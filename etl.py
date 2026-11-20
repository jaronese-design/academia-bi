"""
EduData 360 · ETL en modo comando (lo usa el Cargador de escritorio hecho en C#).

Cada orden imprime UNA sola línea JSON en la salida estándar (stdout).
El avance se informa por la salida de errores (stderr) como líneas JSON:
    {"paso": "limpiar", "pct": 35, "mensaje": "Estandarizando docentes, aulas y horarios"}

Órdenes:
    python etl.py detectar entrada/2026-10            revisa la carpeta sin guardar nada
    python etl.py cargar entrada/2026-10 [--periodo 2026-10] [--sin-nube]
    python etl.py meses                               meses guardados en el historial
    python etl.py borrar 2026-10 [--sin-nube]         manda el mes a la papelera y actualiza Supabase
    python etl.py papelera                            meses borrados o reemplazados
    python etl.py restaurar <id> [--sin-nube]         devuelve un mes de la papelera
    python etl.py reconstruir                         vuelve a subir todo el historial a Supabase
    python etl.py bitacora [--limite 200]             registro de acciones
    python etl.py probar-conexion                     prueba la conexión con Supabase
    python etl.py info                                carpetas y archivo .env que se están usando

Si algo sale mal: {"ok": false, "error": "<codigo>", "mensaje": "<texto para el usuario>"} y código de salida 1.
`main.py` sigue funcionando igual que antes.
"""

import argparse
import contextlib
import csv
import getpass
import json
import math
import os
import platform
import re
import shutil
import sys
import traceback
from datetime import datetime
from pathlib import Path

VERSION = "1.0"
EXTENSIONES = {".html", ".htm", ".ipynb", ".txt"}
RE_PERIODO = re.compile(r"\d{4}-\d{2}")
RE_PAPELERA = re.compile(r"cursos_(\d{4}-\d{2})__(borrado|reemplazado)__(\d{8}-\d{6})\.csv")
CAMPOS_BITACORA = ["fecha", "usuario", "equipo", "accion", "periodo_id", "detalle", "resultado"]

from src import config as cfg  # noqa: E402  (después de las constantes: lee EDUDATA_RAIZ)


class ErrorUsuario(Exception):
    """Error esperado, con un mensaje que se puede mostrar tal cual en la ventana."""

    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def progreso(paso, pct, mensaje=""):
    print(json.dumps({"paso": paso, "pct": pct, "mensaje": mensaje}, ensure_ascii=False),
          file=sys.stderr, flush=True)


def _limpio(v):
    """Convierte valores de pandas/numpy a tipos que JSON entiende."""
    if isinstance(v, dict):
        return {k: _limpio(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_limpio(x) for x in v]
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):
        v = v.item()
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if isinstance(v, (datetime, Path)):
        return str(v)
    return v


def _relativa(ruta):
    try:
        return str(Path(ruta).resolve().relative_to(cfg.RAIZ))
    except ValueError:
        return str(ruta)


def _nombre_mes(periodo_id):
    anio, mes = periodo_id.split("-")
    return f"{cfg.NOMBRE_MES.get(int(mes), mes)} {anio}"


def _validar_periodo(periodo_id):
    if not periodo_id or not RE_PERIODO.fullmatch(periodo_id) or not 1 <= int(periodo_id[5:]) <= 12:
        raise ErrorUsuario("periodo_invalido", f"El periodo «{periodo_id}» no es válido. Usa el formato AAAA-MM, por ejemplo 2026-10.")


def _archivo_mes(periodo_id):
    return cfg.DIR_HISTORICO / f"cursos_{periodo_id}.csv"


def _leer_csv_mes(ruta):
    import pandas as pd
    df = pd.read_csv(ruta, dtype={"id_curso": str, "aula": str}, encoding="utf-8-sig")
    df["aviso"] = df["aviso"].fillna("") if "aviso" in df else ""
    return df


