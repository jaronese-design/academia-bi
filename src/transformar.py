"""Paso 2: limpiar las filas crudas y armar las tablas del modelo para Power BI."""

import re
import unicodedata
from datetime import date

import pandas as pd

from . import config as cfg


# ---------------------------------------------------------------------------
# Normalizaciones de campos sueltos
# ---------------------------------------------------------------------------
def codigo_nivel(nivel):
    t = nivel.strip().lower()
    m = re.search(r"\d+", t)
    num = m.group(0) if m else ""
    if "basic start" in t:
        return "BST"
    if "pre intermediate" in t:
        return f"PI{num}"
    if "pre advance" in t:
        return f"PA{num}"
    if "methodolog" in t or "metodolog" in t:
        return f"MET{num}"
    letra = re.findall(r"\b[a-z]", t)
    return f"{letra[0].upper() if letra else 'C'}{num}"


def programa_de(nivel_corto):
    for prefijo, nombre, orden in cfg.PROGRAMAS:
        if nivel_corto.startswith(prefijo):
            return prefijo, nombre, orden
    return "?", "Otro", 99


def normalizar_frecuencia(texto):
    t = texto.strip().upper().replace("-", "").replace(" ", "")
    if any(x in t for x in ["MWF", "LUMIVI"]):
        return "M-W-F"
    if any(x in t for x in ["TT", "MAJU", "TUE", "THU", "TUTH"]):
        return "TUE-THU"
    if any(x in t for x in ["SAT", "SAB", "SÁB"]):
        return "SATURDAY"
    if any(x in t for x in ["SUN", "DOM"]):
        return "SUNDAY"
    return t or "SIN-FRECUENCIA"


def _a_minutos(h, m, sufijo):
    if sufijo == "PM" and h != 12:
        h += 12
    if sufijo == "AM" and h == 12:
        h = 0
    return h * 60 + m


def parsear_horas(rango):
    """'8:00-12:00PM' -> (480, 720). El AM/PM solo aparece al final; la hora de
    inicio toma el mismo sufijo salvo que quede después del fin."""
    m = re.search(r"(\d+):(\d+)\s*-\s*(\d+):(\d+)\s*([AP]M)", rango, re.I)
    if not m:
        return None, None
    h1, m1, h2, m2, suf = m.groups()
    suf = suf.upper()
    fin = _a_minutos(int(h2), int(m2), suf)
    inicio = _a_minutos(int(h1), int(m1), suf)
    if inicio > fin:
        inicio = _a_minutos(int(h1), int(m1), "AM")
    if fin <= inicio:  # p. ej. "8:00-12:00 AM", que en realidad termina al mediodía
        fin += 12 * 60
    return inicio, fin


def hhmm(minutos):
    return "" if minutos is None or pd.isna(minutos) else f"{int(minutos) // 60:02d}:{int(minutos) % 60:02d}"


def turno_agrupado(frecuencia, inicio):
    """Bloque de aulas que comparten horario (misma lógica de los papelitos)."""
    if inicio is None or pd.isna(inicio):
        return 0
    if frecuencia == "TUE-THU" and 1040 <= inicio <= 1060:
        return 1050
    if 430 <= inicio <= 510:
        return 450
    if 890 <= inicio <= 940:
        return 900
    if frecuencia == "TUE-THU" and 970 <= inicio <= 1020:
        return 900
    return int(inicio)


def franja(inicio):
    if inicio is None or pd.isna(inicio):
        return "Sin horario"
    for desde, hasta, nombre in cfg.FRANJAS:
        if desde <= inicio < hasta:
            return nombre
    return "Sin horario"


def slug(texto):
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


def parsear_periodo(periodo):
    """'2026-Octubre' -> ('2026-10', 2026, 10)."""
    m = re.match(r"(\d{4})\s*-\s*([A-Za-zÁÉÍÓÚáéíóú]+)", periodo or "")
    if not m:
        return periodo, None, None
    anio = int(m.group(1))
    mes = cfg.MESES.get(m.group(2).lower())
    return (f"{anio}-{mes:02d}" if mes else periodo), anio, mes


