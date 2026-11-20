# academia-bi

Extrae la lista de cursos del sistema de la academia, guarda un historial mes a mes
y lo publica como modelo en estrella en Supabase (PostgreSQL), de donde leen Power BI y la app web.

## Instalación (una sola vez)

```bash
pip install -r requirements.txt
```

## Uso cada mes

1. Crea la carpeta del mes, por ejemplo `entrada/2026-11/`.
2. Pon ahí cualquiera de estos formatos (se pueden mezclar):
   - páginas de la lista de cursos guardadas desde el navegador (**Ctrl+S → Página web, solo HTML**);
   - un notebook con el HTML pegado en `html_inputs`;
   - papelitos ya procesados: un notebook con la variable `salida_texto` o un `.txt` con líneas como
     `8:30-10:00AM M-W-F   Barbara Cubas BST/201/29`. Los papelitos no traen cupo, fechas ni público,
     así que ese mes no tendrá ocupación. El mes se toma del nombre de la carpeta (`entrada/2026-07`)
     o de `--periodo 2026-07`.
3. Ejecuta:

```bash
python main.py entrada/2026-11
```

4. En Power BI: **Inicio → Actualizar**.
5. Abre la app web: `python -m streamlit run app.py` y pulsa **Actualizar** en la barra lateral.

Si vuelves a correr el mismo mes, se reemplaza esa foto (no se duplica).
Para volver a subir todo el historial sin cargar nada nuevo: `python main.py --solo-modelo`.

## Estructura

```
academia-bi/
├── entrada/<AAAA-MM>/          lo que bajas del sistema
├── datos/historico/            una foto por mes (cursos_AAAA-MM.csv), no se toca a mano
├── salidas/papelitos/          papelitos_AAAA-MM.txt
├── src/config.py               aulas, público, programas, franjas horarias
├── src/extraer.py              lee HTML / ipynb
├── src/transformar.py          limpia y arma las tablas
├── src/exportar.py             escribe el historial CSV y los papelitos
├── src/nube.py                 sube el modelo a Supabase y lo lee
├── src/asistente.py            Asistente IA (Claude API, texto a SQL de solo lectura)
└── main.py
```

## Base de datos en Supabase

`main.py` sube el modelo completo a Supabase (PostgreSQL) en cada ejecución, en una sola
transacción: si algo falla, la base se queda con la carga anterior.

1. Crea las tablas una sola vez con `sql/01_esquema.sql` (Supabase → SQL Editor → Run).
2. Copia `.env.ejemplo` como `.env` y completa los datos de *Connect → Session pooler*.
3. `python main.py --solo-modelo` sube lo que ya tienes. `--sin-nube` solo guarda el historial local.

Supabase queda igual al historial de la computadora desde donde se ejecuta: usa siempre la misma.

## App web con inicio de sesión (Streamlit)

```bash
python crear_admin.py          # crea el primer usuario (pide la contraseña sin mostrarla)
streamlit run app.py           # abre la app en el navegador (http://localhost:8501)
```

- Lee los datos directamente de Supabase (vista `vw_cursos`), con caché de 10 minutos;
  el botón **Actualizar** de la barra lateral vuelve a leerlos.
- **Inicio de sesión** con usuario y contraseña (PBKDF2-SHA256 con sal). Tras 5 intentos fallidos
  se bloquea 60 segundos. Cada intento queda en la tabla `accesos`.
- **Diseño del login:** las imágenes están en `assets/` (`logo_american.png`, `logo_liberty.png` y
  `banner_login.png`). Para cambiar la imagen de inicios de clase cada mes, reemplaza `banner_login.png`
  por otra con el mismo nombre. Conviene usar los logos originales en buena calidad.
- **¿Recordarme?** mantiene la sesión abierta `RECORDAR_DIAS` días en ese navegador con una cookie firmada;
  «Salir» la borra. Opcional: agrega `APP_SECRET=` con un texto largo al `.env` para firmarla.
- **Ingreso con rostro en ventana emergente:** la cámara se abre en vivo; mientras el rostro esté quieto
  se llena un anillo durante `ROSTRO_SEGUNDOS` segundos y, si la persona se mueve, el conteo empieza de
  nuevo. Luego se toma una sola foto y se compara en el servidor. El detector del navegador (MediaPipe)
  se carga desde internet; si no carga, la ventana usa detección de movimiento.
