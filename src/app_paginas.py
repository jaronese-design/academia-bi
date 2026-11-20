"""Páginas de la app de Streamlit: inicio de sesión, cuenta, usuarios y dashboard."""

import hashlib

import altair as alt
import pandas as pd
import streamlit as st

from . import config as cfg
from . import indicadores as ind
from . import asistente, nube, rostros, seguridad, voz, voz_ui
from .tema import _iniciales, encabezado, tarjeta

AZUL = "#1d6fd8"
AZUL_OSCURO = "#0f2557"
MARINO = "#0f2557"
ROJO = "#f57c1f"  # color de realce (naranja de la marca)
VERDE = "#0ca30c"
AMBAR = "#fab219"
NARANJA = "#f57c1f"
CRITICO = "#d03b3b"


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def pct(x, d=0):
    return "—" if x is None or pd.isna(x) else f"{x * 100:.{d}f} %"


def num(x, d=0):
    return "—" if x is None or pd.isna(x) else f"{x:,.{d}f}"


def titulo(texto):
    st.markdown(f'<div class="card-h">{texto}</div>', unsafe_allow_html=True)


def nota(texto):
    st.caption(texto)


def _tema(chart, alto):
    return (chart.properties(height=alto, background="transparent")
            .configure_view(stroke=None)
            .configure_axis(labelFontSize=12, titleFontSize=12, gridColor="#e1e0d9",
                            domainColor="#c3c2b7", tickColor="#c3c2b7", labelColor="#52514e")
            .configure_legend(orient="top", labelFontSize=12, title=None)
            .configure_text(fontSize=12))


def barras_h(df, cat, val, fmt=",.0f", orden="-x", color=None, escala=None, regla=None, tooltip=None):
    if df.empty:
        st.info("Sin datos para este filtro.")
        return
    base = alt.Chart(df).encode(
        y=alt.Y(f"{cat}:N", sort=orden, title=None, axis=alt.Axis(labelLimit=180)),
        x=alt.X(f"{val}:Q", title=None, axis=alt.Axis(labels=False, ticks=False, grid=False)),
        tooltip=tooltip or [alt.Tooltip(f"{cat}:N"), alt.Tooltip(f"{val}:Q", format=fmt)])
    if color:
        barras = base.mark_bar(cornerRadiusEnd=4, size=18).encode(
            color=alt.Color(f"{color}:N", scale=escala))
    else:
        barras = base.mark_bar(cornerRadiusEnd=4, size=18, color=AZUL)
    texto = base.mark_text(align="left", dx=5, fontWeight=600, color="#0b0b0b").encode(
        text=alt.Text(f"{val}:Q", format=fmt))
    capas = [barras, texto]
    if regla is not None:
        capas.append(alt.Chart(pd.DataFrame({"v": [regla]})).mark_rule(color="#52514e").encode(x="v:Q"))
    st.altair_chart(_tema(alt.layer(*capas), max(80, 30 * len(df))), width="stretch")


def barras_v(df, cat, val, fmt=",.0f", orden=None, color_fijo=AZUL, color=None, escala=None,
             eje_fmt=None, alto=260, tooltip=None):
    if df.empty:
        st.info("Sin datos para este filtro.")
        return
    base = alt.Chart(df).encode(
        x=alt.X(f"{cat}:N", sort=orden, title=None, axis=alt.Axis(labelAngle=0, labelLimit=120)),
        y=alt.Y(f"{val}:Q", title=None, axis=alt.Axis(format=eje_fmt or ",.0f")),
        tooltip=tooltip or [alt.Tooltip(f"{cat}:N"), alt.Tooltip(f"{val}:Q", format=fmt)])
    marca = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=28)
    barras = marca.encode(color=alt.Color(f"{color}:N", scale=escala)) if color else marca.encode(
        color=alt.value(color_fijo))
    texto = base.mark_text(dy=-8, fontWeight=600, color="#0b0b0b").encode(text=alt.Text(f"{val}:Q", format=fmt))
    st.altair_chart(_tema(barras + texto, alto), width="stretch")


