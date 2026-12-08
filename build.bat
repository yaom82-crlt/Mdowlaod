@echo off
REM ============================================================
REM build.bat - Genere MDV05.exe avec FFmpeg embarque
REM ============================================================
setlocal

echo.
echo ============================================
echo  MDV05 // DL-ENGINE - Build Windows
echo ============================================
echo.

REM --- Verification des pre-requis ---
echo [1/5] Verification de Python...
python --version
if errorlevel 1 (
    echo ERREUR : Python n'est pas accessible depuis ce terminal.
    echo Verifie que Python est installe et dans le PATH.
    pause
    exit /b 1
)

echo.
echo [2/5] Verification de FFmpeg...
if not exist "bin\ffmpeg\ffmpeg.exe" (
    echo ERREUR : bin\ffmpeg\ffmpeg.exe introuvable.
    echo Telecharge ffmpeg-release-essentials.zip depuis https://www.gyan.dev/ffmpeg/builds/
    echo et copie ffmpeg.exe + ffprobe.exe dans bin\ffmpeg\
    pause
    exit /b 1
)
if not exist "bin\ffmpeg\ffprobe.exe" (
    echo ERREUR : bin\ffmpeg\ffprobe.exe introuvable.
    pause
    exit /b 1
)
echo OK - FFmpeg present.

echo.
echo [3/5] Verification de l'icone...
if not exist "static\logo.ico" (
    echo AVERTISSEMENT : static\logo.ico introuvable.
    echo L'exe sera genere sans icone personnalisee.
)

echo.
echo [4/5] Nettoyage des anciens builds...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo.
echo [5/5] Compilation avec PyInstaller...
python -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name "MDV05" ^
  --icon "static\logo.ico" ^
  --add-data "index.html;." ^
  --add-data "static;static" ^
  --add-binary "bin\ffmpeg\ffmpeg.exe;bin\ffmpeg" ^
  --add-binary "bin\ffmpeg\ffprobe.exe;bin\ffmpeg" ^
  --hidden-import "webview.platforms.edgechromium" ^
  --hidden-import "webview.platforms.mshtml" ^
  --hidden-import "webview.platforms.winforms" ^
  --hidden-import "clr" ^
  --collect-all "webview" ^
  main.py

if errorlevel 1 (
    echo.
    echo ERREUR : la compilation a echoue. Lis les messages ci-dessus.
    pause
    exit /b 1
)

echo.
echo ============================================
echo  Build termine
echo ============================================
dir /b dist\MDV05.exe
echo.
echo Emplacement : %CD%\dist\MDV05.exe
echo.
pause
endlocal