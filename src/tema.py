"""Estilo visual de la app (después del inicio de sesión): encabezado, barra lateral, tarjetas y títulos.

Solo cambia la apariencia. Las páginas, los roles y sus funciones siguen igual.
Colores: azul marino #0f2557, naranja #f57c1f, azul #1d6fd8, fondo #f6f7f9.
"""

import base64

import streamlit as st

from . import config as cfg
from . import voz_ui
from .login import _imagen, cerrar_sesion

MARINO = "#0f2557"
NARANJA = "#f57c1f"
AZUL = "#1d6fd8"
ALTO_ENCABEZADO = 112

_contador = {"n": 0}


def _b64svg(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


_FONDO_ARRIBA = _b64svg(
    "<svg xmlns='http://www.w3.org/2000/svg' width='420' height='300'>"
    "<circle cx='400' cy='40' r='170' fill='none' stroke='#eceef2' stroke-width='60'/></svg>")
_FONDO_ABAJO = _b64svg(
    "<svg xmlns='http://www.w3.org/2000/svg' width='360' height='280'>"
    "<circle cx='350' cy='300' r='160' fill='none' stroke='#eceef2' stroke-width='60'/></svg>")
_SIDEBAR_CIRCULO = _b64svg(
    "<svg xmlns='http://www.w3.org/2000/svg' width='170' height='130'>"
    f"<circle cx='-10' cy='160' r='160' fill='{NARANJA}'/></svg>")
_CALENDARIO = _b64svg(
    "<svg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' "
    f"stroke='{MARINO}' stroke-width='1.8'><rect x='3.5' y='5' width='17' height='15' rx='2'/>"
    "<path d='M3.5 10h17M8 3v4M16 3v4'/></svg>")


# ---------------------------------------------------------------------------
# Tarjetas: st.container con borde y una clave para darle el estilo blanco
# ---------------------------------------------------------------------------
def reiniciar_tarjetas():
    _contador["n"] = 0


def tarjeta(**kwargs):
    """Contenedor blanco con sombra (reemplaza a st.container(border=True))."""
    _contador["n"] += 1
    return st.container(border=True, key=f"tarjeta_{_contador['n']}", **kwargs)


# ---------------------------------------------------------------------------
# Títulos de página y selector de periodo
# ---------------------------------------------------------------------------
def _al_cambiar_periodo():
    st.session_state["periodo"] = st.session_state["_periodo_w"]


def encabezado(titulo, subtitulo="", periodo=False):
    """Título con la barra naranja, subtítulo y (opcional) el selector de periodo a la derecha."""
    texto = f'<div class="ae-titulo"><h1>{titulo}</h1><p>{subtitulo}</p></div>'
    datos = st.session_state.get("_datos")
    if not periodo or not datos or not len(datos[1]):
        st.markdown(texto, unsafe_allow_html=True)
        return
    per = datos[1]
    ids = list(per["periodo_id"])[::-1]
    nombres = dict(zip(per["periodo_id"], per["nombre"]))
    actual = st.session_state.get("periodo")
    if st.session_state.get("_periodo_w") not in ids:
        st.session_state["_periodo_w"] = actual if actual in ids else ids[0]
    c1, c2 = st.columns([4, 1.1], vertical_alignment="center")
    c1.markdown(texto, unsafe_allow_html=True)
    with c2, st.container(key="sel_periodo"):
        st.selectbox("Periodo", ids, key="_periodo_w", format_func=lambda p: nombres.get(p, p),
                     on_change=_al_cambiar_periodo, label_visibility="collapsed")


# ---------------------------------------------------------------------------
# Encabezado superior (logos + bienvenida + menú del usuario)
# ---------------------------------------------------------------------------
def _iniciales(nombre):
    partes = [p for p in (nombre or "?").split() if p]
    return (partes[0][0] + (partes[1][0] if len(partes) > 1 else "")).upper()


@st.dialog("Ayuda")
def dialogo_ayuda():
    u = st.session_state.get("usuario", {})
    paginas = [cfg.PAGINAS_APP.get(p, "Usuarios y accesos") for p in cfg.ROLES.get(u.get("rol"), [])]
    st.markdown(
        f"Tu rol **{u.get('rol', '')}** puede ver: {', '.join(paginas)}.\n\n"
        "- **Periodo:** el selector de la esquina superior derecha de cada tablero cambia el mes que se muestra.\n"
        "- **Actualizar datos** (barra lateral) vuelve a leer la base de datos; úsalo después de cargar un mes nuevo.\n"
        "- **Mi perfil:** cambia tu contraseña y registra o borra tu rostro para ingresar con la cámara.\n"
        "- **Micrófono** (botón naranja, arriba): di «abrir docentes», «cambiar a septiembre», «mes anterior» o "
        "«ir a mi perfil». Si haces una pregunta, la responde el Asistente IA (si tu rol lo tiene).\n"
        "- Si no puedes ver una página o olvidaste tu contraseña, pide ayuda al Administrador.")


def barra_superior(usuario, pagina_perfil):
    logos = [i for i in (_imagen(n, 300) for n in cfg.LOGIN_LOGOS) if i]
    html_logos = '<span class="ae-sep"></span>'.join(f'<img src="{i}" alt="logo">' for i in logos) or \
        '<div class="ae-marca">AE</div>'
    st.markdown(f"""
<div class="ae-top">
  <div class="ae-logos">{html_logos}</div>
  <div class="ae-bienvenida"><div class="t1">Le damos la bienvenida a</div>
    <div class="t2">{cfg.APP_TITULO}</div><div class="t3">{cfg.APP_LEMA}</div></div>
</div>""", unsafe_allow_html=True)

    voz_ui.mostrar_avisos()
    with st.container(key="menu_usuario", horizontal=True, vertical_alignment="center", gap="small"):
        voz_ui.boton_microfono()
        st.markdown(f'<div class="ae-avatar">{_iniciales(usuario["nombre"])}</div>', unsafe_allow_html=True)
        with st.popover(usuario["nombre"], key="pop_usuario"):
            st.markdown(f'<div class="ae-menu-cab"><div class="ae-avatar">{_iniciales(usuario["nombre"])}</div>'
                        f'<div><b>{usuario["nombre"]}</b><span>{usuario["usuario"]} · {usuario["rol"]}</span></div></div>',
                        unsafe_allow_html=True)
            if st.button("Mi perfil", icon=":material/person:", key="menu_perfil", type="tertiary", width="stretch"):
                st.switch_page(pagina_perfil)
            if st.button("Ayuda", icon=":material/help:", key="menu_ayuda", type="tertiary", width="stretch"):
                dialogo_ayuda()
            st.divider()
            if st.button("Cerrar sesión", icon=":material/logout:", key="menu_salir", type="tertiary", width="stretch"):
                cerrar_sesion()


def barra_lateral(n_meses, n_registros, refrescar):
    with st.sidebar:
        if st.button("Actualizar datos", icon=":material/sync:", key="lat_actualizar", type="tertiary",
                     width="stretch", help="Vuelve a leer los datos de Supabase"):
            refrescar()
        if st.button("Cerrar sesión", icon=":material/logout:", key="lat_salir", type="tertiary", width="stretch"):
            cerrar_sesion()


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------
def css():
    A = ALTO_ENCABEZADO
    st.markdown(f"""
<style>
.stApp {{ background-color: #f6f7f9; background-image: url("{_FONDO_ARRIBA}"), url("{_FONDO_ABAJO}");
          background-repeat: no-repeat; background-position: right top, right bottom; background-attachment: fixed; }}
[data-testid="stMain"], [data-testid="stAppViewContainer"] {{ background: transparent; }}
[data-testid="stHeader"] {{ background: transparent; pointer-events: none; z-index: 1000; }}
[data-testid="stHeader"] * {{ pointer-events: auto; }}
[data-testid="stExpandSidebarButton"] {{ position: fixed; top: 34px; left: 10px; z-index: 1001; }}
[data-testid="stExpandSidebarButton"], [data-testid="stExpandSidebarButton"] span {{ color: {MARINO}; }}
[data-testid="stToolbar"] {{ background: transparent; }}
[data-testid="stMainMenu"], [data-testid="stToolbarActions"], [data-testid="stAppDeployButton"], [data-testid="stStatusWidget"] {{ display: none; }}
.block-container {{ padding-top: {A + 26}px; padding-bottom: 2rem; max-width: 1500px; }}
/* ---- encabezado fijo ---- */
.ae-top {{ position: fixed; top: 0; left: 0; right: 0; height: {A}px; z-index: 990; display: flex; align-items: center;
           gap: 26px; padding: 0 34px 0 56px; background: rgba(255,255,255,.96); backdrop-filter: blur(6px); }}
.ae-top::after {{ content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 2px;
                  background: linear-gradient(90deg, rgba(245,124,31,0) 12%, {NARANJA} 30%, {NARANJA} 60%, rgba(245,124,31,0) 82%); }}
.ae-logos {{ display: flex; align-items: center; gap: 22px; padding-right: 26px; border-right: 2px solid {NARANJA}; height: 70px; }}
.ae-logos img {{ height: 66px; display: block; }}
.ae-sep {{ width: 1px; height: 64px; background: #cfd3da; }}
.ae-marca {{ width: 56px; height: 56px; border-radius: 12px; background: #e3161b; color: #fff; display: grid; place-items: center; font-weight: 700; }}
.ae-bienvenida {{ color: {MARINO}; line-height: 1.25; }}
.ae-bienvenida .t1 {{ font-size: 15px; }}
.ae-bienvenida .t2 {{ font-size: 26px; font-weight: 700; letter-spacing: -.3px; }}
.ae-bienvenida .t3 {{ font-size: 15px; color: #374151; }}
.st-key-menu_usuario {{ position: fixed; top: 30px; right: 34px; z-index: 995; width: auto !important;
                         align-items: center !important; height: 52px; }}
.st-key-menu_usuario > div {{ height: 52px; display: flex; flex-direction: column; justify-content: center;
                               margin: 0 !important; }}
.st-key-menu_usuario > [data-testid="stElementContainer"] * {{ margin: 0 !important; }}
.ae-avatar {{ width: 50px; height: 50px; border-radius: 50%; background: linear-gradient(135deg, {MARINO}, {AZUL});
              color: #fff; display: grid; place-items: center; font-weight: 700; font-size: 17px;
              box-shadow: 0 0 0 3px #fff, 0 2px 10px rgba(15,37,87,.25); }}
.st-key-pop_usuario button {{ border: 0; background: transparent !important; box-shadow: none; padding: 4px 6px; }}
.st-key-pop_usuario button p {{ font-weight: 600; font-size: 15px; color: {MARINO}; }}
[data-testid="stPopoverBody"] {{ border-radius: 16px; padding: 14px 10px; min-width: 270px; background: #fff;
    box-shadow: 0 10px 34px rgba(15,37,87,.16); border: 0; }}
[data-testid="stPopoverBody"] [data-testid="stBaseButton-tertiary"] > div {{ justify-content: flex-start; width: 100%; gap: 10px; }}
.ae-menu-cab {{ display: flex; gap: 12px; align-items: center; padding: 2px 8px 10px; }}
.ae-menu-cab span {{ display: block; font-size: 12.5px; color: #6b7280; }}
.ae-menu-cab b {{ color: {MARINO}; font-size: 15.5px; }}
[data-testid="stPopoverBody"] [data-testid="stBaseButton-tertiary"] {{ justify-content: flex-start; padding: 9px 12px;
    border-radius: 10px; color: {MARINO}; }}
[data-testid="stPopoverBody"] [data-testid="stBaseButton-tertiary"]:hover {{ background: #fff1e6; color: {NARANJA}; }}
[data-testid="stPopoverBody"] hr {{ margin: 6px 0; }}
.st-key-pop_mic button {{ width: 48px; height: 48px; min-height: 0; border-radius: 50%; padding: 0; border: 0;
    background: {NARANJA}; box-shadow: 0 4px 14px rgba(245,124,31,.4); justify-content: center; }}
.st-key-pop_mic button:hover {{ background: #df6a0f; }}
.st-key-pop_mic button p, .st-key-pop_mic button > div > div:last-child {{ display: none; }}
.st-key-pop_mic button [data-testid="stIconMaterial"] {{ color: #fff; font-size: 26px; }}
/* ---- barra lateral ---- */
[data-testid="stSidebar"] {{ top: {A}px; height: calc(100vh - {A}px) !important; border-top-right-radius: 26px;
    background: {MARINO} url("{_SIDEBAR_CIRCULO}") no-repeat left bottom; border: 0; }}
[data-testid="stSidebar"] > div {{ background: transparent; }}
[data-testid="stSidebarHeader"] {{ height: 18px; min-height: 0; padding: 0; }}
[data-testid="stSidebarContent"] {{ padding-top: 0; padding-bottom: 120px; }}
[data-testid="stSidebarNav"] a [data-testid="stIconMaterial"] {{ font-size: 22px; color: #fff; }}
[data-testid="stSidebarNav"] a {{ padding: 8px 14px; margin: 0 10px; border-radius: 14px; gap: 10px; }}
[data-testid="stSidebarNav"] a span {{ color: #fff !important; font-size: 15.5px; font-weight: 500; }}
[data-testid="stSidebarNav"] a:hover {{ background: rgba(255,255,255,.08); }}
[data-testid="stSidebarNav"] a[aria-current="page"] {{ background: {NARANJA}; box-shadow: 0 6px 16px rgba(245,124,31,.35); }}
[data-testid="stSidebarNav"] a[aria-current="page"] span {{ font-weight: 600; }}
[data-testid="stNavSectionHeader"], [data-testid="stNavSectionHeader"] * {{ color: rgba(255,255,255,.5) !important;
    font-size: 11.5px !important; letter-spacing: .8px; text-transform: uppercase; }}
.ae-lateral-sep {{ height: 1px; background: rgba(255,255,255,.15); margin: 4px 10px 6px; }}
[data-testid="stSidebar"] [data-testid="stBaseButton-tertiary"] {{ justify-content: flex-start; padding: 10px 14px;
    margin: 0 10px; width: calc(100% - 20px); border-radius: 14px; color: #fff; }}
[data-testid="stSidebar"] [data-testid="stBaseButton-tertiary"] > div {{ justify-content: flex-start; width: 100%; gap: 10px; }}
[data-testid="stSidebar"] [data-testid="stBaseButton-tertiary"] p {{ color: #fff; font-size: 15.5px; font-weight: 500; }}
[data-testid="stSidebar"] [data-testid="stBaseButton-tertiary"] [data-testid="stIconMaterial"] {{ color: #fff; }}
[data-testid="stSidebar"] [data-testid="stBaseButton-tertiary"]:hover {{ background: rgba(255,255,255,.08); }}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{ color: rgba(255,255,255,.55) !important; padding: 0 24px; }}
/* ---- títulos de página ---- */
.ae-titulo h1 {{ font-size: 34px; font-weight: 700; color: {MARINO}; margin: 0; padding: 0 0 0 16px;
                 border-left: 5px solid {NARANJA}; line-height: 1.15; letter-spacing: -.4px; }}
.ae-titulo p {{ font-size: 16.5px; color: #374151; margin: 4px 0 6px 21px; }}
.st-key-sel_periodo [data-testid="stSelectbox"] div[role="group"] {{ background: #fff url("{_CALENDARIO}") no-repeat 16px center;
    padding-left: 34px; border-radius: 14px; border: 1px solid #e1e4ea; min-height: 50px; box-shadow: 0 2px 8px rgba(15,37,87,.05); }}
.st-key-sel_periodo input {{ font-weight: 600; color: {MARINO}; background: transparent; }}
/* ---- tarjetas ---- */
[class*="st-key-tarjeta_"] {{ background: #fff; border: 0 !important; border-radius: 18px;
    box-shadow: 0 4px 22px rgba(15,37,87,.06); padding: 20px 22px; }}
[class*="st-key-tarjeta_"] > [data-testid="stVerticalBlock"] {{ border: 0; padding: 0; }}
.card-h {{ background: none; color: {MARINO}; font-weight: 700; font-size: 19px; padding: 0 0 0 12px; border-radius: 0;
           border-left: 4px solid {NARANJA}; margin: 2px 0 12px; line-height: 1.2; }}
/* ---- KPI (st.metric) ---- */
[data-testid="stColumn"] {{ container-type: inline-size; }}
[data-testid="stMetric"] {{ position: relative; background: #fff; border: 0 !important; border-radius: 18px;
    box-shadow: 0 4px 22px rgba(15,37,87,.06); padding: 16px; min-height: 124px; }}
[data-testid="stMetricIcon"] {{ position: absolute; left: 16px; top: 16px; width: 46px; height: 46px; border-radius: 13px;
    background: {MARINO}; color: #fff; display: grid; place-items: center; font-size: 26px !important; }}
[data-testid="stColumn"]:nth-child(even) [data-testid="stMetricIcon"] {{ background: {NARANJA}; }}
[data-testid="stMetricLabel"] > div > span:first-child {{ width: 0; min-width: 0; margin: 0; overflow: visible; }}
[data-testid="stMetricLabel"] {{ min-height: 46px; padding-left: 58px; }}
[data-testid="stMetricLabel"] p {{ font-size: 14.5px; font-weight: 600; color: {MARINO}; white-space: normal; line-height: 1.25; }}
[data-testid="stMetricValue"] p, [data-testid="stMetricValue"] {{ font-size: 30px; font-weight: 700; color: {MARINO}; }}
[data-testid="stMetricDelta"] {{ background: none !important; padding: 0; }}
[data-testid="stMetricDelta"] p {{ font-weight: 600; font-size: 13px; }}
[data-testid="stMetricDeltaDescription"] p {{ font-size: 12.5px; color: #374151; }}
[data-testid="stMetric"] > div:last-child:has([data-testid="stMetricChart"]) {{ height: 38px; margin-top: 8px; }}
@container (min-width: 340px) {{
  [data-testid="stMetric"] {{ padding: 20px 150px 18px 90px; }}
  [data-testid="stMetricIcon"] {{ width: 58px; height: 58px; left: 18px; top: 22px; font-size: 32px !important; border-radius: 15px; }}
  [data-testid="stMetricLabel"] {{ padding-left: 0; min-height: 0; }}
  [data-testid="stMetric"] > div:last-child:has([data-testid="stMetricChart"]) {{ display: block; position: absolute;
      right: 16px; top: 24px; width: 124px; height: 70px; }}
}}
[data-testid="stColumn"]:nth-child(odd) [data-testid="stMetricChart"] .mark-area path {{ fill: rgba(29,111,216,.14) !important; stroke: none !important; }}
[data-testid="stColumn"]:nth-child(odd) [data-testid="stMetricChart"] .mark-line path {{ stroke: {AZUL} !important; }}
[data-testid="stColumn"]:nth-child(even) [data-testid="stMetricChart"] .mark-area path {{ fill: rgba(245,124,31,.16) !important; stroke: none !important; }}
[data-testid="stColumn"]:nth-child(even) [data-testid="stMetricChart"] .mark-line path {{ stroke: {NARANJA} !important; }}
/* ---- Mi perfil ---- */
.ae-perfil {{ display: flex; flex-direction: column; align-items: center; text-align: center; padding: 10px 0 6px; }}
.ae-avatar.grande {{ width: 150px; height: 150px; font-size: 52px; box-shadow: 0 0 0 6px #fff, 0 6px 24px rgba(15,37,87,.25);
                     margin-bottom: 18px; }}
.ae-perfil .nombre {{ font-size: 21px; font-weight: 700; color: {MARINO}; }}
.ae-perfil .rol {{ font-size: 15px; color: #374151; margin: 2px 0 14px; }}
.ae-perfil .estado {{ font-size: 13px; padding: 6px 14px; border-radius: 999px; background: #eef0f4; color: #4b5563; }}
.ae-perfil .estado.on {{ background: #e7f6ec; color: #1b873f; }}
[class*="st-key-perfil_"] [data-baseweb="input"] {{ border-radius: 14px; background: #f3f4f7; border-color: #e5e7eb; min-height: 50px; }}
[class*="st-key-perfil_"] input:disabled {{ color: {MARINO}; -webkit-text-fill-color: {MARINO}; font-size: 15.5px; }}
/* ---- pestañas tipo píldora y botones principales ---- */
.st-key-perfil_tabs [role="tablist"] {{ background: #fff; border-radius: 999px; padding: 4px; width: fit-content;
    box-shadow: 0 4px 18px rgba(15,37,87,.06); gap: 4px; border: 0; }}
.stTabs [data-testid="stTab"] {{ border-radius: 999px; padding: 10px 24px; }}
.stTabs [data-testid="stTab"] p {{ font-size: 15.5px; }}
.stTabs [data-testid="stTab"][aria-selected="true"] {{ background: {NARANJA}; }}
.stTabs [data-testid="stTab"][aria-selected="true"] p {{ color: #fff; font-weight: 600; }}
.stTabs [role="tablist"] .react-aria-SelectionIndicator {{ display: none; }}
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {{ border-radius: 14px; font-weight: 600; }}
@media (max-width: 760px) {{
  .ae-top {{ padding: 0 12px 0 56px; gap: 12px; }}
  .ae-logos img {{ height: 42px; }} .ae-logos {{ gap: 10px; padding-right: 12px; height: 48px; }}
  .ae-bienvenida .t1, .ae-bienvenida .t3 {{ display: none; }} .ae-bienvenida .t2 {{ font-size: 17px; }}
  .st-key-menu_usuario {{ top: 30px; right: 10px; }}
  .st-key-menu_usuario > .st-key-pop_usuario, .st-key-menu_usuario > [data-testid="stElementContainer"] {{ display: none; }}
  .st-key-pop_mic button {{ width: 42px; height: 42px; }}
  .ae-titulo h1 {{ font-size: 26px; }}
}}
</style>""", unsafe_allow_html=True)
