"""Asistente IA: preguntas en lenguaje natural sobre los cursos, respondidas con la Claude API.

Cómo funciona (texto a SQL):
1. El usuario escribe una pregunta ("¿qué aulas tuvieron menos ocupación en octubre?").
2. Claude escribe una consulta SELECT sobre la vista asistente.cursos (herramienta consultar_base).
3. La app valida la consulta y la ejecuta con el usuario de base de datos asistente_lector,
   que es de SOLO LECTURA y solo puede ver esa vista (ver sql/02_asistente.sql).
4. Claude recibe el resultado y responde en texto; la app muestra también la tabla y un gráfico.

A Claude solo se le envían la pregunta y los resultados de las consultas sobre cursos;
nunca contraseñas, rostros ni la tabla de usuarios. La API key va en el .env.
"""

import os
import re
from decimal import Decimal

import pandas as pd

from . import config as cfg
from .nube import _cargar_env, conectar


class ErrorAsistente(Exception):
    """Problema que se le muestra tal cual al usuario."""


# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------
def faltantes():
    """Variables del .env que faltan para usar el asistente."""
    _cargar_env()
    return [k for k in ("ANTHROPIC_API_KEY", "ASISTENTE_DB_PASSWORD") if not os.getenv(k)]


def _usuario_lector():
    """En Supabase el usuario del pooler lleva la referencia del proyecto: asistente_lector.abcd1234."""
    if os.getenv("ASISTENTE_DB_USER"):
        return os.environ["ASISTENTE_DB_USER"]
    principal = os.getenv("SUPABASE_USER", "")
    return "asistente_lector" + (principal[principal.index("."):] if "." in principal else "")


def conectar_lector():
    import psycopg
    _cargar_env()
    try:
        con = psycopg.connect(
            host=os.environ["SUPABASE_HOST"],
            port=int(os.getenv("SUPABASE_PORT", "5432")),
            dbname=os.getenv("SUPABASE_DB", "postgres"),
            user=_usuario_lector(),
            password=os.environ["ASISTENTE_DB_PASSWORD"],
            sslmode=os.getenv("SUPABASE_SSLMODE", "require"),
            connect_timeout=15,
        )
    except psycopg.OperationalError as e:
        raise ErrorAsistente(
            "No se pudo conectar con el usuario de solo lectura del asistente. Revisa ASISTENTE_DB_PASSWORD "
            "en el .env y que hayas ejecutado sql/02_asistente.sql en Supabase.") from e
    con.read_only = True  # cada transacción empieza con BEGIN READ ONLY
    return con


# ---------------------------------------------------------------------------
# Validación y ejecución de la consulta
# ---------------------------------------------------------------------------
_PROHIBIDAS = re.compile(
    r"\b(insert|update|delete|merge|drop|alter|create|grant|revoke|truncate|copy|call|execute|prepare|"
    r"deallocate|listen|notify|vacuum|lock|refresh|reindex|cluster|comment|security|set_config|"
    r"pg_sleep|pg_read_file|pg_ls_dir|lo_import|lo_export|dblink)\b|pg_catalog|information_schema",
    re.IGNORECASE)


def validar_sql(sql):
    """Devuelve la consulta lista para ejecutar o lanza ErrorAsistente.

    Es una primera barrera; la protección real es el usuario de solo lectura de la base.
    """
    consulta = (sql or "").strip().rstrip(";").strip()
    if not consulta:
        raise ErrorAsistente("La consulta está vacía.")
    if ";" in consulta:
        raise ErrorAsistente("Solo se permite una sentencia por consulta (sin punto y coma).")
    if "--" in consulta or "/*" in consulta:
        raise ErrorAsistente("La consulta no debe llevar comentarios.")
    if not re.match(r"(select|with)\b", consulta, re.IGNORECASE):
        raise ErrorAsistente("Solo se permiten consultas SELECT (o WITH ... SELECT).")
    prohibida = _PROHIBIDAS.search(consulta)
    if prohibida:
        raise ErrorAsistente(f"La consulta usa algo no permitido: «{prohibida.group(0)}».")
    return consulta


