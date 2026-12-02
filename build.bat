@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/4] 패키지 설치...
python -m pip install -r requirements.txt pyinstaller || goto :err
echo [2/4] passcode 필요 버전 빌드...
python -m PyInstaller --noconfirm --onefile --windowed --uac-admin --name AutoSight main.py || goto :err
echo [3/4] passcode + PC 등록 버전 빌드...
python -m PyInstaller --noconfirm --onefile --windowed --uac-admin --name AutoSight_pclock main_pclock.py || goto :err
echo [4/4] passcode 없는 버전 빌드...
python -m PyInstaller --noconfirm --onefile --windowed --uac-admin --name AutoSight_nopass main_nopass.py || goto :err
echo.
echo 완료: dist\AutoSight.exe (passcode), dist\AutoSight_pclock.exe (passcode + PC 등록), dist\AutoSight_nopass.exe (passcode 없음)
pause
exit /b 0
:err
echo 빌드 실패
pause
exit /b 1
