"""Micrófono de la app: transcribe, entiende el comando y navega, o le pasa la pregunta al Asistente IA."""

import streamlit as st

from . import config as cfg
from . import voz
from .login import cerrar_sesion

NOMBRES = {**cfg.PAGINAS_APP, "cuenta": "Mi perfil", "usuarios": "Usuarios y accesos"}


def configurar(paginas, permitidas, periodos, refrescar):
    """Se llama en cada ejecución desde app.py, antes de dibujar las páginas."""
    st.session_state["_voz_ctx"] = {"paginas": paginas, "permitidas": list(permitidas) + ["cuenta"],
                                    "periodos": list(periodos), "refrescar": refrescar}


def avisar(texto, icono=":material/mic:"):
    st.session_state.setdefault("_avisos_voz", []).append((texto, icono))


def mostrar_avisos():
    for texto, icono in st.session_state.pop("_avisos_voz", []):
        st.toast(texto, icon=icono)


def transcribir(audio_bytes):
    """Whisper con mensaje de carga. Lanza voz.ErrorVoz."""
    aviso = ("Escuchando…" if voz.modelo_listo()
             else "Preparando el reconocimiento de voz (la primera vez descarga el modelo, unos minutos)…")
    with st.spinner(aviso):
        return voz.transcribir(audio_bytes)


def _cambiar_periodo(periodo):
    ids = st.session_state["_voz_ctx"]["periodos"]
    actual = st.session_state.get("periodo")
    if periodo in ("anterior", "siguiente"):
        i = ids.index(actual) if actual in ids else len(ids) - 1
        i = i - 1 if periodo == "anterior" else i + 1
        if not 0 <= i < len(ids):
            avisar("No hay un mes " + ("anterior" if periodo == "anterior" else "siguiente") + " cargado.",
                   ":material/info:")
            return
        periodo = ids[i]
    st.session_state["_periodo_pendiente"] = periodo  # app.py lo aplica al inicio de la siguiente ejecución


def ejecutar(texto, en_asistente=False):
    """Hace lo que pidió el usuario. Devuelve el texto si es una pregunta para responder aquí mismo
    (en_asistente=True); en los demás casos navega con st.switch_page / st.rerun y no devuelve nada útil."""
    ctx = st.session_state["_voz_ctx"]
    acc = voz.interpretar(texto, ctx["permitidas"], ctx["periodos"])
    tipo = acc["tipo"]

    if tipo == "pregunta":
        if "asistente" not in ctx["permitidas"]:
            avisar(f"«{texto}»: tu rol no tiene el Asistente IA. Prueba con «abrir resumen» o «cambiar a septiembre».",
                   ":material/info:")
            st.rerun()
        if en_asistente:
            return acc["texto"]
        st.session_state["_pregunta_voz"] = acc["texto"]
        st.switch_page(ctx["paginas"]["asistente"])

    avisar(f"«{texto}»")
    if tipo == "salir":
        cerrar_sesion()
    if tipo == "actualizar":
        ctx["refrescar"]()
    if tipo == "sin_permiso":
        avisar(f"Tu rol no tiene acceso a {NOMBRES.get(acc['pagina'], acc['pagina'])}.", ":material/block:")
    elif tipo == "sin_periodo":
        avisar(f"No hay datos cargados de {acc['mes']}.", ":material/info:")
    elif tipo == "desconocido":
        avisar("No entendí el comando. Prueba con «abrir docentes», «cambiar a septiembre» o «ir a mi perfil».",
               ":material/help:")
    elif tipo == "navegar":
        if acc.get("periodo"):
            _cambiar_periodo(acc["periodo"])
        if acc.get("pagina"):
            st.switch_page(ctx["paginas"][acc["pagina"]])
    st.rerun()


def boton_microfono():
    """Botón del micrófono en el encabezado (todas las páginas)."""
    n = st.session_state.setdefault("_voz_n", 0)
    if st.session_state.pop("_cerrar_mic", False):
        st.session_state["pop_mic"] = False  # se cierra el panel después de un comando
    with st.popover("Voz", icon=":material/mic:", key="pop_mic", on_change="rerun",
                    help="Hablar con la app (comandos o preguntas al Asistente IA)"):
        st.markdown("**Habla con la app**")
        audio = st.audio_input("Pulsa el micrófono, habla y vuelve a pulsar para terminar", key=f"mic_{n}")
        st.caption("Comandos: «abrir docentes», «cambiar a septiembre», «mes anterior», «ir a mi perfil». "
                   "Si haces una pregunta, la responde el Asistente IA.")
    if audio is None:
        return
    datos = audio.getvalue()
    st.session_state["_voz_n"] = n + 1  # micrófono limpio para el siguiente comando
    st.session_state["_cerrar_mic"] = True
    try:
        texto = transcribir(datos)
    except voz.ErrorVoz as e:
        avisar(str(e), ":material/mic_off:")
        st.rerun()
    ejecutar(texto)
