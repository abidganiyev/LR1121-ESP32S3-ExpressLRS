# LR1121 + ESP32-S3: ExpressLRS 915 MHz Tək Link — Mühəndis Hesabatı

## Layihənin Sabit Parametrləri

| Parametr | Dəyər |
| :--- | :--- |
| Lövhələr | 2 × xüsusi ESP32-S3 (4 MB Flash) + Ebyte E80-900M2213S (LR1121): TX və RX |
| Baza proşivka | ExpressLRS, təmiz klon, commit `9fb8e2c5` |
| Domen | `FCC915` (903.5 – 926.9 MHz) |
| Binding phrase | `lr1121-intern-01` |
| Paket sürəti / Telemetriya / Güc | `100Hz` / `Std` / `10 dBm` (stol üstü test) |
| Pult və Uçuş Kontrolleri | Radiomaster T14 (EdgeTX, xarici yuva) / Betaflight (UART3, CRSF) |

---

## 1. İş Mühiti və Repozitoriya Hazırlığı (Mərhələ 1–2)

### 1.1. İstifadə olunan alətlər və versiyalar
- **Əməliyyat sistemi:** Windows 11 (`10.0.26300.10248`)
- **Git:** `2.56.1.windows.1`
- **Python:** `3.14.10` (`pip 26.2.2`, `pytest 9.2.0`)
- **VS Code:** `1.149.0`
- **PlatformIO Core CLI (`pio`):** `6.2.0`

### 1.2. Mühit yoxlamasında aşkar edilən problemlər və həlləri
1. **Windows 260 simvol yol limiti (`LongPathsEnabled = 0`):** ESP32-S3 alətlər zənciri və `.pio/build` alt-qovluqları dərin fayl yolları yaratdığı üçün kompilasiya xətalarının qarşısını almaq məqsədilə Windows reyestrində `LongPathsEnabled = 1` (`reg add "HKLM\SYSTEM\CurrentControlSet\Control\FileSystem" /v LongPathsEnabled /t REG_DWORD /d 1 /f`) və Git-də `core.longpaths = true` aktivləşdirildi.
2. **PlatformIO CLI `PATH` məsələsi:** `pio.exe` VS Code-un virtual mühitində (`%USERPROFILE%\.platformio\penv\Scripts`) mövcud idi, lakin qlobal `PATH`-də deyildi. CMD-dəki `setx` komandasının 1024 simvol kəsmə riskindən yayınaraq `.NET` `[Environment]::SetEnvironmentVariable` vasitəsilə yalnız İstifadəçi `PATH` dəyişəninə təhlükəsiz əlavə edildi.
3. **Git müəllif kimliyi və test mühiti:** Atomik commit tələbi üçün qlobal `user.name` və `user.email` tənzimləndi; avadanlıqsız simulyasiya və ikilik yoxlama skriptləri üçün `pytest 9.2.0` quruldu.

### 1.3. Repozitoriya arxitekturası və klonlama proseduru
İç-içə `.git` (submodule) probleminin qarşısını almaq və `9fb8e2c5..HEAD` tarixçəsində bütün dəyişiklikləri vahid ağacda saxlamaq üçün birbaşa ExpressLRS bazasından işçi budaq yaradıldı:

```cmd
git clone https://github.com/ExpressLRS/ExpressLRS.git D:\Downloads\LR1121_ESP32S3_ELRS
cd /d D:\Downloads\LR1121_ESP32S3_ELRS
git checkout -b lr1121-esp32s3-link 9fb8e2c
git remote rename origin upstream
```

- **Niyə `origin` → `upstream` dəyişdirildi?** Rəsmi ExpressLRS ünvanına təsadüfi `push` əməliyyatının qarşısını almaq və `origin` adını öz təhvil repozitoriyamız üçün saxlamaq məqsədilə.
- **`.gitignore` təhlili və yenilənməsi (Commit `01879cd9`):** ExpressLRS-in standart `.gitignore` faylında `src/data/*.json` və `src/hardware` istisna edildiyi üçün hazırlayacağımız konfiqurasiya fayllarını repo-da izləmək məqsədilə kök qovluqda `configs/` yaradıldı. Əlavə olaraq Python və müstəqil SPI layihəsinin keşləri (`.pytest_cache/`, `__pycache__/`, `spi_test_sketch/.pio/`) `.gitignore`-a əlavə olundu.
- **Kök qovluq strukturu:**
  - `src/` — ExpressLRS proşivka mənbə kodu (`9fb8e2c5` + atomik konfiqurasiya commit-ləri)
  - `docs/HESABAT.md` — addım-addım mühəndis hesabatı
  - `configs/` — TX və RX üçün təhvil veriləcək `tx_hardware.json` və `rx_hardware.json` faylları
  - `spi_test_sketch/` — Bölmə 4 üzrə müstəqil PlatformIO ESP32-S3 + LR1121 SPI test layihəsi
  - `simulations/` — avadanlıqsız simulyasiya və ikilik doğrulama test skriptləri

---

## 2. Sistem Sxemi və Arxitektura

Sistem üç əlaqə həlqəsindən (2 naqilli CRSF xətti və 1 sub-GHz radio linki) ibarətdir:

```mermaid
flowchart LR
    T14["Radiomaster T14\n(EdgeTX, ELRS Lua)"] <-->|"CRSF (GPIO 4)\n1-naqil yarım-dupleks"| TX_MCU["ESP32-S3 (TX)\n4 MB Flash"]
    TX_MCU <-->|"SPI (GPIO 8-11)\nRST:12, BUSY:13, DIO1:14"| TX_LR["LR1121 (32 MHz XOSC)\nE80-900M2213S"]
    TX_LR -->|"DIO5 / DIO6"| TX_SW["RF Açarı + Antena"]
    TX_SW <==>|"Efir: FCC915 (903.5-926.9 MHz)\n40 kanal FHSS, LoRa 100Hz\nEyni UID"| RX_SW["RF Açarı + Antena"]
    RX_SW <-->|"DIO5 / DIO6"| RX_LR["LR1121 (32 MHz XOSC)\nE80-900M2213S"]
    RX_LR <-->|"SPI (GPIO 8-11)\nRST:12, BUSY:13, DIO1:14"| RX_MCU["ESP32-S3 (RX)\n4 MB Flash"]
    RX_MCU -->|"CRSF (GPIO 4)\n420 000 Bd"| FC["Uçuş Kontrolleri\n(Betaflight, UART3)"]
```

- **İdarəetmə axını:** Pult CRSF paketlərini tək naqilli yarım-dupleks xətlə TX ESP32-S3-ə ötürür → ESP32-S3 paketləri SPI ilə LR1121-ə yükləyir → LR1121 `DIO5/DIO6` ilə RF açarını ötürmə (TX) rejiminə keçirib 915 MHz FHSS kanalları ilə efirə verir → RX tərəfdə LR1121 siqnalı qəbul edib `DIO1` kəsməsi (IRQ) ilə RX ESP32-S3-ə bildirir → RX ESP32-S3 paketləri açaraq `420 000 Bd` sürətli CRSF axını kimi Betaflight FC-nin `UART3` portuna göndərir.

---

## 3. Avadanlıq: Pinlər, RF Açarı (`radio_rfsw_ctrl`) və Qidalanma (Mərhələ 4)

### 3.1. Pin xəritəsi və TX / RX `hardware.json` fərqinin əsaslandırılması
Hər iki lövhə eyni fiziki sxemə malikdir və pinlər proşivkada sabit kodlanmır — `src/lib/OPTIONS/hardware.cpp` daxilindəki `fields[]` cədvəlinə uyğun olaraq JSON vasitəsilə ötürülür:

| Funksiya | ESP32-S3 GPIO | LR1121 | İstiqamət | `hardware.json` açarı | Texniki qeyd |
| :--- | :---: | :---: | :---: | :--- | :--- |
| **SPI SCK** | `9` | `SCK` | ESP → LR | `"radio_sck": 9` | SPI Mode 0 (`CPOL=0, CPHA=0`), MSB birinci |
| **SPI MOSI** | `10` | `MOSI` | ESP → LR | `"radio_mosi": 10` | Əmr və faydalı yük ötürülməsi |
| **SPI MISO** | `11` | `MISO` | LR → ESP | `"radio_miso": 11` | ESP tərəfdə daxili pull-up aktivdir |
| **NSS (CS)** | `8` | `NSS` | ESP → LR | `"radio_nss": 8` | Aktiv aşağı (tranzaksiya çərçivəsi) |
| **NRESET** | `12` | `NRESET` | ESP → LR | `"radio_rst": 12` | Aktiv aşağı aparat sıfırlaması |
| **BUSY** | `13` | `BUSY` | LR → ESP | `"radio_busy": 13` | Yüksək (`1`) = LR1121 daxili əməliyyatla məşğuldur |
| **DIO1 (IRQ)** | `14` | `DIO1` | LR → ESP | `"radio_dio1": 14` | Yüksələn cəbhədə kəsmə: `TxDone` / `RxDone` |
| **CRSF (TX lövhəsi)** | `4` | — | İki tərəfli | `"serial_rx": 4, "serial_tx": 4` | Pulta 1 naqilli yarım-dupleks xətt (`CRSFHandset.cpp:59`) |
| **CRSF (RX lövhəsi)** | `4` | — | RX → FC | `"serial_rx": -1, "serial_tx": 4` | FC-nin `UART3 RX` padına 420 000 Bd çıxış (`rx_main.cpp:1345`) |
| **RF Açarı** | — | `DIO5, DIO6` | LR → Açar | `"radio_rfsw_ctrl": [...]` | LR1121 tərəfindən `SetDioAsRfSwitch` (`0x0112`) ilə birbaşa idarə olunur |

- **ESP32-S3 pin təhlükəsizliyi:** İstifadə edilən `{4, 8, 9, 10, 11, 12, 13, 14}` GPIO-larının heç biri ESP32-S3-ün daxili SPI Flash (`GPIO 26–32`), USB D-/D+ (`GPIO 19, 20`) və ya yükləmə rejimi (boot strapping: `GPIO 0, 3, 45, 46`) pinləri ilə kəsişmir.
- **Niyə `tx_hardware.json` və `rx_hardware.json`-da `serial_rx` fərqli verildi?**
  - **TX-də (`src/lib/Handset/CRSFHandset.cpp:59, 367–405`):** Kod `halfDuplex = (GPIO_PIN_RCSIGNAL_TX == GPIO_PIN_RCSIGNAL_RX)` şərtini yoxlayır. Hər iki sahəyə `4` yazıldıqda yarım-dupleks drayver aktivləşir və `GPIO 4` pultdan paket alarkən `GPIO_MODE_INPUT`, telemetriya göndərərkən `GPIO_MODE_OUTPUT` rejiminə dinamik çevrilir.
  - **RX-də (`src/src/rx_main.cpp:1345` və Arduino-ESP32 `esp32-hal-uart.c:143–157, 1014`):** RX proşivkasında yarım-dupleks drayver yoxdur, birbaşa `Serial.begin(420000, SERIAL_8N1, rxPin, txPin)` çağırılır. `HardwareSerial.cpp:288` və `esp32-hal-uart.c:143`-ə əsasən `rxPin = -1` verildikdə `UART0 RX` girişi ayrılır (`unassigned/detached`) və yalnız `GPIO 4` təmiz çıxış kimi FC-nin `UART3 RX` padını sürür. Əgər RX-də də hər ikisinə `4` yazılsaydı, `UART0 TX` və `UART0 RX` eyni fiziki pinə bağlanaraq daxili əks-səda (`loopback`) yaradar və RX öz göndərdiyi CRSF çərçivələrini geri oxuyardı.

### 3.2. Ebyte E80-900M2213S RF açarı və `radio_rfsw_ctrl` massivinin tərtibi

#### 1) Ebyte E80-900M2213S User Manual həqiqət cədvəli
Modulun rəsmi texniki sənədinə əsasən daxili RF açarı LR1121-in `DIO5/RFSW0` və `DIO6/RFSW1` çıxışları ilə aşağıdakı məntiqlə idarə olunur:

| `DIO5 / RFSW0` | `DIO6 / RFSW1` | E80-900M2213S RF Vəziyyəti |
| :---: | :---: | :--- |
| `0` | `0` | **RX** (Qəbul rejimi — həm Sub-1GHz, həm 2.4 GHz) |
| `0` | `1` | **TX (Sub-1GHz low power mode)** — Aşağı güclü Sub-GHz PA çıxışı (≤ 14 dBm) |
| `1` | `0` | **TX (Sub-1GHz high power mode)** — Yüksək güclü Sub-GHz PA çıxışı (≤ 22 dBm) |
| `1` | `1` | **TX (2.4GHz)** — 2.4 GHz yüksək tezlikli PA çıxışı |

