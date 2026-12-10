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
  - `configs/` — TX və RX üçün təhvil veriləcək `hardware.json` faylları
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

## 3. Avadanlıq: Pinlər, RF Açarı (`radio_rfsw_ctrl`) və Qidalanma
*(Mərhələ 4-də doldurulacaq)*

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

*(Qeyd: `100Hz` paket sürəti, `Std` telemetriya nisbəti və `10 dBm` TX gücü kompilyasiya bayrağı deyil; mümkün güc pillələri və standart `10 dBm` `hardware.json`-da, işçi rejim isə ELRS Lua / `options.json`-da idarə olunur.)*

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

### 7.5. `hardware.json` faylının lövhəyə düşmə mexanizmi (Kod analizi)
`src/lib/OPTIONS/options.cpp` (sətir 257–293) və `src/lib/OPTIONS/hardware.cpp` (sətir 217–252) əsasında `hardware_init()` funksiyası açılışda 2 mərhələli ardıcıllıqla işləyir:
1. **1-ci prioritet — LittleFS (`/hardware.json`):** Əvvəlcə `0x3D0000` ünvanındakı LittleFS bölməsində `/hardware.json` faylını axtarır. Fayl ora ya terminaldan `src/data/hardware.json` qoyularaq `pio run -d src -e <env> -t uploadfs` komandası ilə, ya da cihazın veb-interfeysindən (`http://10.0.0.1/hardware.html` → `POST /hardware.json`, `devWIFI.cpp:1122`) yazılır.
2. **2-ci prioritet — Proşivka sonluğu (`strmFlash`):** LittleFS-də fayl yoxdursa, `app0` daxilində proşivka kodunun bitdiyi ünvandan `128 (product) + 16 (device) + 512 (options) = 656` bayt sonrakı 2048 baytlıq sahəni yoxlayır. Biz `0) Leave bare` seçdiyimiz üçün bu sahə boşdur (`0x00`) və konfiqurasiya birbaşa LittleFS-dəki `/hardware.json` faylından yüklənir.

### 7.6. Yığma komandaları və nəticələri (T1)
Kök qovluqdan icra edilən yığma komandaları:

```cmd
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART
pio run -d src -e Unified_ESP32S3_LR1121_RX_via_UART
```

**Yığma çıxışı xülasəsi:**
- **Hesablanmış UID sətri:** `UID bytes: 27,145,247,170,205,123`
- **TX yaddaş sərfi:** `RAM: 20.9% (68,432 / 327,680 B)`, `Flash: 79.5% (1,563,373 / 1,966,080 B)`, yekun `firmware.bin` = `1,566,448 B` (`[SUCCESS]`)
- **RX yaddaş sərfi:** yekun `firmware.bin` = `1,197,376 B` (`60.9%` / `1,966,080 B`), seçim: `0) Leave bare` (`[SUCCESS]`)

*(Fiziki silmə, proşivka və fayl sistemi yükləmə komandaları tam prosedur kimi Mərhələ 8-də əlavə ediləcək.)*

---

## 8. Simulyasiya və Doğrulama Testlərinin Nəticələri

### 8.1. Test #1 — İkilik İmic, 4 MB Bölmələr Cədvəli və Gömülmüş Konfiqurasiya (`simulations/test_01_build_artifacts.py`, Commit `0511bf68`)
Avadanlıq olmadan birbaşa kompilasiya olunmuş `bootloader.bin`, `partitions.bin` və `firmware.bin` fayllarını bayt səviyyəsində analiz edən avtomatik test skripti yazıldı:
- **Yoxlanan meyarlar:**
  1. TX və RX üçün həm `bootloader.bin`, həm də `firmware.bin` ESP32 imic başlığında (`magic = 0xE9`) flash ölçüsü yarım-baytının `0x2` (**`4MB`**) olması;
  2. `partitions.bin` ikilik cədvəlində bütün bölmələrin son ünvanının `0x400000` (**4,194,304 B**) daxilində qalması və `firmware.bin` ölçüsünün `app0` (`1,966,080 B`) həcmini aşmaması;
  3. `firmware.bin` quyruğundakı `OPTIONS_JSON` blokunda `uid == [27, 145, 247, 170, 205, 123]`, `domain == 1` (`FCC915`), `wifi-on-interval == 60`, RX-də `lock-on-first-connection == True` olması və 2048 baytlıq `hardware.json` sahəsinin təmiz (`bare = True`) qalması.
- **İcra komandası və nəticə:**
  ```cmd
  python -m pytest simulations/test_01_build_artifacts.py -v
  ```
  Nəticə: **`4 passed in 0.04s`**.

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

### 9.2. Atomik Commit Jurnalının Xülasəsi (`9fb8e2c5..HEAD`)
- `3a2d9f96` — `docs: muhit qurasdirilmasi ve hesabat senedinin ilkin strukturunu elave et`
- `6fe079ad` — `config(esp32s3): 4MB flash hecmi, min_spiffs cedveli ve LittleFS fayl sistemini teyin et`
- `3e730a7e` — `config(user_defines): FCC915 tezlik domeni ve lr1121-intern-01 binding phrase teyin et`
- `01879cd9` — `chore(gitignore): pytest/pycache keslerini ve spi_test_sketch .pio qovlugunu istisna et`
- `0511bf68` — `test(build): 4MB flash basligi, partitions.bin ve gomulmus UID/FCC915 dogrulama skriptini elave et`