def aula_normalizada(aula):
    return cfg.AULAS_EQUIVALENTES.get(aula, aula)


# ---------------------------------------------------------------------------
# Limpieza: filas crudas -> una tabla plana por curso
# ---------------------------------------------------------------------------
def limpiar(filas, fecha_extraccion):
    registros = []
    for f in filas:
        nombre = f["nombre_curso"]
        m_hora = re.search(r"(\d+:\d+\s*-\s*\d+:\d+\s*[AP]M)", nombre, re.I)
        rango = m_hora.group(1).replace(" ", "") if m_hora else ""
        inicio, fin = parsear_horas(rango)

        m_frec = re.search(r"\(([^)]+)\)", nombre)
        frecuencia = normalizar_frecuencia(m_frec.group(1) if m_frec else "")

        m_aula_nombre = re.search(r"AULA\s+(\d+)-([A-Z]{2})", nombre)
        aula_nombre = aula_normalizada(m_aula_nombre.group(1)) if m_aula_nombre else ""
        publico = m_aula_nombre.group(2) if m_aula_nombre else ""
        if not publico:
            m_pub = re.search(r"\d{3}(AD|MX|CH)", f["codigo_curso"])
            publico = m_pub.group(1) if m_pub else "?"

        m_aula = re.search(r"Aula\s+(\d+)", f["aula_asignada_texto"], re.I)
        aula = aula_normalizada(m_aula.group(1)) if m_aula else aula_nombre
        avisos = []
        if not m_aula:
            avisos.append("Sin aula asignada" + (" (se usa la del nombre)" if aula_nombre else ""))
        elif aula_nombre and aula != aula_nombre:
            avisos.append(f"Aula del nombre ({aula_nombre}) distinta a la asignada ({aula})")

        docente = f["docente"].strip()
        docente = cfg.DOCENTES_ALIAS.get(docente, docente) or "Por asignar"
        nivel_corto = codigo_nivel(f["nivel"])
        periodo_id, _, _ = parsear_periodo(f["periodo"])

        registros.append({
            "id_curso": f["id_curso"],
            "periodo_id": periodo_id,
            "periodo": f["periodo"],
            "codigo_curso": f["codigo_curso"],
            "nombre_curso": nombre,
            "nivel": f["nivel"],
            "nivel_corto": nivel_corto,
            "docente": docente,
            "docente_id": slug(docente),
            "aula": aula,
            "publico": publico,
            "frecuencia": frecuencia,
            "horario": rango,
            "min_inicio": inicio,
            "min_fin": fin,
            "horario_id": f"{frecuencia} {hhmm(inicio)}-{hhmm(fin)}",
            "alumnos": f["alumnos"],
            "valor_parentesis": f["valor_parentesis"],
            "fecha_desde": pd.to_datetime(f["fecha_desde"], dayfirst=True, errors="coerce"),
            "fecha_hasta": pd.to_datetime(f["fecha_hasta"], dayfirst=True, errors="coerce"),
            "sin_docente": docente == "Por asignar",
            "aviso": "; ".join(avisos),
            "fecha_extraccion": fecha_extraccion,
            "fuente": f.get("fuente", "Q10 (HTML)"),
        })
    return pd.DataFrame(registros)