def _resumen(df):
    """Cifras del mes con las mismas reglas que indicadores.py (Power BI y la app web)."""
    import pandas as pd
    from src.indicadores import POR_ASIGNAR

    n = len(df)
    aviso = df["aviso"].fillna("").astype(str)
    sin_doc = df["sin_docente"].astype(str).str.lower().isin(["true", "1"])
    if "docente_id" in df:
        sin_doc = sin_doc | (df["docente_id"] == POR_ASIGNAR)
    obs = sin_doc | aviso.str.contains("distinta") | aviso.str.contains("Sin aula")

    cupo = pd.to_numeric(df["valor_parentesis"], errors="coerce")
    alumnos = pd.to_numeric(df["alumnos"], errors="coerce").fillna(0)
    con_cupo = cupo.notna() & (cupo > 0)
    ocup = (alumnos / cupo).where(con_cupo)

    return {
        "cursos": n,
        "alumnos": int(alumnos.sum()),
        "sin_docente": int(sin_doc.sum()),
        "observaciones": int(obs.sum()),
        "calidad": round(1 - obs.sum() / n, 4) if n else None,
        "tiene_cupo": bool(con_cupo.any()),
        "ocupacion": round(float(alumnos[con_cupo].sum() / cupo[con_cupo].sum()), 4) if con_cupo.any() else None,
        "grupos_bajo_50": int((ocup < 0.5).sum()),
        "fuente": ", ".join(sorted(df["fuente"].dropna().astype(str).unique())) if "fuente" in df else "Q10 (HTML)",
    }