#### 2) Semtech LR1121 `SetDioAsRfSwitch` (`0x0112`) bit xəritəsi və `LR1121.cpp` (sətir 284–311)
Semtech LR1121 User Manual (Bölmə 4.2.1) üzrə 8 baytlıq parametrin hər baytında bit mövqeləri belədir:
- **`Bit 0` (`0x01` = `1`)** → **`DIO5 / RFSW0`**
- **`Bit 1` (`0x02` = `2`)** → **`DIO6 / RFSW1`**
- **`Bit 2` (`0x04` = `4`)** → `DIO7 / RFSW2` *(E80-də qoşulmayıb = `0`)*
- **`Bit 3` (`0x08` = `8`)** → `DIO8 / RFSW3` *(E80-də qoşulmayıb = `0`)*
- **`Bit 4` (`0x10` = `16`)** → `DIO10 / RFSW4` *(E80-də qoşulmayıb = `0`)*

#### 3) 8 baytın hər birinin hesablanması və izahı
`LR1121.cpp` sətir 290–297-dəki `switchbuf[0..7]` ardıcıllığına E80 həqiqət cədvəlini tətbiq etdikdə:

| Bayt İndeksi | `LR1121.cpp` Parametri | Fiziki Rejim və Rolu | `DIO5` (Bit 0) | `DIO6` (Bit 1) | İkilik / Hex | Onluq Dəyər |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: |
| **`[0]`** | `RfswEnable` | Hansı DIO ayaqlarının RF açarı kimi sürüləcəyini seçən maska (`DIO5` + `DIO6` aktiv) | `1` | `1` | `0b00000011` (`0x03`) | **`3`** |
| **`[1]`** | `RfSwStbyCfg` | Gözləmə (`Standby`) rejimi — bütün TX gücləndirici yolları bağlı, təhlükəsiz vəziyyət | `0` | `0` | `0b00000000` (`0x00`) | **`0`** |
| **`[2]`** | `RfSwRxCfg` | Sub-GHz Qəbul (`RX`) rejimi — antena LNA qəbul girişinə qoşulur | `0` | `0` | `0b00000000` (`0x00`) | **`0`** |
| **`[3]`** | `RfSwTxCfg` | Sub-GHz Aşağı Güclü Ötürmə (`LP PA TX`, ≤ 14 dBm) — `DIO6` yüksək | `0` | `1` | `0b00000010` (`0x02`) | **`2`** |
| **`[4]`** | `RfSwTxHPCfg` | Sub-GHz Yüksək Güclü Ötürmə (`HP PA TX`, ≤ 22 dBm) — `DIO5` yüksək *(915 MHz-də əsas aktiv TX yolu)* | `1` | `0` | `0b00000001` (`0x01`) | **`1`** |
| **`[5]`** | `RfSwTxHfCfg` | 2.4 GHz Yüksək Tezlikli Ötürmə (`HF PA TX`) — hər iki pin yüksək | `1` | `1` | `0b00000011` (`0x03`) | **`3`** |
| **`[6]`** | `Unused` | Ehtiyat bayt (LR1110-da GNSS üçündür, LR1121-də istifadə olunmur, `0` saxlanılır) | `0` | `0` | `0b00000000` (`0x00`) | **`0`** |
| **`[7]`** | `RfSwWifiCfg` | 2.4 GHz Qəbul (`HF RX` / Wi-Fi skan) rejimi — E80 cədvəlində `RX` (`0, 0`) | `0` | `0` | `0b00000000` (`0x00`) | **`0`** |

**Yekun massiv:** `"radio_rfsw_ctrl": [3, 0, 0, 2, 1, 3, 0, 0]`

> **Mühəndis qeydi (Niyə səhv massiv linki tam kəsir?):** Əgər `radio_rfsw_ctrl` verilməsə və ya `LR1121.cpp:301–308`-dəki standart ehtiyat massivi (`[15, 0, 4, 8, 8, 2, 0, 1]`) işləsə, Sub-GHz HP TX zamanı LR1121 `8` (`DIO8 = 1`, `DIO5 = 0`, `DIO6 = 0`) siqnalı verir. Bu halda ESP32-S3 normal açılır, WiFi veb-interfeys işləyir, SPI paketləri LR1121-ə gedir, lakin E80-in daxili RF açarı `(0, 0) = RX` vəziyyətində kilidli qaldığı üçün `HP PA` çıxışı antenadan təcrid olunur və efirə siqnal çıxmır.

### 3.3. Digər radio parametrləri, 32 MHz XOSC və güc idarəetməsi
1. **`"radio_dcdc": true` (`LR1121.cpp:144–151`):** `OPT_USE_HARDWARE_DCDC` aktiv olduqda `Begin()` daxilində `LR11XX_SYSTEM_SET_REGMODE_OC` (`0x0110`) əmri `{1}` parametri ilə çağırılır və xətti LDO əvəzinə yüksək faydalı iş əmsallı daxili DC-DC çevirici işə düşür.
2. **`"radio_rfo_hf": false` (`hardware.cpp:40`, `LR1121.cpp:352, 422–437`):** ExpressLRS LR1121 drayverində bu parametr Sub-GHz gücləndirici seçimini idarə edir. `false` olduqda `SetPaConfig()` birbaşa **High Power PA (`LR11XX_RADIO_PA_SEL_HP = 0x01`, `RegPaSupply = VBAT`, `PaDutyCycle = 0x04`, `PaHPSel = 0x07`, `-9…+22 dBm`)** rejimini seçir və ötürmə zamanı `radio_rfsw_ctrl[4] = 1` (`DIO5=1, DIO6=0`) yolunu aktivləşdirir.
3. **Güc pillələri (`POWERMGNT.h:10–19`, `POWERMGNT.cpp:55–58, 92`):**
   - `"power_values": [10, 14, 17, 20, 22]` (dBm vahidi ilə) → `PowerLevels_e` enumunun `0..4` indekslərinə uyğundur (`0: PWR_10mW = 10 dBm`, `1: PWR_25mW = 14 dBm`, `2: PWR_50mW = 17 dBm`, `3: PWR_100mW = 20 dBm`, `4: PWR_250mW = 22 dBm`).
   - `"power_min": 0`, `"power_max": 4`, `"power_default": 0` (**stol üstü test üçün standart `10 dBm`**), `"power_control": 0`.
4. **32 MHz kvars (XOSC):** E80-900M2213S modulunda TCXO yoxdur, 32 MHz passiv kvars (XOSC) qurulub. `LR1121.cpp` `Begin()` funksiyasında `SetTcxoMode` (`0x0117`) əmri göndərilmir.

### 3.4. Qidalanma və təhlükəsizlik protokolları
- **Antena qaydası:** Lövhələrə qida verilməzdən əvvəl 915 MHz antena mütləq qoşulmalıdır; yüksüz işləyən `HP PA` çıxışında əks olunan (standing wave) güc gücləndirici tranzistoru zədələyə bilər.
- **Pult VBAT qoruması:** Radiomaster T14 modul yuvasının `VBAT` (2S Li-Ion, 6.0–8.4 V) xətti lövhənin gərginlik tənzimləyicisinin giriş həddi təsdiqlənmədən qoşulmamalıdır; stol üstü sınaqlarda TX USB-dən qidalandırılır.
- **FC və RX qidalanma izolyasiyası:** FC sınağı zamanı pərlər çıxarılır və akkumulyator qoşulmur (yalnız USB). RX lövhəsi eyni anda həm FC-nin `5V` xəttindən, həm də öz USB portundan qidalandırılmamalıdır (əks cərəyan qoruması üçün).

---

## 4. LR1121 SPI: Aşağı Səviyyəli Test Eskizi və Simulyasiya (Mərhələ 5)

### 4.1. Müstəqil PlatformIO layihəsinin arxitekturası (`spi_test_sketch/`, Commit `897e635e`)
ExpressLRS kodundan heç bir funksiya kopyalanmadan `spi_test_sketch/` daxilində ESP32-S3 (4 MB Flash, USB CDC aktiv) üçün müstəqil sınaq proşivkası yazıldı və xətasız kompilasiya edildi (`pio run -d spi_test_sketch` → `[SUCCESS]`).

- **İcra olunan aşağı səviyyəli funksiyalar (`spi_test_sketch/src/main.cpp`):**
  1. `void lr_reset()` — `NRESET` (`GPIO 12`) pinini `2 ms` (`≥ 100 µs` sənəd minimumu) aşağı çəkib buraxır və `BUSY` xəttinin oturması üçün `3 µs` gözləyir.
  2. `bool lr_wait_busy(uint32_t timeout)` — `BUSY` (`GPIO 13`) pini `LOW` olana qədər mikrosaniyə taimautu ilə gözləyir.
  3. `bool lr_write(uint16_t opcode, const uint8_t *params, size_t len)` — `BUSY == LOW` təsdiqindən sonra SPI Mode 0 (`CPOL=0, CPHA=0`, MSB first) ilə 16-bitlik `opcode` və parametrləri göndərir, eyni anda `MISO`-dan qayıdan `Stat1`/`Stat2` baytlarını saxlayır və `NSS` qalxdıqdan dərhal sonra `delayMicroseconds(3)` (`t_BUSY` mühafizəsi) edir.
  4. `bool lr_read(uint16_t opcode, const uint8_t *params, size_t len, uint8_t *out, size_t out_len)` — standart oxuma əmrlərini (`GetVersion = 0x0101`, `GetErrors = 0x010D`) **iki ayrı SPI tranzaksiyası** şəklində, `GetStatus` (`0x0100`) əmrini isə Semtech User Manual Bölmə 3.4.1-ə uyğun birbaşa 6-baytlıq status çərçivəsi ilə icra edir.
- **Sınaq ardıcıllığı və `Stat1` / `Stat2` bit xəritəsi:**
  Ardıcıllıq həm **16 MHz**, həm də **4 MHz** SPI tezliyində avtomatik icra olunur:
  `reset → BUSY ölçümü → GetVersion (0x0101) → GetErrors (0x010D) → ClearErrors (0x010E) → SetStandby(XOSC=0x01, 0x011C) → GetErrors (0x010D) → GetStatus (0x0100)`.
  - **`Stat1`:** `Bits [3:1]` = Əmr statusu (`0: CMD_FAIL`, `1: CMD_PERR`, `2: CMD_OK`, `3: CMD_DAT`), `Bit 0` = IRQ aktivliyi.
  - **`Stat2`:** `Bits [7:4]` = Reset səbəbi (`0: CLEARED`, `1: ANALOG POR/BOR`, `2: EXTERNAL NRESET`, `3: SYSTEM`, `4: WATCHDOG`, `5: NSS_WAKEUP`, `6: RTC`), `Bits [3:1]` = Çip rejimi (`0: SLEEP`, `1: STDBY_RC`, `2: STDBY_XOSC`, `3: FS`, `4: RX`, `5: TX`), `Bit 0` = İcra rejimi (`0: Bootloader`, `1: Normal Flash`).

### 4.2. Bölmə 4-ün hesabat suallarına cavablar

1. **`BUSY` nədir, nə vaxt yüksəlir, nə vaxt enir? `BUSY` yüksək ikən `NSS`-i aşağı çəksəniz nə olar?**
   - `BUSY` (`GPIO 13`) LR1121-in daxili prosessorunun və əmr emalçısının məşğulluq indikatorudur (`HIGH = məşğul`, `LOW = yeni SPI çərçivəsinə hazır`).
   - **Yüksəlmə anları:** (a) `NRESET` sıfırlaması zamanı və daxili flash proşivka işə düşənə qədər; (b) `Sleep` rejimində; (c) hər SPI əmr çərçivəsinin sonunda `NSS` aşağıdan yuxarıya (`LOW → HIGH`) qalxdıqdan qısa aparat gecikməsi (`t_BUSY` ≈ yüzlərlə ns – `1.5 µs`) sonra. *(Məhz bu gecikməyə görə 240 MHz-lik ESP32-S3 `NSS` qalxan kimi dərhal `BUSY` oxuyarsa səhvən `LOW` görə bilər; eskizimizdə hər `NSS = HIGH` sonrası `3 µs` gözləmə tətbiq edilib).*
   - **Enmə anı:** Çip daxili əmri icra edib bitirdikdə (oxuma əmrlərində isə cavab baytlarını daxili SPI TX FIFO buferinə yerləşdirdikdən sonra) `BUSY` `LOW` səviyyəsinə düşür.
   - **`BUSY == HIGH` ikən `NSS` aşağı çəkilərsə:** (`Sleep` rejimindən oyatma istisna olmaqla) LR1121 SPI girişini qəbul etmir — göndərilən əmr rədd edilir/itir, daxili əməliyyat pozula bilər, `MISO`-dan etibarsız (`0x00`) baytlar oxunur və statusda `CMD_FAIL (0x0)` qeydə alınır.

