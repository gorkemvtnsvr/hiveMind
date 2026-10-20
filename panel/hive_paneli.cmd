@echo off
rem Hive Mind panelini konsolsuz açar. Windows açılışına eklenmez; çift tıklayarak başlatılır.
where pythonw >/dev/null 2>nul
if %errorlevel%==0 (
  start "" pythonw "%~dp0panel.py"
) else (
  start "" python "%~dp0panel.py"
)