def linea(df, cat, val, orden, destacado=None, fmt=",.0f"):
    if df.empty:
        st.info("Sin datos.")
        return
    df = df.copy()
    df["destacado"] = df[cat] == destacado
    base = alt.Chart(df).encode(
        x=alt.X(f"{cat}:N", sort=orden, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y(f"{val}:Q", title=None, scale=alt.Scale(zero=False), axis=alt.Axis(format="~s")),
        tooltip=[alt.Tooltip(f"{cat}:N", title="Mes"), alt.Tooltip(f"{val}:Q", format=fmt, title="Alumnos")])
    capas = [base.mark_line(color=AZUL, strokeWidth=2),
             base.mark_point(filled=True, size=90, opacity=1, stroke="white", strokeWidth=2).encode(
                 color=alt.condition("datum.destacado", alt.value(ROJO), alt.value(AZUL))),
             base.mark_text(dy=-14, fontWeight=600, color="#0b0b0b").encode(text=alt.Text(f"{val}:Q", format=fmt))]
    st.altair_chart(_tema(alt.layer(*capas), 260), width="stretch")


def _datos():
    return st.session_state["_datos"]


def _mes():
    df, per, _ = _datos()
    return df[df["periodo_id"] == st.session_state["periodo"]], per


def _serie(fn):
    """Valor de un indicador en cada mes hasta el seleccionado (para los mini-gráficos de los KPI)."""
    df, per, _ = _datos()
    pid = st.session_state["periodo"]
    valores = []
    for p in per.loc[per["periodo_id"] <= pid, "periodo_id"]:
        v = fn(df[df["periodo_id"] == p])
        if v is not None and not pd.isna(v):
            valores.append(float(v))
    return valores if len(valores) > 1 else None


def _kpi_delta(actual, fn):
    """(variación, descripción) para st.metric; ambos None si no hay mes anterior cargado."""
    d = _delta(actual, fn)
    return {"delta": d, "delta_description": VS if d else None}


def _delta(actual, fn):
    """Variación % frente al mes anterior, como texto para st.metric."""
    df, per, _ = _datos()
    ant = ind.mes_anterior(st.session_state["periodo"], per)
    if not ant or actual is None:
        return None
    v = ind.variacion(actual, fn(df[df["periodo_id"] == ant]))
    return None if v is None else f"{v * 100:+.1f} %"


VS = "vs. mes anterior"


def _nombre(per, pid):
    fila = per[per["periodo_id"] == pid]
    return fila["nombre"].iloc[0] if len(fila) else pid


SEGUNDOS_REVISION = 30  # cada cuánto se pregunta a Supabase si hay datos nuevos


@st.cache_data(ttl=SEGUNDOS_REVISION, show_spinner=False)
def version_datos():
    """Huella de los datos en Supabase (una consulta muy liviana, compartida por todos los usuarios)."""
    return nube.version_datos()


@st.cache_data(ttl=6 * 3600, max_entries=3, show_spinner="Cargando datos desde Supabase…")
def leer_datos(version):  # `version` solo sirve de llave: si cambia, se vuelve a leer todo
    cursos = nube.leer_vista()
    periodos = nube.leer_tabla("dim_periodo")
    aulas = nube.leer_tabla("dim_aula").sort_values("orden")
    df, per = ind.preparar(cursos, periodos)
    return df, per, aulas


def cargar_datos():
    """Datos del tablero. Se vuelven a leer solos cuando el Cargador (o main.py) sube algo nuevo."""
    return leer_datos(version_datos())


def _limpiar_cache():
    version_datos.clear()
    leer_datos.clear()


cargar_datos.clear = _limpiar_cache  # app.py lo usa en el botón «Actualizar datos»


def _hash(b):
    return hashlib.sha256(b).hexdigest()


def _registrar_fotos(usuario, archivos):
    """Registra varias fotos subidas. Devuelve [(archivo, ok, mensaje)]; una foto mala no detiene las demás."""
    resultados = []
    for a in archivos or []:
        try:
            total = rostros.registrar(usuario, a.getvalue())
            resultados.append((a.name, True, f"registrada (total: {total})"))
        except rostros.ErrorRostro as e:
            resultados.append((a.name, False, str(e)))
        except Exception as e:
            resultados.append((a.name, False, f"error: {type(e).__name__}: {e}"))
    return resultados


def _mostrar_resultados(resultados):
    for nombre, ok, mensaje in resultados:
        (st.success if ok else st.warning)(f"{nombre}: {mensaje}")


from .login import cerrar_sesion, pagina_login  # noqa: E402,F401  (las usa app.py)


# ---------------------------------------------------------------------------
# Mi cuenta (todos los usuarios)
# ---------------------------------------------------------------------------
def pagina_cuenta():
    u = st.session_state["usuario"]
    encabezado("Mi perfil", "Gestiona tu información y la seguridad de tu cuenta")
    n_rostros = rostros.contar(u["usuario"])
    tab_info, tab_seg = st.tabs([":material/person: Información personal", ":material/lock: Seguridad"], key="perfil_tabs")
    with tab_info:
        c1, c2 = st.columns([1, 1.3], gap="large")
        with c1, tarjeta():
            titulo("Mi cuenta")
            estado = (f"Ingreso con rostro activado ({n_rostros} foto(s))" if n_rostros
                      else "Ingreso con rostro desactivado")
            st.markdown(f'''<div class="ae-perfil"><div class="ae-avatar grande">{_iniciales(u["nombre"])}</div>
<div class="nombre">{u["nombre"]}</div><div class="rol">{u["rol"]}</div>
<div class="estado {'on' if n_rostros else ''}">{estado}</div></div>''', unsafe_allow_html=True)
        with c2, tarjeta():
            titulo("Información de la cuenta")
            st.text_input("Nombre de usuario", u["usuario"], disabled=True, icon=":material/person:", key="perfil_usuario")
            st.text_input("Nombre completo", u["nombre"], disabled=True, icon=":material/badge:", key="perfil_nombre")
            st.text_input("Rol", u["rol"], disabled=True, icon=":material/star:", key="perfil_rol")
            st.caption("Para cambiar tu nombre o tu rol, pide ayuda al Administrador. "
                       "Tu contraseña y tu rostro se gestionan en la pestaña Seguridad.")
    with tab_seg:

        c1, c2 = st.columns(2, gap="large")
        with c1:
            with tarjeta():
                titulo("Cambiar contraseña")
                with st.form("cambiar_clave", clear_on_submit=True):
                    actual = st.text_input("Contraseña actual", type="password")
                    nueva = st.text_input("Nueva contraseña", type="password", help="Mínimo 8 caracteres, con letras y números.")
                    repetir = st.text_input("Repetir nueva contraseña", type="password")
                    if st.form_submit_button("Guardar", type="primary"):
                        if not seguridad.autenticar(u["usuario"], actual):
                            st.error("La contraseña actual no es correcta.")
                        elif nueva != repetir:
                            st.error("Las contraseñas nuevas no coinciden.")
                        else:
                            try:
                                seguridad.cambiar_contrasena(u["usuario"], nueva)
                                st.success("Contraseña actualizada.")
                            except ValueError as e:
                                st.error(str(e))
        with c2:
            with tarjeta():
                titulo("Reconocimiento facial (opcional)")
                n = rostros.contar(u["usuario"])
                if n:
                    st.success(f"Activado: tienes {n} foto(s) registrada(s). Puedes ingresar con tu rostro.")
                else:
                    st.info("Desactivado. Registra 2 o 3 fotos (con distinta luz o ángulo) para activarlo.")
                if n < cfg.ROSTROS_POR_USUARIO:
                    t_cam, t_sub = st.tabs(["Tomar foto", "Subir imagen"])
                    with t_sub:
                        n_mc = st.session_state.get("_n_subida_mc", 0)
                        fotos_mc = st.file_uploader("Imágenes de tu rostro (JPG o PNG)", type=["jpg", "jpeg", "png"],
                                                    accept_multiple_files=True, key=f"fotos_mc_{n_mc}")
                        if fotos_mc and st.button("Registrar imágenes"):
                            with st.spinner("Procesando…"):
                                st.session_state["_res_mc"] = _registrar_fotos(u["usuario"], fotos_mc[:cfg.ROSTROS_POR_USUARIO - n])
                            st.session_state["_n_subida_mc"] = n_mc + 1
                            st.rerun()
                        _mostrar_resultados(st.session_state.pop("_res_mc", []))
                    with t_cam:
                        foto = st.camera_input("Agregar una foto de tu rostro", key="cam_registro")
                    if foto is not None:
                        datos = foto.getvalue()
                        if st.session_state.get("_foto_registro") != _hash(datos):
                            st.session_state["_foto_registro"] = _hash(datos)
                            try:
                                with st.spinner("Procesando…"):
                                    total = rostros.registrar(u["usuario"], datos)
                                st.success(f"Foto registrada. Total: {total}.")
                                st.rerun()
                            except rostros.ErrorRostro as e:
                                st.warning(str(e))
                            except Exception as e:
                                st.error("No se pudo registrar la foto.")
                                with st.expander("Detalle técnico"):
                                    st.code(f"{type(e).__name__}: {e}")
                if n and st.button("Desactivar y borrar mis fotos registradas"):
                    rostros.eliminar_todos(u["usuario"])
                    st.rerun()
                st.caption("No se guarda la foto: solo una huella numérica de 128 valores en la base de datos.")


# ---------------------------------------------------------------------------
# Usuarios (solo Administrador)
# ---------------------------------------------------------------------------
def pagina_usuarios():
    yo = st.session_state["usuario"]
    encabezado("Usuarios y accesos", "Crea usuarios, asigna roles y revisa los accesos")
    usuarios = seguridad.listar_usuarios()
    tabla = pd.DataFrame(usuarios)
    if not tabla.empty:
        tabla["rostro"] = tabla["rostros"].map(lambda n: f"Sí ({n})" if n else "No")
        st.dataframe(tabla[["usuario", "nombre", "rol", "activo", "rostro", "creado"]], hide_index=True,
                     width="stretch",
                     column_config={"activo": st.column_config.CheckboxColumn("Activo"),
                                    "creado": st.column_config.DatetimeColumn("Creado", format="DD/MM/YYYY")})

    c1, c2 = st.columns(2, gap="large")
    with c1:
        with tarjeta():
            titulo("Crear usuario")
            rol = st.selectbox("Rol", list(cfg.ROLES), index=len(cfg.ROLES) - 1, key="nuevo_rol")
            nombres = st.text_input("Nombres", key="nuevo_nombres", placeholder="Joshua")
            apellidos = st.text_input("Apellidos", key="nuevo_apellidos", placeholder="Vásquez Rojas")
            if rol == "Administrador":
                usuario = st.text_input("Usuario", key="nuevo_usuario", help="Para administradores se elige a mano. Sin espacios.")
            else:
                usuario = seguridad.generar_usuario(nombres, apellidos, {x["usuario"] for x in usuarios})
                st.text_input("Usuario (se genera automáticamente)", value=usuario or "", disabled=True,
                              help="Inicial del primer nombre + primer apellido, sin tildes.")
            clave = st.text_input("Contraseña inicial", type="password", key="nuevo_clave",
                                  help="Mínimo 8 caracteres, con letras y números.")
            n_sub = st.session_state.get("_n_subida", 0)
            fotos = st.file_uploader("Fotos del rostro (opcional)", type=["jpg", "jpeg", "png"],
                                     accept_multiple_files=True, key=f"fotos_nuevo_{n_sub}",
                                     help=f"De 1 a {cfg.ROSTROS_POR_USUARIO} fotos de frente, una sola persona por foto. "
                                          "Activa el ingreso con reconocimiento facial.")
            if st.button("Crear usuario", type="primary"):
                if not nombres.strip() or not apellidos.strip():
                    st.error("Completa nombres y apellidos.")
                elif not usuario:
                    st.error("Escribe el usuario.")
                else:
                    try:
                        nombre = f"{' '.join(nombres.split())} {' '.join(apellidos.split())}"
                        if fotos and len(fotos) > cfg.ROSTROS_POR_USUARIO:
                            raise ValueError(f"Sube como máximo {cfg.ROSTROS_POR_USUARIO} fotos.")
                        creado = seguridad.crear_usuario(usuario, nombre, rol, clave)
                        with st.spinner("Procesando fotos…") if fotos else st.empty():
                            resultados = _registrar_fotos(creado, fotos)
                        for k in ("nuevo_nombres", "nuevo_apellidos", "nuevo_usuario", "nuevo_clave"):
                            st.session_state.pop(k, None)
                        st.session_state["_n_subida"] = n_sub + 1  # vacía el campo de fotos
                        ok = sum(r[1] for r in resultados)
                        extra = f" Rostro activado con {ok} foto(s)." if ok else ""
                        st.session_state["_creado"] = (f"Usuario «{creado}» creado para {nombre} ({rol}). "
                                                       f"Comunícale su usuario y contraseña inicial.{extra}")
                        st.session_state["_resultados_fotos"] = [r for r in resultados if not r[1]]
                        st.rerun()
                    except ValueError as e:
                        st.error(str(e))
            if "_creado" in st.session_state:
                st.success(st.session_state.pop("_creado"))
                _mostrar_resultados(st.session_state.pop("_resultados_fotos", []))
            st.caption("Páginas por rol: " + " · ".join(
                f"**{r}**: {', '.join(cfg.PAGINAS_APP.get(p, 'Usuarios') for p in ps)}" for r, ps in cfg.ROLES.items()))

    with c2:
        with tarjeta():
            titulo("Editar usuario")
            if not usuarios:
                st.info("No hay usuarios.")
            else:
                sel = st.selectbox("Usuario", [x["usuario"] for x in usuarios], key="editar_sel")
                datos = next(x for x in usuarios if x["usuario"] == sel)
                es_yo = sel == yo["usuario"]
                with st.form("editar_usuario"):
                    nombre = st.text_input("Nombre", datos["nombre"])
                    rol = st.selectbox("Rol", list(cfg.ROLES), index=list(cfg.ROLES).index(datos["rol"]) if datos["rol"] in cfg.ROLES else 0, disabled=es_yo)
                    activo = st.checkbox("Activo", datos["activo"], disabled=es_yo)
                    nueva = st.text_input("Nueva contraseña (dejar vacío para no cambiarla)", type="password")
                    if st.form_submit_button("Guardar cambios", type="primary"):
                        try:
                            quita_admin = datos["rol"] == "Administrador" and (rol != "Administrador" or not activo)
                            if quita_admin and seguridad.contar_administradores_activos() <= 1:
                                raise ValueError("Debe quedar al menos un Administrador activo.")
                            seguridad.actualizar_usuario(sel, nombre, rol, activo)
                            if nueva:
                                seguridad.cambiar_contrasena(sel, nueva)
                            st.success("Cambios guardados.")
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))
                libres = cfg.ROSTROS_POR_USUARIO - datos["rostros"]
                if libres > 0:
                    n_ed = st.session_state.get("_n_subida_ed", 0)
                    fotos_ed = st.file_uploader(f"Agregar fotos del rostro de {sel} ({datos['rostros']} registradas, "
                                                f"caben {libres} más)", type=["jpg", "jpeg", "png"],
                                                accept_multiple_files=True, key=f"fotos_ed_{sel}_{n_ed}")
                    if fotos_ed and st.button("Registrar fotos"):
                        with st.spinner("Procesando fotos…"):
                            res = _registrar_fotos(sel, fotos_ed[:libres])
                        st.session_state["_n_subida_ed"] = n_ed + 1
                        st.session_state["_res_ed"] = res
                        st.rerun()
                _mostrar_resultados(st.session_state.pop("_res_ed", []))
                if datos["rostros"] and st.button(f"Borrar rostros registrados de {sel}"):
                    rostros.eliminar_todos(sel)
                    st.rerun()
                if not es_yo:
                    confirmar = st.checkbox(f"Confirmo que quiero eliminar a {sel}")
                    if st.button("Eliminar usuario", disabled=not confirmar):
                        if datos["rol"] == "Administrador" and seguridad.contar_administradores_activos() <= 1:
                            st.error("No se puede eliminar al último Administrador.")
                        else:
                            seguridad.eliminar_usuario(sel)
                            st.rerun()

    with tarjeta():
        titulo("Últimos accesos")
        acc = pd.DataFrame(seguridad.ultimos_accesos())
        if acc.empty:
            st.info("Aún no hay accesos registrados.")
        else:
            acc["metodo"] = acc["metodo"].map({"contrasena": "Contraseña", "rostro": "Rostro", "recordado": "Sesión recordada"})
            acc["exito"] = acc["exito"].map({True: "Correcto", False: "Fallido"})
            st.dataframe(acc, hide_index=True, width="stretch",
                         column_config={"fecha": st.column_config.DatetimeColumn("Fecha", format="DD/MM/YYYY HH:mm")})

    with tarjeta():
        titulo("Últimas preguntas al Asistente IA")
        try:
            ia = pd.DataFrame(asistente.ultimas_consultas())
        except Exception:
            ia = None
            st.info("Ejecuta sql/02_asistente.sql en Supabase para activar el registro del asistente.")
        if ia is not None and ia.empty:
            st.info("Aún no hay preguntas registradas.")
        elif ia is not None:
            ia["exito"] = ia["exito"].map({True: "Respondida", False: "Error"})
            st.dataframe(ia, hide_index=True, width="stretch", column_config={
                "fecha": st.column_config.DatetimeColumn("Fecha", format="DD/MM/YYYY HH:mm"),
                "usuario": "Usuario", "pregunta": "Pregunta", "filas": "Filas", "exito": "Resultado"})