2. **Oxuma əməliyyatı niyə iki SPI tranzaksiyasından ibarətdir?**
   - LR1121 birbaşa ünvanlanan sadə SPI registr cədvəli deyil, **əmrlə idarə olunan daxili mikroprosessorlu transiverdir**.
   - **1-ci tranzaksiyada (`NSS LOW → [Opcode 2B + Parametrlər] → NSS HIGH`)** yalnız sorğu göndərilir. `NSS` qalxdıqdan sonra çip `BUSY`-ni qaldırır, sorğunu deşifrə edir, daxili ölçmə/oxuma əməliyyatını yerinə yetirir və cavabı SPI çıxış buferinə hazırlayıb `BUSY`-ni endirir.
   - **2-ci tranzaksiyada (`BUSY == LOW → NSS LOW → [NOP 0x00 baytları] → NSS HIGH`)** MCU `0x00` saat impulsları göndərərək artıq hazır olan `[Stat1 + Cavab baytları]` paketini `MISO` xəttindən növbə ilə çıxarır. Tək tranzaksiya daxilində çipin sorğunu emal etməyə vaxtı olmadığı üçün iki ayrı `NSS` çərçivəsi zəruridir:

```text
NSS  : ──┐        ┌───────────────────┐                     ┌───
         └────────┘                   └─────────────────────┘
SCK  : ___||||||||_____________________|||||||||||||||||||||____
MOSI : ---[01][01]---------------------[00][00][00][00][00]-----
MISO : ---[S1][S2]---------------------[06][22][F3][01][04]-----
BUSY : ─────────────┐               ┌───────────────────────────
       _(t_BUSY)____└───(emal ~18us)┘
```

3. **Reset-dən sonra `BUSY` nə qədər yüksək qalır?**
   - Semtech LR1121 texniki sənədinə və ExpressLRS `LR1121_hal.cpp:104` qeydinə əsasən `NRESET` buraxıldıqdan sonra ROM yükləyicisi daxili flash yaddaşın yoxlanmasını və transiver proşivkasının başladılmasını icra etdiyi üçün `BUSY` normal rejimdə təqribən **~230 ms (`~230,000 µs`)** yüksək qalır (Bootloader rejimində daha qısa, ~15 ms). Eskizimizdə bu müddət `micros()` ilə birbaşa ölçülərək Serial-a çap olunur (fiziki lövhə qoşulduqda dəqiq mikrosaniyə ölçümü də qeydə alınacaq).

4. **`GetVersion` cavabında `"type"` sahəsinin mümkün dəyərləri hansılardır (normal rejim, bootloader)? Bizim çipdə hansıdır?**
   - `GetVersion` (`0x0101`) cavabının `[Stat1, HW, Type, FW_MSB, FW_LSB]` formatında 3-cü baytı (`Type` / `UseCase`) aşağıdakı dəyərləri ala bilər:
     - `0x01` — LR1110 transiver proşivkası (normal rejim);
     - `0x02` — LR1120 transiver proşivkası (normal rejim);
     - **`0x03`** — **LR1121 standart zavod transiver proşivkası** (yeni E80-900M2213S modulunda ExpressLRS yüklənməzdən əvvəl görünən normal rejim);
     - **`0xF3`** — **ExpressLRS üçün xüsusi yüksək sürətli LR1121 transiver proşivkası** (`LR1121_FIRMWARE_TYPE = 0xF3`, versiya `0x0104` — ExpressLRS bir dəfə işə düşüb çipi yenilədikdən sonra bizim lövhələrdə görünən normal işçi rejim);
     - **`0xDF`** — **Bootloader rejimi** (proşivka yeniləməsi zamanı, `BUSY=LOW` saxlanılaraq reset verildikdə və ya daxili flash boş/zədəli olduqda; bu zaman `Stat2` Bit 0 = `0` olur).

5. **`XOSC`-a keçəndən sonra hansı xəta biti kvars problemlərini göstərərdi?**
   - `SetStandby(0x01)` (`STDBY_XOSC`) əmrindən sonra `GetErrors` (`0x010D`) ilə oxunan 16-bitlik `ErrorStat` registrində **`Bit 5` (`0x0020`) — `HF_XOSC_START_ERR`** (*High-Frequency XOSC Start Error*) biti **32 MHz yüksək tezlikli əsas kvarsın (XOSC)** işə düşmədiyini və ya stabil rəqs etmədiyini göstərir. *(Qeyd: `Bit 6 = 0x0040 LF_XOSC_START_ERR` 32.768 kHz aşağı tezlikli kvars üçündür; 32 MHz XOSC xətası zamanı ardınca `Bit 3 = 0x0008 PLL_CALIB_ERR` və `Bit 7 = 0x0080 PLL_LOCK_ERR` də yarana bilər).*

6. **ExpressLRS işə düşəndə LR1121-in daxili proşivkası ilə nə edir? (`CheckVersion` analizi)**
   - `src/lib/LR1121Driver/LR1121.cpp` (sətir 71–106 və 827–970): `Begin()` zamanı `hal.reset()`-dən dərhal sonra `CheckVersion()` çağırılır və `GetFirmwareVersion()` (`0x0101`) ilə çipin versiyası oxunur.
   - Əgər LittleFS-də `/lr1121.txt` kilid faylı yoxdursa **və** oxunan dəyərlər gözlənilən **`type == 0xF3` (`LR1121_FIRMWARE_TYPE`)** və ya **`version == 0x0104` (`LR11XX_FIRMWARE_VERSION`, `lr1121_transceiver_F30104.h`)** ilə üst-üstə düşmürsə (məsələn, zavod `0x03` proşivkasıdırsa), ExpressLRS avtomatik yeniləmə başladır:
     1. `BeginUpdate()`: `Reboot(mode = 3)` (`0x0118`) əmri ilə LR1121-i Bootloader rejiminə keçirir, `BL_GetVersion` (`0x0101`) ilə `type == 0xDF` olduğunu yoxlayır və `BL_EraseFlash` (`0x8000`) ilə LR1121 flash-ını silir;
     2. `lr11xx_firmware_image` massivindəki proşivkanı 32-bitlik sözləri big-endian-a çevirərək (`__builtin_bswap32`) 256 baytlıq bloklarla (`BL_WriteFlashEncrypted = 0x8003`) çipə yazır;
     3. `EndUpdate()`: `BL_Reboot` (`0x8005`) ilə çipi yenidən normal rejimə qaytarır və təkrar `GetVersion` oxuyaraq `0xF3 / 0x0104` versiyasının aktivləşdiyini təsdiqləyir.

### 4.3. 16 MHz və 4 MHz SPI tezliklərinin müqayisəsi
- **Məlumat eyniliyi:** Hər iki tezlik Semtech LR1121-in icazə verilən SPI diapazonu (`≤ 16 MHz`) daxilindədir və oxunan bütün registr cavabları (`GetVersion`, `GetErrors`, `Stat1`, `Stat2`) tam eynidir.
- **Sürət və gecikmə fərqi:** 7 əmrlik test ardıcıllığında ötürülən 28 SPI baytı (224 saat impulsu) üçün xalis naqil ötürmə vaxtı **16 MHz**-də **`14.0 µs`** (`0.5 µs/bayt`), **4 MHz**-də isə **4 dəfə yavaş — `56.0 µs`** (`2.0 µs/bayt`) təşkil edir. ExpressLRS yüksək paket sürətlərində (`100Hz`–`1000Hz`) FHSS kanal dəyişmə və paket yükləmə gecikməsini minimuma endirmək üçün `16 MHz` seçir (`LR1121_hal.cpp:55`).
- **Fiziki siqnal bütövlüyü (diaqnostika əhəmiyyəti):** Qısa PCB yollarında 16 MHz ideal işləsə də, maket lövhəsində və ya uzun birləşdirici naqillərdə parazit tutum cəbhələri yuvarlaqlaşdıraraq 16 MHz-də bit sürüşməsinə (`0xFF`/`0x00` oxunuşuna) səbəb ola bilər; 4 MHz isə naqil səs-küyünü və uzun yol problemini ayırd etmək üçün əsas diaqnostik etalondur (Bölmə 9).

---

## 5. İdentifikatorlar: `binding phrase` → `UID`
## 5. İdentifikatorlar: `binding phrase` → `UID` (Mərhələ 6)

### 5.1. `src/python/build_flags.py` faylında `binding phrase` → `UID` çevrilmə alqoritmi
`src/python/build_flags.py` (sətir 39–40 və 66–71) yığma zamanı `src/user_defines.txt` faylını sətir-sətir oxuyaraq aşağıdakı alqoritmi icra edir:
1. Hər sətirin əvvəlindəki və sonundakı boşluqlar təmizlənir (`define = define.strip()`).
2. Əgər sətir `-D` ilə başlayırsa və içərisində `MY_BINDING_PHRASE` açar sözü varsa, təkcə dırnaq içindəki ifadə deyil, **`-DMY_BINDING_PHRASE="..."` şəkilli bütöv kompilyasiya sətri** UTF-8 bayt massivininə çevrilir (`define.encode()`).
3. Bu bayt massivindən **128-bitlik (16 bayt) MD5** xülasəsi (`hashlib.md5(...).digest()`) hesablanır.
4. MD5 nəticəsinin **ilk 6 baytı (`digest()[0:6]`)** kəsilib götürülür; vergüllə birləşdirilərək həm C++ preprosessoruna `-DMY_UID=b0,b1,b2,b3,b4,b5` bayrağı kimi, həm də proşivka sonuna yazılan `OPTIONS_JSON["uid"]` massivi kimi ötürülür.

### 5.2. `lr1121-intern-01` üçün əl/Python hesablaması və yığma çıxışı ilə müqayisə
- **MD5 funksiyasının dəqiq girişi (38 bayt):** `-DMY_BINDING_PHRASE="lr1121-intern-01"`
  *(Diqqət: Yalnız `"lr1121-intern-01"` heşlənsəydi, tamam fərqli və yanlış UID alınardı).*
- **Hesablanmış MD5 ilk 6 baytı:**
  - **Hex formatında:** `0x1B, 0x91, 0xF7, 0xAA, 0xCD, 0x7B`
  - **Onluq formatda:** `27, 145, 247, 170, 205, 123`
- **PlatformIO yığma çıxışındakı sətir:** `UID bytes: 27,145,247,170,205,123` → **100% üst-üstə düşür.**

### 5.3. `UID`-in efirdə istifadə olunduğu 4 əsas mexanizm
ExpressLRS efirdə `UID`-in son 4 baytını (`UID[2..5]` — 32-bitlik Master UID; `OTA.cpp:49` `OtaUidIsBound`) dörd müstəqil qatda istifadə edir:

1. **FHSS tezlik sıçrayışı ardıcıllığı (`src/lib/OTA/OTA.cpp:41–45`, `src/lib/FHSS/FHSS.cpp:104–178`, `random.cpp:6–25`):**
   `OtaGetUidSeed()` funksiyası `UID[2..5]` və `OTA_VERSION_ID` əsasında 32-bitlik toxum yaradır. `FHSSrandomiseFHSSsequenceBuild()` bu toxumla xətti konqruent PRNG-ni (`seed = (214013 * seed + 2531011) % 2^31`) işə salaraq 240 elementlik (`(256 / 40) * 40`) `FHSSsequence[]` massivində sinxron kanaldan (`ch20 = 915.500 MHz`) başqa bütün 40 kanalın sıçrayış sırasını qarışdırır (`tx_main.cpp:470`, `rx_main.cpp:325`).
2. **Paket CRC-sinin başlanğıc dəyəri (`src/lib/OTA/OTA.cpp:28–39, 475–502`):**
   `OtaUpdateCrcInitFromUid()` funksiyası `UID[4]` və `UID[5]` baytlarını `OTA_VERSION_ID << 8` ilə XOR edərək 16-bitlik `OtaCrcInitializer` sabitini formalaşdırır. Hər OTA paketinin CRC-si hesablanarkən və RX-də yoxlanarkən `OtaCrcInitializer ^ nonceValidator` başlanğıc dəyəri kimi götürülür.