def _a_papelera(ruta, periodo_id, motivo):
    cfg.DIR_PAPELERA.mkdir(parents=True, exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d-%H%M%S")
    destino = cfg.DIR_PAPELERA / f"cursos_{periodo_id}__{motivo}__{marca}.csv"
    n = 1
    while destino.exists():  # dos movimientos en el mismo segundo
        destino = cfg.DIR_PAPELERA / f"cursos_{periodo_id}__{motivo}__{marca}-{n}.csv"
        n += 1
    shutil.move(str(ruta), str(destino))
    return destino


# ---------------------------------------------------------------------------
# Supabase
# ---------------------------------------------------------------------------
def _vaciar_nube():
    from src import nube
    with nube.conectar() as con, con.cursor() as cur:
        cur.execute("delete from fact_cursos")
        for nombre in [t for t in nube.TABLAS if t != "fact_cursos"]:
            cur.execute(f"delete from {nombre}")


def _subir(sin_nube=False):
    """Reconstruye el modelo desde el historial y lo sube. Nunca lanza error: lo informa."""
    from src import nube
    from src.exportar import leer_historico
    from src.transformar import construir_modelo

    hist = leer_historico()
    periodos = sorted(hist["periodo_id"].unique()) if not hist.empty else []
    base = {"periodos": periodos, "cursos": int(len(hist))}

    if sin_nube:
        return {**base, "estado": "omitido",
                "mensaje": "Guardado solo en el historial. Súbelo con «Reconstruir Supabase» cuando tengas internet."}
    if not nube.configurada():
        return {**base, "estado": "no_configurado",
                "mensaje": "Falta el archivo .env con los datos de Supabase."}
    try:
        if hist.empty:
            _vaciar_nube()
            return {**base, "estado": "actualizado", "mensaje": "El historial quedó vacío; Supabase también."}
        tablas = construir_modelo(hist)
        filas = nube.subir_modelo(tablas)
        return {**base, "estado": "actualizado", "cursos": filas["fact_cursos"],
                "mensaje": f"Supabase actualizado ({filas['fact_cursos']} cursos, {len(filas) - 1} dimensiones)."}
    except Exception as e:  # el historial local ya quedó bien; solo falló la nube
        return {**base, "estado": "error",
                "mensaje": "No se pudo subir a Supabase. El historial local sí se guardó; "
                           "usa «Reconstruir Supabase» cuando tengas conexión.",
                "detalle": f"{type(e).__name__}: {e}"[:400]}


# ---------------------------------------------------------------------------
# Bitácora (CSV local + tabla bitacora_cargas en Supabase)
# ---------------------------------------------------------------------------
def _usuario():
    try:
        return getpass.getuser()
    except Exception:
        return os.getenv("USERNAME", "desconocido")


def registrar(accion, periodo_id, detalle, resultado, nube_ok=True):
    fila = {
        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "usuario": _usuario(),
        "equipo": platform.node(),
        "accion": accion,
        "periodo_id": periodo_id or "",
        "detalle": detalle,
        "resultado": resultado,
    }
    try:
        cfg.ARCHIVO_BITACORA.parent.mkdir(parents=True, exist_ok=True)
        nuevo = not cfg.ARCHIVO_BITACORA.exists()
        with open(cfg.ARCHIVO_BITACORA, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=CAMPOS_BITACORA)
            if nuevo:
                w.writeheader()
            w.writerow(fila)
    except OSError as e:
        print(f"[aviso] No se pudo escribir la bitácora local: {e}", file=sys.stderr)

    if not nube_ok:
        return
    try:
        from src import nube
        if not nube.configurada():
            return
        with nube.conectar() as con, con.cursor() as cur:
            cur.execute("""
                create table if not exists bitacora_cargas (
                    id          bigint generated always as identity primary key,
                    fecha       timestamp not null,
                    usuario     text,
                    equipo      text,
                    accion      text not null,
                    periodo_id  text,
                    detalle     text,
                    resultado   text
                )""")
            cur.execute(
                "insert into bitacora_cargas (fecha, usuario, equipo, accion, periodo_id, detalle, resultado) "
                "values (%s, %s, %s, %s, %s, %s, %s)",
                [fila[c] for c in CAMPOS_BITACORA])
    except Exception as e:
        print(f"[aviso] No se pudo guardar la bitácora en Supabase: {type(e).__name__}", file=sys.stderr)


def _resultado(nube_info):
    return "correcto" if nube_info["estado"] == "actualizado" else "pendiente"


# ---------------------------------------------------------------------------
# Órdenes
# ---------------------------------------------------------------------------
def _procesar(rutas, periodo_arg):
    """Lee y limpia las entradas. Devuelve (df del mes, periodo, cursos de otro mes, archivos)."""
    from src.extraer import extraer_filas, filas_desde_papelitos, leer_entradas, periodo_desde_rutas
    from src.transformar import limpiar

    if periodo_arg:
        _validar_periodo(periodo_arg)
    archivos = []
    for r in rutas:
        p = Path(r)
        if not p.exists():
            raise ErrorUsuario("no_encontrado", f"No se encontró «{r}».")
        archivos += [a for a in (sorted(p.iterdir()) if p.is_dir() else [p])
                     if a.is_file() and a.suffix.lower() in EXTENSIONES]
    if not archivos:
        raise ErrorUsuario("sin_archivos", "La carpeta no tiene reportes de Q10 (.html, .ipynb o .txt).")

    progreso("extraer", 10, "Leyendo los reportes de Q10")
    htmls, lineas = leer_entradas([str(a) for a in archivos])
    filas = extraer_filas(htmls)
    if lineas:
        periodo_pap = periodo_arg or periodo_desde_rutas(rutas)
        if not periodo_pap:
            raise ErrorUsuario("falta_periodo",
                               "Hay papelitos, pero no se sabe de qué mes son. Pon la carpeta con el nombre "
                               "AAAA-MM (por ejemplo 2026-10) o indica el periodo.")
        filas += filas_desde_papelitos(lineas, periodo_pap)
    if not filas:
        raise ErrorUsuario("sin_cursos", "No se encontraron cursos en los reportes.")

    progreso("limpiar", 35, "Estandarizando docentes, aulas y horarios")
    df = limpiar(filas, fecha_extraccion=datetime.now().replace(microsecond=0))
    periodo = periodo_arg or df["periodo_id"].mode()[0]
    _validar_periodo(periodo)
    otros = int((df["periodo_id"] != periodo).sum())
    df = df[df["periodo_id"] == periodo].reset_index(drop=True)
    return df, periodo, otros, archivos


def cmd_detectar(a):
    df, periodo, otros, archivos = _procesar(a.rutas, a.periodo)
    return {
        "periodo_id": periodo,
        "nombre": _nombre_mes(periodo),
        "archivos": len(archivos),
        "cursos": len(df),
        "cursos_otro_mes": otros,
        "ya_existe": _archivo_mes(periodo).exists(),
    }


def cmd_cargar(a, ctx):
    from src.exportar import guardar_historico, guardar_papelitos

    df, periodo, otros, archivos = _procesar(a.rutas, a.periodo)
    ctx["periodo"] = periodo

    progreso("validar", 55, "Revisando registros incompletos")
    resumen = _resumen(df)
    avisos = [{"codigo": r.codigo_curso, "aviso": r.aviso} for r in df[df["aviso"] != ""].itertuples()]
    if resumen["sin_docente"]:
        avisos += [{"codigo": r.codigo_curso, "aviso": "Sin docente asignado"}
                   for r in df[df["sin_docente"]].itertuples()]

    progreso("guardar", 70, "Guardando en el historial")
    anterior = _archivo_mes(periodo)
    reemplazo = anterior.exists()
    respaldo = _a_papelera(anterior, periodo, "reemplazado") if reemplazo else None
    ruta_hist = guardar_historico(df, periodo)
    ruta_pap = guardar_papelitos(df, periodo)

    progreso("subir", 85, "Subiendo a Supabase")
    nube_info = _subir(a.sin_nube)
    progreso("fin", 100, "Listo")

    accion = "Recarga" if reemplazo else "Carga"
    registrar(accion, periodo, f"{resumen['cursos']} cursos · {resumen['alumnos']} alumnos"
              + (" · reemplazó la versión anterior" if reemplazo else ""),
              _resultado(nube_info), nube_ok=not a.sin_nube)
    return {
        "periodo_id": periodo,
        "nombre": _nombre_mes(periodo),
        "archivos": len(archivos),
        "cursos_otro_mes": otros,
        **resumen,
        "avisos": avisos[:200],
        "reemplazo": reemplazo,
        "respaldo_anterior": respaldo.name if respaldo else None,
        "historial": _relativa(ruta_hist),
        "papelitos": _relativa(ruta_pap),
        "nube": nube_info,
    }


def cmd_meses(a):
    meses = []
    for ruta in sorted(cfg.DIR_HISTORICO.glob("cursos_*.csv"), reverse=True):
        pid = ruta.stem.replace("cursos_", "")
        if not RE_PERIODO.fullmatch(pid):
            continue
        df = _leer_csv_mes(ruta)
        cargado = None
        if "fecha_extraccion" in df and df["fecha_extraccion"].notna().any():
            cargado = str(df["fecha_extraccion"].dropna().max())[:16]
        meses.append({"periodo_id": pid, "nombre": _nombre_mes(pid), "cargado": cargado,
                      "archivo": _relativa(ruta), **_resumen(df)})
    return {"meses": meses, "total_cursos": sum(m["cursos"] for m in meses)}


def cmd_borrar(a, ctx):
    _validar_periodo(a.periodo)
    ctx["periodo"] = a.periodo
    ruta = _archivo_mes(a.periodo)
    if not ruta.exists():
        raise ErrorUsuario("no_existe", f"{_nombre_mes(a.periodo)} no está en el historial.")
    resumen = _resumen(_leer_csv_mes(ruta))
    progreso("borrar", 30, "Moviendo el mes a la papelera")
    destino = _a_papelera(ruta, a.periodo, "borrado")
    progreso("subir", 70, "Actualizando Supabase")
    nube_info = _subir(a.sin_nube)
    progreso("fin", 100, "Listo")
    registrar("Borrado", a.periodo, f"{resumen['cursos']} cursos movidos a la papelera",
              _resultado(nube_info), nube_ok=not a.sin_nube)
    return {"periodo_id": a.periodo, "nombre": _nombre_mes(a.periodo), "cursos": resumen["cursos"],
            "papelera_id": destino.name, "nube": nube_info}


def cmd_papelera(a):
    elementos = []
    if cfg.DIR_PAPELERA.exists():
        for ruta in sorted(cfg.DIR_PAPELERA.glob("cursos_*.csv"), reverse=True):
            m = RE_PAPELERA.match(ruta.name)
            if not m:
                continue
            pid, motivo, marca = m.groups()
            fecha = datetime.strptime(marca[:15], "%Y%m%d-%H%M%S").strftime("%Y-%m-%d %H:%M")
            try:
                r = _resumen(_leer_csv_mes(ruta))
            except Exception:
                r = {"cursos": None, "alumnos": None}
            elementos.append({"id": ruta.name, "periodo_id": pid, "nombre": _nombre_mes(pid),
                              "motivo": motivo, "fecha": fecha, "cursos": r["cursos"], "alumnos": r["alumnos"]})
    return {"papelera": elementos}


def cmd_restaurar(a, ctx):
    nombre = Path(a.id).name  # nunca rutas: solo el nombre del archivo dentro de la papelera
    m = RE_PAPELERA.match(nombre)
    origen = cfg.DIR_PAPELERA / nombre
    if not m or not origen.exists():
        raise ErrorUsuario("no_existe", "Ese elemento ya no está en la papelera.")
    pid = m.group(1)
    ctx["periodo"] = pid
    actual = _archivo_mes(pid)
    respaldo = _a_papelera(actual, pid, "reemplazado") if actual.exists() else None
    progreso("restaurar", 30, "Devolviendo el mes al historial")
    cfg.DIR_HISTORICO.mkdir(parents=True, exist_ok=True)
    shutil.move(str(origen), str(actual))
    resumen = _resumen(_leer_csv_mes(actual))
    progreso("subir", 70, "Actualizando Supabase")
    nube_info = _subir(a.sin_nube)
    progreso("fin", 100, "Listo")
    registrar("Restauración", pid, f"{resumen['cursos']} cursos devueltos desde la papelera"
              + (" · la versión que había pasó a la papelera" if respaldo else ""),
              _resultado(nube_info), nube_ok=not a.sin_nube)
    return {"periodo_id": pid, "nombre": _nombre_mes(pid), "cursos": resumen["cursos"],
            "respaldo_anterior": respaldo.name if respaldo else None, "nube": nube_info}


def cmd_reconstruir(a, ctx):
    progreso("subir", 40, "Subiendo todo el historial a Supabase")
    nube_info = _subir(False)
    progreso("fin", 100, "Listo")
    registrar("Reconstrucción", "", f"{nube_info['cursos']} cursos · periodos: "
              f"{', '.join(nube_info['periodos']) or 'ninguno'}", _resultado(nube_info))
    if nube_info["estado"] != "actualizado":
        raise ErrorUsuario("nube_" + nube_info["estado"], nube_info["mensaje"])
    return {"nube": nube_info}


def cmd_bitacora(a):
    filas = []
    if cfg.ARCHIVO_BITACORA.exists():
        with open(cfg.ARCHIVO_BITACORA, newline="", encoding="utf-8-sig") as f:
            filas = list(csv.DictReader(f))
    filas.reverse()
    return {"registros": filas[: a.limite], "total": len(filas)}


def _enmascarar(usuario):
    if "." in usuario:
        base, ref = usuario.split(".", 1)
        return f"{base}.{ref[:4]}" + "•" * max(len(ref) - 4, 4)
    return usuario[:3] + "•" * max(len(usuario) - 3, 4)


def cmd_probar_conexion(a):
    from src import nube
    if not nube.configurada():
        raise ErrorUsuario("no_configurado", f"Falta el archivo .env con los datos de Supabase en {cfg.RAIZ}.")
    info = {"servidor": os.getenv("SUPABASE_HOST"), "puerto": int(os.getenv("SUPABASE_PORT", "5432")),
            "usuario": _enmascarar(os.getenv("SUPABASE_USER", ""))}
    try:
        with nube.conectar() as con, con.cursor() as cur:
            cur.execute("select count(*), count(distinct periodo_id) from fact_cursos")
            cursos, periodos = cur.fetchone()
    except Exception as e:
        raise ErrorUsuario("sin_conexion",
                           "No se pudo conectar con Supabase. Revisa tu internet y los datos del .env. "
                           f"Si el proyecto estuvo una semana sin uso, reactívalo en el panel de Supabase. "
                           f"({type(e).__name__})")
    return {**info, "conectado": True, "cursos_en_nube": cursos, "periodos_en_nube": periodos}


def cmd_info(a):
    env = cfg.RAIZ / ".env"
    return {"version": VERSION, "raiz": str(cfg.RAIZ), "env": str(env), "env_existe": env.exists(),
            "historico": str(cfg.DIR_HISTORICO), "papelera": str(cfg.DIR_PAPELERA),
            "papelitos": str(cfg.DIR_PAPELITOS), "bitacora": str(cfg.ARCHIVO_BITACORA),
            "usuario": _usuario()}


# ---------------------------------------------------------------------------
def crear_parser():
    ap = argparse.ArgumentParser(prog="etl", description="EduData 360 · ETL en modo comando")
    sub = ap.add_subparsers(dest="orden", required=True)

    p = sub.add_parser("detectar"); p.add_argument("rutas", nargs="+"); p.add_argument("--periodo")
    p = sub.add_parser("cargar"); p.add_argument("rutas", nargs="+"); p.add_argument("--periodo")
    p.add_argument("--sin-nube", action="store_true")
    sub.add_parser("meses")
    p = sub.add_parser("borrar"); p.add_argument("periodo"); p.add_argument("--sin-nube", action="store_true")
    sub.add_parser("papelera")
    p = sub.add_parser("restaurar"); p.add_argument("id"); p.add_argument("--sin-nube", action="store_true")
    sub.add_parser("reconstruir")
    p = sub.add_parser("bitacora"); p.add_argument("--limite", type=int, default=500)
    sub.add_parser("probar-conexion")
    sub.add_parser("info")
    return ap


ORDENES = {
    "detectar": cmd_detectar, "meses": cmd_meses, "papelera": cmd_papelera, "bitacora": cmd_bitacora,
    "probar-conexion": cmd_probar_conexion, "info": cmd_info,
}
ORDENES_CON_BITACORA = {  # las que cambian datos: si fallan, también quedan en la bitácora
    "cargar": (cmd_cargar, "Carga"), "borrar": (cmd_borrar, "Borrado"),
    "restaurar": (cmd_restaurar, "Restauración"), "reconstruir": (cmd_reconstruir, "Reconstrucción"),
}


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    salida = sys.stdout
    args = crear_parser().parse_args(argv)
    ctx = {}
    try:
        with contextlib.redirect_stdout(sys.stderr):  # cualquier print suelto no ensucia el JSON
            if args.orden in ORDENES_CON_BITACORA:
                datos = ORDENES_CON_BITACORA[args.orden][0](args, ctx)
            else:
                datos = ORDENES[args.orden](args)
        respuesta, codigo = {"ok": True, **datos}, 0
    except ErrorUsuario as e:
        respuesta, codigo = {"ok": False, "error": e.codigo, "mensaje": e.mensaje}, 1
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        respuesta, codigo = {"ok": False, "error": "interno",
                             "mensaje": f"Error inesperado: {type(e).__name__}: {e}"[:500]}, 1

    if codigo and args.orden in ORDENES_CON_BITACORA and args.orden != "reconstruir":
        with contextlib.redirect_stdout(sys.stderr):
            registrar(ORDENES_CON_BITACORA[args.orden][1], ctx.get("periodo", ""),
                      respuesta["mensaje"][:300], "error", nube_ok=not getattr(args, "sin_nube", False))

    salida.write(json.dumps(_limpio(respuesta), ensure_ascii=False) + "\n")
    salida.flush()
    return codigo


if __name__ == "__main__":
    sys.exit(main())
