"""
Ejecutar:  streamlit run app.py
Requiere el archivo .env con la conexión a Supabase y al menos un usuario
creado con:  python crear_admin.py
"""

import streamlit as st

from src import config as cfg
from src import app_paginas as ap
from src import login, tema, voz_ui

st.set_page_config(page_title=f"{cfg.APP_TITULO} · American English", page_icon="📊", layout="wide")

# (el estilo de la app está en src/tema.py; el del login, en src/login.py)

usuario = st.session_state.get("usuario")
if not usuario:  # «¿Recordarme?»: cookie válida en este navegador
    usuario = login.sesion_recordada()
    if usuario:
        st.session_state["usuario"] = usuario

if not usuario:
    st.navigation([st.Page(ap.pagina_login, title="Iniciar sesión", icon=":material/lock:", url_path="login")],
                  position="hidden").run()
    st.stop()

# --- datos (desde Supabase; se releen solos cuando hay cambios) ---------------------------
try:
    version = ap.version_datos()
    st.session_state["_datos"] = ap.leer_datos(version)
    st.session_state["_version_vista"] = version  # la versión que se está mostrando
except Exception as e:
    st.error("No se pudieron leer los datos de Supabase. Revisa tu conexión y el archivo .env.")
    st.code(f"{type(e).__name__}: {e}")
    if st.button("Cerrar sesión"):
        ap.cerrar_sesion()
    st.stop()

df, periodos, _ = st.session_state["_datos"]
permitidas = cfg.ROLES.get(usuario["rol"], [])

PAGINAS = {
    "resumen": (ap.pagina_resumen, ":material/dashboard:"),
    "ocupacion": (ap.pagina_ocupacion, ":material/groups:"),
    "aulas": (ap.pagina_aulas, ":material/meeting_room:"),
    "docentes": (ap.pagina_docentes, ":material/school:"),
    "tendencias": (ap.pagina_tendencias, ":material/trending_up:"),
    "calidad": (ap.pagina_calidad, ":material/fact_check:"),
}
tablero = [st.Page(f, title=cfg.PAGINAS_APP[k], icon=i, url_path=k) for k, (f, i) in PAGINAS.items() if k in permitidas]
cuenta = [st.Page(ap.pagina_cuenta, title="Mi perfil", icon=":material/person:", url_path="cuenta")]
if "usuarios" in permitidas:
    cuenta.append(st.Page(ap.pagina_usuarios, title="Usuarios y accesos", icon=":material/admin_panel_settings:", url_path="usuarios"))

secciones = {"Dashboard": tablero} if tablero else {}
if "asistente" in permitidas:
    secciones["Análisis"] = [st.Page(ap.pagina_asistente, title=cfg.PAGINAS_APP["asistente"],
                                     icon=":material/smart_toy:", url_path="asistente")]
secciones["Cuenta"] = cuenta
pagina = st.navigation(secciones)

login.escribir_cookie_pendiente()

# periodo seleccionado (el selector está en el encabezado de cada tablero)
if len(periodos):
    ids = list(periodos["periodo_id"])
    if st.session_state.get("periodo") not in ids:
        st.session_state["periodo"] = ids[-1]
    pendiente = st.session_state.pop("_periodo_pendiente", None)  # cambio de mes pedido por voz
    if pendiente in ids:
        st.session_state["periodo"] = st.session_state["_periodo_w"] = pendiente


def _refrescar():
    ap.cargar_datos.clear()
    st.rerun()


# Si el Cargador sube, borra o restaura un mes, la página se actualiza sola (sin recargar el navegador).
@st.fragment(run_every=ap.SEGUNDOS_REVISION)
def _vigilar_datos_nuevos():
    try:
        version = ap.version_datos()
    except Exception:  # sin conexión momentánea: se reintenta en la próxima vuelta
        return
    if st.session_state.get("_version_vista") is None:
        st.session_state["_version_vista"] = version
    elif version != st.session_state["_version_vista"]:
        st.session_state["_version_vista"] = version
        st.session_state["_aviso_datos_nuevos"] = True
        st.rerun(scope="app")


if st.session_state.pop("_aviso_datos_nuevos", False):
    st.toast("Llegaron datos nuevos desde el Cargador: el tablero ya está actualizado.", icon=":material/sync:")


# páginas por clave para los comandos de voz (no se usa url_path: la primera página del menú lo tiene vacío)
claves = [k for k in PAGINAS if k in permitidas] + ["cuenta"] + (["usuarios"] if "usuarios" in permitidas else [])
paginas_por_clave = dict(zip(claves, tablero + cuenta))
if "asistente" in permitidas:
    paginas_por_clave["asistente"] = secciones["Análisis"][0]
voz_ui.configurar(paginas_por_clave, permitidas, list(periodos["periodo_id"]) if len(periodos) else [], _refrescar)
tema.css()
tema.barra_superior(usuario, pagina_perfil=cuenta[0])
tema.barra_lateral(len(periodos), len(df), _refrescar)
tema.reiniciar_tarjetas()
_vigilar_datos_nuevos()

if not len(df) and pagina.url_path in PAGINAS:
    st.info("Todavía no hay datos en Supabase. Ejecuta main.py para cargar los meses.")
else:
    pagina.run()