3. **Sinxron (`SYNC`) paket yoxlaması (`src/src/tx_main.cpp:408–415`, `src/src/rx_main.cpp:1001–1012, 1067`):**
   TX hər sinxron paketə `syncPtr->UID4 = UID[4]` və `syncPtr->UID5 = UID[5]` (ModelMatch aktivdirsə aşağı 6 bit `(~modelId) & 0x3F` ilə XOR-lanır) yazır. RX `ProcessRfPacket_SYNC()` daxilində `otaSync->UID4 == UID[4]` və `UID5`-in yuxarı 2 bitinin (`~0x3F`) uyğunluğunu yoxlayır (cəmi 10 bit açıq SYNC sahəsində, 16 bit CRC toxumunda, 32 bit FHSS ardıcıllığında təsdiqlənir).
4. **IQ inversiyası və FSK SyncWord (`tx_main.cpp:437, 473`, `rx_main.cpp:308, 328`, `LR1121.cpp:185–191`):**
   `bool invertIQ = InBindingMode || (UID[5] & 0x01);` ifadəsi ilə `UID[5]`-in tək/cütlüyünə görə məntiqi IQ bayrağı seçilir (bizdə `0x7B & 1 = 1` → `true`; GFSK rejimlərində isə `UID[5]` və `UID[4]` birbaşa FSK SyncWord kimi ötürülür). *Mühüm LR1121 kod detalı:* 2.4 GHz LoRa-da bu bit çirp polarizasiyasını birbaşa tərsinə çevirir, lakin **900 MHz Sub-GHz LoRa rejimində** `LR1121.cpp:188–191` (`if (isSubGHz) inverted = LR11XX_RADIO_LORA_IQ_STANDARD;`) SX127x uyğunluğu üçün fiziki IQ rejimini standart saxlayır.

### 5.4. Bizim `UID` üçün FHSS toxumu (seed) və CRC başlanğıc dəyərinin hex hesablanması
`src/include/targets.h` (sətir 8) daxilindən: **`OTA_VERSION_ID = 4` (`0x04`)**.
`UID = [0x1B, 0x91, 0xF7, 0xAA, 0xCD, 0x7B]` üçün:

1. **FHSS toxumu (`OtaGetUidSeed()`, `OTA.cpp:43–44`):**
   ```text
   Seed = (UID[2] << 24) + (UID[3] << 16) + (UID[4] << 8) + (UID[5] ^ OTA_VERSION_ID)
        = (0xF7 << 24)   + (0xAA << 16)   + (0xCD << 8)   + (0x7B ^ 0x04)
        = 0xF7000000     + 0x00AA0000     + 0x0000CD00     + 0x0000007F
        = 0xF7AACD7F  (onluq: 4,155,166,079)
   ```
   *(Bu toxumla `FCC915`-də yaranan ilk 10 FHSS kanalı: `ch20 (915.5 MHz, sync) → ch29 (920.9) → ch11 (910.1) → ch28 (920.3) → ch09 (908.9) → ch07 (907.7) → ch22 (916.7) → ch36 (925.1) → ch16 (913.1) → ch04 (905.9)`).*

2. **CRC başlanğıc dəyəri (`OtaCrcInitializer`, `OTA.cpp:34–38`):**
   ```text
   OtaCrcInitializer = ((UID[4] << 8) | UID[5]) ^ (OTA_VERSION_ID << 8)
                     = ((0xCD << 8) | 0x7B)     ^ (0x04 << 8)
                     = 0xCD7B ^ 0x0400
                     = 0xC97B  (onluq: 51,579)
   ```

### 5.5. Sual 5: Binding phrase olmadan yığılmış iki lövhə necə bağlanır? Pultdakı `Bind` əmri nə edir və niyə lazım deyil?
- **Binding phrase olmadan bağlanma proseduru:**
  1. `firmwareOptions.hasUID == false` olduqda **TX** öz ESP32 WiFi MAC ünvanını (`esp_read_mac(UID, ESP_MAC_WIFI_STA)`, `tx_main.cpp:1351`) özünün sabit Master `UID`-i kimi götürür.
  2. **RX** isə `UID[2..5] == {0,0,0,0}` (`!OtaUidIsBound(UID)`, `rx_main.cpp:1747`) olduqda açılışda avtomatik (yaxud batareyanı 3 dəfə tez qoşub-ayırmaqla `GetPowerOnCounter() >= 3`, `rx_main.cpp:1738`) **`InBindingMode = true`** rejiminə keçir: `50Hz` bind sürətində, sinxron tezlikdə, `OtaCrcInitializer = OTA_VERSION_ID (0x0004)` və `invertIQ = true` ilə gözləyir.
  3. Pultun ELRS Lua menyusundan **`[Bind]`** seçildikdə TX `EnterBindingMode()` (`tx_main.cpp:1004–1029`) funksiyası ilə müvəqqəti `50Hz` bind rejiminə (`OtaCrcInitializer = 4`) düşür və `SendUIDOverMSP()` (`tx_main.cpp:995–1002`) vasitəsilə öz `UID[2..5]` baytlarını `MSP_ELRS_BIND` paketində efirə ötürür. RX paketi qəbul edib (`rx_main.cpp:955`) həmin 4 baytı NVS konfiqurasiyasına (`config.SetUID(UID)`, `rx_main.cpp:918`) həkk edir və normal rejimə keçir.
- **Bu layihədə `Bind` niyə lazım deyil və basıldıqda nə baş verir?**
  - Hər iki lövhə `lr1121-intern-01` ilə yığıldığı üçün eyni `UID` artıq hər iki çipin flash yaddaşındadır; lövhələr yandırılan kimi avtomatik bağlanır və **`[Bind]` əmrinə ehtiyac yoxdur**.
  - Pultda `[Bind]` basıldıqda TX aktiv `100Hz` linkini dayandırıb `25` paketlik (`BindingSpamAmount = 25`) bind yayımına keçir (RX isə artıq bound olduğuna görə buna məhəl qoymur). Bundan əlavə, **`tx_main.cpp:1565–1571`**-dəki `#if defined(RADIO_LR1121)` bloku 12-ci paketdə `SetRFLinkRate(RATE_DUALBAND_BINDING)` çağıraraq 2.4 GHz diapazonuna keçməyə cəhd edir; tək-diapazonlu (`power_values_dual` təyin edilməmiş) 915 MHz lövhədə bu keçid boş güc massivinə müraciət edərək pultda `Bind` əmrinin asılı qalmasına səbəb ola bilər (Bölmə 9).

### 5.6. Sual 6: İki fərqli binding phrase ilə yığılmış TX və RX bir-birini nə üçün tutmur? (Kod səviyyəsində)
Fərqli binding phrase fərqli `UID[2..5]` yaradır və əlaqə ardıcıl **4 mühafizə səviyyəsində** rədd edilir:
1. **Fiziki çirp / SyncWord qatı (`tx_main.cpp:437, 473`, `rx_main.cpp:308, 328`):** 2.4 GHz LoRa-da `UID[5] & 1` fərqlidirsə demodulyator paketi fiziki qatda görmür; FSK rejimlərində isə `UID[5], UID[4]` aparat SyncWord uyğunsuzluğuna görə rədd edilir.
2. **OTA CRC başlanğıc toxumu qatı (`OTA.cpp:34–38, 475–502`):** RX `915.500 MHz` sinxron kanalında gözləyərkən TX-in paketini qəbul etsə də, paketin CRC-sini öz `OtaCrcInitializer` dəyəri ilə hesablayır; `UID[4..5]` fərqli olduğundan `OtaValidatePacketCrc()` dərhal `false` qaytarır (simulyasiyamızda sinxron kanala düşən 4 paketin 4-ü də məhz bu addımda atıldı).
3. **SYNC paketi identifikator yoxlaması (`rx_main.cpp:1004–1011`):** Təsadüfi CRC toqquşması baş versə belə, `ProcessRfPacket_SYNC()` daxilində `otaSync->UID4 != UID[4]` və `(otaSync->UID5 & ~0x3F) != (UID[5] & ~0x3F)` yoxlaması sinxronlaşmanı ləğv edir.
4. **FHSS sıçrayış cədvəli fərqi (`OTA.cpp:41–45`, `FHSS.cpp:144–178`):** `OtaGetUidSeed()` 32-bitlik toxumu fərqli olduğu üçün TX və RX-in 240 addımlıq `FHSSsequence[]` massivləri tamamilə başqa tezliklərə sıçrayır (simulyasiyada 100 paketdən 96-sı heç eyni tezliyə düşmədi).

---

## 6. Protokollar: CRSF və Efir

### 6.1. CRSF çərçivə formatı və CRC8 polinomu
`src/include/crsf_protocol.h` (sətir 31–66), `src/lib/CrsfProtocol/CRSFRouter.h` və `src/lib/CRC/crc.cpp` fayllarının təhlili əsasında CRSF paket strukturu 5 sahədən ibarətdir:

```text
+-------------+-----------+-----------+----------------------+-------------+
| Sync / Addr |    Len    |   Type    |       Payload        |    CRC8     |
|   (1 bayt)  | (1 bayt)  | (1 bayt)  |      (N bayt)        |  (1 bayt)   |
+-------------+-----------+-----------+----------------------+-------------+
  0xC8 (FC)     N + 2 B     məs: 0x16   məs: 22 B (16 kanal)   |<-- CRC8 ->|
                                        |<----- CRC8 hesablanan sahə ----->|
```

- **`Sync / Addr` (`1 bayt`):** Standart sinxronizasiya / ünvan baytı **`0xC8`** (`CRSF_SYNC_BYTE` / `CRSF_ADDRESS_FLIGHT_CONTROLLER`; həmçinin marşrutlamada `0xEA` Radio Transmitter, `0xEC` CRSF Receiver, `0xEE` CRSF Transmitter qəbul olunur).
- **`Len` (`1 bayt`):** `Len = sizeof(Type) + sizeof(Payload) + sizeof(CRC8) = N + 2` (maksimum çərçivə ölçüsü `64` bayt, `Len <= 62`).
- **`CRC8` (`1 bayt`):** **DVB-S2 standartlı `0xD5` polinomu** (`x^8 + x^7 + x^6 + x^4 + x^2 + 1`, `GENERIC_CRC8(0xD5)`, başlanğıc qiymət `0x00`, MSB-first). CRC yalnız **`[Type .. Payload sonu]`** baytları üzrə hesablanır (`Sync` və `Len` daxil edilmir).

### 6.2. `RC_CHANNELS_PACKED` (`0x16`) paketinin bit səviyyəsində quruluşu və skriptlə deşifrəsi
- **Quruluş (`crsf_channels_s`):** `Type = 0x16` (`CRSF_FRAMETYPE_RC_CHANNELS_PACKED`). `16` idarəetmə kanalının hər biri **`11 bit`** (`0..2047`) işarəsiz tam ədəd kimi little-endian bit axını şəklində sıxlaşdırılır: `16 × 11 bit = 176 bit = 22 bayt` payload (`Len = 22 + 2 = 24 = 0x18`, ümumi çərçivə = **`26 bayt`**).
  - Məsələn, `Byte[0]` daxilində `ch0[7:0]`, `Byte[1]` daxilində `ch0[10:8]` (aşağı 3 bit) və `ch1[4:0]` (yuxarı 5 bit), `Byte[2]` daxilində `ch1[10:5]` və `ch2[1:0]` yerləşir; hər `8` kanaldan bir (`88 bit = 11 bayt`) bit sərhədi yenidən tam bayta düşür.
- **Tik → Mikrosaniyə xəritələnməsi (`crsf_protocol.h:19–25, 412`):**
  - `172` (`CRSF_CHANNEL_VALUE_STD_MIN`) → **`988 µs`** (`-100%`)
  - `191` (`CRSF_CHANNEL_VALUE_1000`) → **`1000 µs`**
  - `992` (`CRSF_CHANNEL_VALUE_MID`) → **`1500 µs`** (`0%`, mərkəz)
  - `1792` (`CRSF_CHANNEL_VALUE_2000`) → **`2000 µs`**
  - `1811` (`CRSF_CHANNEL_VALUE_STD_MAX`) → **`2012 µs`** (`+100%`)
