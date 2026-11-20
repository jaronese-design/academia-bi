"""Configuración del proyecto: todo lo que podrías querer cambiar está aquí."""

import os
import sys
from pathlib import Path

# Carpeta raíz del proyecto (donde están datos/, salidas/ y el .env).
#  * EDUDATA_RAIZ: la fija el Cargador de escritorio (C#) al llamar al ETL.
#  * Empaquetado con PyInstaller (etl/etl.exe): la carpeta de arriba de etl/.
#  * Ejecutando con Python: la carpeta del proyecto.
if os.getenv("EDUDATA_RAIZ"):
    RAIZ = Path(os.environ["EDUDATA_RAIZ"]).resolve()
elif getattr(sys, "frozen", False):
    RAIZ = Path(sys.executable).resolve().parent.parent
else:
    RAIZ = Path(__file__).resolve().parent.parent
DIR_HISTORICO = RAIZ / "datos" / "historico"
DIR_PAPELERA = RAIZ / "datos" / "papelera"      # meses borrados o reemplazados (se pueden restaurar)
ARCHIVO_BITACORA = RAIZ / "datos" / "bitacora.csv"
DIR_PAPELITOS = RAIZ / "salidas" / "papelitos"

# Aulas del edificio, en el orden en que salen en los papelitos.
# Si se agrega un aula nueva, añádela aquí.
AULAS = [
    "101",
    "201", "202", "203", "204",
    "301", "302", "303", "304",
    "401", "402", "403", "404",
    "501", "502", "503", "504",
]
# El sistema a veces registra el aula 101 como "100".
AULAS_EQUIVALENTES = {"100": "101"}

# Público del curso (sufijo del aula en el nombre: "AULA 204-AD").
PUBLICO = {
    "AD": "Adultos",
    "MX": "Mixto",
    "CH": "Niños",
}

# Programas: prefijo del código corto -> (nombre, orden en la progresión).
# El orden importa: el más largo va primero para que "PI" no se confunda con "I".
PROGRAMAS = [
    ("BST", "Basic Start", 1),
    ("MET", "Metodología de inglés", 7),
    ("PI", "Pre Intermediate", 3),
    ("PA", "Pre Advanced", 5),
    ("B", "Basic", 2),
    ("I", "Intermediate", 4),
    ("A", "Advanced", 6),
]

# Frecuencias: código normalizado -> (nombre para mostrar, orden).
FRECUENCIAS = {
    "M-W-F": ("Lun-Mié-Vie", 1),
    "TUE-THU": ("Mar-Jue", 2),
    "SATURDAY": ("Sábado", 3),
    "SUNDAY": ("Domingo", 4),
}

# Franjas horarias según la hora de inicio (minutos desde medianoche).
FRANJAS = [
    (0, 12 * 60, "Mañana"),
    (12 * 60, 18 * 60, "Tarde"),
    (18 * 60, 24 * 60, "Noche"),
]

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}
NOMBRE_MES = {v: k.capitalize() for k, v in MESES.items() if k != "setiembre"}

# Docentes escritos de distinta forma en distintos meses -> nombre único.
# Agrega aquí los casos que confirmes con la academia, por ejemplo:
#   "Pablo Huamani": "Juan Pablo Huamani",
DOCENTES_ALIAS = {
}

# Nombres de relleno que en los papelitos significan "sin docente".
DOCENTES_VACIOS = {"por asignar", "sin docente", "aa aaa", ""}

# ---------------------------------------------------------------------------
# App web (Streamlit): roles y páginas que puede ver cada uno
# ---------------------------------------------------------------------------
PAGINAS_APP = {
    "resumen": "Resumen ejecutivo",
    "ocupacion": "Ocupación de grupos",
    "aulas": "Aulas y horarios",
    "docentes": "Docentes",
    "tendencias": "Tendencias",
    "calidad": "Calidad de datos",
    "asistente": "Asistente IA",
}
ROLES = {
    "Administrador": list(PAGINAS_APP) + ["usuarios"],
    "Dirección": ["resumen", "tendencias", "asistente"],
    "Coordinación": ["ocupacion", "aulas", "docentes", "calidad"],
}

# Asistente IA (Claude API): preguntas en lenguaje natural -> SQL de solo lectura
MODELO_IA = "claude-haiku-5-5"   # económico; para respuestas más finas: "claude-sonnet-5-5"
IA_MAX_TOKENS = 1500             # largo máximo de cada respuesta de Claude
IA_MAX_PASOS = 4                 # consultas SQL que puede hacer Claude por pregunta
IA_MAX_FILAS = 500               # filas máximas que devuelve una consulta
IA_PREGUNTAS_POR_SESION = 30     # límite de preguntas por inicio de sesión (controla el gasto)

# Reconocimiento facial (OpenCV YuNet + SFace)
DIR_MODELOS = RAIZ / "modelos"
MODELO_DETECTOR = "face_detection_yunet_2023mar.onnx"
MODELO_RECONOCEDOR = "face_recognition_sface_2021dec.onnx"
URL_MODELOS = "https://github.com/opencv/opencv_zoo/raw/main/models"
ROSTRO_UMBRAL = 0.40      # similitud coseno mínima (OpenCV recomienda 0.363); más alto = más estricto
ROSTROS_POR_USUARIO = 5   # máximo de fotos registradas por persona
INTENTOS_MAXIMOS = 5      # intentos fallidos (contraseña o rostro) antes de bloquear 60 s
ROSTRO_SEGUNDOS = 5       # segundos que el rostro debe estar quieto antes de tomar la foto
RECORDAR_DIAS = 7         # "¿Recordarme?": días que la sesión queda abierta en ese navegador

# Detector de rostros en el navegador (MediaPipe). Si no carga, la ventana usa solo detección de movimiento.
MP_BUNDLE = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs"
MP_WASM = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm"
MP_MODELO = ("https://storage.googleapis.com/mediapipe-models/face_detector/"
             "blaze_face_short_range/float16/1/blaze_face_short_range.tflite")

# Encabezado de la app (después de iniciar sesión)
APP_TITULO = "Big Data Analytics"
APP_LEMA = "Analiza. Descubre. Decide."

# Página de inicio de sesión (imágenes en la carpeta assets/)
DIR_ASSETS = RAIZ / "assets"
LOGIN_BANNER = "banner_login.png"   # cámbiala cada mes por la imagen de inicios de clase
LOGIN_LOGOS = ["logo_american.png", "logo_liberty.png"]

# Voz (micrófono): Whisper transcribe en tu PC; edge-tts lee las respuestas del Asistente
VOZ_MODELO = "base"                 # tiny | base | small (más grande = entiende mejor, pero es más lento)
VOZ_TTS = "es-PE-CamilaNeural"      # voz peruana; también "es-PE-AlexNeural" (masculina)
VOZ_VELOCIDAD = "+5%"
