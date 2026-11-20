"""Conexión con la base de datos en Supabase (PostgreSQL).

Los datos de conexión se leen del archivo .env en la raíz del proyecto
(ver .env.ejemplo). La contraseña nunca va en el código.
"""

import math
import os
from datetime import date, datetime

import pandas as pd

from . import config as cfg

# Orden de carga: primero las dimensiones, al final la tabla de hechos.
TABLAS = {
    "dim_periodo": ["periodo_id", "periodo", "anio", "mes", "mes_nombre", "fecha_mes", "orden"],
    "dim_docente": ["docente_id", "docente"],
    "dim_nivel": ["nivel_corto", "nivel", "programa_codigo", "programa", "orden_programa", "numero", "orden"],
    "dim_aula": ["aula", "piso", "orden"],
    "dim_publico": ["publico", "publico_nombre"],
    "dim_horario": ["horario_id", "frecuencia", "frecuencia_nombre", "orden_frecuencia", "horario",
                    "hora_inicio", "hora_fin", "duracion_min", "franja", "turno_agrupado", "orden"],
    "fact_cursos": ["curso_periodo_id", "id_curso", "periodo_id", "codigo_curso", "nivel_corto",
                    "docente_id", "aula", "publico", "horario_id", "alumnos", "valor_parentesis",
                    "fecha_desde", "fecha_hasta", "sin_docente", "aviso", "fecha_extraccion", "fuente"],
}
ENTEROS = {"anio", "mes", "orden", "orden_programa", "numero", "piso", "orden_frecuencia",
           "duracion_min", "alumnos", "valor_parentesis"}
FECHAS = {"fecha_mes", "fecha_desde", "fecha_hasta"}


def _cargar_env():
    try:
        from dotenv import load_dotenv
        load_dotenv(cfg.RAIZ / ".env")
    except ImportError:
        pass
    # En el servidor (Streamlit Community Cloud) no hay .env: los datos van en Settings → Secrets.
    # Streamlit ya los copia a variables de entorno; esto lo asegura por si aún no los leyó.
    if not os.getenv("SUPABASE_HOST"):
        try:
            import streamlit as st
            for clave, valor in st.secrets.items():
                if isinstance(valor, (str, int, float)):
                    os.environ.setdefault(clave, str(valor))
        except Exception:  # sin Streamlit o sin secrets: se sigue con lo que haya
            pass


def configurada():
    _cargar_env()
    return all(os.getenv(k) for k in ("SUPABASE_HOST", "SUPABASE_USER", "SUPABASE_PASSWORD"))


def conectar():
    """Abre una conexión a PostgreSQL con los datos del .env."""
    import psycopg
    _cargar_env()
    return psycopg.connect(
        host=os.environ["SUPABASE_HOST"],
        port=int(os.getenv("SUPABASE_PORT", "5432")),
        dbname=os.getenv("SUPABASE_DB", "postgres"),
        user=os.environ["SUPABASE_USER"],
        password=os.environ["SUPABASE_PASSWORD"],
        sslmode=os.getenv("SUPABASE_SSLMODE", "require"),
        connect_timeout=15,
    )


def _valor(v, columna):
    if v is None or v is pd.NaT:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if hasattr(v, "item"):  # numpy -> Python
        v = v.item()
    if columna in ENTEROS:
        return int(v)
    if columna in FECHAS:
        if isinstance(v, (pd.Timestamp, datetime)):
            return v.date()
        if isinstance(v, str):
            return date.fromisoformat(v[:10])
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    if columna == "aula" and v == "":
        return None
    return v


def subir_modelo(tablas):
    """Reemplaza el contenido del modelo en Supabase en una sola transacción.

    Si algo falla, no se cambia nada: la base queda con la carga anterior.
    Devuelve {tabla: filas subidas}.
    """
    resumen = {}
    with conectar() as con, con.cursor() as cur:
        cur.execute("delete from fact_cursos")
        for nombre in [t for t in TABLAS if t != "fact_cursos"]:
            cur.execute(f"delete from {nombre}")
        for nombre, columnas in TABLAS.items():
            df = tablas[nombre]
            filas = [tuple(_valor(v, c) for v, c in zip(fila, columnas))
                     for fila in df[columnas].itertuples(index=False, name=None)]
            marcas = ", ".join(["%s"] * len(columnas))
            cur.executemany(f"insert into {nombre} ({', '.join(columnas)}) values ({marcas})", filas)
            resumen[nombre] = len(filas)
    return resumen


def version_datos():
    """Huella barata del contenido de fact_cursos: cambia con cada carga, borrado o restauración.

    La app web la consulta cada pocos segundos para saber si debe volver a leer todo.
    """
    with conectar() as con, con.cursor() as cur:
        cur.execute("select count(*), coalesce(max(fecha_extraccion)::text, ''), "
                    "coalesce(string_agg(distinct periodo_id, ','), '') from fact_cursos")
        return "|".join(str(x) for x in cur.fetchone())


def leer_vista():
    """Devuelve la vista vw_cursos como DataFrame (la usa la app de Streamlit)."""
    with conectar() as con, con.cursor() as cur:
        cur.execute("select * from vw_cursos")
        columnas = [d.name for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=columnas)


def leer_tabla(nombre):
    """Lee una tabla del modelo (solo las de TABLAS) como DataFrame."""
    if nombre not in TABLAS:
        raise ValueError(nombre)
    with conectar() as con, con.cursor() as cur:
        cur.execute(f"select * from {nombre}")
        columnas = [d.name for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=columnas)