- **Betaflight üçün ExpressLRS telemetriya kanalları (`src/src/rx-serial/SerialCRSF.cpp:51–63`):** Standart rejimdə RX `PackedRCdataOut` strukturunun son iki kanalına bağlantı göstəricilərini yerləşdirir:
  - **`ch14` (`CH15` / Betaflight `AUX11`):** **LQ (`0..100%`)** (`191..1792` tik → `1000..2000 µs`)
  - **`ch15` (`CH16` / Betaflight `AUX12`):** **RSSI dBm**
- **26-baytlıq real çərçivənin `simulations/test_05_crsf_air_failsafe.py` ilə deşifrəsi:**
  - **Xam Hex (`26 B`):** `C8 18 16 E0 03 DF 2F C0 07 70 F0 B1 62 E2 E0 03 1F F8 C0 07 3E F0 01 1C AE 8C`
  - **Başlıq və CRC:** `Sync = 0xC8`, `Len = 0x18` (`24 B`), `Type = 0x16`, `CRC8 = 0x8C` (`0xD5` polinomu ilə doğrulandı).
  - **Açılmış kanallar:** `CH1 (Roll) = 992 (1500 µs)`, `CH2 (Pitch) = 992 (1500 µs)`, `CH3 (Throttle) = 191 (1000 µs)`, `CH4 (Yaw) = 992 (1500 µs)`, `CH5 (AUX1 Arm) = 1792 (2000 µs, ARMED)`, `CH7 = 172 (988 µs)`, `CH8 = 1811 (2012 µs)`, **`CH15 (AUX11) = 1792 → LQ = 100%`**, **`CH16 (AUX12) = 1392 → 1750 µs (RSSI)`**.

### 6.3. Handset ↔ TX və RX ↔ FC baud sürətləri: fərqin səbəbi və dəyişdirilmə yeri
- **Handset (Radiomaster T14 / EdgeTX) ↔ TX:** Standart **`400 000 Bd`**. `src/lib/Handset/CRSFHandset.cpp` (sətir 42, 496–576) ESP32-S3 `UART0` aparat `UART_AUTOBAUD_REG(0)` impulslarını ölçərək `TxToHandsetBauds[] = {400000, 115200, 5250000, 3750000, 1870000, 921600, 2250000}` siyahısından uyğun sürəti və siqnal inversiyasını avtomatik seçir. Sürət pultda **EdgeTX → Model Setup → External RF → Baudrate** menyusundan dəyişdirilir.
- **RX ↔ Betaflight FC (`UART3`):** Standart **`420 000 Bd`** (`src/src/rx_main.cpp:1278` → `serialBaud = firmwareOptions.uart_baud`). Bu dəyər yığım vaxtı `src/user_defines.txt`-də `-DRCVR_UART_BAUD=<baud>` seçimi ilə, iş vaxtı isə RX-in **Web UI** səhifəsində (`http://10.0.0.1` → `rcvr-uart-baud`) dəyişdirilir.
- **Niyə fərqlidir?** Tarixi aparat məhdudiyyəti: TBS Crossfire yaradılarkən FrSky Taranis (STM32F2, OpenTX/EdgeTX) pultlarının xarici JR yuvasındakı `S.Port` yarım-dupleks transiveri və taymer böləcəyi dəqiq `400 000 Bd` dəstəkləyirdi. Əksinə, qəbuledici ilə uçuş kontrolleri (FC) arasındakı tam-dupleks UART spesifikasiyası TBS və Betaflight tərəfindən `420 000 Bd` kimi standartlaşdırılıb. TX və RX bir-birinə RF (`OTA4`/`OTA8`) vasitəsilə bağlı olduğundan iki UART şininin fərqli sürətdə işləməsi tam müstəqildir.

### 6.4. TX modulunda 1-məftilli yarım-dupleks (`1-wire half-duplex`) iş prinsipi (`GPIO 4`)
`configs/tx_hardware.json` faylında `"serial_rx": 4, "serial_tx": 4` təyin edildiyi üçün `CRSFHandset.cpp` (sətir 59, 331, 364–411) JR yuvasının tək `S.Port / DATA` xəttini zaman-bölgülü sorğu-cavab rejimində idarə edir:
1. **Dinləmə fazası (`duplex_set_RX()`):** `GPIO 4` girişə (`GPIO_MODE_INPUT`) keçirilir və ESP32-S3 GPIO Matrix vasitəsilə `U0RXD_IN_IDX` siqnalına bağlanır (inversiya rejiminə uyğun daxili `pulldown`/`pullup` qoşulur). `400 000 Bd`-də `26` baytlıq (`260` bit, `8N1`) RC paketinin ötürülməsi cəmi **`650.0 µs`** çəkir.
2. **Telemetriya cavab fazası (`duplex_set_TX()`):** Pultdan düzgün CRC-li RC paketi alındıqdan dərhal sonra növbədə telemetriya paketi varsa, `GPIO 4` çıxışa (`GPIO_MODE_OUTPUT`) çevrilir, **`U0RXD_IN_IDX` girişi sabit məntiqi səviyyəyə (`0x30`/`0x38`) ayrılır ki, UART0 öz göndərdiyi baytları oxuyub əks-səda (`self-echo`) yaratmasın**, `U0TXD_OUT_IDX` isə `GPIO 4`-ə qoşulur. Paket ötürülüb UART FIFO boşaldıqdan (`flush`) dərhal sonra pin yenidən `duplex_set_RX()` vəziyyətinə qaytarılır (`10 000 µs`-lik `100Hz` dövründə `>8.5 ms` təmiz ehtiyat vaxt qalır).

### 6.5. `FCC915` tezlik diapazonu və `100Hz` LoRa efir parametrləri
- **`FCC915` tezlik planı (`src/lib/FHSS/FHSS.cpp:20`):** **`903.500 MHz` – `926.900 MHz`**, cəmi **`40` kanal**, kanal addımı `(926.9 - 903.5) / 39 = 600 kHz`, mərkəz/sinxronizasiya kanalı `ch 20 = 915.500 MHz`.
- **`100Hz` rejiminin parametrləri (`src/src/common.cpp:37, 59` → `RATE_LORA_900_100HZ`, indeks `5`, `src/lib/OTA/OTA.h`):**
  - **Modulyasiya:** Sub-GHz LoRa (`RadioBandMod::Combined::LORA_900`)
  - **Zolaq eni (`BW`):** **`500 kHz`** (`LR11XX_RADIO_LORA_BW_500`)
  - **Yayılma əmsalı (`SF`):** **`SF7`** (`LR11XX_RADIO_LORA_SF7`)
  - **Kodlama dərəcəsi (`CR`):** **`4/7`** (`LR11XX_RADIO_LORA_CR_4_7`), preambula = **`8` simvol**
  - **OTA paket ölçüsü və TOA:** **`OTA4_PACKET_SIZE = 8 bayt`**, efirdə qalma müddəti (`TOA`) = **`8770 µs`** (`10 000 µs` dövrün `87.7%`-i)
  - **FHSS və Telemetriya:** `FHSShopInterval = 4` (hər `40 ms`-də bir tezlik sıçrayışı), standart telemetriya nisbəti `TLM_RATIO_1_32` (`1:32`)
  - **Qəbuledici həssaslığı (`RXsensitivity`):** **`-117 dBm`**

### 6.6. LR1121 Sub-GHz (`900 MHz`) üçün bütün dəstəklənən paket sürətləri
`src/src/common.cpp` (sətir 32–40 və 54–62) daxilində LR1121-in `LORA_900` zolağı üçün təyin edilmiş bütün **9 paket rejimi**:

| İndeks | Rejim (`enum`) | Modulyasiya / `BW` | `SF` / Bitrate | `CR` / `Fdev` | Paket (`OTA`) | İnterval (`µs`) | `TOA` (`µs`) | Standart TLM | Həssaslıq (`dBm`) |
| :---: | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `0` | `1000Hz 8ch` (`FSK`) | GFSK / `467 kHz` | `300 kbps` | `Fdev 100 kHz` | `13 B` (`OTA8`) | `1000` | `658` | `1:128` | `-101` |
| `1` | `250Hz` | LoRa / `500 kHz` | `SF5` | `4/8` | `8 B` (`OTA4`) | `4000` | `3216` | `1:64` | **`-111`** |
| `2` | `200Hz 8ch` (`Full`) | LoRa / `500 kHz` | `SF5` | `4/7` | `13 B` (`OTA8`) | `5000` | `4240` | `1:64` | `-111` |
| `3` | `200Hz` | LoRa / `500 kHz` | `SF6` | `4/7` | `8 B` (`OTA4`) | `5000` | `4380` | `1:64` | `-112` |
| `4` | `100Hz 8ch` (`Full`) | LoRa / `500 kHz` | `SF6` | `4/8` | `13 B` (`OTA8`) | `10000` | `6690` | `1:32` | `-112` |
| **`5`** | **`100Hz` *(Hədəf)*** | **LoRa / `500 kHz`** | **`SF7`** | **`4/7`** | **`8 B` (`OTA4`)** | **`10000`** | **`8770`** | **`1:32`** | **`-117`** |
| `6` | `50Hz` | LoRa / `500 kHz` | `SF8` | `4/7` | `8 B` (`OTA4`) | `20000` | `18560` | `1:16` | `-120` |
| `7` | `25Hz` | LoRa / `500 kHz` | `SF9` | `4/7` | `8 B` (`OTA4`) | `40000` | `29950` | `1:8` | **`-123`** |
| `8` | `D50Hz` (`DVDA`) | LoRa / `500 kHz` (4×) | `SF6` | `4/7` | `8 B` (`OTA4`) | `5000` (×4) | `4380` | `Off` | `-112` |

### 6.7. Failsafe zənciri: pult söndürüldükdə `TX → RX → Betaflight FC` xronologiyası
`CRSFHandset.cpp:47`, `tx_main.cpp:713–719`, `devSerialIO.cpp:229`, `SerialCRSF.cpp:32` və `rx_main.cpp:2097` əsasında pult `t = 0 ms` anında söndürüldükdə zəncir aşağıdakı ardıcıllıqla işləyir:

1. **Ssenari A — Real uçuş / JR yuvasından qidalanma (TX qidası pultla birlikdə kəsilir):**
   - **`t = 0 ms` (TX):** Pult və TX modulu enerjisiz qalır, LR1121-in efirə `100Hz` (`10 ms`) OTA paket ötürməsi dərhal dayanır.
   - **`t = 10 ms` (RX → FC UART):** SBUS-dan fərqli olaraq CRSF-də `devSerialIO.cpp:229` (`confirmFrameAvailable(ctx)`) yalnız yeni OTA paketi gəldikdə `true` qaytarır. Yeni paket gəlmədiyi üçün `SerialCRSF::sendRCFrame()` `UART3` xəttinə `RC_CHANNELS_PACKED` göndərməyi **dərhal dayandırır**.
   - **`t ≈ 100 ms` (Betaflight Stage 1 — `RXLOSS`):** Betaflight `UART3`-də sonuncu RC çərçivəsindən `100 ms` keçdikdə kanalları etibarsız sayır və OSD/Configurator-da `RXLOSS` bayrağını qaldırır.
   - **`t ≈ 500 ms` (Betaflight Stage 2 — Failsafe):** Standart `failsafe_delay = 4` (`0.4 s = 400 ms`) bitdikdə Stage 2 Failsafe (Drop / Land / GPS Rescue) aktivləşir — **tapşırığın `< 1 s` qəbul meyarı (`~0.5 s`) tam təmin edilir**.
   - **`t = 3500 ms` (RX daxili hal keçidi):** RX `DisconnectTimeoutMs = 3500 ms` ərzində FHSS ardıcıllığını izləməyə davam edir; paket gəlmədikdə `LostConnection(true)` ilə `disconnected` rejiminə (`915.5 MHz` sync kanalında gözləməyə, `60 s` sonra isə Auto-WiFi-a) keçir. Pult yenidən yandırıldıqda `UARTconnected()` `syncspam` başladır və `LOCK_ON_FIRST_CONNECTION` sayəsində link `< 200–500 ms` ərzində avtomatik bərpa olunur.
2. **Ssenari B — Masaüstü (Bench) sınaq qeydi (TX ayrıca USB kabeli ilə PC-dən qidalanırsa):**
   - Pult söndürüldükdə TX-in USB qidası kəsilmədiyi üçün `CRSFHandset::UARTwdt()` `UARTwdtInterval = 1000 ms` tamamlanana qədər gözləyir və yalnız `t = 1000 ms`-də `UARTdisconnected()` daxilində `hwTimer::stop()` çağıraraq RF ötürməni dayandırır (`Stage 2 ≈ 1500 ms`). Buna görə T9 fiziki testində `< 1 s` ölçümü zamanı TX birbaşa pultun JR yuvasından qidalandırılmalıdır.

