@echo off
setlocal EnableExtensions DisableDelayedExpansion

:: ============================================================================
:: LR1121 + ESP32-S3 ExpressLRS [915 MHz] - Windows 10/11 Avtomatik Muhit Qurasdirici
:: Istifadesi:
::   setup_windows_env.bat               - Yoxla, catismayani yukle, yig ve test et
::   setup_windows_env.bat --check-only  - Hec ne yuklemeden yalniz muhiti/versiyalari yoxla
::   setup_windows_env.bat --skip-build  - Yalniz proqram/paketleri qur, proshivka yigma
::   setup_windows_env.bat --rebuild     - Butun proshivka ve LittleFS imiclerini yeniden yig
:: ============================================================================

set "REPO_ROOT=%~dp0"
if "%REPO_ROOT:~-1%"=="\" set "REPO_ROOT=%REPO_ROOT:~0,-1%"
pushd "%REPO_ROOT%"

set "MODE_CHECK_ONLY=0"
set "MODE_SKIP_BUILD=0"
set "MODE_REBUILD=0"
set "MISSING_COUNT=0"
set "FAIL_COUNT=0"
set "EXTRA_PATHS="

:parse_args
if "%~1"=="" goto :args_done
if /i "%~1"=="--check-only" set "MODE_CHECK_ONLY=1"
if /i "%~1"=="--skip-build" set "MODE_SKIP_BUILD=1"
if /i "%~1"=="--rebuild" set "MODE_REBUILD=1"
if /i "%~1"=="--help" goto :show_help
if /i "%~1"=="-h" goto :show_help
shift
goto :parse_args

:show_help
echo Istifadesi:
echo   setup_windows_env.bat               : Tam avtomatik yoxlama, qurasdirma ve dogrulama
echo   setup_windows_env.bat --check-only  : Yalniz movcud muhiti ve versiyalari yoxla
echo   setup_windows_env.bat --skip-build  : Proqramlari qurasdir, lakin pio build ishe salma
echo   setup_windows_env.bat --rebuild     : Butun .bin imiclerini sifirdan yeniden yig
popd
exit /b 0

:args_done
echo ============================================================================
echo   LR1121 + ESP32-S3 ExpressLRS - Windows Muhit Yoxlama ve Qurasdirma Skripti
echo   Qovluq: %REPO_ROOT%
echo ============================================================================
echo.

:: ----------------------------------------------------------------------------
:: [1/8] Windows OS [64-bit], winget ve LongPathsEnabled
:: ----------------------------------------------------------------------------
echo [1/8] Windows OS versiyasi ve LongPathsEnabled yoxlanilir...
ver
if /i not "%PROCESSOR_ARCHITECTURE%"=="AMD64" if /i not "%PROCESSOR_ARCHITECTURE%"=="ARM64" (
    echo   [XEBERDARLIQ] 64-bit Windows tovsiye olunur. Cari arxitektura: %PROCESSOR_ARCHITECTURE%
)
set "HAS_WINGET=0"
where winget >nul 2>&1
if not errorlevel 1 set "HAS_WINGET=1"
if "%HAS_WINGET%"=="1" echo   [OK] winget paket meneceri movcuddur.
if "%HAS_WINGET%"=="0" echo   [MELUMAT] winget tapilmadi; lazim olarsa birbasa HTTPS endirme istifade edilecek.

reg query "HKLM\SYSTEM\CurrentControlSet\Control\FileSystem" /v LongPathsEnabled 2>nul | findstr /i "0x1" >nul
if not errorlevel 1 goto :longpaths_ok

echo   [CATISMIR] Windows LongPathsEnabled aktiv deyil [0x1 olmalidir].
set /a MISSING_COUNT+=1
if "%MODE_CHECK_ONLY%"=="1" goto :step2_git