# ---------------------------------------------------------------------------
# Asistente IA (Claude API)
# ---------------------------------------------------------------------------
EJEMPLOS_IA = [
    "¿Qué aulas tuvieron menos ocupación este mes?",
    "Compara los alumnos por programa entre todos los meses",
    "¿Qué docentes tienen carga horaria alta?",
    "¿Qué grupos podrían fusionarse por baja ocupación?",
    "¿Cuántos alumnos hay por franja horaria y frecuencia?",
]


def _grafico_ia(df, tipo, x, y):
    """Gráfico simple sugerido por Claude; se omite si las columnas no sirven."""
    if tipo in (None, "ninguno") or df is None or df.empty or len(df) > 40:
        return
    if x not in df.columns or y not in df.columns or not pd.api.types.is_numeric_dtype(df[y]):
        return
    datos = df[[x, y]].copy()
    datos[x] = datos[x].astype(str)
    es_pct = datos[y].dropna().between(0, 1).all() and not pd.api.types.is_integer_dtype(datos[y])
    fmt = ".1%" if es_pct else ",.0f" if pd.api.types.is_integer_dtype(datos[y]) else ",.1f"
    if tipo == "barras_horizontales":
        barras_h(datos, x, y, fmt=fmt, orden=None)
    elif tipo == "linea":
        base = alt.Chart(datos).encode(
            x=alt.X(f"{x}:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y(f"{y}:Q", title=None, scale=alt.Scale(zero=False)),
            tooltip=[alt.Tooltip(f"{x}:N"), alt.Tooltip(f"{y}:Q", format=fmt)])
        capa = (base.mark_line(color=AZUL, strokeWidth=2)
                + base.mark_point(filled=True, size=80, color=AZUL)
                + base.mark_text(dy=-12, fontWeight=600, color="#0b0b0b").encode(text=alt.Text(f"{y}:Q", format=fmt)))
        st.altair_chart(_tema(capa, 260), width="stretch")
    else:
        barras_v(datos, x, y, fmt=fmt, orden=None, eje_fmt="%" if es_pct else None)


def _mostrar_respuesta_ia(item):
    st.markdown(item["texto"].replace("$", "\\$"))
    if item.get("audio"):
        st.audio(item["audio"], format="audio/mpeg", autoplay=item.pop("reproducir", False))
    elif item.get("sin_voz"):
        st.caption("No se pudo generar la respuesta hablada (se necesita internet).")
    consultas = [c for c in item.get("consultas", []) if c.get("df") is not None]
    if consultas:
        c = consultas[-1]  # la última consulta exitosa es la que sustenta la respuesta
        _grafico_ia(c["df"], c.get("grafico"), c.get("eje_x"), c.get("eje_y"))
        with st.expander(f"Ver datos y consulta SQL ({len(c['df'])} filas)"):
            st.dataframe(c["df"], hide_index=True, width="stretch")
            if c.get("truncado"):
                st.caption(f"Se muestran las primeras {cfg.IA_MAX_FILAS} filas.")
            for i, q in enumerate(item["consultas"], 1):
                st.caption(f"Consulta {i}: {q.get('proposito') or ''}" + (" · con error, Claude la corrigió" if q.get("error") else ""))
                st.code(q["sql"], language="sql")
    if item.get("tokens"):
        st.caption(f"Tokens usados: {item['tokens'][0]:,} de entrada · {item['tokens'][1]:,} de salida")


def _historial_ia(chat):
    """Últimos intercambios en texto, para que Claude entienda preguntas de seguimiento."""
    mensajes = []
    for item in chat[-6:]:
        if item["rol"] == "user":
            mensajes.append({"role": "user", "content": item["texto"]})
        else:
            texto = item["texto"]
            ok = [c for c in item.get("consultas", []) if c.get("df") is not None]
            if ok:
                texto += f"\n\n(Consulta usada: {ok[-1]['sql']})"
            mensajes.append({"role": "assistant", "content": texto})
    while mensajes and mensajes[0]["role"] != "user":
        mensajes.pop(0)
    return mensajes


def pagina_asistente():
    encabezado("Asistente IA", "Pregunta en español sobre cursos, alumnos, aulas y docentes; "
               "Claude consulta la base de datos y responde con cifras", periodo=True)

    falta = asistente.faltantes()
    if falta:
        st.info("El asistente aún no está configurado. Agrega al archivo .env: " + ", ".join(f"`{f}`" for f in falta)
                + ". Luego reinicia la app. Los pasos están en el README (sección Asistente IA).")
        return

    _, per = _mes()
    pid = st.session_state.get("periodo")
    contexto = (f"Periodo seleccionado en la app: {pid} ({_nombre(per, pid)}). "
                f"Periodos disponibles: {', '.join(per['periodo_id'])}.")

    chat = st.session_state.setdefault("ia_chat", [])
    usadas = st.session_state.setdefault("ia_usadas", 0)

    c1, c3, c2 = st.columns([2.2, 1.3, 1], vertical_alignment="center")
    c1.caption(f"Preguntas en esta sesión: {usadas} de {cfg.IA_PREGUNTAS_POR_SESION} · modelo {cfg.MODELO_IA}")
    hablar = c3.toggle("Responder en voz alta", value=True, key="ia_voz")
    if chat and c2.button("Nueva conversación", width="stretch"):
        st.session_state["ia_chat"] = []
        st.rerun()

    for item in chat:
        with st.chat_message(item["rol"], avatar=":material/person:" if item["rol"] == "user" else ":material/smart_toy:"):
            if item["rol"] == "user":
                st.markdown((":material/mic: " if item.get("voz") else "") + item["texto"].replace("$", "\\$"))
            elif item.get("error"):
                st.error(item["texto"])
            else:
                _mostrar_respuesta_ia(item)

    ejemplo = None
    if not chat:
        st.markdown("**Prueba con una de estas preguntas:**")
        ejemplo = st.pills("Ejemplos", EJEMPLOS_IA, label_visibility="collapsed", key="ia_ejemplo")

    agotado = usadas >= cfg.IA_PREGUNTAS_POR_SESION
    entrada = st.chat_input("Escribe tu pregunta o pulsa el micrófono para hablar…", accept_audio=True,
                            disabled=agotado)
    if agotado:
        st.warning("Llegaste al límite de preguntas de esta sesión. Cierra sesión y vuelve a entrar para continuar.")
        st.session_state.pop("_pregunta_voz", None)
        return
    pregunta, por_voz = "", False
    if entrada:
        pregunta = (entrada.text or "").strip()
        if not pregunta and entrada.audio is not None:
            try:
                texto = voz_ui.transcribir(entrada.audio.getvalue())
            except voz.ErrorVoz as e:
                st.warning(str(e))
                return
            pregunta = voz_ui.ejecutar(texto, en_asistente=True) or ""  # un comando navega y no vuelve
            por_voz = True
    if not pregunta and st.session_state.get("_pregunta_voz"):
        pregunta, por_voz = st.session_state.pop("_pregunta_voz"), True
    pregunta = (pregunta or ejemplo or "").strip()
    if not pregunta:
        return

    historial = _historial_ia(chat)
    chat.append({"rol": "user", "texto": pregunta, "voz": por_voz})
    st.session_state["ia_usadas"] = usadas + 1
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown((":material/mic: " if por_voz else "") + pregunta.replace("$", "\\$"))
    with st.chat_message("assistant", avatar=":material/smart_toy:"):
        usuario = st.session_state["usuario"]["usuario"]
        try:
            with st.spinner("Consultando los datos…"):
                r = asistente.preguntar(pregunta, historial, contexto)
        except asistente.ErrorAsistente as e:
            chat.append({"rol": "assistant", "texto": str(e), "error": True})
            asistente.registrar(usuario, pregunta, [], False, str(e))
        else:
            item = {"rol": "assistant", "texto": r["respuesta"], "consultas": r["consultas"],
                    "tokens": (r["tokens_entrada"], r["tokens_salida"])}
            if hablar:
                with st.spinner("Preparando la respuesta hablada…"):
                    audio = voz.sintetizar(r["respuesta"])
                item.update({"audio": audio, "reproducir": True} if audio else {"sin_voz": True})
            chat.append(item)
            exito = any(c.get("df") is not None for c in r["consultas"])
            asistente.registrar(usuario, pregunta, r["consultas"], exito or not r["consultas"])
    st.session_state.pop("ia_ejemplo", None)
    st.rerun()  # vuelve a dibujar la conversación completa con el contador actualizado


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
def pagina_resumen():
    d, per = _mes()
    df_all, _, _ = _datos()
    pid = st.session_state["periodo"]
    encabezado("Resumen ejecutivo", "Resumen general de alumnos, cursos y ocupación del mes", periodo=True)
    oc = ind.ocupacion(d)
    progs = d.groupby(["programa", "orden_programa"], as_index=False).agg(alumnos=("alumnos", "sum"), cursos=("alumnos", "size"))
    top = progs.sort_values("alumnos", ascending=False)["programa"].iloc[0] if len(progs) else "—"
    texto = f"En **{_nombre(per, pid)}** hay **{num(ind.alumnos(d))}** alumnos en **{ind.cursos(d)}** cursos"
    texto += (f", con una ocupación de **{pct(oc)}** y **{ind.grupos_baja(d)}** grupos por debajo del 50 % de su cupo"
              if oc is not None else " (este mes no tiene cupo registrado)")
    st.markdown(texto + f". El programa con más alumnos es **{top}**.")

    k = st.columns(5)
    k[0].metric("Alumnos", num(ind.alumnos(d)), icon=":material/groups:", **_kpi_delta(ind.alumnos(d), ind.alumnos),
                chart_data=_serie(ind.alumnos), chart_type="area", border=True)
    k[1].metric("Cursos", num(ind.cursos(d)), icon=":material/menu_book:", **_kpi_delta(ind.cursos(d), ind.cursos),
                chart_data=_serie(ind.cursos), chart_type="area", border=True)
    k[2].metric("Ocupación", pct(oc), icon=":material/donut_large:", chart_data=_serie(ind.ocupacion),
                chart_type="area", border=True)
    k[3].metric("Grupos con baja ocupación", "—" if oc is None else ind.grupos_baja(d), icon=":material/trending_down:",
                border=True)
    k[4].metric("Docentes activos", ind.docentes_activos(d), icon=":material/school:",
                **_kpi_delta(ind.docentes_activos(d), ind.docentes_activos),
                chart_data=_serie(ind.docentes_activos), chart_type="area", border=True)

    c1, c2 = st.columns(2)
    with c1, tarjeta():
        titulo("Alumnos por programa")
        barras_h(progs.sort_values("orden_programa"), "programa", "alumnos", orden=None)
    with c2, tarjeta():
        titulo("Evolución de alumnos por mes")
        serie = df_all.groupby("periodo_id", as_index=False)["alumnos"].sum().merge(per[["periodo_id", "corto", "orden"]])
        linea(serie, "corto", "alumnos", orden=list(per["corto"]), destacado=per.loc[per["periodo_id"] == pid, "corto"].iloc[0])
        nota("El punto naranja es el mes seleccionado.")
    c3, c4 = st.columns(2)
    with c3, tarjeta():
        titulo("Alumnos por público")
        barras_h(d.groupby("publico_nombre", as_index=False)["alumnos"].sum(), "publico_nombre", "alumnos")
        nota("Los meses cargados desde papelitos no indican el público (Sin dato).")
    with c4, tarjeta():
        titulo("Alumnos por frecuencia")
        fr = d.groupby(["frecuencia_nombre", "orden_frecuencia"], as_index=False)["alumnos"].sum().sort_values("orden_frecuencia")
        barras_v(fr, "frecuencia_nombre", "alumnos", orden=list(fr["frecuencia_nombre"]))


def pagina_ocupacion():
    d, per = _mes()
    encabezado("Ocupación de grupos", "Qué tan llenos están los grupos frente a su cupo", periodo=True)
    d = d[d["valor_parentesis"].notna() & (d["valor_parentesis"] >= 10)]
    if d.empty:
        st.info(f"{_nombre(per, st.session_state['periodo'])} no tiene cupo registrado (fuente: papelitos), "
                "así que la ocupación no se calcula para este mes.")
        return
    fusion = ind.candidatos_fusion(d)
    k = st.columns(5)
    k[0].metric("Ocupación", pct(ind.ocupacion(d)), icon=":material/donut_large:", chart_data=_serie(ind.ocupacion),
                chart_type="area", border=True)
    k[1].metric("Vacantes libres", num(ind.cupo(d) - ind.alumnos(d)), icon=":material/event_seat:", border=True)
    k[2].metric("Grupos con baja ocupación", ind.grupos_baja(d), help="Por debajo del 50 % del cupo",
                icon=":material/trending_down:", border=True)
    k[3].metric("Grupos llenos", ind.grupos_llenos(d), help="95 % o más", icon=":material/check_circle:", border=True)
    k[4].metric("Candidatos a fusionar", len(fusion), icon=":material/merge:", border=True)

    c1, c2 = st.columns(2)
    with c1, tarjeta():
        titulo("Grupos por tramo de ocupación")
        tramos = ["Menos de 40 %", "40 a 70 %", "70 a 95 %", "95 % o más"]
        t = pd.cut(d["ocupacion"], [-1, 0.4, 0.7, 0.95, 99], right=False, labels=tramos).value_counts().reindex(tramos).reset_index()
        t.columns = ["tramo", "grupos"]
        barras_v(t, "tramo", "grupos", orden=tramos, color="tramo",
                 escala=alt.Scale(domain=tramos, range=["#86b6ef", "#5598e7", AZUL, AZUL_OSCURO], ) )
    with c2, tarjeta():
        titulo("Ocupación por frecuencia y franja")
        g = d.groupby(["frecuencia_nombre", "orden_frecuencia", "franja"]).apply(
            lambda x: x["alumnos"].sum() / x["valor_parentesis"].sum(), include_groups=False).rename("oc").reset_index()
        piv = g.pivot_table(index=["orden_frecuencia", "frecuencia_nombre"], columns="franja", values="oc").reset_index(level=0, drop=True)
        piv = piv[[f for f in ind.FRANJAS if f in piv.columns]]
        rampa = ["#cde2fb", "#b7d3f6", "#9ec5f4", "#86b6ef", "#6da7ec", "#5598e7", "#3987e5", "#2a78d6", "#256abf", "#1c5cab"]

        def color(v):
            if pd.isna(v):
                return ""
            i = max(0, min(9, round((v - 0.4) / 0.5 * 9)))
            return f"background-color:{rampa[i]};color:{'white' if i >= 6 else '#0b0b0b'}"
        st.dataframe(piv.style.format(lambda v: "—" if pd.isna(v) else f"{v * 100:.0f} %").map(color),
                     width="stretch")
        nota("Más oscuro = grupos más llenos.")

    with tarjeta():
        titulo("Detalle de grupos (de menor a mayor ocupación)")
        t = d.sort_values("ocupacion")[["codigo_curso", "nivel_corto", "docente", "frecuencia_nombre", "hora_inicio",
                                        "aula", "alumnos", "valor_parentesis", "ocupacion", "curso_periodo_id"]].copy()
        t["estado"] = t["ocupacion"].map(lambda o: "🔴 Baja" if o < 0.4 else "🟡 Media" if o < 0.7 else "🟢 Alta")
        t["fusionar"] = t["curso_periodo_id"].map(lambda c: "Sí" if c in fusion else "")
        st.dataframe(t.drop(columns="curso_periodo_id"), hide_index=True, width="stretch", column_config={
            "codigo_curso": "Curso", "nivel_corto": "Nivel", "docente": "Docente", "frecuencia_nombre": "Frecuencia",
            "hora_inicio": "Hora", "aula": "Aula", "alumnos": "Alumnos", "valor_parentesis": "Cupo",
            "ocupacion": st.column_config.ProgressColumn("Ocupación", format="percent", min_value=0, max_value=1),
            "estado": "Estado", "fusionar": "Fusionar"})
        nota("Excluye cursos con cupo menor a 10. Candidato a fusionar: grupo bajo 50 % con otro del mismo nivel y frecuencia también bajo 50 %.")


def pagina_aulas():
    d, per = _mes()
    _, _, aulas = _datos()
    total = len(aulas)
    encabezado("Aulas y horarios", "Uso de las aulas por frecuencia y turno", periodo=True)
    k = st.columns(4)
    k[0].metric("Uso de aulas", pct(ind.uso_aulas(d, total)), help="Bloques aula-turno ocupados",
                icon=":material/meeting_room:", chart_data=_serie(lambda x: ind.uso_aulas(x, total)),
                chart_type="area", border=True)
    k[1].metric("Bloques ocupados", ind.bloques_ocupados(d), icon=":material/event_busy:", border=True)
    k[2].metric("Bloques libres", ind.bloques_disponibles(d, total) - ind.bloques_ocupados(d),
                icon=":material/event_available:", border=True)
    k[3].metric("Choques de aula", ind.choques(d), icon=":material/warning:", border=True)

    frecs = d.sort_values("orden_frecuencia")["frecuencia_nombre"].unique().tolist()
    c1, c2 = st.columns([1.15, 1])
    with c1, tarjeta():
        titulo("Mapa de aulas por turno")
        frec = st.segmented_control("Frecuencia", frecs, default=frecs[0] if frecs else None, key="frec_aulas")
        f = d[d["frecuencia_nombre"] == frec]
        turnos = sorted(f["turno_agrupado"].dropna().unique())
        celdas = {}
        for (aula, turno), g in f.dropna(subset=["aula"]).groupby(["aula", "turno_agrupado"]):
            celdas[(aula, turno)] = f"⚠ {len(g)} grupos" if len(g) > 1 else f"{g['nivel_corto'].iloc[0]} · {int(g['alumnos'].iloc[0])}"
        mapa = pd.DataFrame([[celdas.get((a, t), "Libre") for t in turnos] for a in aulas["aula"]],
                            index=aulas["aula"], columns=turnos)
        mapa.index.name = "Aula"

        def color(v):
            if v == "Libre":
                return "background-color:#e2f3e2;color:#2f6b2f"
            if v.startswith("⚠"):
                return "background-color:#f9e0e0;color:#b42727;font-weight:600"
            return "background-color:#e1ecfa"
        st.dataframe(mapa.style.map(color), width="stretch", height=36 * (len(mapa) + 1) + 3)
        nota("Verde = libre · Azul = ocupada (nivel · alumnos) · Rojo = choque. Los horarios cercanos se agrupan en el mismo bloque.")
    with c2:
        with tarjeta():
            titulo("Uso de aulas por frecuencia")
            uso = pd.DataFrame([{"frecuencia": fr, "uso": ind.uso_aulas(d[d["frecuencia_nombre"] == fr], total)} for fr in frecs])
            barras_v(uso, "frecuencia", "uso", fmt=".0%", eje_fmt="%", orden=frecs)
        with tarjeta():
            titulo("Uso de aulas por piso")
            turnos_mes = d[["frecuencia", "turno_agrupado"]].drop_duplicates().shape[0]
            pisos = []
            for p, ap in aulas.groupby("piso"):
                oc = ind.bloques_ocupados(d[d["piso"] == p])
                pisos.append({"piso": f"Piso {int(p)}", "uso": oc / (turnos_mes * len(ap)) if turnos_mes else 0})
            barras_v(pd.DataFrame(pisos), "piso", "uso", fmt=".0%", eje_fmt="%", alto=230)


def pagina_docentes():
    d, per = _mes()
    encabezado("Docentes", "Carga horaria y distribución de los docentes", periodo=True)
    k = st.columns(4)
    prom = ind.horas_por_docente(d)
    k[0].metric("Docentes activos", ind.docentes_activos(d), icon=":material/school:",
                **_kpi_delta(ind.docentes_activos(d), ind.docentes_activos),
                chart_data=_serie(ind.docentes_activos), chart_type="area", border=True)
    k[1].metric("Horas por docente", num(prom, 1), help="Horas de clase semanales", icon=":material/schedule:",
                chart_data=_serie(ind.horas_por_docente), chart_type="area", border=True)
    k[2].metric("Cursos sin docente", ind.sin_docente(d), icon=":material/person_off:", border=True)
    k[3].metric("Concentración top 5", pct(ind.concentracion_top5(d)), help="De las horas dictadas",
                icon=":material/pie_chart:", border=True)

    doc = (d[d["docente_id"] != ind.POR_ASIGNAR].groupby("docente", as_index=False)
           .agg(cursos=("alumnos", "size"), alumnos=("alumnos", "sum"), horas=("horas", "sum"),
                frecuencias=("frecuencia", "nunique")).sort_values("horas", ascending=False))
    doc["alumnos_por_curso"] = doc["alumnos"] / doc["cursos"]
    doc["carga"] = doc["horas"].map(ind.carga)
    c1, c2 = st.columns(2)
    with c1, tarjeta():
        titulo("Horas semanales por docente")
        barras_h(doc, "docente", "horas", fmt=".1f", color="carga", regla=prom,
                 escala=alt.Scale(domain=["Alta", "Media", "Baja"], range=[NARANJA, AZUL, AMBAR]),
                 tooltip=["docente", "cursos", "alumnos", alt.Tooltip("horas:Q", format=".1f"), "carga"])
        nota(f"Línea vertical: promedio ({num(prom, 1)} h). Carga alta: 25 h o más; baja: menos de 12 h.")
    with c2, tarjeta():
        titulo("Cursos vs. alumnos por curso")
        sc = alt.Chart(doc).mark_circle(size=110, color=AZUL, opacity=0.85, stroke="white", strokeWidth=1.5).encode(
            x=alt.X("cursos:Q", title="Cursos a cargo", scale=alt.Scale(zero=True)),
            y=alt.Y("alumnos_por_curso:Q", title="Alumnos por curso", scale=alt.Scale(zero=True)),
            tooltip=["docente", "cursos", alt.Tooltip("alumnos_por_curso:Q", format=".1f", title="Alumnos por curso")])
        st.altair_chart(_tema(sc, 320), width="stretch")
        nota("Abajo a la derecha: muchos cursos con grupos pequeños, candidatos a fusionar grupos.")

    with tarjeta():
        titulo("Detalle por docente")
        st.dataframe(doc, hide_index=True, width="stretch", column_config={
            "docente": "Docente", "cursos": "Cursos", "alumnos": "Alumnos",
            "horas": st.column_config.NumberColumn("Horas semanales", format="%.1f"),
            "frecuencias": "Frecuencias",
            "alumnos_por_curso": st.column_config.NumberColumn("Alumnos por curso", format="%.1f"), "carga": "Carga"})


def pagina_tendencias():
    df, per, _ = _datos()
    encabezado("Tendencias", "Evolución de los alumnos mes a mes", periodo=True)
    serie = df.groupby("periodo_id", as_index=False)["alumnos"].sum().merge(per[["periodo_id", "corto", "nombre", "orden"]]).sort_values("orden")
    ult = serie["periodo_id"].iloc[-1] if len(serie) else None
    ant = ind.mes_anterior(ult, per) if ult else None
    a_ult = int(serie["alumnos"].iloc[-1]) if len(serie) else None
    a_ant = int(serie.loc[serie["periodo_id"] == ant, "alumnos"].iloc[0]) if ant else None
    k = st.columns(4)
    k[0].metric("Alumnos último mes", num(a_ult), help=_nombre(per, ult) if ult else None, icon=":material/groups:",
                chart_data=list(serie["alumnos"]) if len(serie) > 1 else None, chart_type="area", border=True)
    k[1].metric("Variación último mes", pct(ind.variacion(a_ult, a_ant), 1),
                help=f"vs {_nombre(per, ant)}" if ant else "Sin mes anterior cargado", icon=":material/swap_vert:", border=True)
    k[2].metric("Crecimiento desde el inicio", pct(ind.variacion(a_ult, int(serie["alumnos"].iloc[0])), 1) if len(serie) > 1 else "—",
                help=f"desde {serie['nombre'].iloc[0]}" if len(serie) else None, icon=":material/trending_up:", border=True)
    k[3].metric("Promedio mensual", num(serie["alumnos"].mean() if len(serie) else None), icon=":material/functions:",
                border=True)

    c1, c2 = st.columns(2)
    with c1, tarjeta():
        titulo("Evolución de alumnos por mes")
        linea(serie, "corto", "alumnos", orden=list(serie["corto"]))
    with c2, tarjeta():
        if ant:
            titulo(f"Variación por frecuencia: {serie['corto'].iloc[-1]} vs {per.loc[per['periodo_id'] == ant, 'corto'].iloc[0]}")
            a = df[df["periodo_id"] == ult].groupby("frecuencia_nombre")["alumnos"].sum()
            b = df[df["periodo_id"] == ant].groupby("frecuencia_nombre")["alumnos"].sum()
            orden = df.sort_values("orden_frecuencia")["frecuencia_nombre"].unique().tolist()
            v = (a.reindex(orden).fillna(0) - b.reindex(orden).fillna(0)).reset_index()
            v.columns = ["frecuencia", "variacion"]
            v["signo"] = v["variacion"].map(lambda x: "Sube" if x >= 0 else "Baja")
            barras_v(v, "frecuencia", "variacion", fmt="+,.0f", orden=orden, color="signo",
                     escala=alt.Scale(domain=["Sube", "Baja"], range=[VERDE, CRITICO]))
        else:
            titulo("Variación por frecuencia")
            st.info("Falta cargar el mes anterior al último para calcular la variación.")

    with tarjeta():
        titulo("Alumnos por programa y mes")
        piv = df.pivot_table(index=["orden_programa", "programa"], columns="periodo_id", values="alumnos", aggfunc="sum").reset_index(level=0, drop=True)
        piv = piv[[p for p in per["periodo_id"] if p in piv.columns]]
        piv.columns = [per.loc[per["periodo_id"] == c, "corto"].iloc[0] for c in piv.columns]
        st.dataframe(piv.style.format("{:,.0f}", na_rep="—"), width="stretch")
        nota("La variación entre meses consecutivos se ve en la línea de evolución y en Power BI.")


def pagina_calidad():
    d, per = _mes()
    df, _, _ = _datos()
    encabezado("Calidad de datos", "Registros con observaciones para corregir en Q10", periodo=True)
    obs = d[d["tipo_obs"].notna()]
    k = st.columns(4)
    k[0].metric("Calidad de los registros", pct(ind.calidad(d), 1), help=f"{len(obs)} de {len(d)} cursos con observaciones",
                icon=":material/verified:", border=True)
    k[1].metric("Sin aula asignada", int((d["tipo_obs"] == "Sin aula asignada").sum()), icon=":material/location_off:",
                border=True)
    k[2].metric("Aulas cruzadas", int((d["tipo_obs"] == "Aula cruzada").sum()), icon=":material/sync_alt:", border=True)
    k[3].metric("Sin docente", ind.sin_docente(d), icon=":material/person_off:", border=True)

    c1, c2 = st.columns(2)
    with c1, tarjeta():
        titulo("Cursos cargados por mes")
        pm = df.groupby(["periodo_id", "fuente"], as_index=False).size().merge(per[["periodo_id", "corto"]])
        pm = pm.rename(columns={"size": "cursos"})
        barras_v(pm, "corto", "cursos", orden=list(per["corto"]), color="fuente",
                 escala=alt.Scale(range=[AZUL, "#eb6834"]))
        nota("Un mes con muchos menos cursos que los demás indica una carga incompleta.")
    with c2, tarjeta():
        titulo("Observaciones por tipo")
        t = obs["tipo_obs"].value_counts().rename_axis("tipo").reset_index(name="cursos")
        barras_h(t, "tipo", "cursos") if len(t) else st.success("Sin observaciones en este mes.")
        nota("Cada curso se cuenta una vez, en su primera observación.")

    with tarjeta():
        titulo("Cursos con observaciones (para corregir en Q10)")
        st.dataframe(obs[["codigo_curso", "frecuencia_nombre", "hora_inicio", "docente", "aula", "tipo_obs", "aviso"]],
                     hide_index=True, width="stretch", column_config={
                         "codigo_curso": "Curso", "frecuencia_nombre": "Frecuencia", "hora_inicio": "Hora",
                         "docente": "Docente", "aula": "Aula", "tipo_obs": "Observación", "aviso": "Detalle"})
