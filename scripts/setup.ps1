@echo off
cd /d "%~dp0\.."
echo === OrigCheck Setup ===

echo [1/4] Python dependencies...
pip install -r requirements.txt

echo [2/4] Playwright browser...
playwright install chromium

echo [3/4] Frontend dependencies...
cd web
call npm install
call npm run build
cd ..

echo [4/4] Initialize database...
python -c "from database.database import init_db; init_db(); print('Database ready')"

echo.
echo Setup complete! Run: scripts\start.ps1
echo   UI:  http://127.0.0.1:5173  (dev) or http://127.0.0.1:8000 (production build)
echo   API: http://127.0.0.1:8000/docs
