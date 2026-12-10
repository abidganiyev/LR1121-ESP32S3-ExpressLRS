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

## 4. LR1121 SPI: Aşağı Səviyyəli Test Eskizi və Simulyasiya
*(Mərhələ 5-də doldurulacaq)*

---

## 5. İdentifikatorlar: `binding phrase` → `UID`
*(Mərhələ 6-da tam doldurulacaq; ilkin yığım təsdiqi: `UID bytes: 27,145,247,170,205,123`)*

---

## 6. Protokollar: CRSF və Efir
*(Mərhələ 7-də doldurulacaq)*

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

*(Fiziki silmə, proşivka və fayl sistemi yükləmə komandaları tam prosedur kimi Mərhələ 8-də əlavə ediləcək.)*

---

## 8. Simulyasiya və Doğrulama Testlərinin Nəticələri

### 8.1. Test #1 — İkilik İmic, 4 MB Bölmələr Cədvəli və Gömülmüş Konfiqurasiya (`simulations/test_01_build_artifacts.py`, Commit `0511bf68`)
- `bootloader.bin` və `firmware.bin` başlıqlarında (`0xE9`) flash ölçüsünün `4MB` (`0x2`) olması, `partitions.bin` son ünvanının `0x400000` (4 MB) daxilində qalması, `OPTIONS_JSON` daxilində `uid == [27, 145, 247, 170, 205, 123]`, `domain == 1` (`FCC915`) və `bare == True` olması yoxlanıldı (`4/4 PASSED`).

### 8.2. Test #2 — `hardware.json` Sxemi, E80-900M2213S RF Açar Simulyasiyası və LittleFS (`simulations/test_02_hardware_rfsw.py`, Commit `c0349221`)
- **Yoxlanan meyarlar:**
  1. `tx_hardware.json` və `rx_hardware.json` fayllarındakı bütün açar və tiplərin birbaşa `src/lib/OPTIONS/hardware.cpp` `fields[]` cədvəli ilə 100% uyğunluğu;
  2. ESP32-S3 daxili SPI Flash (`GPIO 26–32`), USB (`19–20`) və strapping (`0, 3, 45, 46`) pinləri ilə kəsişmə olmaması; TX yarım-dupleks (`4/4`) və RX əks-sədasız (`-1/4`) pin məntiqi;
  3. LR1121 `SetDioAsRfSwitch` (`0x0112`) + E80-900M2213S həqiqət cədvəlinin aparat simulyasiyası: `Standby`, `Sub-GHz RX`, `Sub-GHz LP TX`, `Sub-GHz HP TX (10..22 dBm)`, `2.4G TX` və `2.4G RX` rejimlərinin hamısında düzgün RF yolunun açılması və standart ehtiyat massivinin (`[15,0,4,8,8,2,0,1]`) E80-də TX yolunu aça bilməməsinin (neqativ test) sübutu;
  4. `littlefs.bin` (`131,072 B`) daxilində `littlefs` superblok imzasının və `/hardware.json` məzmununun ikilik səviyyədə təsdiqi.
- **Birgə test nəticəsi (`python -m pytest simulations/ -v`):** **`8 passed in 0.04s`**.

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

### 9.2. Atomik Commit Jurnalının Xülasəsi (`9fb8e2c5..HEAD`)
- `3a2d9f96` — `docs: muhit qurasdirilmasi ve hesabat senedinin ilkin strukturunu elave et`
- `6fe079ad` — `config(esp32s3): 4MB flash hecmi, min_spiffs cedveli ve LittleFS fayl sistemini teyin et`
- `3e730a7e` — `config(user_defines): FCC915 tezlik domeni ve lr1121-intern-01 binding phrase teyin et`
- `01879cd9` — `chore(gitignore): pytest/pycache keslerini ve spi_test_sketch .pio qovlugunu istisna et`
- `0511bf68` — `test(build): 4MB flash basligi, partitions.bin ve gomulmus UID/FCC915 dogrulama skriptini elave et`
- `aef40aeb` — `docs(report): merhele 2-3 kod analizi, 4MB flash/LittleFS, yigim ve ikilik test neticelerini elave et`
- `25fbd6f5` — `config(hardware): ESP32-S3 pinleri ve E80-900M2213S radio_rfsw_ctrl ile TX/RX hardware.json elave et`
- `c0349221` — `test(hardware): E80-900M2213S RF acar simulyasiyasi, pin tehlukesizliyi ve LittleFS imic testini elave et`