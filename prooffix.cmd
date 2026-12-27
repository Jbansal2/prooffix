@echo off
setlocal
set "PROOFFIX_ROOT=%~dp0"
set "PYTHONPATH=%PROOFFIX_ROOT%src;%PYTHONPATH%"
if not defined PROOFFIX_MODEL set "PROOFFIX_MODEL=gpt-6-luna"
"%PROOFFIX_ROOT%.venv\Scripts\python.exe" -m prooffix.cli %*
exit /b %ERRORLEVEL%