# ---------------------------------------------------------------------------
# Modelo en estrella
# ---------------------------------------------------------------------------
def construir_modelo(hist):
    """hist: todos los periodos juntos (tabla plana). Devuelve {nombre: DataFrame}."""
    # Si un curso aparece en varias corridas del mismo periodo, gana la más reciente.
    hist = (hist.sort_values("fecha_extraccion")
                .drop_duplicates(["id_curso", "periodo_id"], keep="last")
                .reset_index(drop=True))

    fact = hist[[
        "id_curso", "periodo_id", "codigo_curso", "nivel_corto", "docente_id",
        "aula", "publico", "horario_id", "alumnos", "valor_parentesis",
        "fecha_desde", "fecha_hasta", "sin_docente", "aviso", "fecha_extraccion", "fuente",
    ]].copy()
    fact.insert(0, "curso_periodo_id", fact["id_curso"].astype(str) + "|" + fact["periodo_id"])

    # Periodos
    filas = []
    for pid, periodo in hist[["periodo_id", "periodo"]].drop_duplicates().itertuples(index=False):
        _, anio, mes = parsear_periodo(periodo)
        filas.append({
            "periodo_id": pid,
            "periodo": periodo,
            "anio": anio,
            "mes": mes,
            "mes_nombre": cfg.NOMBRE_MES.get(mes, ""),
            "fecha_mes": pd.Timestamp(date(anio, mes, 1)) if anio and mes else pd.NaT,
        })
    dim_periodo = pd.DataFrame(filas).sort_values("periodo_id").reset_index(drop=True)
    dim_periodo["orden"] = range(1, len(dim_periodo) + 1)

    # Docentes (se muestra el nombre más reciente)
    dim_docente = (hist.sort_values("fecha_extraccion")
                       .drop_duplicates("docente_id", keep="last")[["docente_id", "docente"]]
                       .sort_values("docente").reset_index(drop=True))

    # Niveles
    filas = []
    niveles = hist.assign(_p=(hist["fuente"] != "Q10 (HTML)").astype(int)).sort_values("_p")
    for nc, nivel in niveles[["nivel_corto", "nivel"]].drop_duplicates("nivel_corto").itertuples(index=False):
        prefijo, programa, orden_prog = programa_de(nc)
        m = re.search(r"\d+", nc)
        num = int(m.group(0)) if m else 0
        filas.append({
            "nivel_corto": nc,
            "nivel": nivel,
            "programa_codigo": prefijo,
            "programa": programa,
            "orden_programa": orden_prog,
            "numero": num,
            "orden": orden_prog * 100 + num,
        })
    dim_nivel = pd.DataFrame(filas).sort_values("orden").reset_index(drop=True)

    # Aulas (todas las configuradas, aunque no se usen ese mes)
    aulas = sorted(set(cfg.AULAS) | set(hist["aula"].dropna()),
                   key=lambda a: (cfg.AULAS.index(a) if a in cfg.AULAS else 99, a))
    dim_aula = pd.DataFrame({
        "aula": aulas,
        "piso": [int(a[0]) if a[:1].isdigit() else None for a in aulas],
        "orden": range(1, len(aulas) + 1),
    })

    # Público
    codigos = sorted(set(cfg.PUBLICO) | set(hist["publico"].dropna()))
    dim_publico = pd.DataFrame({
        "publico": codigos,
        "publico_nombre": [cfg.PUBLICO.get(c, "Sin dato") for c in codigos],
    })

    # Horarios
    hs = hist[["horario_id", "frecuencia", "horario", "min_inicio", "min_fin"]].drop_duplicates("horario_id")
    dim_horario = pd.DataFrame({
        "horario_id": hs["horario_id"],
        "frecuencia": hs["frecuencia"],
        "frecuencia_nombre": hs["frecuencia"].map(lambda f: cfg.FRECUENCIAS.get(f, (f, 99))[0]),
        "orden_frecuencia": hs["frecuencia"].map(lambda f: cfg.FRECUENCIAS.get(f, (f, 99))[1]),
        "horario": hs["horario"],
        "hora_inicio": hs["min_inicio"].map(hhmm),
        "hora_fin": hs["min_fin"].map(hhmm),
        "duracion_min": (hs["min_fin"] - hs["min_inicio"]),
        "franja": hs["min_inicio"].map(franja),
        "turno_agrupado": [hhmm(turno_agrupado(f, i)) for f, i in zip(hs["frecuencia"], hs["min_inicio"])],
        "_min": hs["min_inicio"],
    })
    dim_horario = dim_horario.sort_values(["orden_frecuencia", "_min"]).drop(columns="_min").reset_index(drop=True)
    dim_horario["orden"] = range(1, len(dim_horario) + 1)

    return {
        "fact_cursos": fact,
        "dim_periodo": dim_periodo,
        "dim_docente": dim_docente,
        "dim_nivel": dim_nivel,
        "dim_aula": dim_aula,
        "dim_publico": dim_publico,
        "dim_horario": dim_horario,
    }
