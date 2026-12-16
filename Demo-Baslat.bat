@echo off
title M2C Intelligence
set "ROOT=%~dp0"
if not defined API_PORT set "API_PORT=8010"
if not defined UI_PORT set "UI_PORT=5190"
rem OneDrive / ag klasorlerinde hardlink calismaz; Python paketlerini kopyalayarak kur
set "UV_LINK_MODE=copy"
cd /d "%ROOT%" 2>nul
if not exist "%ROOT%web\package.json" (
  echo web klasoru bulunamadi. Bu dosya proje ana klasorunde durmali.
  pause
  exit /b 1
)

where node >nul 2>nul
if errorlevel 1 (
  echo Node.js bulunamadi. https://nodejs.org adresinden LTS surumunu kurup tekrar dene.
  pause
  exit /b 1
)
where uv >nul 2>nul
if errorlevel 1 (
  echo uv bulunamadi. https://docs.astral.sh/uv/ adresinden kurup tekrar dene.
  pause
  exit /b 1
)

if not exist "%ROOT%web\node_modules" (
  echo Paketler kuruluyor, ilk seferde 1-2 dakika surer...
  pushd "%ROOT%web"
  call npm install
  if errorlevel 1 (
    popd
    echo npm install basarisiz oldu.
    pause
    exit /b 1
  )
  popd
)

echo Python paketleri hazirlaniyor...
call uv sync
if errorlevel 1 (
  echo uv sync basarisiz oldu.
  pause
  exit /b 1
)
if not exist "%ROOT%data\m2c.db" (
  echo Deneme verisi uretiliyor...
  call uv run python scripts\generate_data.py
  if errorlevel 1 (
    echo Veri uretilemedi.
    pause
    exit /b 1
  )
)

echo API baslatiliyor (127.0.0.1:%API_PORT%)...
start "M2C API %API_PORT%" /d "%ROOT%" cmd /k uv run uvicorn m2c.api:app --host 127.0.0.1 --port %API_PORT%

echo API'nin acilmasi bekleniyor...
set /a TRIES=0
:waitapi
curl -s -o nul --noproxy 127.0.0.1 http://127.0.0.1:%API_PORT%/api/summary && goto apiready
set /a TRIES+=1
if %TRIES% GEQ 60 goto apitimeout
timeout /t 1 /nobreak >nul
goto waitapi
:apitimeout
echo API 60 saniyede acilmadi; API penceresindeki hataya bak.
goto startui
:apiready
echo API hazir.
:startui

echo Ekran aciliyor. Tarayici kendiliginden acilacak.
echo Kapatmak icin hem bu pencereyi hem API penceresini kapat.
cd /d "%ROOT%web"
call npm run dev -- --open
pause