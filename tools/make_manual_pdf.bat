@echo off
rem Print docs\CCKP_Extractor_User_Manual.html to PDF with Microsoft Edge (headless).
rem Usage:  tools\make_manual_pdf.bat
setlocal
cd /d "%~dp0.."

set "EDGE=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if not exist "%EDGE%" set "EDGE=%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
if not exist "%EDGE%" (
    echo Microsoft Edge was not found. Open the HTML manual in a browser and print it to PDF instead.
    exit /b 1
)

set "HTML=%CD%\docs\CCKP_Extractor_User_Manual.html"
set "PDF=%CD%\docs\CCKP_Extractor_User_Manual.pdf"
set "URL=file:///%HTML:\=/%"
set "PROFILE=%TEMP%\cckp_manual_edge_profile"

rem --no-pdf-header-footer keeps the file path and date out of the page margins.
"%EDGE%" --headless=new --disable-gpu --no-first-run --no-default-browser-check ^
    --disable-sync --disable-extensions --user-data-dir="%PROFILE%" ^
    --no-pdf-header-footer --print-to-pdf-no-header --virtual-time-budget=5000 ^
    --print-to-pdf="%PDF%" "%URL%" 2>nul
if errorlevel 1 (
    echo PDF printing failed.
    exit /b 1
)
echo Written: docs\CCKP_Extractor_User_Manual.pdf
endlocal