---

## 7. Mühit, Yığma (`user_defines.txt`, 4 MB Flash) və Yükləmə Proseduru

### 7.1. Niyə PlatformIO-nun standart hədəfi uyğun deyil?
`src/platformio.ini` faylının analizi göstərdi ki, layihədə `default_envs` təyin edilməyib və birbaşa elan olunan ilk mühit `[env:native]`-dir (PC üzərində unit-test hədəfi; üstəlik `lib_ignore` siyahısında `LR1121Driver` söndürülüb). Buna görə `-e <env_adı>` göstərilmədən edilən standart yığım ESP32-S3 proşivkası yaratmır.

### 7.2. Yığma hədəflərinin (`env`) seçimi və əsaslandırması
`src/targets/common.ini`, `esp32s3-tx.ini`, `esp32s3-rx.ini` və `src/python/build_env_setup.py` fayllarının təhlili:
- Hər iki hədəf `common.ini`-dəki `[radio_LR1121]` blokundan (`-DRADIO_LR1121=1` bayrağı, `SX127xDriver` və `SX1280Driver` kitabxanalarının istisnası) və `[env_common_esp32]` baza blokundan (`espressif32@6.12.0`, Arduino freymvorku) miras alır.
- `build_env_setup.py` (sətir 53–80) hədəf adının sonluğuna görə yükləmə protokolunu seçir:
  - `_via_WIFI`: `elrs_tx.local` / `elrs_rx.local` üzərindən HTTP OTA yeniləməsi;
  - `_via_ETX`: `ETXinitPassthrough` ilə EdgeTX pultunun modul yuvasından passthrough yükləmə;
  - `_via_BetaflightPassthrough`: `BFinitPassthrough` ilə uçuş kontrolleri üzərindən (420 000 Bd) yükləmə;
  - **`_via_UART`**: birbaşa `esptool.py` vasitəsilə USB/UART üzərindən (`460800` Bd) yükləmə.
- Lövhələr kompüterə birbaşa USB ilə qoşularaq sıfırdan proqramlaşdırıldığı üçün seçilən hədəflər:
  - **TX:** `Unified_ESP32S3_LR1121_TX_via_UART`
  - **RX:** `Unified_ESP32S3_LR1121_RX_via_UART`

#### RX yığımında çıxan konfiqurasiya sualının səbəbi və doğru cavabı
- **Kod mənbəyi:** `build_env_setup.py` (sətir 93) hər `.bin` yaradıldıqdan sonra `UnifiedConfiguration.appendConfiguration` funksiyasını çağırır. `src/python/UnifiedConfiguration.py` daxilindəki `interactiveProductSelect()` (sətir 146–175) `hardware/targets.json` bazasında hədəf adına (`_via_.*` kəsildikdən sonra) uyğun hazır kommersiya məhsullarını axtarır.
- **Niyə yalnız RX-də çıxdı?** `Unified_ESP32S3_LR1121_TX` üçün bazada uyğun məhsul siyahısı boşdur (`len(products) == 0`), ona görə skript sual vermədən `None` qaytarır. `Unified_ESP32S3_LR1121_RX` üçün isə bazada 3 hazır ikili-diapazonlu zavod qəbuledicisi (`1) BlackSheep IP YB-Diversity Dual Band RX`, `2) RadioMaster ER12 Dual Band True Diversity RX`, `3) RadioMaster ER16 Dual Band True Diversity RX`) tapıldığı üçün interaktiv seçim menyusu çıxır.
- **Doğru seçim:** **`0` (`0) Leave bare (no configuration)`)**. Hazır brendlərdən biri seçilsəydi, `appendToFirmware()` həmin zavod lövhəsinin fərqli GPIO və ikili-radio pinlərini proşivkanın sonuna yazardı. `0` seçildikdə 2048 baytlıq layout sahəsi sıfırlarla (`0x00`) doldurulur ("bare" saxlanılır) və proşivka bizim xüsusi `hardware.json` faylımızı oxuyur.

### 7.3. `src/user_defines.txt` konfiqurasiyası (Commit `3e730a7e`)
`src/user_defines.txt` və onu emal edən `src/python/build_flags.py` təhlil edilərək aşağıdakı seçimlər təyin olundu:

| Seçim (`user_defines.txt`) | Kodda təsiri (`build_flags.py` / C++) | Məqsədi |
| :--- | :--- | :--- |
| `-DMY_BINDING_PHRASE="lr1121-intern-01"` | Bütöv sətirdən MD5 alınıb ilk 6 baytı `-DMY_UID=27,145,247,170,205,123` və `OPTIONS_JSON["uid"]` kimi yazılır | TX və RX-in əl ilə Bind rejiminə salınmadan eyni identifikatorla avtomatik bağlanması |
| `-DRegulatory_Domain_FCC_915` | `-DRegulatory_Domain_FCC_915` makrosu və `OPTIONS_JSON["domain"] = 1` təyin edilir | LR1121 sub-GHz modulu üçün 903.5–926.9 MHz FCC915 tezlik planının seçilməsi |
| `-DLOCK_ON_FIRST_CONNECTION` *(standart)* | RX-də `OPTIONS_JSON["lock-on-first-connection"] = True` yazılır | İlk bağlantıdan sonra RX-in həmin paket sürətinə (100Hz) kilidlənib siqnal qopmalarında sürətli bərpası |
| `-DAUTO_WIFI_ON_INTERVAL=60` *(standart)* | `OPTIONS_JSON["wifi-on-interval"] = 60` yazılır | Bağlantı olmadıqda 60 san sonra veb-interfeys (`10.0.0.1`) üçün WiFi AP rejiminin açılması |
| `#-DRCVR_UART_BAUD=400000` *(şərhdə qaldı)* | Şərhdə qaldıqda standart `420000` Bd istifadə olunur | Betaflight FC (`UART3`) ilə standart 420 000 Bd CRSF sürət uyğunluğu |

### 7.4. 4 MB Flash və Fayl Sistemi Uyğunlaşdırması (Commit `6fe079ad`)
Standart konfiqurasiyanın kod təhlili zamanı **iki kritik uyğunsuzluq** aşkar edildi:

1. **8 MB vs 4 MB Flash başlığı (`esp32-s3-devkitc-1.json`):**
   `esp32s3-tx.ini` və `esp32s3-rx.ini` fayllarında istifadə olunan `board = esp32-s3-devkitc-1` tərifində `"flash_size": "8MB"`, `"maximum_size": 8388608` və `"partitions": "default_8MB.csv"` göstərilib. 4 MB fiziki flash-a malik ESP32-S3 moduluna 8 MB başlıqlı (`header`) ikilik fayl yazıldıqda ESP-IDF yükləyicisi `Detected size(4096k) smaller than the size in the binary image header(8192k)` xətası ilə dayanır.
2. **SPIFFS vs LittleFS fayl sistemi uyğunsuzluğu (`options.cpp` & `hardware.cpp`):**
   ExpressLRS C++ kodu (`src/lib/OPTIONS/options.cpp:263` → `LittleFS.begin(true)` və `src/lib/OPTIONS/hardware.cpp:147,223` → `LittleFS.open("/hardware.json", "r")`) konfiqurasiyanı **LittleFS** fayl sistemindən oxuyur. Lakin `.ini` fayllarında `board_build.filesystem = littlefs` göstərilmədiyi üçün PlatformIO standartda **SPIFFS** imici yaradır; çip ilk açılışda SPIFFS strukturunu tanımayıb bölməni yenidən formatlayır və yüklənmiş `hardware.json` silinir.

**Edilən düzəliş:** Həm `src/targets/esp32s3-tx.ini` (`[env_common_esp32s3tx]`), həm də `src/targets/esp32s3-rx.ini` (`[env_common_esp32s3rx]`) fayllarına aşağıdakı parametrlər əlavə edildi:

```ini
board_upload.flash_size = 4MB
board_upload.maximum_size = 4194304
board_build.partitions = min_spiffs.csv
board_build.filesystem = littlefs
```

**`min_spiffs.csv` bölmələr cədvəlinin 4 MB (`0x400000` = 4,194,304 B) yaddaş xəritəsi:**

| Bölmə (`Label`) | Növ / Alt-növ | Başlanğıc (`Offset`) | Ölçü (`Size`) | Son ünvan | Rolu |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `nvs` | `data / nvs` | `0x009000` | `0x005000` (20 KB) | `0x00E000` | WiFi/sistem NVS yaddaşı |
| `otadata` | `data / ota` | `0x00E000` | `0x002000` (8 KB) | `0x010000` | Aktiv OTA bölmə seçimi |
| `app0` | `app / ota_0` | `0x010000` | `0x1E0000` (1,920 KB) | `0x1F0000` | Əsas ExpressLRS proşivkası |
| `app1` | `app / ota_1` | `0x1F0000` | `0x1E0000` (1,920 KB) | `0x3D0000` | WiFi OTA yeniləmə bölməsi |
| `spiffs` | `data / spiffs` | `0x3D0000` | `0x020000` (128 KB) | `0x3F0000` | **LittleFS** (`/hardware.json`, `/options.json`) |
| `coredump` | `data / coredump` | `0x3F0000` | `0x010000` (64 KB) | **`0x400000`** | qəza (crash) diaqnostikası (tam 4.00 MB sərhədi) |

### 7.5. `hardware.json` faylları və lövhəyə düşmə mexanizmi (Commit `25fbd6f5`)
TX və RX üçün hazırlanan konfiqurasiya faylları `configs/tx_hardware.json` və `configs/rx_hardware.json` daxilində saxlanıldı. `src/lib/OPTIONS/options.cpp` (sətir 257–293) və `hardware.cpp` (sətir 217–252) əsasında `hardware_init()` açılışda 2 mərhələli ardıcıllıqla işləyir:
1. **1-ci prioritet — LittleFS (`/hardware.json`):** `0x3D0000` ünvanındakı LittleFS bölməsində `/hardware.json` faylını axtarır. Fayl ora terminaldan `copy /y configs\tx_hardware.json src\data\hardware.json` edilib `pio run -d src -e <env> -t uploadfs` komandası ilə (yaxud `http://10.0.0.1/hardware.html` → `POST /hardware.json` veb-interfeysi ilə) yazılır.
2. **2-ci prioritet — Proşivka sonluğu (`strmFlash`):** LittleFS-də fayl yoxdursa, `app0` daxilində proşivka kodunun bitdiyi ünvandan `656` bayt sonrakı 2048 baytlıq sahəni yoxlayır (`0) Leave bare` seçildiyi üçün bu sahə sıfırdır).

**LittleFS imic yığımının sınağı (`buildfs`):**
```cmd
if not exist src\data mkdir src\data
copy /y configs\tx_hardware.json src\data\hardware.json
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART -t buildfs
```
`tool-mklittlefs` vasitəsilə `/hardware.json` faylını ehtiva edən `131,072` baytlıq (`0x20000`) `littlefs.bin` imici xətasız yaradıldı.

### 7.6. Yığma komandaları və nəticələri (T1)
```cmd
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART
pio run -d src -e Unified_ESP32S3_LR1121_RX_via_UART
```
- **Hesablanmış UID sətri:** `UID bytes: 27,145,247,170,205,123`
- **TX yaddaş sərfi:** `RAM: 20.9% (68,432 / 327,680 B)`, `Flash: 79.5% (1,563,373 / 1,966,080 B)`, yekun `firmware.bin` = `1,566,448 B` (`[SUCCESS]`)
- **RX yaddaş sərfi:** yekun `firmware.bin` = `1,197,376 B` (`60.9%` / `1,966,080 B`), seçim: `0) Leave bare` (`[SUCCESS]`)

### 7.7. Terminaldan Yazma Proseduru (TX və RX Platalarının Sıfırdan Proqramlaşdırılması)