echo   [QURASDIRILIR] LongPathsEnabled=1 aktivlesdirilir [UAC icazesi istene biler]...
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { Set-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name 'LongPathsEnabled' -Value 1 -ErrorAction Stop } catch { Start-Process reg -ArgumentList 'add HKLM\SYSTEM\CurrentControlSet\Control\FileSystem /v LongPathsEnabled /t REG_DWORD /d 1 /f' -Verb RunAs -Wait }"
reg query "HKLM\SYSTEM\CurrentControlSet\Control\FileSystem" /v LongPathsEnabled 2>nul | findstr /i "0x1" >nul
if errorlevel 1 echo   [XEBERDARLIQ] LongPathsEnabled aktivlesdirile bilmedi [CMD-ni Admin kimi calisdirin].
if not errorlevel 1 echo   [OK] Windows LongPathsEnabled = 1 aktivlesdirildi.
goto :step2_git

:longpaths_ok
echo   [OK] Windows LongPathsEnabled = 1.

:: ----------------------------------------------------------------------------
:: [2/8] Git [teleb: min 2.30+] ve core.longpaths
:: ----------------------------------------------------------------------------
:step2_git
echo.
echo [2/8] Git [min 2.30+] ve core.longpaths yoxlanilir...
if exist "%ProgramFiles%\Git\cmd\git.exe" call :add_extra_path "%ProgramFiles%\Git\cmd"
if exist "%LOCALAPPDATA%\Programs\Git\cmd\git.exe" call :add_extra_path "%LOCALAPPDATA%\Programs\Git\cmd"
where git >nul 2>&1
if not errorlevel 1 goto :check_git_ver

echo   [CATISMIR] Git tapilmadi.
set /a MISSING_COUNT+=1
if "%MODE_CHECK_ONLY%"=="1" goto :step3_python
call :install_git
where git >nul 2>&1
if errorlevel 1 (
    echo   [XETA] Git qurasdirila bilmedi!
    set /a FAIL_COUNT+=1
    goto :step3_python
)

:check_git_ver
set "GIT_VER_OK=0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$raw=(git --version 2>$null); if (-not $raw) { exit 1 }; $v=($raw -join '') -replace '[^0-9\.]',''; $p=$v.Split('.'); if ([int]$p[0] -gt 2 -or ([int]$p[0] -eq 2 -and [int]$p[1] -ge 30)) { exit 0 } else { exit 1 }"
if not errorlevel 1 set "GIT_VER_OK=1"
if "%GIT_VER_OK%"=="0" (
    echo   [KOHNE VERSIYA] Git versiyasi 2.30-dan kicikdir, yenilenir...
    set /a MISSING_COUNT+=1
    if "%MODE_CHECK_ONLY%"=="0" call :install_git
)
for /f "delims=" %%V in ('git --version 2^>nul') do echo   [OK] %%V [teleb: min 2.30+]

set "GIT_LP="
for /f "delims=" %%L in ('git config --global core.longpaths 2^>nul') do set "GIT_LP=%%L"
if /i "%GIT_LP%"=="true" goto :git_lp_ok
if "%MODE_CHECK_ONLY%"=="1" (
    echo   [CATISMIR] git core.longpaths true deyil.
    set /a MISSING_COUNT+=1
    goto :step3_python
)
git config --global core.longpaths true
echo   [DUZELDILDI] git config --global core.longpaths true edildi.
goto :step3_python

:git_lp_ok
echo   [OK] git core.longpaths = true.

:: ----------------------------------------------------------------------------
:: [3/8] Python [teleb: min 3.10+, Windows Store stub-dan qorunmaqla] ve pip
:: ----------------------------------------------------------------------------
:step3_python
echo.
echo [3/8] Python [min 3.10+] ve pip yoxlanilir...
call :detect_real_python
if "%REAL_PYTHON_OK%"=="1" goto :python_present

echo   [CATISMIR] Uygun Python [min 3.10+] tapilmadi.
set /a MISSING_COUNT+=1
if "%MODE_CHECK_ONLY%"=="1" goto :step4_pytest

call :install_python
call :detect_real_python
if "%REAL_PYTHON_OK%"=="0" (
    echo   [XETA] Python 3.10+ qurasdirila bilmedi!
    set /a FAIL_COUNT+=1
    goto :step5_vscode
)

