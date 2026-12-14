@echo off
rem ===========================================================================
rem  Build the CCKP Extreme Precipitation Data Extractor as a Windows program.
rem
rem    build_exe.bat            folder build  -> dist\CCKP_Extractor\CCKP_Extractor.exe
rem                             (starts fast; give users the whole folder)
rem    build_exe.bat onefile    single file   -> dist\CCKP_Extractor_onefile\CCKP_Extractor.exe
rem                             (one exe; starts slower because it unpacks itself)
rem
rem  The manual (docs) and the examples are copied next to the exe.
rem  The 1 GB "extremesdata" dataset is NOT bundled: copy it next to the exe,
rem  or use  File > Choose data folder...  in the program.
rem
rem  Python: set PYTHON to a python.exe that has the packages, e.g.
rem    set PYTHON=C:\Python313\python.exe
rem    build_exe.bat
rem  Otherwise the "py" launcher is used, then "python" on the PATH.
rem ===========================================================================
setlocal EnableExtensions
cd /d "%~dp0"

set "APP=CCKP_Extractor"
set "MODE=onedir"
if /i "%~1"=="onefile" set "MODE=onefile"
if /i "%~1"=="/?" goto :usage
if /i "%~1"=="help" goto :usage

rem ---- find Python ----------------------------------------------------------
if defined PYTHON goto :check_python
where py >nul 2>nul && (set "PYTHON=py -3") && goto :check_python
set "PYTHON=python"

:check_python
echo Using Python: %PYTHON%
%PYTHON% -c "import sys; print('  ' + sys.version.split()[0] + '  ' + sys.executable)" 2>nul
if errorlevel 1 (
    echo.
    echo ERROR: Python was not found. Install Python 3.10+ or set PYTHON to the full path of python.exe.
    goto :fail
)
%PYTHON% -c "import pandas, numpy, matplotlib, PyQt6.QtWidgets" 2>nul
if errorlevel 1 (
    echo.
    echo ERROR: this Python is missing packages the program needs. Install them with:
    echo     %PYTHON% -m pip install -r requirements.txt
    echo or set PYTHON to another python.exe that has pandas, numpy, matplotlib and PyQt6.
    goto :fail
)
%PYTHON% -m PyInstaller --version >nul 2>nul
if errorlevel 1 (
    echo.
    echo ERROR: PyInstaller is not installed for this Python. Install it with:
    echo     %PYTHON% -m pip install pyinstaller
    goto :fail
)

rem ---- make sure the bundled files exist ----------------------------------------
if not exist "assets\app_icon.ico" (
    echo Icon not found - generating it ...
    %PYTHON% tools\make_icon.py || goto :fail
)
for %%F in (cckp_gui.py national-subnational-relation.csv assets\app_icon.ico assets\app_icon.png tools\version_info.txt tools\pyinstaller_excludes.txt) do (
    if not exist "%%F" (
        echo ERROR: missing %%F
        goto :fail
    )
)

rem Packages the program never uses, which pandas would otherwise drag in (saves ~300 MB).
set "EXCLUDES="
for /f "usebackq delims=" %%L in ("tools\pyinstaller_excludes.txt") do (
    for %%M in (%%L) do call set "EXCLUDES=%%EXCLUDES%% --exclude-module %%M"
)

rem ---- build ----------------------------------------------------------------------
if "%MODE%"=="onefile" (
    set "PYI_MODE=--onefile"
    set "OUT=dist\%APP%_onefile"
    set "DISTPATH=dist\%APP%_onefile"
) else (
    set "PYI_MODE=--onedir"
    set "OUT=dist\%APP%"
    set "DISTPATH=dist"
)
echo.
echo Building %MODE% into %OUT% ... (this takes a few minutes)
if exist "%OUT%" rmdir /s /q "%OUT%"

%PYTHON% -m PyInstaller --noconfirm --clean --log-level WARN ^
    %PYI_MODE% --windowed --name "%APP%" ^
    --icon "%CD%\assets\app_icon.ico" ^
    --version-file "%CD%\tools\version_info.txt" ^
    --add-data "%CD%\assets;assets" ^
    --add-data "%CD%\national-subnational-relation.csv;." ^
    %EXCLUDES% ^
    --distpath "%DISTPATH%" --workpath build --specpath build ^
    cckp_gui.py
if errorlevel 1 (
    echo.
    echo ERROR: PyInstaller failed - see the messages above.
    goto :fail
)

rem ---- copy the manual, examples and read-me next to the exe -------------------
if exist "docs" (
    robocopy "docs" "%OUT%\docs" CCKP_Extractor_User_Manual.pdf CCKP_Extractor_User_Manual.html /njh /njs /nfl /ndl /np >nul
    robocopy "docs\images" "%OUT%\docs\images" *.png /njh /njs /nfl /ndl /np >nul
)
if exist "examples" robocopy "examples" "%OUT%\examples" *.* /njh /njs /nfl /ndl /np >nul
copy /y "tools\dist_readme.txt" "%OUT%\README.txt" >nul
if exist "LICENSE" copy /y "LICENSE" "%OUT%\LICENSE.txt" >nul

echo.
echo ===========================================================================
echo  Done:  %OUT%\%APP%.exe
echo.
echo  Next:  copy the "extremesdata" folder into %OUT%\
echo         (or choose it in the program: File ^> Choose data folder...)
echo         and give users the whole %OUT% folder.
echo ===========================================================================
endlocal
exit /b 0

:usage
echo Usage:  build_exe.bat [onefile]
echo   (no argument)  folder build   -^> dist\%APP%\%APP%.exe
echo   onefile        single exe     -^> dist\%APP%_onefile\%APP%.exe
endlocal
exit /b 0

:fail
echo.
echo Build stopped.
endlocal
exit /b 1
