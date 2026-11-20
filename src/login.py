"""Página de inicio de sesión: usuario y contraseña, «¿Recordarme?» y ventana de reconocimiento facial."""

import base64
import hashlib
import hmac
import io
import os
import time
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from . import config as cfg
from . import rostros, seguridad

_camara = components.declare_component("camara_rostro", path=str(Path(__file__).parent / "componentes" / "camara_rostro"))

COOKIE = "ae_recordar"
NARANJA = "#f57c1f"


# ---------------------------------------------------------------------------
# Imágenes (carpeta assets/)
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def _imagen(nombre, ancho_max=1400):
    """Archivo de assets/ como data URI (JPEG o PNG reducido). None si no existe."""
    ruta = cfg.DIR_ASSETS / nombre
    if not ruta.exists():
        return None
    from PIL import Image
    im = Image.open(ruta)
    im.thumbnail((ancho_max, ancho_max))
    buf = io.BytesIO()
    if im.mode in ("RGBA", "LA", "P"):
        im.save(buf, "PNG", optimize=True)
        tipo = "png"
    else:
        im.convert("RGB").save(buf, "JPEG", quality=88)
        tipo = "jpeg"
    return f"data:image/{tipo};base64,{base64.b64encode(buf.getvalue()).decode()}"


def _logos(alto=58):
    imgs = [_imagen(n, 300) for n in cfg.LOGIN_LOGOS]
    imgs = [i for i in imgs if i]
    if not imgs:
        return '<div class="brand-mark">AE</div>'
    sep = '<span class="lg-sep"></span>'
    return sep.join(f'<img src="{i}" style="height:{alto}px" alt="logo">' for i in imgs)


# ---------------------------------------------------------------------------
# «¿Recordarme?»: token firmado guardado en una cookie del navegador
# ---------------------------------------------------------------------------
def _secreto():
    from .nube import _cargar_env
    _cargar_env()
    base = os.getenv("APP_SECRET") or ("academia-bi|" + os.getenv("SUPABASE_PASSWORD", ""))
    return hashlib.sha256(base.encode()).digest()