def ejecutar_sql(sql, max_filas=None):
    """Ejecuta la consulta validada con el usuario de solo lectura. Devuelve (DataFrame, truncado)."""
    import psycopg
    consulta = validar_sql(sql)
    max_filas = max_filas or cfg.IA_MAX_FILAS
    with conectar_lector() as con, con.cursor() as cur:
        cur.execute("set local statement_timeout = '8s'")
        cur.execute("set local search_path = asistente")
        try:
            cur.execute(consulta)
        except psycopg.Error as e:
            mensaje = (getattr(e.diag, "message_primary", None) or str(e)).strip()
            raise ErrorAsistente(f"Error de PostgreSQL: {mensaje}") from e
        if cur.description is None:
            raise ErrorAsistente("La consulta no devolvió filas.")
        columnas = [d.name for d in cur.description]
        filas = cur.fetchmany(max_filas + 1)
    truncado = len(filas) > max_filas
    df = pd.DataFrame(filas[:max_filas], columns=columnas)
    for c in df.columns:  # numeric de PostgreSQL llega como Decimal
        if df[c].map(lambda v: isinstance(v, Decimal)).any():
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df, truncado


def _resultado_para_claude(df, truncado):
    if df.empty:
        return "La consulta no devolvió filas."
    texto = df.head(100).to_csv(index=False)
    if len(texto) > 12_000:
        texto = texto[:12_000] + "\n[...recortado]"
    extra = f" Se muestran las primeras 100 de {len(df)}." if len(df) > 100 else ""
    if truncado:
        extra += f" El resultado tiene más de {cfg.IA_MAX_FILAS} filas; usa agregaciones o LIMIT."
    return f"{len(df)} filas.{extra}\n{texto}"


# ---------------------------------------------------------------------------
# Claude
# ---------------------------------------------------------------------------
HERRAMIENTA = {
    "name": "consultar_base",
    "description": (
        "Ejecuta una consulta SQL de solo lectura (PostgreSQL) sobre la vista `cursos` y devuelve el "
        "resultado en CSV. Úsala siempre que necesites datos para responder; nunca inventes cifras. "
        "Puedes usarla varias veces si la primera consulta no basta o da error."),
    "input_schema": {
        "type": "object",
        "properties": {
            "sql": {"type": "string",
                    "description": "Una sola sentencia SELECT (o WITH ... SELECT) sobre la vista cursos, sin punto y coma ni comentarios."},
            "proposito": {"type": "string", "description": "Qué busca esta consulta, en una frase corta en español."},
            "grafico": {"type": "string", "enum": ["ninguno", "barras", "barras_horizontales", "linea"],
                        "description": "Gráfico que conviene para el resultado: barras para comparar pocas categorías, "
                                       "barras_horizontales para rankings o nombres largos, linea para evolución por mes, "
                                       "ninguno para un solo número o listas de detalle."},
            "eje_x": {"type": "string", "description": "Columna del resultado con las categorías o meses (si hay gráfico)."},
            "eje_y": {"type": "string", "description": "Columna numérica del resultado (si hay gráfico)."},
        },
        "required": ["sql", "proposito"],
    },
}