- **Diseño:** el estilo de la app (encabezado con logos, barra lateral azul marino, tarjetas blancas, KPI con
  ícono y mini-gráfico, menú del usuario) está en `src/tema.py`; los colores base, en `.streamlit/config.toml`.
  El título del encabezado se cambia en `src/config.py` (`APP_TITULO` y `APP_LEMA`).
- **Roles** (en `src/config.py`, `ROLES`): Administrador ve todo y gestiona usuarios; Dirección ve
  Resumen, Tendencias y el Asistente IA; Coordinación ve Ocupación, Aulas, Docentes y Calidad.
- **Reconocimiento facial opcional:** cada usuario, ya dentro con su contraseña, registra 2 o 3 fotos
  en *Mi cuenta*. Se guarda solo la huella (vector de 128 valores, OpenCV SFace) en la tabla `rostros`;
  la comparación se hace en la base con pgvector. Umbral en `ROSTRO_UMBRAL`.
  Los modelos (unos 40 MB) se descargan solos la primera vez en la carpeta `modelos/`.
- La cámara solo funciona en `localhost` o en HTTPS.
- Para publicarla en Streamlit Community Cloud, pon las variables `SUPABASE_*` del `.env`
  en los *Secrets* de la app (nivel raíz) y no subas el `.env` a GitHub.

## Asistente IA (Claude API)

Página **Asistente IA** (Administrador y Dirección): se escribe una pregunta en español
(«¿qué aulas tuvieron menos ocupación este mes?») y Claude responde con cifras, un gráfico y la
tabla de datos. Por dentro, Claude escribe una consulta `SELECT`, la app la ejecuta y Claude redacta
la respuesta con el resultado. La consulta SQL siempre se puede ver en «Ver datos y consulta SQL».

**Configuración (una sola vez):**

