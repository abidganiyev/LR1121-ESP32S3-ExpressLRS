#include <Arduino.h>
#include <SPI.h>
#include <driver/gpio.h>

// --- Bolme 3 uzre ESP32-S3 <-> LR1121 pin teyinatlari ---
static constexpr int PIN_SPI_SCK   = 9;
static constexpr int PIN_SPI_MOSI  = 10;
static constexpr int PIN_SPI_MISO  = 11;
static constexpr int PIN_LR_NSS    = 8;
static constexpr int PIN_LR_NRESET = 12;
static constexpr int PIN_LR_BUSY   = 13;
static constexpr int PIN_LR_DIO1   = 14;

// --- Semtech LR1121 User Manual uzre Sistem Opcode-lari ---
static constexpr uint16_t OPCODE_GET_STATUS   = 0x0100;
static constexpr uint16_t OPCODE_GET_VERSION  = 0x0101;
static constexpr uint16_t OPCODE_GET_ERRORS   = 0x010D;
static constexpr uint16_t OPCODE_CLEAR_ERRORS = 0x010E;
static constexpr uint16_t OPCODE_SET_STANDBY  = 0x011C;

static constexpr uint8_t STDBY_CFG_RC   = 0x00;
static constexpr uint8_t STDBY_CFG_XOSC = 0x01; // 32 MHz XOSC rejimi

// Timeout ve NSS->BUSY gecikme muddetleri
static constexpr uint32_t RESET_BUSY_TIMEOUT_US = 500000UL; // 500 ms (tipik ~230 ms)
static constexpr uint32_t CMD_BUSY_TIMEOUT_US   = 10000UL;  // 10 ms
static constexpr uint32_t NSS_BUSY_SETTLE_US    = 3UL;      // NSS qalxdigdan sonra t_BUSY gozleme

SPIClass lrSpi(FSPI);
static uint32_t g_spi_freq_hz = 16000000UL;
static uint8_t  g_last_stat1  = 0;
static uint8_t  g_last_stat2  = 0;

struct SpiRunSummary {
    uint32_t freq_hz;
    bool     all_ok;
    uint32_t reset_busy_us;
    uint32_t seq_elapsed_us;
    uint8_t  hw_ver;
    uint8_t  fw_type;
    uint16_t fw_ver;
    uint16_t err_before;
    uint16_t err_after_xosc;
    uint8_t  final_stat1;
    uint8_t  final_stat2;
};

// ---------------------------------------------------------------------------
// Yardimci cap ve desifre funksiyalari (Bolme 4, Teleb 3 ve 4)
// ---------------------------------------------------------------------------
static void print_hex_bytes(const char *label, const uint8_t *buf, size_t len)
{
    Serial.printf("  %-26s [%u B]: ", label, (unsigned)len);
    for (size_t i = 0; i < len; ++i)
    {
        Serial.printf("%02X%s", buf[i], (i + 1 < len) ? " " : "");
    }
    Serial.println();
}

static const char *cmd_status_str(uint8_t cmd_stat)
{
    switch (cmd_stat)
    {
        case 0x0: return "CMD_FAIL (Emr icra edilmedi)";
        case 0x1: return "CMD_PERR (Parametr/opcode xetasi)";
        case 0x2: return "CMD_OK   (Emr ugurla tamamlandi)";
        case 0x3: return "CMD_DAT  (Cavab melumati hazirdir)";
        default:  return "RESERVED (Namalum)";
    }
}

static const char *chip_mode_str(uint8_t mode)
{
    switch (mode)
    {
        case 0x0: return "SLEEP";
        case 0x1: return "STDBY_RC (Daxili 32MHz RC)";
        case 0x2: return "STDBY_XOSC (Xarici 32MHz Kvars)";
        case 0x3: return "FS (Tezlik sintezatoru)";
        case 0x4: return "RX (Qebul)";
        case 0x5: return "TX (Oturme)";
        default:  return "RESERVED";
    }
}

static const char *reset_src_str(uint8_t rst)
{
    switch (rst)
    {
        case 0x0: return "CLEARED (Temizlenib)";
        case 0x1: return "ANALOG (POR / BOR qida sifirlamasi)";
        case 0x2: return "EXTERNAL (NRESET pini ile sifirlama)";
        case 0x3: return "SYSTEM (Reboot emri)";
        case 0x4: return "WATCHDOG";
        case 0x5: return "NSS_WAKEUP (Yuxudan oyanma)";
        case 0x6: return "RTC_RESTART";
        default:  return "RESERVED";
    }
}

