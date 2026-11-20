@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

echo ==========================================================
echo   EduData 360 - Crear el Cargador de escritorio (.exe)
echo ==========================================================
echo.

where dotnet >nul 2>nul
if errorlevel 1 (
  echo [ERROR] No se encontro el SDK de .NET.
  echo         Instala Visual Studio 2022 con la carga "Desarrollo de escritorio de .NET".
  pause
  exit /b 1
)
where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] No se encontro Python en el PATH.
  pause
  exit /b 1
)

set "SALIDA=dist\EduData360_Cargador"

echo [1/4] Instalando lo necesario para el motor de datos...
python -m pip install -q -r requirements-etl.txt
if errorlevel 1 goto :error

echo [2/4] Empaquetando el motor de datos de Python (etl.exe)...
python -m PyInstaller --noconfirm --clean --onedir --console --name etl ^
  --distpath build_exe\etl_dist --workpath build_exe\trabajo --specpath build_exe ^
  --collect-all psycopg --collect-all psycopg_binary ^
  --exclude-module streamlit --exclude-module cv2 --exclude-module anthropic ^
  --exclude-module faster_whisper --exclude-module edge_tts --exclude-module matplotlib ^
  --exclude-module tkinter --exclude-module pkg_resources --exclude-module setuptools ^
  --exclude-module scipy --exclude-module pyarrow --exclude-module PIL --exclude-module IPython ^
  --exclude-module lxml --exclude-module python_calamine --exclude-module openpyxl ^
  --exclude-module sqlalchemy --exclude-module numba --exclude-module torch ^
  "%~dp0etl.py"
if errorlevel 1 goto :error

echo [3/4] Compilando la ventana en C# (EduData360.Cargador.exe)...
dotnet publish escritorio\EduData360.Cargador\EduData360.Cargador.csproj -c Release -r win-x64 ^
  --self-contained true -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true ^
  -o "%SALIDA%"
if errorlevel 1 goto :error

echo [4/4] Armando la carpeta final...
if exist "%SALIDA%\etl" rmdir /s /q "%SALIDA%\etl"
xcopy /e /i /q /y "build_exe\etl_dist\etl" "%SALIDA%\etl" >nul
if errorlevel 1 goto :error

if not exist "%SALIDA%\datos\historico" mkdir "%SALIDA%\datos\historico"
if not exist "%SALIDA%\datos\papelera" mkdir "%SALIDA%\datos\papelera"
if not exist "%SALIDA%\salidas\papelitos" mkdir "%SALIDA%\salidas\papelitos"
if not exist "%SALIDA%\entrada" mkdir "%SALIDA%\entrada"

rem El historial se copia solo la primera vez, para no pisar lo que ya se cargo con el Cargador.
if not exist "%SALIDA%\datos\historico\cursos_*.csv" (
  if exist "datos\historico\cursos_*.csv" xcopy /q /y "datos\historico\cursos_*.csv" "%SALIDA%\datos\historico\" >nul
)

rem Credenciales: se copia tu .env solo si la carpeta final todavia no tiene uno.
if exist "%SALIDA%\.env" goto :sin_env
if exist ".env" (
  copy /y ".env" "%SALIDA%\.env" >nul
) else (
  copy /y ".env.ejemplo" "%SALIDA%\.env.ejemplo" >nul
  echo [AVISO] No hay .env: copia .env.ejemplo como .env dentro de %SALIDA% y completalo.
)
:sin_env
copy /y "LEEME_CARGADOR.md" "%SALIDA%\LEEME.md" >nul

echo.
echo ==========================================================
echo   Listo. El Cargador esta en: %SALIDA%
echo   Abre EduData360.Cargador.exe con doble clic.
echo   OJO: esa carpeta tiene tu .env (contrasena de Supabase).
echo        No la subas a GitHub ni la compartas.
echo ==========================================================
start "" "%SALIDA%"
pause
exit /b 0

:error
echo.
echo [ERROR] Algo fallo en el paso anterior. Copia el mensaje de arriba y envialo para revisarlo.
pause
exit /b 1
