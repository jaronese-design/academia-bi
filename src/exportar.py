"""Paso 3: guardar el historial local y los papelitos."""

import pandas as pd

from . import config as cfg
from .transformar import turno_agrupado


def guardar_historico(df, periodo_principal):
    """Una foto por periodo. Si vuelves a correr el mismo mes, se reemplaza."""
    cfg.DIR_HISTORICO.mkdir(parents=True, exist_ok=True)
    ruta = cfg.DIR_HISTORICO / f"cursos_{periodo_principal}.csv"
    df.to_csv(ruta, index=False, encoding="utf-8-sig")
    return ruta


def leer_historico():
    archivos = sorted(cfg.DIR_HISTORICO.glob("cursos_*.csv"))
    if not archivos:
        return pd.DataFrame()
    partes = [pd.read_csv(a, dtype={"id_curso": str, "aula": str}, encoding="utf-8-sig") for a in archivos]
    hist = pd.concat(partes, ignore_index=True)
    for col in ("fecha_desde", "fecha_hasta", "fecha_extraccion"):
        hist[col] = pd.to_datetime(hist[col], errors="coerce")
    hist["publico"] = hist["publico"].fillna("?")
    hist["aviso"] = hist["aviso"].fillna("")
    if "fuente" not in hist:
        hist["fuente"] = "Q10 (HTML)"
    hist["fuente"] = hist["fuente"].fillna("Q10 (HTML)")
    return hist



def guardar_papelitos(df, periodo_principal):
    """Mismo formato que el notebook: un bloque por turno, una línea por aula."""
    cfg.DIR_PAPELITOS.mkdir(parents=True, exist_ok=True)
    d = df.copy()
    d["_ofrec"] = d["frecuencia"].map(lambda f: cfg.FRECUENCIAS.get(f, (f, 99))[1])
    d["_turno"] = [turno_agrupado(f, i) for f, i in zip(d["frecuencia"], d["min_inicio"])]

    lineas = []
    for _, grupo in d.groupby(["_ofrec", "_turno", "frecuencia"], sort=True):
        por_aula = {r.aula: r for r in grupo.itertuples()}
        usadas = [cfg.AULAS.index(a) for a in por_aula if a in cfg.AULAS]
        if not usadas:
            continue
        for aula in cfg.AULAS[: max(usadas) + 1]:
            r = por_aula.get(aula)
            lineas.append("" if r is None else
                          f"{r.horario} ({r.frecuencia})         {r.docente} "
                          f"{r.nivel_corto}/{r.aula}/{r.alumnos}")

    ruta = cfg.DIR_PAPELITOS / f"papelitos_{periodo_principal}.txt"
    ruta.write_text("\n".join(lineas), encoding="utf-8")
    return ruta