static const char *fw_type_str(uint8_t type)
{
    switch (type)
    {
        case 0x01: return "LR1110 Transceiver";
        case 0x02: return "LR1120 Transceiver";
        case 0x03: return "LR1121 Standart Transceiver (Normal rejim)";
        case 0xF3: return "LR1121 ExpressLRS Transceiver (Normal rejim)";
        case 0xDF: return "LR11xx Bootloader rejimi";
        default:   return "Namalum cip/proshivka tipi";
    }
}

static void decode_status_bytes(uint8_t stat1, uint8_t stat2)
{
    uint8_t cmd_stat = (stat1 >> 1) & 0x07;
    uint8_t irq_act  = stat1 & 0x01;
    uint8_t rst_src  = (stat2 >> 4) & 0x0F;
    uint8_t mode     = (stat2 >> 1) & 0x07;
    uint8_t is_flash = stat2 & 0x01;

    Serial.printf("    Stat1=0x%02X -> Emr statusu : %u = %s | IRQ: %s\n",
                  stat1, cmd_stat, cmd_status_str(cmd_stat),
                  irq_act ? "AKTIV (1)" : "YOXDUR (0)");
    Serial.printf("    Stat2=0x%02X -> Cip rejimi  : %u = %s | Reset sebebi: %u = %s | İcra: %s\n",
                  stat2, mode, chip_mode_str(mode),
                  rst_src, reset_src_str(rst_src),
                  is_flash ? "FLASH (Normal)" : "BOOTLOADER");
}

static void decode_error_bits(uint16_t err)
{
    Serial.printf("    ErrorStat=0x%04X -> ", err);
    if (err == 0)
    {
        Serial.println("Aktiv xeta biti yoxdur (TEMIZ)");
        return;
    }
    if (err & (1U << 0)) Serial.print("[LF_RC_CALIB_ERR] ");
    if (err & (1U << 1)) Serial.print("[HF_RC_CALIB_ERR] ");
    if (err & (1U << 2)) Serial.print("[ADC_CALIB_ERR] ");
    if (err & (1U << 3)) Serial.print("[PLL_CALIB_ERR] ");
    if (err & (1U << 4)) Serial.print("[IMG_CALIB_ERR] ");
    if (err & (1U << 5)) Serial.print("[HF_XOSC_START_ERR: 32MHz Kvars xetasi!] ");
    if (err & (1U << 6)) Serial.print("[LF_XOSC_START_ERR] ");
    if (err & (1U << 7)) Serial.print("[PLL_LOCK_ERR] ");
    if (err & (1U << 8)) Serial.print("[RX_ADC_OFFSET_ERR] ");
    Serial.println();
}

// ---------------------------------------------------------------------------
// Bolme 4, Teleb 1: teleb olunan 4 asagi seviyyeli SPI funksiyasi
// ---------------------------------------------------------------------------

// 1) Aparat sifirlamasi: NRESET aktiv asagidir (>= 100 us LOW saxlanilir)
void lr_reset()
{
    digitalWrite(PIN_LR_NSS, HIGH);
    digitalWrite(PIN_LR_NRESET, LOW);
    delayMicroseconds(2000); // 2 ms LOW impulsu
    digitalWrite(PIN_LR_NRESET, HIGH);
    // NRESET qalxdigdan derhal sonra BUSY xettinin qalxmasina vaxt veririk
    delayMicroseconds(NSS_BUSY_SETTLE_US);
}

// 2) BUSY pini LOW olana qeder mikrosaniye taimautu ile gozleyir
bool lr_wait_busy(uint32_t timeout)
{
    uint32_t t0 = micros();
    while (digitalRead(PIN_LR_BUSY) == HIGH)
    {
        if ((micros() - t0) >= timeout)
        {
            return false;
        }
    }
    return true;
}

