@echo off
cd /d "%~dp0"
python -m venv env || goto fail
env\Scripts\python -m pip install pyinstaller winocr wordfreq PyQt6 mss numpy pillow opencv-python-headless ctranslate2 sentencepiece || goto fail
curl -L -o NotoSans.ttf "https://github.com/google/fonts/raw/main/ofl/notosans/NotoSans%%5Bwdth%%2Cwght%%5D.ttf" || goto fail
env\Scripts\python -c "import offline; offline.MODEL='model'; offline.download(show=True)" || goto fail
env\Scripts\pyinstaller -y --noconsole --name TranslatorDiscord --icon icon.ico --add-data "icon.png;." --add-data "NotoSans.ttf;." --collect-all wordfreq --collect-all winrt --collect-all winocr --collect-all language_data --collect-all ctranslate2 --collect-all sentencepiece translator.py || goto fail
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" winget install -e --id JRSoftware.InnoSetup
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
"%ISCC%" setup.iss || goto fail
echo DONE: Output\TranslatorDiscordSetup.exe
pause
exit /b
:fail
echo ERROR. Take a photo of this window.
pause