1. Crea una cuenta en la Console de Anthropic (https://console.anthropic.com), carga saldo y crea una
   API key. La suscripción Claude Pro **no** sirve para esto: la API se paga aparte, por uso.
2. Abre `sql/02_asistente.sql`, cambia `CAMBIA_ESTA_CONTRASENA` por una contraseña nueva y ejecútalo
   en Supabase → SQL Editor. Al final debe mostrar `true, false, false, false`.
3. Agrega al `.env` `ANTHROPIC_API_KEY` y `ASISTENTE_DB_PASSWORD` (ver `.env.ejemplo`).
4. `python -m pip install -r requirements.txt` y reinicia la app.

**Seguridad:**

- Las consultas se ejecutan con `asistente_lector`, un usuario de base de datos de **solo lectura**
  que solo ve la vista `asistente.cursos`; no puede ver `usuarios`, `rostros` ni `accesos` ni modificar nada.
  Además la app solo acepta una sentencia `SELECT` y corta las consultas que tardan más de 8 s.
- A Claude solo se le envían la pregunta y los resultados sobre cursos (incluye nombres de docentes).
- Cada pregunta queda registrada en la tabla `consultas_ia` (se ve en *Usuarios y accesos*).
- Gasto controlado: modelo `MODELO_IA` (Haiku, el más económico), máximo `IA_MAX_PASOS` consultas por
  pregunta y `IA_PREGUNTAS_POR_SESION` preguntas por sesión. Debajo de cada respuesta se muestran
  los tokens usados.

## Tablas del modelo

| Tabla | Clave | Contenido |
|---|---|---|
| `fact_cursos` | `curso_periodo_id` | Un curso en un periodo: alumnos, docente, aula, público, horario, fechas, avisos |
| `dim_periodo` | `periodo_id` | Año, mes, nombre del mes, primer día del mes, orden |
| `dim_docente` | `docente_id` | Nombre del docente |
| `dim_nivel` | `nivel_corto` | Nivel, programa (Basic Start, Basic, Pre Intermediate, Intermediate, Pre Advanced, Advanced, Metodología) y orden de progresión |
| `dim_aula` | `aula` | Piso y orden |
| `dim_publico` | `publico` | AD = Adultos, MX = Mixto, CH = Niños |
| `dim_horario` | `horario_id` | Frecuencia, hora inicio/fin, duración, franja (mañana/tarde/noche), turno agrupado |

Columna `aviso` en `fact_cursos`: marca cursos sin aula asignada o con el aula del nombre distinta a la asignada.

## Conectar en Power BI

1. Instala una vez el certificado de Supabase en Windows (Supabase → Project Settings → Database →
   SSL Configuration → Download certificate → doble clic → Instalar → Usuario actual →
   «Entidades de certificación raíz de confianza»). Sin él, Power BI rechaza la conexión cifrada.
2. **Obtener datos → Base de datos PostgreSQL**: servidor `<host del pooler>:5432`, base `postgres`,
   modo Importar; credenciales en la pestaña **Base de datos** (usuario `postgres.<referencia>`).
   Marca las 7 tablas del esquema `public` → **Cargar**.
3. En **Vista de modelo**, verifica estas relaciones (de muchos a uno, filtro en una dirección);
   Power BI suele detectarlas solo porque las columnas se llaman igual:

| De `fact_cursos` | A |
|---|---|
| `periodo_id` | `dim_periodo[periodo_id]` |
| `docente_id` | `dim_docente[docente_id]` |
| `nivel_corto` | `dim_nivel[nivel_corto]` |
| `aula` | `dim_aula[aula]` |
| `publico` | `dim_publico[publico]` |
| `horario_id` | `dim_horario[horario_id]` |

4. **Ordenar por columna** (Vista de tabla → seleccionar columna → *Ordenar por columna*), para que no salga en orden alfabético:
   - `dim_nivel[nivel_corto]` y `dim_nivel[programa]` → por `orden` / `orden_programa`
   - `dim_periodo[mes_nombre]` y `dim_periodo[periodo]` → por `orden`
   - `dim_horario[frecuencia_nombre]` → por `orden_frecuencia`; `dim_horario[horario_id]` → por `orden`
   - `dim_aula[aula]` → por `orden`
5. Para gráficos de evolución en el tiempo, usa `dim_periodo[fecha_mes]` (primer día del mes) como eje.

## Medidas DAX sugeridas

Crea una tabla vacía `Medidas` y agrega:

```DAX
Alumnos = SUM ( fact_cursos[alumnos] )

Cursos = COUNTROWS ( fact_cursos )

Promedio alumnos por curso = DIVIDE ( [Alumnos], [Cursos] )

Cursos sin docente = CALCULATE ( [Cursos], fact_cursos[sin_docente] = TRUE () )

Docentes activos = DISTINCTCOUNT ( fact_cursos[docente_id] )

Alumnos mes anterior =
VAR ordenActual = MAX ( dim_periodo[orden] )
RETURN
    CALCULATE ( [Alumnos], REMOVEFILTERS ( dim_periodo ), dim_periodo[orden] = ordenActual - 1 )

Variación vs mes anterior = DIVIDE ( [Alumnos] - [Alumnos mes anterior], [Alumnos mes anterior] )

Aulas usadas = DISTINCTCOUNT ( fact_cursos[aula] )
```

Cuando confirmes qué es el número entre paréntesis (`valor_parentesis`, ej. el 23 en "11 (23)"):
si es la capacidad, agrega

```DAX
Ocupación % = DIVIDE ( [Alumnos], SUM ( fact_cursos[valor_parentesis] ) )
```

## Ideas de páginas

- **Resumen del mes:** tarjetas de Alumnos, Cursos, Docentes activos, Variación vs mes anterior; barras por programa y por público.
- **Horarios:** matriz frecuencia × turno con alumnos; barras por franja.
- **Aulas:** matriz aula × `dim_horario[turno_agrupado]` (mapa de calor con formato condicional) para ver aulas libres.
- **Docentes:** tabla con cursos y alumnos por docente; segmentador por periodo.
- **Evolución:** línea de alumnos por `dim_periodo[periodo]`, con leyenda por programa.

## Ajustes frecuentes (en `src/config.py`)

- Aula nueva → agrégala a `AULAS`.
- Nuevo público o programa → `PUBLICO` / `PROGRAMAS`.
- Cambiar dónde empieza la tarde o la noche → `FRANJAS`.

## Cargador de escritorio (EduData 360)

Ventana de Windows en C# (carpeta `escritorio/`) que carga, borra y restaura meses sin usar la terminal.
Usa `etl.py`, que hace lo mismo que `main.py` pero responde en JSON. Guía completa: `LEEME_CARGADOR.md`.
Para crear el ejecutable: doble clic en `crear_exe.bat`.