:python_present
for /f "delims=" %%P in ('"%PYTHON_EXE%" --version 2^>^&1') do echo   [OK] %%P [teleb: min 3.10+] - %PYTHON_EXE%
"%PYTHON_EXE%" -m pip --version >nul 2>&1
if not errorlevel 1 goto :pip_present
if "%MODE_CHECK_ONLY%"=="1" (
    echo   [CATISMIR] pip modulu tapilmadi.
    set /a MISSING_COUNT+=1
    goto :step4_pytest
)
echo   [QURASDIRILIR] pip ensurepip ile aktivlesdirilir...
"%PYTHON_EXE%" -m ensurepip --upgrade

:pip_present
for /f "delims=" %%M in ('"%PYTHON_EXE%" -m pip --version 2^>nul') do echo   [OK] %%M

:: ----------------------------------------------------------------------------
:: [4/8] Pytest [teleb: min 7.0+] ve Python Scripts PATH inteqrasiyasi
:: ----------------------------------------------------------------------------
:step4_pytest
echo.
echo [4/8] Python simulyasiya paketi [pytest min 7.0+] yoxlanilir...
if "%REAL_PYTHON_OK%"=="0" (
    echo   [KECILDI] Python olmadigi ucun pytest yoxlanilmadi.
    goto :step5_vscode
)

"%PYTHON_EXE%" -c "import pytest; major=int(pytest.__version__.split('.')[0]); assert major >= 7" >nul 2>&1
if not errorlevel 1 goto :pytest_present

echo   [CATISMIR] pytest [min 7.0+] qurulmayib ve ya kohnedir.
set /a MISSING_COUNT+=1
if "%MODE_CHECK_ONLY%"=="1" goto :step5_vscode

echo   [QURASDIRILIR] pytest pip vasitesile yuklenir...
"%PYTHON_EXE%" -m pip install --upgrade pytest
"%PYTHON_EXE%" -c "import pytest; major=int(pytest.__version__.split('.')[0]); assert major >= 7" >nul 2>&1
if errorlevel 1 (
    echo   [XETA] pytest qurasdirila bilmedi!
    set /a FAIL_COUNT+=1
    goto :step5_vscode
)

:pytest_present
for /f "delims=" %%T in ('"%PYTHON_EXE%" -m pytest --version 2^>^&1') do echo   [OK] %%T [teleb: min 7.0+]
set "PY_USER_SCRIPTS="
for /f "delims=" %%S in ('"%PYTHON_EXE%" -c "import site, os; p=os.path.join(site.getuserbase(),'Scripts'); print(p if os.path.isdir(p) else '')" 2^>nul') do set "PY_USER_SCRIPTS=%%S"
if not "%PY_USER_SCRIPTS%"=="" (
    if "%MODE_CHECK_ONLY%"=="0" call :ensure_user_path "%PY_USER_SCRIPTS%"
    call :add_extra_path "%PY_USER_SCRIPTS%"
)

:: ----------------------------------------------------------------------------
:: [5/8] VS Code ve Extension-lar [PlatformIO IDE, C/C++, Python]
:: ----------------------------------------------------------------------------
:step5_vscode
echo.
echo [5/8] VS Code ve lazimi Extension-lar yoxlanilir...
call :detect_vscode
if "%VSCODE_OK%"=="1" goto :vscode_present

echo   [CATISMIR] VS Code [code CLI] tapilmadi.
set /a MISSING_COUNT+=1
if "%MODE_CHECK_ONLY%"=="1" goto :step6_pio

call :install_vscode
call :detect_vscode
if "%VSCODE_OK%"=="0" (
    echo   [XEBERDARLIQ] VS Code CLI tapilmadi; CMD uzerinden pio yigimi yene tam isleyecek.
    goto :step6_pio
)

:vscode_present
set "VSC_VER="
for /f "delims=" %%C in ('call "%CODE_CMD%" --version 2^>nul') do (
    if not defined VSC_VER set "VSC_VER=%%C"
)
echo   [OK] VS Code versiya: %VSC_VER%

set "EXT_LIST_FILE=%TEMP%\elrs_vscode_exts_%RANDOM%.txt"
call "%CODE_CMD%" --list-extensions > "%EXT_LIST_FILE%" 2>nul

call :ensure_vscode_ext "platformio.platformio-ide" "%EXT_LIST_FILE%"
call :ensure_vscode_ext "ms-vscode.cpptools" "%EXT_LIST_FILE%"
call :ensure_vscode_ext "ms-python.python" "%EXT_LIST_FILE%"