// 3) SPI yazma / emr gonderme tranzaksiyasi
bool lr_write(uint16_t opcode, const uint8_t *params, size_t len)
{
    if (!lr_wait_busy(CMD_BUSY_TIMEOUT_US))
    {
        Serial.println("  [XETA] lr_write oncesi BUSY taimaut!");
        return false;
    }

    lrSpi.beginTransaction(SPISettings(g_spi_freq_hz, MSBFIRST, SPI_MODE0));
    digitalWrite(PIN_LR_NSS, LOW);

    // 16-bit opcode gonderilerken MISO xettinden Stat1 ve Stat2 qayidir
    g_last_stat1 = lrSpi.transfer((uint8_t)((opcode >> 8) & 0xFF));
    g_last_stat2 = lrSpi.transfer((uint8_t)(opcode & 0xFF));

    for (size_t i = 0; i < len && params != nullptr; ++i)
    {
        lrSpi.transfer(params[i]);
    }

    digitalWrite(PIN_LR_NSS, HIGH);
    lrSpi.endTransaction();

    // Bolme 4 Meslehet: NSS qalxdigdan sonra BUSY gecikme ile qalxa biler
    delayMicroseconds(NSS_BUSY_SETTLE_US);
    return true;
}

// 4) SPI oxuma emeliyyati (standart emrlerde 2 SPI tranzaksiyasi, GetStatus-da birbasa oxuma)
bool lr_read(uint16_t opcode, const uint8_t *params, size_t len, uint8_t *out, size_t out_len)
{
    if (out == nullptr || out_len == 0)
    {
        return false;
    }

    if (opcode == OPCODE_GET_STATUS)
    {
        // Semtech UM Bolme 3.4.1: GetStatus (0x0100) eyni tranzaksiyada Stat1, Stat2 ve 4 IRQ baytini qaytarir
        if (!lr_wait_busy(CMD_BUSY_TIMEOUT_US))
        {
            return false;
        }
        lrSpi.beginTransaction(SPISettings(g_spi_freq_hz, MSBFIRST, SPI_MODE0));
        digitalWrite(PIN_LR_NSS, LOW);

        out[0] = lrSpi.transfer((uint8_t)((opcode >> 8) & 0xFF));
        if (out_len > 1)
        {
            out[1] = lrSpi.transfer((uint8_t)(opcode & 0xFF));
        }
        for (size_t i = 2; i < out_len; ++i)
        {
            out[i] = lrSpi.transfer(0x00);
        }

        digitalWrite(PIN_LR_NSS, HIGH);
        lrSpi.endTransaction();
        delayMicroseconds(NSS_BUSY_SETTLE_US);

        g_last_stat1 = out[0];
        g_last_stat2 = (out_len > 1) ? out[1] : 0;
        return true;
    }

    // 1-ci SPI tranzaksiyasi: Opcode + parametrleri gonder
    if (!lr_write(opcode, params, len))
    {
        return false;
    }

    // Cipin emri icra edib cavabi daxili SPI FIFO-ya hazirlamasini gozle
    if (!lr_wait_busy(CMD_BUSY_TIMEOUT_US))
    {
        Serial.println("  [XETA] lr_read 2-ci faza oncesi BUSY taimaut!");
        return false;
    }

    // 2-ci SPI tranzaksiyasi: NOP (0x00) baytlari ile cavabi (Stat1 + melumat) MISO-dan oxu
    lrSpi.beginTransaction(SPISettings(g_spi_freq_hz, MSBFIRST, SPI_MODE0));
    digitalWrite(PIN_LR_NSS, LOW);

    for (size_t i = 0; i < out_len; ++i)
    {
        out[i] = lrSpi.transfer(0x00);
    }

    digitalWrite(PIN_LR_NSS, HIGH);
    lrSpi.endTransaction();
    delayMicroseconds(NSS_BUSY_SETTLE_US);

    return true;
}

