@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

title Interview Protocol Doctor - 一键启动
cd /d "%~dp0"

echo ================================================================
echo   Interview Protocol Doctor · 访谈提纲诊断器 (Windows 一键启动)
echo ================================================================
echo.

:: 1. 检测可用的 Python 3.9+（兼容 python 与 py -3，排除 Windows Store 假占位程序）
set "PYTHON_CMD="
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
if %errorlevel%==0 (
    set "PYTHON_CMD=python"
) else (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
    if !errorlevel!==0 (
        set "PYTHON_CMD=py -3"
    )
)

if not defined PYTHON_CMD (
    echo [错误] 未检测到 Python 3.9 及以上版本！
    echo.
    echo 请先安装 Python 3.9+：https://www.python.org/downloads/
    echo 安装时请务必勾选界面底部的 "Add Python to PATH" 选项，安装完成后重新双击本脚本。
    echo.
    pause
    exit /b 1
)

for /f "delims=" %%v in ('%PYTHON_CMD% --version 2^>^&1') do set "PY_VER=%%v"
echo [1/4] 检测到环境：%PY_VER%

:: 2. 首次启动自动创建虚拟环境 .venv
set "VENV_PYTHON=.venv\Scripts\python.exe"
if not exist "%VENV_PYTHON%" (
    echo [2/4] 首次启动，正在创建独立虚拟环境 .venv ...
    %PYTHON_CMD% -m venv .venv
    if errorlevel 1 (
        echo [错误] 创建虚拟环境失败，请检查 Python 安装是否完整或当前目录是否有写入权限。
        pause
        exit /b 1
    )
) else (
    echo [2/4] 已检测到本地虚拟环境 .venv
)

:: 3. 检测并安装依赖（优先清华大学 PyPI 国内镜像，失败自动回退阿里云镜像）
"%VENV_PYTHON%" -c "import streamlit" >nul 2>&1
if errorlevel 1 (
    echo [3/4] 正在通过国内镜像安装项目依赖（首次安装约需 1-2 分钟，请稍候）...
    echo       镜像源：清华大学 PyPI 镜像
    "%VENV_PYTHON%" -m pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple --trusted-host pypi.tuna.tsinghua.edu.cn >nul 2>&1
    "%VENV_PYTHON%" -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple --trusted-host pypi.tuna.tsinghua.edu.cn
    if errorlevel 1 (
        echo.
        echo [提示] 清华镜像安装失败，正在自动切换阿里云 PyPI 镜像重试...
        "%VENV_PYTHON%" -m pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/ --trusted-host mirrors.aliyun.com
        if errorlevel 1 (
            echo.
            echo [错误] 依赖安装失败，请检查网络连接后重试。
            pause
            exit /b 1
        )
    )
    echo       依赖安装完成！
) else (
    echo [3/4] 依赖已就绪（streamlit 已安装），跳过下载
)

:: 确保存在温润学术纸感主题配置（避免新环境缺失 .streamlit/config.toml）
if not exist ".streamlit\config.toml" (
    if not exist ".streamlit" mkdir ".streamlit"
    (
        echo [theme]
        echo base = "light"
        echo primaryColor = "#1B5E5A"
        echo backgroundColor = "#FAF8F4"
        echo secondaryBackgroundColor = "#F3EFE7"
        echo textColor = "#232524"
        echo font = "sans serif"
        echo.
        echo [browser]
        echo gatherUsageStats = false
    ) > ".streamlit\config.toml"
)

:: 4. 自动选择空闲端口（默认 8501，若被占用则顺延）并启动服务
set "PORT=8501"
for %%p in (8501 8502 8503 8504 8505) do (
    netstat -ano | findstr /R /C:":%%p .*LISTENING" >nul 2>&1
    if errorlevel 1 (
        set "PORT=%%p"
        goto :port_ready
    )
)
:port_ready

echo [4/4] 正在启动访谈提纲诊断器网页服务...
echo.
echo   访问地址：http://localhost:%PORT%
echo   提示：浏览器将自动打开；保持本窗口开启即可使用，按 Ctrl+C 可停止服务。
echo ================================================================
echo.

:: 延迟约 3 秒自动打开默认浏览器，并使用 headless 模式跳过首次邮箱提示
start "" /b cmd /c "ping -n 4 127.0.0.1 >nul && start http://localhost:%PORT%"
"%VENV_PYTHON%" -m streamlit run app.py --server.port %PORT% --server.headless true --browser.gatherUsageStats false

if errorlevel 1 (
    echo.
    echo [错误] 服务启动异常退出，请查看上方报错信息。
    pause
    exit /b 1
)

endlocal
