"""Indicadores del dashboard calculados con pandas.

Son las mismas fórmulas que las medidas DAX de Power BI y que la página HTML,
para que las tres vistas den los mismos números.
"""

import pandas as pd

POR_ASIGNAR = "por-asignar"
SESIONES = {"M-W-F": 3, "TUE-THU": 2}
FRANJAS = ["Mañana", "Tarde", "Noche"]


def preparar(cursos, periodos):
    """Agrega columnas derivadas a la vista vw_cursos."""
    df = cursos.copy()
    for c in ["alumnos", "valor_parentesis", "duracion_min", "orden_programa", "orden_nivel",
              "orden_frecuencia", "piso", "orden_periodo"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["aviso"] = df["aviso"].fillna("")
    df["docente"] = df["docente"].fillna("Por asignar")
    df["sesiones"] = df["frecuencia"].map(SESIONES).fillna(1)
    df["horas"] = df["duracion_min"].fillna(0) * df["sesiones"] / 60
    con_cupo = df["valor_parentesis"].notna() & (df["valor_parentesis"] > 0)
    df["ocupacion"] = (df["alumnos"] / df["valor_parentesis"]).where(con_cupo)
    df["tipo_obs"] = None
    df.loc[df["docente_id"] == POR_ASIGNAR, "tipo_obs"] = "Sin docente"
    df.loc[df["aviso"].str.contains("distinta"), "tipo_obs"] = "Aula cruzada"
    df.loc[df["aviso"].str.contains("Sin aula"), "tipo_obs"] = "Sin aula asignada"
    per = periodos.sort_values("orden").copy()
    per["corto"] = per["mes_nombre"].str[:3] + " " + per["anio"].astype(int).astype(str)
    per["nombre"] = per["mes_nombre"] + " " + per["anio"].astype(int).astype(str)
    return df, per


def mes_anterior(periodo_id, periodos):
    anio, mes = map(int, periodo_id.split("-"))
    mes -= 1
    if mes == 0:
        anio, mes = anio - 1, 12
    previo = f"{anio}-{mes:02d}"
    return previo if previo in set(periodos["periodo_id"]) else None


def variacion(actual, anterior):
    if actual is None or anterior in (None, 0):
        return None
    return (actual - anterior) / anterior


# --- indicadores sobre un conjunto de cursos -------------------------------
def alumnos(d): return int(d["alumnos"].sum())
def cursos(d): return len(d)


def ocupacion(d):
    c = d[d["ocupacion"].notna()]
    return c["alumnos"].sum() / c["valor_parentesis"].sum() if len(c) else None


def cupo(d):
    c = d[d["valor_parentesis"].notna()]
    return int(c["valor_parentesis"].sum()) if len(c) else None


def grupos_baja(d): return int((d["ocupacion"] < 0.5).sum())
def grupos_llenos(d): return int((d["ocupacion"] >= 0.95).sum())


def bloques_ocupados(d):
    return d[d["aula"].notna()][["frecuencia", "turno_agrupado", "aula"]].drop_duplicates().shape[0]


def bloques_disponibles(d, total_aulas):
    return d[["frecuencia", "turno_agrupado"]].drop_duplicates().shape[0] * total_aulas


def uso_aulas(d, total_aulas):
    disp = bloques_disponibles(d, total_aulas)
    return bloques_ocupados(d) / disp if disp else None


def choques(d): return int(d["aula"].notna().sum()) - bloques_ocupados(d)


def docentes_activos(d): return d.loc[d["docente_id"] != POR_ASIGNAR, "docente_id"].nunique()
def sin_docente(d): return int((d["docente_id"] == POR_ASIGNAR).sum())


def horas_por_docente(d):
    n = docentes_activos(d)
    return d.loc[d["docente_id"] != POR_ASIGNAR, "horas"].sum() / n if n else None


def concentracion_top5(d):
    h = d[d["docente_id"] != POR_ASIGNAR].groupby("docente_id")["horas"].sum().sort_values(ascending=False)
    return h.head(5).sum() / h.sum() if h.sum() else None


def calidad(d): return 1 - d["tipo_obs"].notna().sum() / len(d) if len(d) else None


def candidatos_fusion(d):
    """Grupos bajo 50 % con otro grupo del mismo nivel y frecuencia también bajo 50 %."""
    bajos = d[d["ocupacion"] < 0.5]
    conteo = bajos.groupby(["nivel_corto", "frecuencia"])["curso_periodo_id"].transform("count")
    return set(bajos.loc[conteo > 1, "curso_periodo_id"])


def carga(horas):
    return "Alta" if horas >= 25 else "Baja" if horas < 12 else "Media"