if exist "%EXT_LIST_FILE%" del /q "%EXT_LIST_FILE%" >nul 2>&1

:: ----------------------------------------------------------------------------
:: [6/8] PlatformIO Core CLI [pio min 6.1.0+] ve qlobal CMD PATH teyini
:: ----------------------------------------------------------------------------
:step6_pio
echo.
echo [6/8] PlatformIO Core CLI [pio min 6.1.0+] ve qlobal CMD PATH yoxlanilir...
set "PIO_PENV_SCRIPTS=%USERPROFILE%\.platformio\penv\Scripts"
set "PIO_OK=0"

where pio >nul 2>&1
if not errorlevel 1 (
    pio --version >nul 2>&1
    if not errorlevel 1 set "PIO_OK=1"
)

if "%PIO_OK%"=="0" (
    if exist "%PIO_PENV_SCRIPTS%\pio.exe" (
        "%PIO_PENV_SCRIPTS%\pio.exe" --version >nul 2>&1
        if not errorlevel 1 (
            echo   [TAPILDI] pio lokal .platformio\penv daxilindedir, PATH-a qosulur...
            if "%MODE_CHECK_ONLY%"=="0" call :ensure_user_path "%PIO_PENV_SCRIPTS%"
            call :add_extra_path "%PIO_PENV_SCRIPTS%"
            set "PIO_OK=1"
        )
    )
)
if "%PIO_OK%"=="1" goto :check_pio_ver

echo   [CATISMIR] PlatformIO Core CLI [pio] tapilmadi.
set /a MISSING_COUNT+=1
if "%MODE_CHECK_ONLY%"=="1" goto :step7_build

if "%REAL_PYTHON_OK%"=="0" (
    echo   [XETA] PlatformIO qurasdirmaq ucun Python teleb olunur!
    set /a FAIL_COUNT+=1
    goto :step7_build
)

echo   [QURASDIRILIR] Resmi get-platformio.py endirilir ve qurasdirilir...
set "GET_PIO_PY=%TEMP%\get-platformio.py"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -UseBasicParsing -Uri 'https://raw.githubusercontent.com/platformio/platformio-core-installer/master/get-platformio.py' -OutFile '%GET_PIO_PY%'"
if not exist "%GET_PIO_PY%" (
    echo   [XETA] get-platformio.py endirile bilmedi! Internet baglantisini yoxlayin.
    set /a FAIL_COUNT+=1
    goto :step7_build
)
"%PYTHON_EXE%" "%GET_PIO_PY%"
del /q "%GET_PIO_PY%" >nul 2>&1

if exist "%PIO_PENV_SCRIPTS%\pio.exe" (
    call :ensure_user_path "%PIO_PENV_SCRIPTS%"
    call :add_extra_path "%PIO_PENV_SCRIPTS%"
    set "PIO_OK=1"
) else (
    echo   [XETA] PlatformIO Core qurasdirilmasi ugursuz oldu!
    set /a FAIL_COUNT+=1
    goto :step7_build
)

:check_pio_ver
powershell -NoProfile -ExecutionPolicy Bypass -Command "$raw=(pio --version 2>$null); if (-not $raw) { exit 1 }; $v=($raw -join '') -replace '[^0-9\.]',''; $p=$v.Split('.'); if ($p.Length -ge 2 -and ([int]$p[0] -gt 6 -or ([int]$p[0] -eq 6 -and [int]$p[1] -ge 1))) { exit 0 } else { exit 1 }"
if errorlevel 1 (
    echo   [KOHNE VERSIYA] PlatformIO 6.1-den kicikdir, yenilenir...
    set /a MISSING_COUNT+=1
    if "%MODE_CHECK_ONLY%"=="0" pio upgrade
)
for /f "delims=" %%I in ('pio --version 2^>nul') do echo   [OK] %%I [teleb: min 6.1.0+]
if exist "%PIO_PENV_SCRIPTS%\pio.exe" (
    if "%MODE_CHECK_ONLY%"=="0" call :ensure_user_path "%PIO_PENV_SCRIPTS%"
)

