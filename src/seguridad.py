"""Usuarios, contraseñas, roles y registro de accesos (tablas en Supabase).

Las contraseñas se guardan con PBKDF2-SHA256 y una sal aleatoria por usuario;
nunca en texto plano. Los roles y sus páginas se definen en config.ROLES.
"""

import base64
import hashlib
import hmac
import re
import secrets

from . import config as cfg
from .nube import conectar

ITERACIONES = 310_000


# ---------------------------------------------------------------------------
# Contraseñas
# ---------------------------------------------------------------------------
def cifrar(contrasena):
    sal = secrets.token_bytes(16)
    clave = hashlib.pbkdf2_hmac("sha256", contrasena.encode("utf-8"), sal, ITERACIONES)
    return "pbkdf2_sha256${}${}${}".format(
        ITERACIONES, base64.b64encode(sal).decode(), base64.b64encode(clave).decode())


def verificar(contrasena, guardado):
    try:
        _, iteraciones, sal, clave = guardado.split("$")
        calculada = hashlib.pbkdf2_hmac("sha256", contrasena.encode("utf-8"),
                                        base64.b64decode(sal), int(iteraciones))
        return hmac.compare_digest(calculada, base64.b64decode(clave))
    except (ValueError, TypeError):
        return False


def validar_contrasena(contrasena):
    """Devuelve un mensaje de error, o None si la contraseña es aceptable."""
    if len(contrasena) < 8:
        return "La contraseña debe tener al menos 8 caracteres."
    if not re.search(r"[A-Za-z]", contrasena) or not re.search(r"\d", contrasena):
        return "La contraseña debe combinar letras y números."
    return None


def normalizar_usuario(usuario):
    return re.sub(r"\s+", "", (usuario or "").strip().lower())


def _limpiar(palabra):
    """'Vásquez' -> 'vasquez', 'Peña' -> 'pena'; quita todo lo que no sea letra."""
    import unicodedata
    sin_tildes = unicodedata.normalize("NFKD", palabra).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", sin_tildes.lower())


def generar_usuario(nombres, apellidos, existentes=None):
    """Usuario automático: inicial del primer nombre + primer apellido.

    'Joshua', 'Vásquez Rojas' -> jvasquez; si existe -> jvasquezr; luego jvasquez2, jvasquez3...
    """
    n = [_limpiar(x) for x in (nombres or "").split()]
    a = [_limpiar(x) for x in (apellidos or "").split()]
    n, a = [x for x in n if x], [x for x in a if x]
    if not n or not a:
        return None
    base = (n[0][0] + a[0])[:28]
    if existentes is None:
        existentes = {u["usuario"] for u in listar_usuarios()}
    candidatos = [base] + ([base + a[1][0]] if len(a) > 1 else [])
    candidatos += [f"{base}{i}" for i in range(2, 100)]
    return next(c for c in candidatos if c not in existentes)


# ---------------------------------------------------------------------------
# Usuarios
# ---------------------------------------------------------------------------
def autenticar(usuario, contrasena):
    """Devuelve el usuario (dict) si las credenciales son válidas; si no, None."""
    usuario = normalizar_usuario(usuario)
    with conectar() as con, con.cursor() as cur:
        cur.execute("select usuario, nombre, rol, contrasena, activo from usuarios where usuario = %s",
                    (usuario,))
        fila = cur.fetchone()
    valido = bool(fila and fila[4] and verificar(contrasena, fila[3]))
    registrar_acceso(usuario, "contrasena", valido)
    if not valido:
        return None
    return {"usuario": fila[0], "nombre": fila[1], "rol": fila[2]}


def obtener_usuario(usuario):
    """Usuario activo (dict) o None. Lo usa «¿Recordarme?»."""
    with conectar() as con, con.cursor() as cur:
        cur.execute("select usuario, nombre, rol from usuarios where usuario = %s and activo", (usuario,))
        fila = cur.fetchone()
    return {"usuario": fila[0], "nombre": fila[1], "rol": fila[2]} if fila else None


def listar_usuarios():
    with conectar() as con, con.cursor() as cur:
        cur.execute("""
            select u.usuario, u.nombre, u.rol, u.activo, u.creado, count(r.id) as rostros
            from usuarios u left join rostros r on r.usuario = u.usuario
            group by u.usuario order by u.usuario""")
        cols = [d.name for d in cur.description]
        return [dict(zip(cols, f)) for f in cur.fetchall()]


def crear_usuario(usuario, nombre, rol, contrasena):
    usuario = normalizar_usuario(usuario)
    if not re.fullmatch(r"[a-z0-9._-]{3,30}", usuario):
        raise ValueError("El usuario debe tener 3 a 30 caracteres: letras, números, punto, guion o guion bajo.")
    if rol not in cfg.ROLES:
        raise ValueError(f"Rol no válido: {rol}")
    error = validar_contrasena(contrasena)
    if error:
        raise ValueError(error)
    with conectar() as con, con.cursor() as cur:
        cur.execute("select 1 from usuarios where usuario = %s", (usuario,))
        if cur.fetchone():
            raise ValueError(f"El usuario «{usuario}» ya existe.")
        cur.execute("insert into usuarios (usuario, nombre, rol, contrasena) values (%s, %s, %s, %s)",
                    (usuario, nombre.strip(), rol, cifrar(contrasena)))
    return usuario


def cambiar_contrasena(usuario, nueva):
    error = validar_contrasena(nueva)
    if error:
        raise ValueError(error)
    with conectar() as con, con.cursor() as cur:
        cur.execute("update usuarios set contrasena = %s where usuario = %s", (cifrar(nueva), usuario))


def actualizar_usuario(usuario, nombre, rol, activo):
    if rol not in cfg.ROLES:
        raise ValueError(f"Rol no válido: {rol}")
    with conectar() as con, con.cursor() as cur:
        cur.execute("update usuarios set nombre = %s, rol = %s, activo = %s where usuario = %s",
                    (nombre.strip(), rol, activo, usuario))


def eliminar_usuario(usuario):
    with conectar() as con, con.cursor() as cur:
        cur.execute("delete from usuarios where usuario = %s", (usuario,))  # sus rostros se borran en cascada


def contar_administradores_activos():
    with conectar() as con, con.cursor() as cur:
        cur.execute("select count(*) from usuarios where rol = 'Administrador' and activo")
        return cur.fetchone()[0]


# ---------------------------------------------------------------------------
# Accesos
# ---------------------------------------------------------------------------
def registrar_acceso(usuario, metodo, exito):
    try:
        with conectar() as con, con.cursor() as cur:
            cur.execute("insert into accesos (usuario, metodo, exito) values (%s, %s, %s)",
                        (usuario or None, metodo, exito))
    except Exception:
        pass  # el registro de accesos nunca debe impedir el ingreso


def ultimos_accesos(limite=50):
    with conectar() as con, con.cursor() as cur:
        cur.execute("select fecha, usuario, metodo, exito from accesos order by fecha desc limit %s", (limite,))
        cols = [d.name for d in cur.description]
        return [dict(zip(cols, f)) for f in cur.fetchall()]


def paginas_del_rol(rol):
    return cfg.ROLES.get(rol, [])