#### Yazmadan əvvəl 3 məcburi təhlükəsizlik qaydası
1. **Anten qaydası:** Hər iki E80-900M2213S moduluna USB/enerji verməzdən əvvəl **915 MHz anten mütləq qoşulmalıdır** (`HP PA` `+22 dBm`-ə qədər çıxış verdiyi üçün yüksüz ötürmə PA kaskadını zədələyə bilər).
2. **Tək-plata USB qaydası:** TX və RX platalarının aparat hissəsi tam eyni olduğundan (`ESP32-S3 + LR1121`), proşivkaların səhv düşməməsi üçün **eyni anda kompüterə yalnız BİR plata qoşulur**. Yükləmə bitən kimi platanın üzərinə fiziki markerlə **`TX`** və ya **`RX`** etiketi vurulur və `esptool.py` çıxışındakı unikal `MAC` ünvanı qeyd edilir.
3. **Bootloader rejimi (lazım gələrsə):** Yeni ESP32-S3 avtomatik yükləmə rejiminə keçməzsə, `BOOT` (`GPIO 0`) basılı saxlanılıb `RESET` (`EN`) basılıb-buraxılır, sonra `BOOT` buraxılır.

#### A) 1-ci Plata — TX (`Unified_ESP32S3_LR1121_TX_via_UART`)
*(Yalnız TX platası 915 MHz antenlə birlikdə USB-yə qoşulur)*

1. **Flash yaddaşın tam təmizlənməsi (`erase` — köhnə NVS, `otadata` və SPIFFS qalıqlarını silir):**
```cmd
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART -t erase
```
2. **TX `hardware.json` konfiqurasiyasının `0x3D0000` LittleFS bölməsinə yazılması (`uploadfs`):**
```cmd
if not exist src\data mkdir src\data
copy /y configs\tx_hardware.json src\data\hardware.json
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART -t uploadfs
```
3. **TX əsas proşivkasının (`0x10000` `app0`) yığılıb yazılması (`upload`):**
```cmd
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART -t upload
```
*(Qeyd: `build_env_setup.py:90` hər `pio run` çağırışında əvvəlki `firmware.bin`-i sildiyi üçün ardıcıllıq həmişə **`erase` → `uploadfs` → `upload`** şəklində icra olunur. Bitdikdən sonra platanı USB-dən ayırıb üzərinə **`TX`** yazın.)*

#### B) 2-ci Plata — RX (`Unified_ESP32S3_LR1121_RX_via_UART`)
*(TX ayrıldıqdan sonra yalnız RX platası 915 MHz antenlə birlikdə USB-yə qoşulur)*

1. **Flash yaddaşın tam təmizlənməsi:**
```cmd
pio run -d src -e Unified_ESP32S3_LR1121_RX_via_UART -t erase
```
2. **RX `hardware.json` konfiqurasiyasının `0x3D0000` LittleFS bölməsinə yazılması:**
```cmd
copy /y configs\rx_hardware.json src\data\hardware.json
pio run -d src -e Unified_ESP32S3_LR1121_RX_via_UART -t uploadfs
```
3. **RX əsas proşivkasının yığılıb yazılması (menyuda `0` — `Leave bare` seçilir):**
```cmd
pio run -d src -e Unified_ESP32S3_LR1121_RX_via_UART -t upload
```
*(Bitdikdən sonra platanı USB-dən ayırıb üzərinə **`RX`** yazın.)*

#### Hər yükləmədə terminal çıxışında yoxlanmalı 5 nəzarət sətri
1. **`UID bytes: 27,145,247,170,205,123`** — hər iki platada `lr1121-intern-01` ifadəsindən eyni UID-in alındığının təsdiqi;
2. **`'-DRADIO_LR1121=1'` və `'-DRegulatory_Domain_FCC_915'`** — `build flags` siyahısında düzgün radio drayveri və tezlik domeninin aktivliyi;
3. **`HARDWARE: ESP32S3 240MHz, 320KB RAM, 4MB Flash`** — 4 MB flash konfiqurasiyasının seçilməsi;
4. **`Chip is ESP32-S3` və `MAC: xx:xx:xx:xx:xx:xx`** — platanın unikal aparat identifikatorunun qeydiyyatı (TX və RX MAC ünvanları fərqli olmalıdır);
5. **`Hash of data verified.` və `[SUCCESS]`** — həm `0x3D0000` (LittleFS), həm də `0x10000` (`app0`) yazılmasının MD5 yoxlamasından keçməsi.

---

## 8. Simulyasiya və Doğrulama Testlərinin Nəticələri

### 8.1. Test #1 — İkilik İmic, 4 MB Bölmələr Cədvəli və Gömülmüş Konfiqurasiya (`simulations/test_01_build_artifacts.py`, Commit `0511bf68`)
- `bootloader.bin` və `firmware.bin` başlıqlarında (`0xE9`) flash ölçüsünün `4MB` (`0x2`) olması, `partitions.bin` son ünvanının `0x400000` (4 MB) daxilində qalması, `OPTIONS_JSON` daxilində `uid == [27, 145, 247, 170, 205, 123]`, `domain == 1` (`FCC915`) və `bare == True` olması yoxlanıldı (`4/4 PASSED`).

### 8.2. Test #2 — `hardware.json` Sxemi, E80-900M2213S RF Açar Simulyasiyası və LittleFS (`simulations/test_02_hardware_rfsw.py`, Commit `c0349221`)
- C++ `hardware.cpp` sxem uyğunluğu, ESP32-S3 qorunan pin təhlükəsizliyi, E80-900M2213S RF açar həqiqət cədvəlinin bütün rejimlərdə aparat simulyasiyası və `littlefs.bin` (`131,072 B`) superblok doğrulaması icra olundu (`4/4 PASSED`).

### 8.3. Test #3 — Virtual LR1121 SPI Çip Emulyatoru (`simulations/test_03_lr1121_spi_sim.py`, Commit `013a356d`)
- Müstəqil `spi_test_sketch` ikilik imicinin (`4MB` başlığı) və funksiyalarının yoxlanması, 16 MHz (`14.0 µs` naqil vaxtı) vs 4 MHz (`56.0 µs` naqil vaxtı) SPI ardıcıllığı simulyasiyası, 2-fazalı oxuma və `Stat1`/`Stat2` deşifrəsi, 32 MHz kvars qəzası (`HF_XOSC_START_ERR = 0x0020`), Bootloader rejimi (`type = 0xDF, Stat2[0] = 0`) və gecikməli `BUSY` (`t_BUSY`) yarışı testləri icra olundu (`6/6 PASSED`).
- **Ümumi test paketi nəticəsi (`python -m pytest simulations/ -v`):** **`14 passed in 0.23s`**.

### 8.4. Test #4 — `UID`, `FHSS` Ardıcıllığı və `OTA` Efir Linki Simulyatoru (`simulations/test_04_uid_fhss_ota.py`, Commit `34ceb3d4`)
- `lr1121-intern-01` → `UID = [27, 145, 247, 170, 205, 123]`, `OTA_VERSION_ID = 4`, `FHSS Seed = 0xF7AACD7F`, `OtaCrcInitializer = 0xC97B`, `FCC915` 240-addımlı FHSS invariantları və eyni phrase (`100% LQ`) vs fərqli phrase (`0% LQ`) 4-qatlı paket simulyasiyası doğrulandı (`5/5 PASSED`, cəmi **`19 passed in 0.24s`**).

### 8.5. Test #5 — CRSF `0xD5` Dekoderi, LR1121 900 MHz Paket Rejimləri və Failsafe Simulyatoru (`simulations/test_05_crsf_air_failsafe.py`, Commit `355c2578`)
- `crsf_protocol.h` və `OTA.h` sabitlərinin (`0xC8`, `0x16`, `172/191/992/1792/1811`, `OTA4 = 8 B`, `OTA8 = 13 B`) yoxlanması, `26` baytlıq `RC_CHANNELS_PACKED` çərçivəsinin bit-səviyyəli kodlanması/deşifrəsi (`AUX11 = LQ`, `AUX12 = RSSI` və 1-bit CRC8 `0xD5` xəta rəddi daxil), `400 000 Bd` yarım-dupleks (`650.0 µs`) və `420 000 Bd` (`619.05 µs`) vaxt büdcəsi, `common.cpp`-dəki bütün 9 LR1121 Sub-GHz rejimi (`250Hz = -111 dBm`, `100Hz = -117 dBm`, `25Hz = -123 dBm` → hər addımda `+6 dB` / `~2x` məsafə) və `TX → RX → Betaflight FC` Failsafe zamanlaması (`500 ms < 1000 ms`) doğrulandı (`5/5 PASSED`, ümumi paket: **`24 passed in 0.26s`**).

### 8.6. Mərhələli Sınaqlar (`T1`–`T10`) İcra Vəziyyəti və Fiziki Stend Protokolu

Fiziki lövhələr olmadığı mərhələdə `T1, T3, T4, T5` və protokol hesablamaları ikilik analiz + Python aparat emulyasiyası ilə tam doğrulandı; fiziki PCB-lər təhvil alındıqda icra ediləcək ardıcıl stend protokolu aşağıdakı kimidir:

| Sınaq | Məqsəd | Hazırkı Status (Kod / Simulyasiya) | Fiziki Stenddə Yoxlama Addımı və Keçid Meyarı |
| :---: | :--- | :--- | :--- |
| **T1** | Proşivka yığımı (`TX` və `RX`) | **TAMAMLANDI** (`1.56 MB` TX, `1.19 MB` RX, `4MB` başlıq, `test_01`) | İkilik imiclər hazırdır |
| **T2** | Qida və qısaqapanma yoxlaması | Hazır protokol | Enerji verməzdən əvvəl multimetrlə `3V3–GND` qısaqapanma yoxlaması, `3.30 V ± 5%` sabitliyi və 915 MHz antenlərin qoşulması |
| **T3** | Aşağı səviyyəli SPI rabitəsi (`16 MHz` / `4 MHz`) | **KOD + EMULYASİYA TAMAMLANDI** (`spi_test_sketch/`, `test_03`) | `pio run -d spi_test_sketch -t upload -t monitor` → `HW=0x22`, `Type=0x03/0xF3`, `GetErrors=0x0000`, `Mode=2 (STDBY_XOSC)`, `Reset=0` |
| **T4** | `hardware.json` və LittleFS | **TAMAMLANDI** (`tx/rx_hardware.json`, `littlefs.bin`, `test_02`) | Bölmə 7.7 ardıcıllığı ilə `erase` → `uploadfs` → `upload` |
| **T5** | `UID`, `FHSS` və `OTA` Bind uyğunluğu | **TAMAMLANDI** (`UID=27,145,247,170,205,123`, `Seed=0xF7AACD7F`, `test_04`) | TX və RX eyni anda qidalandıqda əl ilə Bind etmədən sabit LED ilə dərhal bağlanmalıdır |
| **T6** | Web UI (`10.0.0.1`), LR1121 FW və CW testi | Kod təhlili tamamlandı (`LR1121.cpp:71–106`, `163–168`) | `60 s` gözləyib `ExpressLRS TX` / `ExpressLRS RX` WiFi AP-yə (`expresslrs`) daxil olmaq: `http://10.0.0.1/hardware.html`-da pinləri, əsas səhifədə LR1121 versiyasının **`0xF3 / 0104`** olduğunu və **Continuous Wave (`915.5 MHz`)** rejimini yoxlamaq |
| **T7** | Radiomaster T14 (EdgeTX) + TX linki | `GPIO 4` 1-wire `400 000 Bd` autobaud doğrulandı (`test_05`) | T14-də `External RF = CRSF (400k)`, `elrsV3.lua` skriptində `Packet Rate = 100Hz`, `Telem Ratio = Std (1:32)`, `TX Power = 10 mW (10 dBm, Dynamic=Off)` və yuxarı sağ küncdə **`C` (Connected)** simvolunu görmək |
| **T8** | RX → Betaflight FC (`UART3`) CRSF və kanallar | `26 B` CRSF + `AUX11=LQ` / `AUX12=RSSI` doğrulandı (`test_05`) | RX `GPIO 4` → FC `UART3 RX` + ortaq `GND`; Betaflight `Ports: UART3 Serial RX = ON`, `Receiver: Serial / CRSF`, çubuqlar `1000–2000 µs` səlis hərəkət edir, **`AUX11` (`CH15`) = `100%` LQ (`2000 µs`)** |
| **T9** | Failsafe (`< 1 s`) və avtomatik bərpa | Zamanlama modelləşdirildi (`500 ms < 1000 ms`, `test_05`) | TX birbaşa T14-ün JR yuvasından qidalanarkən pultu söndürmək: **`< 1 s` (`~0.5 s`) ərzində Betaflight `RXLOSS` / Failsafe** aktivləşir; pultu açdıqda link avtomatik bərpa olunur |
| **T10** | `25Hz`, `100Hz`, `250Hz` müqayisəsi | Mənbə kodundan (`common.cpp`) riyazi müqayisə çıxarıldı | Lua-dan rejimləri dəyişib `LQ`, `RSSI dBm`, `SNR` və çubuq gecikməsini müqayisə etmək (aşağıdakı cədvəl) |

