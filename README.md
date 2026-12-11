# LR1121 + ESP32-S3: 915 MHz ExpressLRS Tək Link (`FCC915`)

Bu repozitoriya **iki ədəd eyni xüsusi ESP32-S3 (4 MB Flash) + Ebyte E80-900M2213S (Semtech LR1121, 32 MHz XOSC)** lövhəsi üzərində **915 MHz (`FCC915`) ExpressLRS TX/RX** rabitə linkinin sıfırdan qurulması, aşağı səviyyəli SPI sınağı, simulyasiya əsaslı doğrulanması və tam mühəndislik hesabatını əhatə edir.

Layihə tapşırıq şərtinə uyğun olaraq rəsmi **ExpressLRS (`9fb8e2c` / `9fb8e2c5`)** təmiz klonu üzərində qurulub; nüvə C++ koduna müdaxilə edilmədən yalnız zəruri hədəf/konfiqurasiya düzəlişləri və müstəqil sınaq modulları atomik Git commit-ləri ilə əlavə edilib.

---

## 1. Sabit Sistem Parametrləri

| Parametr | Təyin Edilmiş Dəyər |
| :--- | :--- |
| **Lövhələr (2× eyni PCB)** | `ESP32-S3 (4 MB Flash)` + `Ebyte E80-900M2213S (Semtech LR1121)` — biri **TX**, biri **RX** |
| **Baza Proşivka** | Rəsmi `ExpressLRS`, commit `9fb8e2c5` (`lr1121-esp32s3-link` budağı) |
| **Yığma Hədəfləri (`env`)** | `Unified_ESP32S3_LR1121_TX_via_UART` və `Unified_ESP32S3_LR1121_RX_via_UART` (`0: Leave bare`) |
| **Tezlik Domeni** | `FCC915` (`903.500 – 926.900 MHz`, `40` kanal, `600 kHz` addım, sync: `915.500 MHz`) |
| **Binding Phrase → `UID`** | `lr1121-intern-01` → `UID = [27, 145, 247, 170, 205, 123]` (`0x1B 0x91 0xF7 0xAA 0xCD 0x7B`) |
| **FHSS Seed / OTA CRC Init** | `0xF7AACD7F` / `0xC97B` (`OTA_VERSION_ID = 4`) |
| **Efir Rejimi və TX Gücü** | `100Hz` (LoRa `BW 500 kHz`, `SF7`, `CR 4/7`, `8 B OTA4`, `-117 dBm`), Telemetriya `Std (1:32)`, `10 dBm` |
| **RF Açarı (`DIO5/DIO6`)** | `"radio_rfsw_ctrl": [3, 0, 0, 2, 1, 3, 0, 0]`, `"radio_dcdc": true`, `"radio_rfo_hf": false` (`HP PA`) |
| **Xarici İnterfeyslər** | **TX:** Radiomaster T14 (EdgeTX JR yuvası, `GPIO 4` 1-wire CRSF `400k Bd`) · **RX:** Betaflight FC `UART3 RX` (`GPIO 4`, `420k Bd`) |

---

## 2. Repozitoriyanın Strukturu və Təhvil Materialları

```text
LR1121_ESP32S3_ELRS/
├── setup_windows_env.bat                  # Yeni Windows 10/11 cihazında tam avtomatik mühit quraşdırıcı (CMD)
├── docs/
│   └── HESABAT.md                         # Bölmə 1–10 üzrə müfəssəl mühəndislik hesabatı və diaqnostika jurnalı
├── configs/
│   ├── tx_hardware.json                   # TX pin xəritəsi (GPIO 4 yarım-dupleks 4/4) və E80 RF açar massivi
│   └── rx_hardware.json                   # RX pin xəritəsi (GPIO 4 tək-çıxış -1/4) və E80 RF açar massivi
├── spi_test_sketch/
│   ├── platformio.ini                     # Müstəqil ESP32-S3 (4 MB) PlatformIO SPI sınaq layihəsi
│   └── src/main.cpp                       # Sıfırdan yazılmış LR1121 aşağı səviyyəli SPI drayveri (16 MHz & 4 MHz)
├── simulations/
│   ├── test_01_build_artifacts.py         # 4 MB ikilik başlıq, partitions.bin və gömülmüş UID/FCC915/bare yoxlaması
│   ├── test_02_hardware_rfsw.py           # C++ sxem uyğunluğu, pin təhlükəsizliyi, E80 RF açar və LittleFS imic testi
│   ├── test_03_lr1121_spi_sim.py          # Virtual LR1121 SPI çip emulyatoru (16/4 MHz, XOSC 0x0020, 0xDF, t_BUSY)
│   ├── test_04_uid_fhss_ota.py            # UID -> FHSS 240-addım generatoru və eyni/fərqli phrase efir simulyasiyası
│   └── test_05_crsf_air_failsafe.py       # 26B CRSF (0xD5) bit dekoderi, 9 Sub-GHz LoRa rejimi və Failsafe xronologiyası
└── src/
    ├── user_defines.txt                   # MY_BINDING_PHRASE="lr1121-intern-01" və Regulatory_Domain_FCC_915
    └── targets/
        ├── esp32s3-tx.ini                 # 4MB flash, min_spiffs.csv və LittleFS fayl sistemi düzəlişi (TX)
        └── esp32s3-rx.ini                 # 4MB flash, min_spiffs.csv və LittleFS fayl sistemi düzəlişi (RX)
```