:: ----------------------------------------------------------------------------
:: [7/8] ESP32-S3 Toolchain ve Ikilik Imiclerin [.bin / littlefs.bin] Hazirligi
:: ----------------------------------------------------------------------------
:step7_build
echo.
echo [7/8] ESP32-S3 aletler zenciri ve layihe ikilik imicleri yoxlanilir...
set "TX_BIN=%REPO_ROOT%\src\.pio\build\Unified_ESP32S3_LR1121_TX_via_UART\firmware.bin"
set "TX_FS=%REPO_ROOT%\src\.pio\build\Unified_ESP32S3_LR1121_TX_via_UART\littlefs.bin"
set "RX_BIN=%REPO_ROOT%\src\.pio\build\Unified_ESP32S3_LR1121_RX_via_UART\firmware.bin"
set "SPI_BIN=%REPO_ROOT%\spi_test_sketch\.pio\build\esp32s3_lr1121_spi_test\firmware.bin"

if not exist "%REPO_ROOT%\src\platformio.ini" (
    echo   [KECILDI] Cari qovluq repo koku deyil [src\platformio.ini yoxdur].
    goto :step8_verify
)

if "%MODE_SKIP_BUILD%"=="1" (
    echo   [KECILDI] --skip-build rejimi secilib.
    goto :step8_verify
)

set "NEED_BUILD=0"
if "%MODE_REBUILD%"=="1" set "NEED_BUILD=1"
if not exist "%TX_BIN%" set "NEED_BUILD=1"
if not exist "%TX_FS%" set "NEED_BUILD=1"
if not exist "%RX_BIN%" set "NEED_BUILD=1"
if not exist "%SPI_BIN%" set "NEED_BUILD=1"

if "%NEED_BUILD%"=="0" (
    echo   [OK] Butun 4 ikilik imic [TX, RX, LittleFS, SPI Sketch] artiq movcuddur.
    goto :step8_verify
)

if "%MODE_CHECK_ONLY%"=="1" (
    echo   [MELUMAT] Ikilik .bin imicleri hele yigilmayib [yeni klonlanmis repoda normaldir].
    goto :step8_verify
)

if "%PIO_OK%"=="0" (
    echo   [XETA] pio tapilmadigi ucun ESP32-S3 imicleri yigila bilmedi!
    set /a FAIL_COUNT+=1
    goto :step8_verify
)

echo   [YIGILIR] Bu cihazda ESP32-S3 paketleri [espressif32@6.12.0] ve .bin imicleri yigilir...
if not exist "%REPO_ROOT%\spi_test_sketch\platformio.ini" goto :build_rx
if "%MODE_REBUILD%"=="1" goto :do_build_spi
if exist "%SPI_BIN%" goto :build_rx
:do_build_spi
echo     - [7.1] spi_test_sketch yigilir...
pio run -d spi_test_sketch
if errorlevel 1 set /a FAIL_COUNT+=1

:build_rx
if "%MODE_REBUILD%"=="1" goto :do_build_rx
if exist "%RX_BIN%" goto :build_tx_fs
:do_build_rx
echo     - [7.2] Unified_ESP32S3_LR1121_RX_via_UART [avtomatik 0: Leave bare] yigilir...
echo 0| pio run -d src -e Unified_ESP32S3_LR1121_RX_via_UART
if errorlevel 1 set /a FAIL_COUNT+=1

:build_tx_fs
if not exist "%REPO_ROOT%\src\data" mkdir "%REPO_ROOT%\src\data"
copy /y "%REPO_ROOT%\configs\tx_hardware.json" "%REPO_ROOT%\src\data\hardware.json" >nul
echo     - [7.3] TX LittleFS imici [littlefs.bin] yigilir...
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART -t buildfs
if errorlevel 1 set /a FAIL_COUNT+=1

echo     - [7.4] Unified_ESP32S3_LR1121_TX_via_UART proshivkasi yigilir...
pio run -d src -e Unified_ESP32S3_LR1121_TX_via_UART
if errorlevel 1 set /a FAIL_COUNT+=1