def crear_token(usuario):
    vence = int(time.time()) + cfg.RECORDAR_DIAS * 86400
    datos = f"{usuario}|{vence}"
    firma = hmac.new(_secreto(), datos.encode(), hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{datos}|{firma}".encode()).decode()


def leer_token(token):
    """Usuario del token si la firma es válida y no venció; si no, None."""
    try:
        usuario, vence, firma = base64.urlsafe_b64decode(token.encode()).decode().split("|")
    except Exception:
        return None
    esperada = hmac.new(_secreto(), f"{usuario}|{vence}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(firma, esperada) or int(vence) < time.time():
        return None
    return usuario


def _cookie_js(token):
    """Escribe (o borra, si token es None) la cookie de «¿Recordarme?» en el navegador."""
    if token:
        valor = f"{COOKIE}={token}; max-age={cfg.RECORDAR_DIAS * 86400}; path=/; SameSite=Strict"
    else:
        valor = f"{COOKIE}=; max-age=0; path=/; SameSite=Strict"
    st.html(f"<script>document.cookie = {valor!r};</script>", unsafe_allow_javascript=True)


def sesion_recordada():
    """Al abrir la app: si el navegador tiene una cookie válida, entra sin pedir la contraseña."""
    if st.session_state.get("_salio") or st.session_state.get("_cookie_revisada"):
        return None
    st.session_state["_cookie_revisada"] = True
    token = st.context.cookies.get(COOKIE)
    usuario = leer_token(token) if token else None
    if not usuario:
        return None
    try:
        u = seguridad.obtener_usuario(usuario)
    except Exception:
        return None
    if u:
        seguridad.registrar_acceso(u["usuario"], "recordado", True)
    return u


def escribir_cookie_pendiente():
    """Se llama en cada página: guarda la cookie si el usuario marcó «¿Recordarme?»."""
    token = st.session_state.pop("_cookie_nueva", None)
    if token:
        _cookie_js(token)


# ---------------------------------------------------------------------------
# Entrar y salir
# ---------------------------------------------------------------------------
def _entrar(usuario, recordar=False):
    st.session_state["usuario"] = usuario
    for k in ("fallos", "fallos_rostro", "_rostro", "_salio"):
        st.session_state.pop(k, None)
    if recordar:
        st.session_state["_cookie_nueva"] = crear_token(usuario["usuario"])
    st.rerun()


def cerrar_sesion():
    for k in list(st.session_state.keys()):
        del st.session_state[k]
    st.session_state["_salio"] = True          # que la cookie no vuelva a abrir la sesión
    st.session_state["_borrar_cookie"] = True
    st.rerun()


# ---------------------------------------------------------------------------
# Ventanas emergentes
# ---------------------------------------------------------------------------
@st.dialog(" ", width="small")
def dialogo_rostro():
    est = st.session_state.setdefault("_rostro", {"intento": 0, "mensaje": "", "ultimo": None})
    bloqueado_seg = st.session_state.get("rostro_bloqueado_hasta", 0) - time.time()
    if bloqueado_seg > 0 and not est["mensaje"]:
        est["mensaje"] = f"Demasiados intentos. Espera {int(bloqueado_seg) + 1} segundos o usa tu contraseña."

    valor = _camara(
        logo1=_imagen(cfg.LOGIN_LOGOS[0], 300) if cfg.LOGIN_LOGOS else None,
        logo2=_imagen(cfg.LOGIN_LOGOS[1], 300) if len(cfg.LOGIN_LOGOS) > 1 else None,
        intento=est["intento"], mensaje=est["mensaje"], bloqueado=bloqueado_seg > 0,
        segundos=cfg.ROSTRO_SEGUNDOS, mp_bundle=cfg.MP_BUNDLE, mp_wasm=cfg.MP_WASM, mp_modelo=cfg.MP_MODELO,
        key="camara_rostro", default=None)

    if not valor or valor.get("id") == est["ultimo"]:
        return
    est["ultimo"] = valor["id"]
    if valor.get("accion") == "cancelar":
        st.session_state.pop("_rostro", None)
        st.rerun()  # cierra la ventana
    if valor.get("accion") != "foto":
        return

    try:
        u, _ = rostros.identificar(base64.b64decode(valor["imagen"]))
        mensaje = "No te reconocimos. Mira de frente con buena luz." if not u else ""
    except rostros.ErrorRostro as e:
        u, mensaje = None, str(e)
    except Exception as e:
        u, mensaje = None, f"No se pudo usar el reconocimiento facial ({type(e).__name__}). Usa tu contraseña."
    seguridad.registrar_acceso(u["usuario"] if u else None, "rostro", bool(u))
    if u:
        _entrar(u)  # cierra la ventana y abre el dashboard

    fallos = st.session_state.get("fallos_rostro", 0) + 1
    st.session_state["fallos_rostro"] = fallos
    if fallos >= cfg.INTENTOS_MAXIMOS:
        st.session_state["rostro_bloqueado_hasta"] = time.time() + 60
        st.session_state["fallos_rostro"] = 0
        mensaje = "Demasiados intentos fallidos. Espera 60 segundos o usa tu contraseña."
    est["intento"] += 1
    est["mensaje"] = mensaje
    st.rerun(scope="fragment")  # la ventana muestra el mensaje y vuelve a intentar


@st.dialog("¿Olvidaste tu contraseña?")
def dialogo_olvide():
    st.markdown(
        "Por seguridad, la contraseña solo la puede restablecer un **Administrador**.\n\n"
        "1. Pídele que entre a **Usuarios y accesos → Editar usuario**.\n"
        "2. Que escriba una contraseña nueva y te la comunique.\n"
        "3. Luego cámbiala por una tuya en **Mi cuenta**.\n\n"
        "Tu usuario suele ser la inicial de tu nombre y tu primer apellido, por ejemplo `jvasquez`.")


@st.dialog("Ayuda para iniciar sesión")
def dialogo_ayuda():
    st.markdown(
        f"- **Usuario:** en minúsculas y sin tildes (por ejemplo `jvasquez`).\n"
        f"- **Contraseña:** distingue mayúsculas y minúsculas. Tras {cfg.INTENTOS_MAXIMOS} intentos fallidos "
        f"se bloquea 60 segundos.\n"
        f"- **Rostro:** primero ingresa con tu contraseña y registra tu rostro en **Mi cuenta**. En la ventana, "
        f"mantén el rostro quieto {cfg.ROSTRO_SEGUNDOS} segundos; si te mueves, el conteo empieza de nuevo.\n"
        f"- **Cámara:** si no se activa, permite el acceso desde el ícono junto a la dirección del navegador.\n"
        f"- **¿Recordarme?:** mantiene la sesión abierta {cfg.RECORDAR_DIAS} días en ese navegador. "
        f"No lo marques en computadoras compartidas.")


@st.dialog("Términos y condiciones de uso", width="medium")
def dialogo_terminos():
    st.markdown(
        "Esta plataforma es un **proyecto académico** de inteligencia de negocios para el Instituto Cultural "
        "American English. Muestra información agregada de cursos, aulas, horarios y docentes.\n\n"
        "**Datos personales (Ley N.° 29733):**\n"
        "- Las contraseñas se guardan cifradas; nadie puede leerlas.\n"
        "- El reconocimiento facial es **opcional** y requiere tu consentimiento. No se guardan fotos: solo "
        "una huella numérica de 128 valores que no permite reconstruir tu imagen.\n"
        "- Puedes eliminar tu rostro registrado en cualquier momento desde **Mi cuenta**.\n"
        "- Cada inicio de sesión queda registrado para fines de seguridad.\n\n"
        "El acceso es personal. No compartas tu usuario ni tu contraseña.")


# ---------------------------------------------------------------------------
# Página
# ---------------------------------------------------------------------------
def _svg(contenido, color, tam=22):
    return (f'<svg width="{tam}" height="{tam}" viewBox="0 0 24 24" fill="{color}" aria-hidden="true">'
            f'{contenido}</svg>')


ICONO_GRUPO = ('<path d="M16 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm-8 0a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm0 2c-2.7 0-8 1.3-8 4v2'
               'h16v-2c0-2.7-5.3-4-8-4Zm8 0c-.3 0-.7 0-1.1.1 1.2.9 2.1 2.1 2.1 3.9v2h7v-2c0-2.7-5.3-4-8-4Z"/>')
ICONO_ENGRANAJE = ('<path d="M19.4 13a7.6 7.6 0 0 0 0-2l2.1-1.6-2-3.5-2.5 1a7.4 7.4 0 0 0-1.7-1L15 3.3h-4l-.4 2.6'
                   'a7.4 7.4 0 0 0-1.7 1l-2.5-1-2 3.5L6.6 11a7.6 7.6 0 0 0 0 2l-2.1 1.6 2 3.5 2.5-1c.5.4 1.1.7 '
                   '1.7 1l.4 2.6h4l.4-2.6c.6-.3 1.2-.6 1.7-1l2.5 1 2-3.5L19.4 13ZM13 15.5a3.5 3.5 0 1 1 0-7 3.5 3.5'
                   ' 0 0 1 0 7Z"/>')
ICONO_ESCUDO = ('<path d="M12 2 4 5v6c0 5 3.4 9.7 8 11 4.6-1.3 8-6 8-11V5l-8-3Zm-1.2 14.2L7 12.4l1.4-1.4 2.4 2.4 '
                '4.8-4.8 1.4 1.4-6.2 6.2Z"/>')

def _b64svg(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


_FONDO_USUARIO = _b64svg("<svg xmlns='http://www.w3.org/2000/svg' width='20' height='20' "
                  "viewBox='0 0 24 24' fill='none' stroke='#14213d' stroke-width='1.8'><circle cx='12' cy='8' "
                  "r='4'/><path d='M4 21c0-4 3.6-6 8-6s8 2 8 6'/></svg>")
_FONDO_CANDADO = _b64svg("<svg xmlns='http://www.w3.org/2000/svg' width='20' height='20' "
                  "viewBox='0 0 24 24' fill='none' stroke='#14213d' stroke-width='1.8'><rect x='5' y='10' "
                  "width='14' height='11' rx='2'/><path d='M8 10V7a4 4 0 0 1 8 0v3'/><circle cx='12' cy='15.5' "
                  "r='1.2' fill='#14213d'/></svg>")


_DECO_ARRIBA = _b64svg(
    "<svg xmlns='http://www.w3.org/2000/svg' width='460' height='320'>"
    "<circle cx='420' cy='40' r='175' fill='none' stroke='#eceef2' stroke-width='70'/>"
    f"<circle cx='395' cy='-30' r='135' fill='{NARANJA}'/></svg>")
_DECO_IZQ = _b64svg(
    "<svg xmlns='http://www.w3.org/2000/svg' width='320' height='470'>"
    "<circle cx='-70' cy='225' r='180' fill='#eceef2'/>"
    f"<circle cx='-10' cy='490' r='150' fill='{NARANJA}'/></svg>")
_DECO_DER = _b64svg(
    "<svg xmlns='http://www.w3.org/2000/svg' width='340' height='260'>"
    "<circle cx='330' cy='290' r='150' fill='none' stroke='#eceef2' stroke-width='60'/></svg>")


def _css():
    st.markdown(f"""
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
.stApp {{ background-color: #f6f7f9; background-image: url("{_DECO_ARRIBA}"), url("{_DECO_IZQ}"), url("{_DECO_DER}");
          background-repeat: no-repeat; background-position: right top, left bottom, right bottom;
          background-attachment: fixed; }}
[data-testid="stMain"], [data-testid="stAppViewContainer"] {{ background: transparent; }}
.stApp, .stApp input, .stApp button, .stApp p, .stApp label {{ font-family: Inter, "Source Sans Pro", sans-serif; }}
[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ max-width: 1320px; padding: 1.2rem 2.5rem 1rem; position: relative; z-index: 1; }}
.lg-head {{ display: flex; align-items: center; gap: 22px; padding: 4px 0 18px; }}
.lg-head img {{ display: block; }}
.lg-sep {{ display: inline-block; width: 1px; height: 64px; background: #cfd3da; }}
.lg-logos {{ display: flex; align-items: center; gap: 22px; padding-right: 22px; border-right: 2px solid {NARANJA}; }}
.lg-bienvenida {{ color: #14213d; line-height: 1.35; }}
.lg-bienvenida .t1 {{ font-size: 16px; }}
.lg-bienvenida .t2 {{ font-size: 19px; font-weight: 700; letter-spacing: .2px; }}
.lg-bienvenida .t3 {{ font-size: 14px; color: #4b5563; }}
.lg-linea {{ height: 2px; background: linear-gradient(90deg, {NARANJA} 0%, {NARANJA} 55%, rgba(245,124,31,0) 75%);
             margin: 0 -2.5rem 26px; }}
.brand-mark {{ width: 56px; height: 56px; border-radius: 12px; background: #e3161b; color: #fff; display: grid;
               place-items: center; font-weight: 700; font-size: 20px; }}
.lg-banner {{ background: #eceef1; border-radius: 18px; overflow: hidden; }}
.lg-banner img {{ display: block; width: 100%; height: auto; }}
.lg-banner .vacio {{ aspect-ratio: 5/4; display: grid; place-items: center; color: #6b7280; font-size: 15px; }}
.lg-feats {{ display: grid; grid-template-columns: repeat(3, 1fr); margin-top: 30px; }}
.lg-feat {{ padding: 0 22px; border-left: 1px solid #d4d7dd; }}
.lg-feat:first-child {{ border-left: 0; padding-left: 4px; }}
.lg-feat h4 {{ display: flex; align-items: center; gap: 10px; font-size: 16px; font-weight: 600; color: #14213d;
               margin: 0 0 6px; padding: 0; }}
.lg-feat p {{ font-size: 13.5px; line-height: 1.45; color: #4b5563; margin: 0; }}
.st-key-tarjeta_login {{ background: #fff; border-radius: 18px; padding: 34px 34px 26px;
                         box-shadow: 0 6px 28px rgba(20,33,61,.07); }}
.lg-titulo {{ font-size: 28px; font-weight: 600; color: #14213d; margin: 0 0 14px; padding: 0; }}
.st-key-tarjeta_login [data-testid="stWidgetLabel"] p {{ font-size: 14px; font-weight: 500; color: #14213d; }}
.st-key-tarjeta_login [data-baseweb="input"] {{ border-radius: 12px; border: 1px solid #d5d8de; background: #fff;
                                               min-height: 50px; }}
.st-key-tarjeta_login [data-baseweb="input"] > div {{ background: transparent; }}
.st-key-tarjeta_login [data-baseweb="input"]:focus-within {{ border-color: {NARANJA}; }}
.st-key-tarjeta_login input {{ font-size: 15px; padding-left: 48px !important; background-repeat: no-repeat !important;
                               background-position: 16px center !important; }}
.st-key-tarjeta_login input[aria-label="Nombre de usuario"] {{ background-image: url("{_FONDO_USUARIO}") !important; }}
.st-key-tarjeta_login input[aria-label="Contraseña"] {{ background-image: url("{_FONDO_CANDADO}") !important; }}
.st-key-tarjeta_login [data-testid="stCheckbox"] p {{ font-size: 14px; color: #14213d; }}
.st-key-tarjeta_login [data-testid="stBaseButton-primaryFormSubmit"] {{
    background: {NARANJA}; border: 0; border-radius: 12px; min-height: 50px; }}
.st-key-tarjeta_login [data-testid="stBaseButton-primaryFormSubmit"]:hover {{ background: #df6a0f; }}
.st-key-tarjeta_login [data-testid="stBaseButton-primaryFormSubmit"] p {{ font-size: 17px; font-weight: 600; }}
.lg-o {{ display: flex; align-items: center; gap: 12px; color: #14213d; font-size: 14px; margin: 4px 0 0; }}
.lg-o::before, .lg-o::after {{ content: ""; flex: 1; height: 1px; background: #d5d8de; }}
.st-key-btn_rostro button {{ background: #fff; border: 1.6px solid {NARANJA}; border-radius: 14px; min-height: 52px;
                             color: #14213d; }}
.st-key-btn_rostro button:hover {{ background: #fff7f0; color: #14213d; border-color: {NARANJA}; }}
.st-key-btn_rostro button p {{ font-size: 15px; font-weight: 600; }}
.st-key-btn_rostro button [data-testid="stIconMaterial"] {{ color: #1d6fd8; font-size: 26px; }}
.st-key-lg_links {{ gap: 0; }}
.st-key-lg_links button {{ min-height: 0; padding: 2px 0; }}
.st-key-lg_links button p, .st-key-btn_terminos button p {{ color: #1d6fd8; font-size: 13.5px; }}
.st-key-lg_links button:hover p, .st-key-btn_terminos button:hover p {{ text-decoration: underline; }}
.st-key-pie_login {{ position: relative; margin-top: 28px; padding-top: 12px; }}
.st-key-pie_login::before {{ content: ""; position: absolute; top: 0; left: 50%; width: 100vw; transform: translateX(-50%);
                             border-top: 2px solid {NARANJA}; }}
.st-key-pie_login p {{ font-size: 13px; color: #14213d; margin: 0 !important; }}
.st-key-pie_login [data-testid="stElementContainer"] {{ width: auto !important; }}
.st-key-btn_terminos button {{ min-height: 0; padding: 0; }}
.st-key-btn_terminos button p {{ color: #14213d; font-weight: 600; }}
[data-testid="stDialog"] [role="dialog"] {{ border-radius: 18px; background: #fff; }}
.lg-titulo, .lg-head, .lg-feat h4, .lg-feat p, .lg-o {{ font-family: Inter, "Source Sans Pro", sans-serif !important; }}
.lg-banner {{ padding: 26px; }}
.lg-banner img {{ border-radius: 12px; }}
.lg-feat h4 svg {{ margin-right: 2px; flex: none; }}
@media (max-width: 760px) {{
  .block-container {{ padding: 1rem 1rem; }}
  .lg-head {{ flex-wrap: wrap; gap: 12px; }}
  .lg-logos {{ border-right: 0; padding-right: 0; }}
  .lg-feats {{ grid-template-columns: 1fr; gap: 16px; }}
  .lg-feat {{ border-left: 0; padding-left: 4px; }}
  .lg-linea {{ margin-left: -1rem; margin-right: -1rem; }}
  [data-testid="stHorizontalBlock"]:has(.st-key-tarjeta_login) {{ flex-direction: column-reverse; }}
        .lg-titulo {{ font-size: 24px; }}
  .stApp {{ background-size: 200px auto, 140px auto, 0 0; }}
  .st-key-tarjeta_login {{ padding: 24px 20px; }}
}}
</style>""", unsafe_allow_html=True)


def _encabezado():
    return f"""
<div class="lg-head">
  <div class="lg-logos">{_logos()}</div>
  <div class="lg-bienvenida">
    <div class="t1">Le damos la bienvenida a</div>
    <div class="t2">INSTITUTO CULTURAL INTERNACIONAL AMERICAN ENGLISH</div>
    <div class="t3">Plataforma de análisis de datos académicos</div>
  </div>
</div>
<div class="lg-linea"></div>"""


def _panel_izquierdo():
    banner = _imagen(cfg.LOGIN_BANNER)
    img = (f'<img src="{banner}" alt="Inicios de clases">' if banner
           else '<div class="vacio">Coloca la imagen del mes en assets/banner_login.png</div>')
    feats = [
        (ICONO_GRUPO, "#2e9d4a", "Dinámico",
         "Indicadores de alumnos, cursos y ocupación actualizados cada mes con los datos de Q10."),
        (ICONO_ENGRANAJE, "#1d6fd8", "Productivo",
         "Información para decidir sobre aulas, horarios, docentes y grupos que conviene fusionar."),
        (ICONO_ESCUDO, NARANJA, "Seguro",
         "Acceso personal con contraseña o rostro, y cada rol ve solo los tableros que le corresponden."),
    ]
    html_feats = "".join(f'<div class="lg-feat"><h4>{_svg(i, c, 24)}{t}</h4><p>{d}</p></div>' for i, c, t, d in feats)
    return f'<div class="lg-banner">{img}</div><div class="lg-feats">{html_feats}</div>'


def pagina_login():
    _css()
    if st.session_state.pop("_borrar_cookie", False):
        _cookie_js(None)
    st.markdown(_encabezado(), unsafe_allow_html=True)

    izq, der = st.columns([1.5, 1], gap="large")
    with izq:
        st.markdown(_panel_izquierdo(), unsafe_allow_html=True)

    with der, st.container(key="tarjeta_login"):
        st.markdown('<h2 class="lg-titulo">Ingresa a tu cuenta</h2>', unsafe_allow_html=True)
        with st.form("login", border=False):
            usuario = st.text_input("Nombre de usuario", placeholder="Nombre de usuario")
            clave = st.text_input("Contraseña", type="password", placeholder="Contraseña")
            recordar = st.checkbox("¿Recordarme?")
            enviar = st.form_submit_button("Ingresar", type="primary", width="stretch")
        if enviar:
            _validar(usuario, clave, recordar)

        st.markdown('<div class="lg-o">o ingresa con tu rostro</div>', unsafe_allow_html=True)
        if st.button("Iniciar sesión con tu rostro", key="btn_rostro", icon=":material/familiar_face_and_zone:",
                     width="stretch"):
            st.session_state.pop("_rostro", None)
            dialogo_rostro()
        with st.container(key="lg_links", horizontal_alignment="center"):
            if st.button("¿Olvidaste tu contraseña?", type="tertiary", key="btn_olvide"):
                dialogo_olvide()
            if st.button("¿Necesitas ayuda para iniciar sesión?", type="tertiary", key="btn_ayuda"):
                dialogo_ayuda()

    with st.container(key="pie_login", horizontal=True, vertical_alignment="center", gap="medium"):
        st.markdown("Instituto Cultural American English · Proyecto académico de inteligencia de negocios")
        if st.button("Términos y condiciones de uso", type="tertiary", key="btn_terminos"):
            dialogo_terminos()


def _validar(usuario, clave, recordar):
    bloqueado = st.session_state.get("bloqueado_hasta", 0) - time.time()
    if bloqueado > 0:
        st.error(f"Demasiados intentos fallidos. Espera {int(bloqueado) + 1} segundos.")
        return
    if not usuario or not clave:
        st.warning("Escribe tu nombre de usuario y tu contraseña.")
        return
    try:
        u = seguridad.autenticar(usuario, clave)
    except Exception as e:
        st.error("No se pudo conectar con la base de datos. Revisa el archivo .env y tu internet.")
        with st.expander("Detalle técnico"):
            st.code(f"{type(e).__name__}: {e}")
        return
    if u:
        _entrar(u, recordar)
    fallos = st.session_state.get("fallos", 0) + 1
    st.session_state["fallos"] = fallos
    if fallos >= cfg.INTENTOS_MAXIMOS:
        st.session_state["bloqueado_hasta"] = time.time() + 60
        st.session_state["fallos"] = 0
        st.error("Demasiados intentos fallidos. Espera 60 segundos.")
    else:
        st.error("Usuario o contraseña incorrectos.")
