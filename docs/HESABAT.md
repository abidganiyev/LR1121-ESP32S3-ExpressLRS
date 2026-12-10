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
1. **Windows 260 simvol yol limiti (`LongPathsEnabled = 0`):** ESP32-S3 alətlər zənciri və `.pio/build` alt-qovluqları dərin fayl yolları yaratdığı üçün kompilasiya xətalarının qarşısını almaq məqsədilə Windows reyestrində `LongPathsEnabled = 1` və Git-də `core.longpaths = true` aktivləşdirildi.
2. **PlatformIO CLI `PATH` məsələsi:** `pio.exe` VS Code-un virtual mühitində (`%USERPROFILE%\.platformio\penv\Scripts`) mövcud idi, lakin qlobal `PATH`-də deyildi. Terminaldan birbaşa `pio run` işlətmək üçün İstifadəçi `PATH` dəyişəninə əlavə edildi.

### 1.3. Repozitoriya strategiyası
- Rəsmi ExpressLRS repozitoriyası klonlandı və tapşırıqda tələb olunan dəqiq `9fb8e2c5` commit-i üzərindən `lr1121-esp32s3-link` işçi budağı yaradıldı.
- Rəsmi ünvan `upstream` olaraq adlandırıldı ki, bütün dəyişikliklər `9fb8e2c5..HEAD` tarixçəsində təmiz, atomik commit-lər şəklində izlənilə bilsin.
- Kök qovluqda əlavə olaraq `docs/` (hesabat), `configs/` (avadanlıq konfiqurasiyaları), `spi_test_sketch/` (Bölmə 4 SPI layihəsi) və `simulations/` (avadanlıqsız doğrulama və simulyasiya skriptləri) ayrıldı.

---

## 2. Sistem Sxemi və Arxitektura
*(Növbəti mərhələlərdə doldurulacaq)*

## 3. Avadanlıq: Pinlər, RF Açarı (`radio_rfsw_ctrl`) və Qidalanma
*(Mərhələ 4-də doldurulacaq)*

## 4. LR1121 SPI: Aşağı Səviyyəli Test Eskizi və Simulyasiya
*(Mərhələ 5-də doldurulacaq)*

## 5. İdentifikatorlar: `binding phrase` → `UID`
*(Mərhələ 6-da doldurulacaq)*

## 6. Protokollar: CRSF və Efir
*(Mərhələ 7-də doldurulacaq)*

## 7. Mühit, Yığma (`user_defines.txt`, 4 MB Flash) və Yükləmə Proseduru
*(Mərhələ 3 və 8-də doldurulacaq)*

## 8. Simulyasiya və Doğrulama Testlərinin Nəticələri
*(Mərhələ 4–7 boyunca doldurulacaq)*

## 9. Qarşılaşılan Problemlər və Həllər Jurnalının Xülasəsi
*(İş boyunca yenilənir)*