> **Tam Hesabat:** Bütün sualların cavabları, hesablamalar, mənbə kodu sətir istinadları və diaqnostika cədvəlləri üçün baxın: **[`docs/HESABAT.md`](docs/HESABAT.md)**.

---

## 3. İşi Təkrarlamaq Üçün Sürətli Başlanğıc (Quick Start)

### 3.0. Yeni Windows Cihazında Avtomatik Mühit Quraşdırılması (Tək Komanda)
İlk dəfə istifadə olunan istənilən Windows 10/11 cihazında `cmd.exe` açaraq bu skripti işə salmaq kifayətdir (`LongPaths`, `Git >= 2.30`, `Python >= 3.10`, `pytest >= 7.0`, `VS Code` + `Extension`-lar, `PlatformIO CLI >= 6.1` və `PATH` ayarlarını yoxlayır, çatışmayanları avtomatik yükləyir, `.bin` imiclərini yığır və `24` testi doğrular):
```cmd
setup_windows_env.bat
```
*(Heç nə yükləmədən yalnız mövcud mühiti yoxlamaq üçün: `setup_windows_env.bat --check-only`)*

### 3.1. ExpressLRS TX və RX Proşivkalarının Yığılması
```cmd
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART
pio run -d src -e Unified_ESP32S3_LR1121_RX_via_UART
```
*(Qeyd: RX yığımında çıxan konfiqurasiya menyusunda **`0` — `Leave bare (no configuration)`** seçilir.)*

### 3.2. Müstəqil LR1121 SPI Test Eskizinin Yığılması
```cmd
pio run -d spi_test_sketch
```

### 3.3. Bütün Simulyasiya və İkilik Doğrulama Testlərinin İşə Salınması (`24 test`)
```cmd
if not exist src\data mkdir src\data
copy /y configs\tx_hardware.json src\data\hardware.json
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART -t buildfs
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART
python -m pytest simulations/ -v
```

### 3.4. Fiziki Lövhələrə Terminaldan Yükləmə (`erase → uploadfs → upload`)
> **Təhlükəsizlik:** Enerji verməzdən əvvəl **915 MHz anteni** qoşun! Eyni anda kompüterə **yalnız bir lövhə** taxın və bitdikdən sonra üzərinə **`TX`** / **`RX`** etiketi vurun.

**1-ci Lövhə (TX):**
```cmd
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART -t erase
if not exist src\data mkdir src\data
copy /y configs\tx_hardware.json src\data\hardware.json
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART -t uploadfs
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART -t upload
```

**2-ci Lövhə (RX):**
```cmd
pio run -d src -e Unified_ESP32S3_LR1121_RX_via_UART -t erase
copy /y configs\rx_hardware.json src\data\hardware.json
pio run -d src -e Unified_ESP32S3_LR1121_RX_via_UART -t uploadfs
pio run -d src -e Unified_ESP32S3_LR1121_RX_via_UART -t upload
```

### 3.5. Baza `9fb8e2c5` Commit-inə Nəzərən Edilmiş Bütün Dəyişikliklərin Yoxlanması
```cmd
git log --oneline 9fb8e2c5..HEAD
git diff --stat 9fb8e2c5..HEAD
```

---

## 4. Mənbə və Lisenziya
- Baza proşivka: [ExpressLRS/ExpressLRS](https://github.com/ExpressLRS/ExpressLRS) (commit `9fb8e2c5`, GPL-3.0 Lisenziyası — [`LICENSE`](LICENSE)).
- Aparat sənədləri: Semtech LR1121 User Manual & Datasheet, Ebyte E80-900M2213S User Manual.