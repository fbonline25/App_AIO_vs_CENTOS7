@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path app.py,jx1_vm_tool.py,requirements.txt,run_app.bat,README.md,PC_MIGRATION_SETUP_GUIDE.md,.streamlit -DestinationPath ..\jx1_vm_streamlit.zip -Force"
echo Package written to ..\jx1_vm_streamlit.zip
pause

