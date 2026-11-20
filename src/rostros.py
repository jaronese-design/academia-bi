"""Reconocimiento facial con OpenCV: YuNet detecta el rostro y SFace calcula su huella.

La huella es un vector de 128 números; se guarda en Supabase (columna vector)
y la búsqueda del rostro más parecido se hace en la base con pgvector.
Las fotos nunca se guardan.
"""

import urllib.request

from . import config as cfg
from .nube import conectar


class ErrorRostro(Exception):
    """Problema que se le muestra tal cual al usuario."""


_modelos = {}


def _ruta_modelo(nombre, carpeta_url):
    ruta = cfg.DIR_MODELOS / nombre
    if not ruta.exists() or ruta.stat().st_size < 10_000:
        cfg.DIR_MODELOS.mkdir(parents=True, exist_ok=True)
        url = f"{cfg.URL_MODELOS}/{carpeta_url}/{nombre}"
        try:
            urllib.request.urlretrieve(url, ruta)
        except Exception as e:
            ruta.unlink(missing_ok=True)
            raise ErrorRostro(
                f"No se pudo descargar el modelo {nombre}. Revisa tu conexión a internet "
                f"o descárgalo manualmente desde {url} y guárdalo en la carpeta 'modelos'.") from e
    return str(ruta)


def _cargar():
    if not _modelos:
        import cv2
        _modelos["cv2"] = cv2
        _modelos["detector"] = cv2.FaceDetectorYN.create(
            _ruta_modelo(cfg.MODELO_DETECTOR, "face_detection_yunet"), "", (320, 320), 0.85, 0.3, 5000)
        _modelos["reconocedor"] = cv2.FaceRecognizerSF.create(
            _ruta_modelo(cfg.MODELO_RECONOCEDOR, "face_recognition_sface"), "")
    return _modelos


def huella(imagen_bytes):
    """Foto (bytes de JPG/PNG) -> lista de 128 números. Exige exactamente un rostro."""
    import io

    import numpy as np
    from PIL import Image, ImageOps
    try:
        foto = ImageOps.exif_transpose(Image.open(io.BytesIO(imagen_bytes))).convert("RGB")
    except Exception as e:
        raise ErrorRostro("No se pudo leer la imagen. Usa un archivo JPG o PNG.") from e
    foto.thumbnail((1280, 1280))  # las fotos de celular son muy grandes; se reducen sin deformarlas
    m = _cargar()
    cv2 = m["cv2"]
    img = cv2.cvtColor(np.array(foto), cv2.COLOR_RGB2BGR)
    alto, ancho = img.shape[:2]
    m["detector"].setInputSize((ancho, alto))
    _, rostros = m["detector"].detect(img)
    if rostros is None or len(rostros) == 0:
        raise ErrorRostro("No se detectó ningún rostro. Mira a la cámara con buena luz.")
    if len(rostros) > 1:
        raise ErrorRostro("Se detectó más de un rostro. Debe aparecer solo una persona.")
    alineado = m["reconocedor"].alignCrop(img, rostros[0])
    vector = m["reconocedor"].feature(alineado).flatten()
    return [float(x) for x in vector]


def _literal(vector):
    return "[" + ",".join(f"{x:.6f}" for x in vector) + "]"


def registrar(usuario, imagen_bytes):
    """Guarda la huella de una foto para el usuario. Devuelve cuántas tiene registradas."""
    vector = huella(imagen_bytes)
    with conectar() as con, con.cursor() as cur:
        cur.execute("select count(*) from rostros where usuario = %s", (usuario,))
        if cur.fetchone()[0] >= cfg.ROSTROS_POR_USUARIO:
            raise ErrorRostro(f"Ya tienes {cfg.ROSTROS_POR_USUARIO} fotos registradas. Elimina alguna para agregar otra.")
        cur.execute("insert into rostros (usuario, huella) values (%s, %s::vector)", (usuario, _literal(vector)))
        cur.execute("select count(*) from rostros where usuario = %s", (usuario,))
        return cur.fetchone()[0]


def identificar(imagen_bytes):
    """Busca el rostro más parecido entre los usuarios activos.

    Devuelve (usuario_dict o None, similitud). Solo identifica si supera el umbral.
    """
    vector = _literal(huella(imagen_bytes))
    with conectar() as con, con.cursor() as cur:
        cur.execute("""
            select u.usuario, u.nombre, u.rol, 1 - (r.huella <=> %s::vector) as similitud
            from rostros r join usuarios u on u.usuario = r.usuario
            where u.activo
            order by r.huella <=> %s::vector
            limit 1""", (vector, vector))
        fila = cur.fetchone()
    if not fila:
        return None, 0.0
    similitud = float(fila[3])
    if similitud < cfg.ROSTRO_UMBRAL:
        return None, similitud
    return {"usuario": fila[0], "nombre": fila[1], "rol": fila[2]}, similitud


def contar(usuario):
    with conectar() as con, con.cursor() as cur:
        cur.execute("select count(*) from rostros where usuario = %s", (usuario,))
        return cur.fetchone()[0]


def eliminar_todos(usuario):
    with conectar() as con, con.cursor() as cur:
        cur.execute("delete from rostros where usuario = %s", (usuario,))