#### T10 üçün `250Hz` vs `100Hz` vs `25Hz` Nəzəri və Praktiki Müqayisə Cədvəli (`10 dBm` TX gücü ilə)

| Parametr | `250Hz` (`index 1`) | `100Hz` (`index 5` — Hədəf) | `25Hz` (`index 7`) | Mühəndislik nəticəsi |
| :--- | :---: | :---: | :---: | :--- |
| **LoRa Modulyasiyası** | `BW 500 / SF5 / CR 4/8` | **`BW 500 / SF7 / CR 4/7`** | `BW 500 / SF9 / CR 4/7` | Hər 4× sürət azalmasında `SF` +2 artır |
| **Paket dövrü / `TOA`** | `4.0 ms` / `3.22 ms` | **`10.0 ms` / `8.77 ms`** | `40.0 ms` / `29.95 ms` | `25Hz`-də çubuq gecikməsi 10× böyükdür |
| **Standart Telemetriya** | `1:64` | **`1:32`** | `1:8` | Aşağı sürətdə telemetriya sıxlığı artır |
| **RX Həssaslığı (`common.cpp`)** | `-111 dBm` | **`-117 dBm`** | `-123 dBm` | Hər pillədə **`+6 dB`** həssaslıq qazancı |
| **Link Büdcəsi (`10 dBm` TX ilə)** | `121 dB` | **`127 dB`** | `133 dB` | Friis düsturu: `+6 dB ≈ 2.0x` məsafə |
| **Nisbi Sərbəst-Fəza Məsafəsi** | `1.0×` (baza) | **`~2.0×`** | **`~4.0×`** | `100Hz` gecikmə və məsafə arasında ən optimal balansdır |
| **`DisconnectTimeoutMs`** | `3500 ms` | **`3500 ms`** | `6000 ms` | `25Hz`-də RX daxili qopma taymeri daha uzundur |

---

## 9. Qarşılaşılan Problemlər, Həllər və Atomik Commit Tarixçəsi

### 9.1. Problemlər və həllər xülasəsi
| № | Mərhələ | Aşkar edilən problem / risk | Kök səbəb | Tətbiq edilən həll |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Mühit | Windows-da dərin yol xətası riski | `LongPathsEnabled = 0` (260 simvol limiti) | Reyestrdə `LongPathsEnabled = 1` və Git `core.longpaths = true` edildi |
| 2 | Mühit | Terminalda `pio` komandası tanınmırdı | PlatformIO yalnız lokal `penv` daxilində idi | `%USERPROFILE%\.platformio\penv\Scripts` İstifadəçi `PATH`-inə əlavə olundu |
| 3 | Yığma (7.4) | 4 MB lövhədə 8 MB başlıq uyğunsuzluğu | `esp32-s3-devkitc-1.json`-da `"flash_size": "8MB"` | `esp32s3-tx.ini` və `esp32s3-rx.ini`-də `board_upload.flash_size = 4MB` və `maximum_size = 4194304` təyin edildi |
| 4 | Fayl sistemi (7.4) | `uploadfs` zamanı `hardware.json`-un açılışda silinmə riski | Kod `LittleFS` işlədir, PlatformIO isə standartda `SPIFFS` yaradır | `board_build.filesystem = littlefs` əlavə edildi |
| 5 | RX yığımı (7.2) | RX yığımında zavod lövhə seçimi sualı | `targets.json`-da 3 hazır ESP32-S3 LR1121 RX olması | Yad pinlərin qarışmaması üçün `0) Leave bare` seçildi və ikilik testlə təsdiqləndi |
| 6 | Avadanlıq (3.1) | RX-də tək `GPIO 4` pinində UART əks-səda (`loopback`) riski | `rx_main.cpp:1345` tam-dupleks `Serial.begin` çağırır | TX-də yarım-dupleks üçün `4/4`, RX-də yalnız çıxış üçün `serial_rx: -1, serial_tx: 4` təyin olundu |
| 7 | Fayl sistemi (7.5) | `pio run -t buildfs` işlədikdə mövcud `firmware.bin` faylının silinməsi | `build_env_setup.py:90` hər çağırışda şərtsiz `os.remove(.../firmware.bin)` edir | Hər iki `.bin` faylını eyni anda saxlamaq üçün ardıcıllıq `1) -t buildfs` → `2) proşivka yığımı` olaraq müəyyənləşdirildi |
| 8 | SPI eskizi (4.1) | `pio run -d spi_test_sketch` zamanı `NotPlatformIOProjectError` | VS Code `compactFolders` görünüşündə `platformio.ini` səhvən `spi_test_sketch/src/` daxilinə düşmüşdü | Fayl `spi_test_sketch/platformio.ini` kökünə köçürüldü və xətasız yığıldı |

### 9.2. Fiziki Aparat Sınaqları Üçün Qabaqlayıcı Diaqnostika Matrisi
| Simptom (Fiziki Testdə) | Ehtimal olunan kök səbəb | Yoxlama və aradan qaldırma addımı |
| :--- | :--- | :--- |
| `spi_test_sketch`-də `BUSY` daim `HIGH` qalır və ya `Type = 0x00 / 0xFF` | SPI/NRESET naqil xətası, `3.3V` çatışmazlığı və ya çipin lehim qüsuru | Multimetrlə `3.3V`, `GND`, `NSS(8)`, `SCK(9)`, `MOSI(10)`, `MISO(11)`, `NRESET(12)`, `BUSY(13)` bütövlüyünü yoxla; `4 MHz` testi ilə siqnal keyfiyyətini fərqləndir |
| `GetErrors = 0x0020` (`HF_XOSC_START_ERR`) və `Mode != STDBY_XOSC` | E80-900M2213S daxilindəki `32 MHz` passiv kvars işə düşmür və ya səhvən `TCXO` aktiv edilib | `hardware.json`-da `radio_vtcxo` sahəsinin **olmadığını** yoxla (passiv XOSC tələb olunur) |
| Web UI-da `Bad Radio` və ya LR1121 `0x03` / `0xDF` qalır | Zavod çipi hələ ExpressLRS-in `0xF3 / 0104` transiver imicinə yenilənməyib | LittleFS-də `/lr1121.txt` olmadığını təsdiqlə və sabit `3.3V` qida altında yenidən başlat (`CheckVersion()` avtomatik `0xF30104` yazır) |
| Yan-yana məsafədə çox zəif `RSSI` (`-90..-105 dBm`) | Anten taxılmayıb və ya RF açar/PA yolu səhvdir | Anten konnektorunu, `"radio_rfo_hf": false` (`HP PA`) və `"radio_rfsw_ctrl": [3, 0, 0, 2, 1, 3, 0, 0]` dəyərlərini `http://10.0.0.1/hardware.html`-da doğrula |
| Lua-da `C` var, lakin Betaflight-da kanallar hərəkət etmir | RX `GPIO 4` FC `UART3 TX`-ə bağlanıb, ortaq `GND` yoxdur və ya protokol səhvdir | RX `GPIO 4` → FC **`UART3 RX`** + ortaq `GND`; Betaflight `UART3 Serial RX = ON`, `Protocol = CRSF` (`420 000 Bd`) |
| Pult söndürüləndə Betaflight Failsafe `~1.5 s` çəkir (`> 1 s`) | TX platası sınaq zamanı hələ PC-nin USB portundan qidalanır (`UARTwdtInterval = 1000 ms`) | USB kabelini TX-dən ayırıb TX-i birbaşa Radiomaster T14-ün JR yuvasından qidalandır (`~0.5 s < 1 s`) |

### 9.3. Atomik Commit Jurnalının Xülasəsi (`9fb8e2c5..HEAD`)
- `3a2d9f96` — `docs: muhit qurasdirilmasi ve hesabat senedinin ilkin strukturunu elave et`
- `6fe079ad` — `config(esp32s3): 4MB flash hecmi, min_spiffs cedveli ve LittleFS fayl sistemini teyin et`
- `3e730a7e` — `config(user_defines): FCC915 tezlik domeni ve lr1121-intern-01 binding phrase teyin et`
- `01879cd9` — `chore(gitignore): pytest/pycache keslerini ve spi_test_sketch .pio qovlugunu istisna et`
- `0511bf68` — `test(build): 4MB flash basligi, partitions.bin ve gomulmus UID/FCC915 dogrulama skriptini elave et`
- `aef40aeb` — `docs(report): merhele 2-3 kod analizi, 4MB flash/LittleFS, yigim ve ikilik test neticelerini elave et`
- `25fbd6f5` — `config(hardware): ESP32-S3 pinleri ve E80-900M2213S radio_rfsw_ctrl ile TX/RX hardware.json elave et`
- `c0349221` — `test(hardware): E80-900M2213S RF acar simulyasiyasi, pin tehlukesizliyi ve LittleFS imic testini elave et`
- `68b2e5f6` — `docs(report): bolme 3 RF acari, TX/RX hardware.json analizi ve LittleFS simulyasiya neticelerini elave et`
- `897e635e` — `feat(spi-test): ESP32-S3 ucun LR1121 asagi seviyyeli SPI test eskizini (16MHz/4MHz) elave et`
- `013a356d` — `test(spi): Virtual LR1121 SPI cip emulyatoru, 16MHz/4MHz muqayisesi ve xeta ssenarileri testini elave et`
- `ffc42b77` — `docs(report): bolme 4 LR1121 SPI protokolu, 6 sualin cavabi ve virtual cip simulyasiyasini elave et`
- `34ceb3d4` — `test(uid-fhss): binding phrase->UID, FHSS seed/CRC hesablayicisi ve FCC915 link simulyatorunu elave et`
- `52d650f6` — `docs(report): bolme 5 UID, FHSS toxumu, OTA CRC ve Bind mexanizmi analizini elave et`
- `355c2578` — `test(crsf-air): CRSF 0xD5 dekoderi, LR1121 900MHz paket rejimleri ve Failsafe zamanlama simulyatorunu elave et`
- `07a304cd` — `docs(report): bolme 6 CRSF/LoRa protokollari, 26B hex desifresi ve Failsafe analizini elave et`

---

## 10. Təhvil Veriləcək Materiallar (Deliverables) və Repo Yoxlama Cədvəli

Tapşırıq sənədinin 10-cu bölməsində tələb olunan bütün artefaktların repozitoriyadakı dəqiq ünvanları:

| № | Tələb olunan material (PDF Bölmə 10) | Repozitoriyadakı fayl / ünvan | Doğrulama statusu |
| :---: | :--- | :--- | :--- |
| 1 | Baza ExpressLRS klonu (`9fb8e2c`) və atomik Git tarixçəsi | `lr1121-esp32s3-link` budağı (`9fb8e2c5` bazalı) | Hər dəyişiklik səbəbi ilə ayrıca commit edilib |
| 2 | 4 MB Flash və LittleFS PlatformIO hədəf düzəlişləri | `src/targets/esp32s3-tx.ini`, `src/targets/esp32s3-rx.ini` | `test_01_build_artifacts.py` ilə ikilik başlıqda doğrulandı |
| 3 | `FCC915` və `lr1121-intern-01` konfiqurasiyası | `src/user_defines.txt` | `UID = [27, 145, 247, 170, 205, 123]`, `domain = 1` doğrulandı |
| 4 | TX və RX üçün `hardware.json` (`radio_rfsw_ctrl` daxil) | `configs/tx_hardware.json`, `configs/rx_hardware.json` | `test_02_hardware_rfsw.py` və `littlefs.bin` ilə doğrulandı |
| 5 | Müstəqil aşağı səviyyəli LR1121 SPI test eskizi (`16/4 MHz`) | `spi_test_sketch/platformio.ini`, `spi_test_sketch/src/main.cpp` | ESP32-S3 üçün yığıldı (`[SUCCESS]`) və `test_03` ilə simulyasiya olundu |
| 6 | Avtomatlaşdırılmış simulyasiya və doğrulama test paketi | `simulations/test_01..test_05_*.py` | `python -m pytest simulations/ -v` → **`24 passed`** |
| 7 | Müfəssəl mühəndislik hesabatı və diaqnostika jurnalı | `docs/HESABAT.md` | Bölmə 1–10 bütün suallar, düsturlar və kod istinadları ilə tamdır |