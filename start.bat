@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo =======================================================
echo  株探ニュース自動集計アプリ - 起動セットアップ
echo =======================================================
echo.
echo Pythonの依存関係を確認・インストール中...
python -m pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo ライブラリのインストールに失敗しました。
    echo インターネット接続やPythonのパスを確認してください。
    pause
    exit /b %errorlevel%
)

echo.
echo FastAPIサーバーをバックグラウンドで起動中...
start /min python main.py

echo.
echo サーバーの起動をお待ちください (3秒)...
timeout /t 3 >nul

echo.
echo =======================================================
echo  【スマートフォンからのアクセス方法】
echo  1. スマートフォンを同じWi-Fiネットワークに接続してください。
echo  2. ダッシュボード画面右上の「📱 スマホ連携」ボタンをクリックし、
echo     表示されるQRコードをスマートフォンでスキャンしてください。
echo =======================================================
echo.
echo Webダッシュボードを起動しています...
start http://localhost:8000
exit
