@echo off
REM Inkwell first-run stack: adds its own Postgres so a fresh clone needs only Docker.
cd /d "%~dp0"

if not exist ".env" (
  echo [ERROR] .env not found. Run: copy .env.example .env  ^(then fill SECRET_KEY / admin^)
  pause
  exit /b 1
)

set "FP=5300"
for /f "tokens=2 delims==" %%P in ('findstr /b /c:"FRONTEND_PORT=" ".env"') do set "FP=%%P"

echo Starting the first-run stack ^(builds images on first run, may take a few minutes^)...
docker compose -f docker-compose.yml -f docker-compose.firstrun.yml up -d --build
if %errorlevel% neq 0 (
  echo.
  echo First-run stack failed to start - see the output above.
  pause
  exit /b 1
)
echo.
echo First-run stack is up.
echo   App:      http://localhost:%FP%
echo   Postgres: 127.0.0.1:5433 ^(user/password/db from .env POSTGRES_*^)
echo First start scans the content and builds the database: expect 1-3 minutes.
echo Check: curl http://localhost:%FP%/  ^(SPA^), /api/novels ^(401 until login^).
echo Stop with:  docker compose -f docker-compose.yml -f docker-compose.firstrun.yml down -v
echo              ^(the -v also deletes the container database^)
pause