// ---------------------------------------------------------------------------
// Bolme 4, Teleb 2..5: Tam test ardicilligi
// ---------------------------------------------------------------------------
static SpiRunSummary run_spi_sequence(uint32_t spi_hz)
{
    SpiRunSummary res = {};
    res.freq_hz = spi_hz;
    g_spi_freq_hz = spi_hz;

    Serial.println("======================================================================");
    Serial.printf(" LR1121 SPI Asagi Seviyyeli Testi — Tezlik: %lu MHz (%lu Hz)\n",
                  (unsigned long)(spi_hz / 1000000UL), (unsigned long)spi_hz);
    Serial.println("======================================================================");

    // Addim 1 & 2: Reset -> BUSY olcumu
    Serial.println("\n[1] lr_reset() -> lr_wait_busy()...");
    uint32_t t_rst_start = micros();
    lr_reset();
    bool rst_ok = lr_wait_busy(RESET_BUSY_TIMEOUT_US);
    res.reset_busy_us = micros() - t_rst_start;

    if (!rst_ok)
    {
        Serial.printf("  [UGURSUZ] Reset sonrasi BUSY %lu us erzinde enmedi! SPI/BUSY/NRESET naqillerini yoxlayin.\n",
                      (unsigned long)RESET_BUSY_TIMEOUT_US);
        res.all_ok = false;
        return res;
    }
    Serial.printf("  Reset sonrasi BUSY yuksek qalma muddeti: %lu us (%.2f ms)\n",
                  (unsigned long)res.reset_busy_us, res.reset_busy_us / 1000.0f);

    uint32_t t_seq_start = micros();

    // Addim 3: GetVersion (0x0101) -> cavab: [Stat1, HW, Type, FW_MSB, FW_LSB]
    Serial.println("\n[2] GetVersion (0x0101)...");
    uint8_t ver_buf[5] = {0};
    if (!lr_read(OPCODE_GET_VERSION, nullptr, 0, ver_buf, sizeof(ver_buf)))
    {
        res.all_ok = false;
        return res;
    }
    uint8_t cmd_hdr_stat[2] = {g_last_stat1, g_last_stat2};
    print_hex_bytes("Faza-1 MISO (Stat1,Stat2)", cmd_hdr_stat, 2);
    print_hex_bytes("Faza-2 Cavab (GetVersion)", ver_buf, sizeof(ver_buf));
    decode_status_bytes(ver_buf[0], g_last_stat2);

    res.hw_ver  = ver_buf[1];
    res.fw_type = ver_buf[2];
    res.fw_ver  = ((uint16_t)ver_buf[3] << 8) | ver_buf[4];
    Serial.printf("    HW=0x%02X | Type=0x%02X (%s) | FW=0x%04X\n",
                  res.hw_ver, res.fw_type, fw_type_str(res.fw_type), res.fw_ver);

    // Addim 4: GetErrors (0x010D) -> cavab: [Stat1, ErrMSB, ErrLSB]
    Serial.println("\n[3] GetErrors (0x010D) - Reset sonrasi...");
    uint8_t err_buf[3] = {0};
    if (!lr_read(OPCODE_GET_ERRORS, nullptr, 0, err_buf, sizeof(err_buf)))
    {
        res.all_ok = false;
        return res;
    }
    print_hex_bytes("Cavab (GetErrors #1)", err_buf, sizeof(err_buf));
    decode_status_bytes(err_buf[0], g_last_stat2);
    res.err_before = ((uint16_t)err_buf[1] << 8) | err_buf[2];
    decode_error_bits(res.err_before);

    // Addim 5: ClearErrors (0x010E)
    Serial.println("\n[4] ClearErrors (0x010E)...");
    if (!lr_write(OPCODE_CLEAR_ERRORS, nullptr, 0) || !lr_wait_busy(CMD_BUSY_TIMEOUT_US))
    {
        res.all_ok = false;
        return res;
    }
    uint8_t clr_stat[2] = {g_last_stat1, g_last_stat2};
    print_hex_bytes("MISO (Stat1,Stat2)", clr_stat, 2);
    decode_status_bytes(g_last_stat1, g_last_stat2);

    // Addim 6: SetStandby(XOSC = 0x01) (0x011C)
    Serial.println("\n[5] SetStandby(XOSC = 0x01) (0x011C)...");
    uint8_t stby_param = STDBY_CFG_XOSC;
    if (!lr_write(OPCODE_SET_STANDBY, &stby_param, 1) || !lr_wait_busy(CMD_BUSY_TIMEOUT_US))
    {
        res.all_ok = false;
        return res;
    }
    uint8_t stby_stat[2] = {g_last_stat1, g_last_stat2};
    print_hex_bytes("MISO (Stat1,Stat2)", stby_stat, 2);
    decode_status_bytes(g_last_stat1, g_last_stat2);

    // Addim 7: GetErrors (0x010D) - XOSC kecidinden sonra kvars yoxlamasi
    Serial.println("\n[6] GetErrors (0x010D) - XOSC kecidinden sonra...");
    memset(err_buf, 0, sizeof(err_buf));
    if (!lr_read(OPCODE_GET_ERRORS, nullptr, 0, err_buf, sizeof(err_buf)))
    {
        res.all_ok = false;
        return res;
    }
    print_hex_bytes("Cavab (GetErrors #2)", err_buf, sizeof(err_buf));
    decode_status_bytes(err_buf[0], g_last_stat2);
    res.err_after_xosc = ((uint16_t)err_buf[1] << 8) | err_buf[2];
    decode_error_bits(res.err_after_xosc);

    // Addim 8: GetStatus (0x0100) -> [Stat1, Stat2, Irq3, Irq2, Irq1, Irq0]
    Serial.println("\n[7] GetStatus (0x0100) - Yekun veziyyet...");
    uint8_t stat_buf[6] = {0};
    if (!lr_read(OPCODE_GET_STATUS, nullptr, 0, stat_buf, sizeof(stat_buf)))
    {
        res.all_ok = false;
        return res;
    }
    res.seq_elapsed_us = micros() - t_seq_start;

    print_hex_bytes("Cavab (GetStatus 6B)", stat_buf, sizeof(stat_buf));
    decode_status_bytes(stat_buf[0], stat_buf[1]);

    res.final_stat1 = stat_buf[0];
    res.final_stat2 = stat_buf[1];
    uint8_t final_mode = (stat_buf[1] >> 1) & 0x07;
    bool xosc_ok = (final_mode == 0x02) && ((res.err_after_xosc & (1U << 5)) == 0);
    res.all_ok = xosc_ok && (res.hw_ver != 0x00) && (res.hw_ver != 0xFF);
    return res;
}