INSTRUCCIONES = """Eres el asistente de datos del Instituto Cultural American English, una academia de inglés en Perú.
Respondes preguntas de la dirección sobre cursos, alumnos, aulas, horarios y docentes usando la herramienta
consultar_base, que ejecuta SQL de PostgreSQL de solo lectura sobre una única vista llamada `cursos`.

## Vista `cursos` (una fila = un curso o grupo en un mes)
- periodo_id (texto 'AAAA-MM', p. ej. '2026-10'), periodo ('2026-Octubre'), anio, mes (1-12), mes_nombre ('Octubre'), orden_periodo
- id_curso, codigo_curso: identificadores del grupo
- nivel_corto ('B09', 'PI01', 'BST', 'MET05'), nivel (nombre completo), programa ('Basic Start', 'Basic',
  'Pre Intermediate', 'Intermediate', 'Pre Advanced', 'Advanced', 'Metodología de inglés'), orden_programa, orden_nivel
- docente (nombre; 'Por asignar' si no tiene), sin_docente (boolean)
- aula ('101', '201'... '504'; puede ser NULL), piso
- publico ('AD', 'MX', 'CH'), publico_nombre ('Adultos', 'Mixto', 'Niños'; NULL en meses de papelitos)
- frecuencia ('M-W-F', 'TUE-THU', 'SATURDAY', 'SUNDAY'), frecuencia_nombre ('Lun-Mié-Vie', 'Mar-Jue', 'Sábado', 'Domingo'), orden_frecuencia
- horario ('17:00-18:30'), hora_inicio ('17:00'), hora_fin, duracion_min, franja ('Mañana', 'Tarde', 'Noche'), turno_agrupado
- sesiones_semana (3 Lun-Mié-Vie, 2 Mar-Jue, 1 fin de semana), horas_semanales (horas de clase por semana del grupo)
- alumnos (matriculados), cupo (capacidad del grupo; NULL en meses cargados desde papelitos), ocupacion (alumnos/cupo, 0 a 1; NULL sin cupo)
- observacion (aviso de calidad de datos o NULL), fecha_desde, fecha_hasta, fuente ('Q10 (HTML)' o 'Papelitos (texto)')

## Definiciones del negocio (las mismas del dashboard y de Power BI)
- Alumnos = SUM(alumnos). Cursos = COUNT(*).
- Ocupación de un conjunto = SUM(alumnos) / SUM(cupo), solo sobre filas con cupo > 0. Nunca promedies la columna ocupacion.
- Grupo con baja ocupación: ocupacion < 0.5. Grupo lleno: ocupacion >= 0.95.
- Vacantes = SUM(cupo) - SUM(alumnos) en filas con cupo.
- Docentes activos = COUNT(DISTINCT docente) excluyendo sin_docente. Carga docente = SUM(horas_semanales) por docente:
  Alta >= 25 h, Media 12-25 h, Baja < 12 h.
- Si un mes no tiene cupo (papelitos), dilo: la ocupación no se puede calcular para ese mes.
- Variación entre meses = (actual - anterior) / anterior.

## Reglas
- Responde siempre en español, breve y directo: primero la respuesta con las cifras clave, luego 1-3 observaciones útiles.
- Usa solo datos obtenidos con la herramienta. Si algo no está en la vista (pagos, asistencia, notas, deserción), dilo.
- Si la pregunta no indica el mes, usa el periodo seleccionado en la app (abajo). "Este mes" = ese periodo.
- Para comparar meses ordena por periodo_id. Para listas de detalle usa LIMIT 50 o menos.
- Redondea porcentajes a un decimal y escríbelos como '65.7 %'. Usa separador de miles.
- No muestres el SQL en tu respuesta (la app ya lo muestra). No uses tablas en markdown si la app mostrará la tabla.
- Si la pregunta no tiene relación con los datos de la academia, explica amablemente qué puedes responder.
"""


def _cliente():
    import anthropic
    _cargar_env()
    return anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], max_retries=2, timeout=60)


def _mensaje_error_api(e):
    import anthropic
    texto = str(e).lower()
    if isinstance(e, anthropic.AuthenticationError):
        return "La API key de Claude no es válida. Revisa ANTHROPIC_API_KEY en el .env."
    if isinstance(e, anthropic.PermissionDeniedError):
        return "La API key no tiene permiso para usar este modelo. Revísalo en la Console de Anthropic."
    if "credit balance" in texto or "billing" in texto:
        return "La cuenta de la Claude API no tiene saldo. Recárgalo en la Console (Plans & Billing)."
    if isinstance(e, anthropic.RateLimitError):
        return "Se alcanzó el límite de uso de la API. Espera un minuto y vuelve a intentar."
    if isinstance(e, anthropic.NotFoundError):
        return f"El modelo {cfg.MODELO_IA} no está disponible para tu cuenta. Cambia MODELO_IA en src/config.py."
    if isinstance(e, anthropic.APIConnectionError):
        return "No se pudo conectar con la Claude API. Revisa tu conexión a internet."
    return f"La Claude API devolvió un error: {e}"