:: ----------------------------------------------------------------------------
:: [8/8] Avtomatlasdirilmis 24 Pytest Simulyasiya ve Ikilik Dogrulama Paketi
:: ----------------------------------------------------------------------------
:step8_verify
echo.
echo [8/8] Simulyasiya ve ikilik dogrulama testleri [24 pytest] yoxlanilir...
if not exist "%REPO_ROOT%\simulations" (
    echo   [KECILDI] simulations qovlugu yoxdur.
    goto :summary
)
if "%REAL_PYTHON_OK%"=="0" goto :summary
if not exist "%TX_BIN%" (
    echo   [MELUMAT] .bin imicleri hele yigilmadigi ucun pytest yoxlamasi kecildi.
    goto :summary
)

"%PYTHON_EXE%" -m pytest simulations/ -v
if errorlevel 1 (
    echo   [XETA] Bezi pytest testleri ugursuz oldu!
    set /a FAIL_COUNT+=1
) else (
    echo   [OK] Butun 24 simulyasiya ve ikilik dogrulama testi UGURLA KECDI!
)

:summary
echo.
echo ============================================================================
if "%MODE_CHECK_ONLY%"=="1" (
    echo   AUDIT YEKUNU: Catismayan / yenilenmeli komponent sayi = %MISSING_COUNT%
    echo   Avtomatik qurasdirmaq ucun bayraqsiz ishe salin: setup_windows_env.bat
) else (
    if "%FAIL_COUNT%"=="0" (
        echo   [TAM HAZIRDIR] Bu cihazda CMD uzerinden tam idareetme temin olundu!
        echo   Aktiv CMD komandalari: git, python, pytest, pio, code
    ) else (
        echo   [DIQQET] Qurasdirma bitdi, lakin %FAIL_COUNT% merhelede xeta qeyde alindi.
    )
)
echo ============================================================================

popd
endlocal & if not "%EXTRA_PATHS%"=="" set "PATH=%EXTRA_PATHS%%PATH%"
exit /b %FAIL_COUNT%

:: ============================================================================
:: KOMAKCI ALT-PROQRAMLAR [Subroutines]
:: ============================================================================

:add_extra_path
if "%~1"=="" exit /b 0
echo ";%PATH%;" | findstr /i /c:";%~1;" >nul
if not errorlevel 1 exit /b 0
set "PATH=%~1;%PATH%"
set "EXTRA_PATHS=%~1;%EXTRA_PATHS%"
exit /b 0

:ensure_user_path
if "%~1"=="" exit /b 0
powershell -NoProfile -ExecutionPolicy Bypass -Command "$dir='%~1'; $u=[Environment]::GetEnvironmentVariable('Path','User'); if (-not $u) { $u='' }; $parts=$u -split ';' | Where-Object { $_ -ne '' }; if (-not ($parts | Where-Object { $_.TrimEnd('\') -ieq $dir.TrimEnd('\') })) { $new=($parts + $dir) -join ';'; [Environment]::SetEnvironmentVariable('Path',$new,'User'); Write-Host '   [PATH] User PATH-a elave edildi:' $dir }"
exit /b 0

:install_git
if "%HAS_WINGET%"=="1" (
    echo   [QURASDIRILIR] Git winget vasitesile yuklenir...
    winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements
) else (
    echo   [QURASDIRILIR] Git resmi GitHub sehifesinden endirilir...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$rel=Invoke-RestMethod 'https://api.github.com/repos/git-for-windows/git/releases/latest'; $asset=$rel.assets | Where-Object { $_.name -match 'Git-.*-64-bit\.exe$' } | Select-Object -First 1; $out=Join-Path $env:TEMP $asset.name; Invoke-WebRequest -UseBasicParsing -Uri $asset.browser_download_url -OutFile $out; Start-Process $out -ArgumentList '/VERYSILENT /NORESTART' -Wait"
)
if exist "%ProgramFiles%\Git\cmd\git.exe" call :add_extra_path "%ProgramFiles%\Git\cmd"
if exist "%LOCALAPPDATA%\Programs\Git\cmd\git.exe" call :add_extra_path "%LOCALAPPDATA%\Programs\Git\cmd"
exit /b 0