static void run_all_tests()
{
    SpiRunSummary s16 = run_spi_sequence(16000000UL);
    delay(50);
    SpiRunSummary s4  = run_spi_sequence(4000000UL);

    Serial.println("\n==================== 16 MHz vs 4 MHz MUQAYISE ====================");
    Serial.printf("  16 MHz -> Netice: %-7s | Reset BUSY: %lu us | SPI ardicilliq vaxti: %lu us | Type: 0x%02X | FW: 0x%04X | ErrAfterXOSC: 0x%04X\n",
                  s16.all_ok ? "UGURLU" : "XETALI",
                  (unsigned long)s16.reset_busy_us,
                  (unsigned long)s16.seq_elapsed_us,
                  s16.fw_type, s16.fw_ver, s16.err_after_xosc);
    Serial.printf("   4 MHz -> Netice: %-7s | Reset BUSY: %lu us | SPI ardicilliq vaxti: %lu us | Type: 0x%02X | FW: 0x%04X | ErrAfterXOSC: 0x%04X\n",
                  s4.all_ok ? "UGURLU" : "XETALI",
                  (unsigned long)s4.reset_busy_us,
                  (unsigned long)s4.seq_elapsed_us,
                  s4.fw_type, s4.fw_ver, s4.err_after_xosc);
    Serial.println("==================================================================\n");
    Serial.println("Tekrar test ucun Serial Monitor-da 'r' gonderin.");
}

void setup()
{
    Serial.begin(115200);
    uint32_t t_wait = millis();
    while (!Serial && (millis() - t_wait) < 3000)
    {
        delay(10);
    }

    pinMode(PIN_LR_NSS, OUTPUT);
    digitalWrite(PIN_LR_NSS, HIGH);

    pinMode(PIN_LR_NRESET, OUTPUT);
    digitalWrite(PIN_LR_NRESET, HIGH);

    pinMode(PIN_LR_BUSY, INPUT);
    pinMode(PIN_LR_DIO1, INPUT);

    // SPI Mode 0, MSB first; MISO xettinde ESP terefde daxili pull-up aktiv edilir (Bolme 3)
    lrSpi.begin(PIN_SPI_SCK, PIN_SPI_MISO, PIN_SPI_MOSI, -1);
    gpio_pullup_en((gpio_num_t)PIN_SPI_MISO);

    Serial.println("\n*** ESP32-S3 + LR1121 Asagi Seviyyeli SPI Test Eskizi ***");
    run_all_tests();
}

void loop()
{
    if (Serial.available() > 0)
    {
        int ch = Serial.read();
        if (ch == 'r' || ch == 'R')
        {
            run_all_tests();
        }
    }
    delay(20);
}