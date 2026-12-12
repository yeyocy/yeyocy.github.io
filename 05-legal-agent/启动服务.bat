@echo off
chcp 65001 >nul
title 法律 Agent 服务 :8005
cd /d "%~dp0"
echo ==========================================
echo   律策 · 法律案件办理 Agent
echo   本窗口关闭 = 服务停止
echo ==========================================
echo.
echo 作品集入口:  http://127.0.0.1:8005/
echo Agent 对话:  http://127.0.0.1:8005/client
echo 调试控制台:  http://127.0.0.1:8005/console
echo.
start "" http://127.0.0.1:8005/client
"C:\Users\zhangsan\AppData\Local\Programs\Python\Python312\python.exe" -m uvicorn server:app --host 127.0.0.1 --port 8005
pause