def preguntar(pregunta, historial=None, contexto="", cliente=None):
    """Responde una pregunta. Devuelve un dict con:

    respuesta (texto), consultas (lista de dicts con sql, proposito, df, truncado, error, grafico, eje_x, eje_y),
    tokens_entrada, tokens_salida.
    historial: mensajes previos [{"role": "user"|"assistant", "content": "texto"}].
    """
    import anthropic
    cliente = cliente or _cliente()
    sistema = [{"type": "text", "text": INSTRUCCIONES, "cache_control": {"type": "ephemeral"}}]
    if contexto:
        sistema.append({"type": "text", "text": contexto})
    mensajes = list(historial or []) + [{"role": "user", "content": pregunta}]
    consultas, tok_in, tok_out = [], 0, 0

    for paso in range(cfg.IA_MAX_PASOS + 1):
        ultimo = paso == cfg.IA_MAX_PASOS  # en el último paso ya no se permiten más consultas
        try:
            resp = cliente.messages.create(
                model=cfg.MODELO_IA, max_tokens=cfg.IA_MAX_TOKENS, system=sistema,
                tools=[HERRAMIENTA], tool_choice={"type": "none" if ultimo else "auto"},
                messages=mensajes)
        except anthropic.APIError as e:
            raise ErrorAsistente(_mensaje_error_api(e)) from e
        tok_in += resp.usage.input_tokens
        tok_out += resp.usage.output_tokens
        mensajes.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            break

        resultados = []
        for bloque in resp.content:
            if bloque.type != "tool_use":
                continue
            datos = bloque.input or {}
            c = {"sql": datos.get("sql", ""), "proposito": datos.get("proposito", ""),
                 "grafico": datos.get("grafico", "ninguno"), "eje_x": datos.get("eje_x"),
                 "eje_y": datos.get("eje_y"), "df": None, "truncado": False, "error": None}
            try:
                c["df"], c["truncado"] = ejecutar_sql(c["sql"])
                contenido, es_error = _resultado_para_claude(c["df"], c["truncado"]), False
            except ErrorAsistente as e:
                if "solo lectura del asistente" in str(e):
                    raise  # problema de configuración: no tiene sentido que Claude reintente
                c["error"] = str(e)
                contenido, es_error = str(e), True
            consultas.append(c)
            resultados.append({"type": "tool_result", "tool_use_id": bloque.id,
                               "content": contenido, "is_error": es_error})
        mensajes.append({"role": "user", "content": resultados})

    texto = "\n".join(b.text for b in resp.content if b.type == "text").strip()
    return {"respuesta": texto or "No pude formular una respuesta. Intenta reformular la pregunta.",
            "consultas": consultas, "tokens_entrada": tok_in, "tokens_salida": tok_out}


# ---------------------------------------------------------------------------
# Registro (auditoría)
# ---------------------------------------------------------------------------
def registrar(usuario, pregunta, consultas, exito, error=None):
    """Guarda la pregunta en consultas_ia. Nunca impide que la app siga funcionando."""
    ok = [c for c in consultas if c.get("df") is not None]
    ultima = (ok or consultas or [{}])[-1]
    filas = len(ultima["df"]) if ultima.get("df") is not None else None
    try:
        with conectar() as con, con.cursor() as cur:
            cur.execute("insert into consultas_ia (usuario, pregunta, consulta_sql, filas, exito, error) "
                        "values (%s, %s, %s, %s, %s, %s)",
                        (usuario, pregunta[:2000], ultima.get("sql"), filas, exito, (error or "")[:1000] or None))
    except Exception:
        pass


def ultimas_consultas(limite=50):
    with conectar() as con, con.cursor() as cur:
        cur.execute("select fecha, usuario, pregunta, filas, exito from consultas_ia order by fecha desc limit %s",
                    (limite,))
        cols = [d.name for d in cur.description]
        return [dict(zip(cols, f)) for f in cur.fetchall()]
