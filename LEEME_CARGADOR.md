# EduData 360 · Cargador de escritorio

Aplicación de Windows para cargar los reportes mensuales de Q10 a Supabase sin usar la terminal.

- **Ventana:** C# con WPF (.NET 8), carpeta `escritorio/`.
- **Motor de datos:** el mismo ETL en Python de siempre, llamado a través de `etl.py`.
- La contraseña de Supabase solo la lee Python desde el archivo `.env`; C# nunca la toca.

```
Ventana en C#  →  etl.py / etl.exe (Python)  →  Supabase  ←  página web y Power BI
```

## Pantallas

| Pantalla | Qué hace |
|---|---|
| Cargar mes | Eliges la carpeta del mes, revisa el periodo y sube los datos con su progreso y resumen. |
| Gestionar meses | Lista los meses, permite volver a cargarlos, borrarlos (van a la papelera) y restaurarlos. |
| Bitácora | Registro de cada acción: quién, cuándo, qué mes y resultado. Se exporta a CSV. |
| Configuración | Prueba la conexión, abre el `.env` y las carpetas, y activa el modo sin internet. |

## Probar mientras se programa (Visual Studio)

1. Instala **Visual Studio 2022 Community** con la carga **"Desarrollo de escritorio de .NET"**.
2. Abre `escritorio\EduData360.Cargador.sln`.
3. Pulsa **F5**. La app encuentra sola `etl.py` en la carpeta `academia-bi` y lo ejecuta con tu Python.

Necesitas tener instalado lo de `requirements.txt` (o al menos `requirements-etl.txt`) y el archivo `.env`.

## Crear el ejecutable para entregar

Haz doble clic en **`crear_exe.bat`** (en la carpeta `academia-bi`). Hace cuatro cosas:

1. Instala PyInstaller y lo necesario del ETL.
2. Convierte el ETL en `etl\etl.exe`.
3. Compila la ventana de C# en un solo `EduData360.Cargador.exe` que ya incluye .NET.
4. Arma la carpeta final:

```
dist\EduData360_Cargador\
├── EduData360.Cargador.exe   ← doble clic
├── etl\etl.exe               ← motor de datos (no se abre a mano)
├── .env                      ← tus credenciales de Supabase
├── datos\historico\          ← el historial (se copia la primera vez)
├── datos\papelera\           ← meses borrados o reemplazados
├── datos\bitacora.csv        ← la bitácora local
└── salidas\papelitos\        ← distribución de aulas
```

En la PC donde se use no hace falta instalar Python ni .NET.

## Importante

- **Una sola fuente de verdad.** Supabase queda igual al historial de la carpeta desde donde se carga.
  Desde que empiecen a usar el Cargador, carguen siempre desde **esa** carpeta (no mezclen con `python main.py`
  en otra PC), o lo que suba una borrará lo de la otra.
- **No compartas la carpeta final:** contiene el `.env` con la contraseña.
- **Antivirus:** a veces marca como sospechosos los programas hechos con PyInstaller. Si pasa, añade la carpeta
  a las exclusiones de Windows Defender.
- **Supabase pausado:** si el proyecto pasa una semana sin uso, se pausa. Reactívalo en el panel de Supabase
  y prueba la conexión desde Configuración.

## El ETL en modo comando (para referencia)

`etl.py` responde siempre con una línea JSON. También se puede usar a mano:

```
python etl.py detectar entrada/2026-10
python etl.py cargar entrada/2026-10
python etl.py meses
python etl.py borrar 2026-10
python etl.py papelera
python etl.py restaurar <id>
python etl.py reconstruir
python etl.py bitacora
python etl.py probar-conexion
```

`main.py` sigue funcionando igual que antes.