:install_python
if "%HAS_WINGET%"=="1" (
    echo   [QURASDIRILIR] Python 3.12 winget vasitesile yuklenir...
    winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements
) else (
    echo   [QURASDIRILIR] Python 3.12.8 birbasa python.org serverinden endirilir...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$out=Join-Path $env:TEMP 'python-3.12.8-amd64.exe'; Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe' -OutFile $out; Start-Process $out -ArgumentList '/quiet InstallAllUsers=0 PrependPath=1 Include_pip=1 Include_test=0' -Wait"
)
exit /b 0

:install_vscode
if "%HAS_WINGET%"=="1" (
    echo   [QURASDIRILIR] Microsoft Visual Studio Code winget vasitesile yuklenir...
    winget install --id Microsoft.VisualStudioCode -e --source winget --accept-package-agreements --accept-source-agreements
) else (
    echo   [QURASDIRILIR] VS Code birbasa code.visualstudio.com serverinden endirilir...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$out=Join-Path $env:TEMP 'VSCodeUserSetup-x64.exe'; Invoke-WebRequest -UseBasicParsing -Uri 'https://update.code.visualstudio.com/latest/win32-x64-user/stable' -OutFile $out; Start-Process $out -ArgumentList '/VERYSILENT /NORESTART /MERGETASKS=!runcode,addcontextmenufiles,addcontextmenufolders,addtopath' -Wait"
)
exit /b 0

:detect_real_python
set "REAL_PYTHON_OK=0"
set "PYTHON_EXE="
for /f "delims=" %%E in ('python -c "import sys; assert sys.version_info >= (3,10); print(sys.executable)" 2^>nul') do (
    set "PYTHON_EXE=%%E"
    set "REAL_PYTHON_OK=1"
    exit /b 0
)
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*" "C:\Python3*" "%ProgramFiles%\Python3*") do (
    if exist "%%~fD\python.exe" (
        for /f "delims=" %%E in ('"%%~fD\python.exe" -c "import sys; assert sys.version_info >= (3,10); print(sys.executable)" 2^>nul') do (
            set "PYTHON_EXE=%%E"
            set "REAL_PYTHON_OK=1"
            call :add_extra_path "%%~fD"
            call :add_extra_path "%%~fD\Scripts"
            exit /b 0
        )
    )
)
exit /b 0

:detect_vscode
set "VSCODE_OK=0"
set "CODE_CMD="
for /f "delims=" %%W in ('where code.cmd 2^>nul') do (
    set "CODE_CMD=%%W"
    set "VSCODE_OK=1"
    exit /b 0
)
if exist "%LOCALAPPDATA%\Programs\Microsoft VS Code\bin\code.cmd" (
    call :add_extra_path "%LOCALAPPDATA%\Programs\Microsoft VS Code\bin"
    set "CODE_CMD=%LOCALAPPDATA%\Programs\Microsoft VS Code\bin\code.cmd"
    set "VSCODE_OK=1"
    exit /b 0
)
if exist "%ProgramFiles%\Microsoft VS Code\bin\code.cmd" (
    call :add_extra_path "%ProgramFiles%\Microsoft VS Code\bin"
    set "CODE_CMD=%ProgramFiles%\Microsoft VS Code\bin\code.cmd"
    set "VSCODE_OK=1"
    exit /b 0
)
exit /b 0

:ensure_vscode_ext
set "EXT_ID=%~1"
set "LIST_FILE=%~2"
findstr /i /c:"%EXT_ID%" "%LIST_FILE%" >nul 2>&1
if not errorlevel 1 (
    echo   [OK] VS Code Extension: %EXT_ID%
    exit /b 0
)
if exist "%USERPROFILE%\.vscode\extensions\%EXT_ID%-*" (
    echo   [OK] VS Code Extension: %EXT_ID%
    exit /b 0
)
echo   [CATISMIR] VS Code Extension: %EXT_ID%
set /a MISSING_COUNT+=1
if "%MODE_CHECK_ONLY%"=="1" exit /b 0
echo   [QURASDIRILIR] VS Code Extension yuklenir: %EXT_ID% ...
call "%CODE_CMD%" --install-extension "%EXT_ID%" --force >nul 2>&1
if errorlevel 1 (
    echo   [XEBERDARLIQ] Extension yuklene bilmedi: %EXT_ID%
) else (
    echo   [OK] Qurasdirildi: %EXT_ID%
)
exit /b 0