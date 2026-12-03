@echo off
chcp 65001 >nul
REM 一键打包脚本：PyInstaller one-folder 模式
REM 产物：dist\ai-assistant-zd\
REM 注意：24MB 模型与样本题库会一并复制到产物目录，无需用户单独下载。

setlocal
cd /d "%~dp0"

echo [1/4] 检查 PyInstaller...
python -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo 未安装 PyInstaller，正在安装...
    python -m pip install pyinstaller
    if errorlevel 1 goto :fail
)

echo [2/4] 清理旧的构建产物...
if exist build rmdir /s /q build
if exist dist\ai-assistant-zd rmdir /s /q dist\ai-assistant-zd

echo [3/4] 执行打包...
pyinstaller ai-assistant-zd.spec --noconfirm
if errorlevel 1 goto :fail

echo [4/4] 复制模型与样本题库到产物目录...
if not exist models\bge-small-zh-v1.5\model_int8.onnx (
    echo [提示] 未找到本地语义模型，产物将不含模型。
    echo        如需语义检索，请先运行: python scripts\download_model.py
) else (
    xcopy /E /I /Y models\bge-small-zh-v1.5 dist\ai-assistant-zd\models\bge-small-zh-v1.5 >nul
)
if exist data (
    xcopy /E /I /Y data dist\ai-assistant-zd\data >nul
)

echo.
echo 打包完成: %cd%\dist\ai-assistant-zd\
echo 运行: dist\ai-assistant-zd\ai-assistant-zd.exe
endlocal
exit /b 0

:fail
echo 打包失败，请检查上方错误信息。
endlocal
exit /b 1
