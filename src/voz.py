"""Voz: Whisper (voz → texto, en tu PC), comandos para moverse en la app y edge-tts (texto → voz).

- La voz se transcribe localmente con faster-whisper: el audio no sale de la computadora.
- La voz NO se usa para identificar a nadie; solo se convierte en texto.
- edge-tts recibe solo el texto de la respuesta (sin datos personales) para leerlo en voz alta.
"""

import io
import re
import unicodedata

from . import config as cfg


class ErrorVoz(Exception):
    """Problema que se le muestra tal cual al usuario."""


# ---------------------------------------------------------------------------
# Voz → texto (Whisper)
# ---------------------------------------------------------------------------
_whisper = {}

VOCABULARIO = ("Asistente de la academia American English. Alumnos, cursos, ocupación, aulas, horarios, docentes, "
               "tendencias, calidad de datos, Basic, Basic Start, Pre Intermediate, Intermediate, Pre Advanced, "
               "Advanced, Lunes, Miércoles, Viernes, sábado, domingo, junio, julio, agosto, septiembre, octubre.")


def _modelo():
    if "modelo" not in _whisper:
        try:
            from faster_whisper import WhisperModel
        except ImportError as e:
            raise ErrorVoz("Falta instalar el reconocimiento de voz: python -m pip install -r requirements.txt") from e
        try:
            _whisper["modelo"] = WhisperModel(cfg.VOZ_MODELO, device="cpu", compute_type="int8",
                                              download_root=str(cfg.DIR_MODELOS / "whisper"))
        except Exception as e:
            raise ErrorVoz("No se pudo descargar el modelo de voz Whisper. Revisa tu conexión a internet "
                           "(solo se descarga la primera vez).") from e
    return _whisper["modelo"]


def modelo_listo():
    return "modelo" in _whisper


def _wav_a_muestras(audio_bytes):
    """WAV (lo que entrega el micrófono de Streamlit) → arreglo float32 mono a 16 kHz, sin depender de PyAV."""
    import wave

    import numpy as np
    with wave.open(io.BytesIO(audio_bytes)) as w:
        canales, ancho, tasa, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        crudo = w.readframes(n)
    if ancho != 2:
        raise ValueError("solo PCM de 16 bits")
    x = np.frombuffer(crudo, dtype=np.int16).astype(np.float32) / 32768.0
    if canales > 1:
        x = x.reshape(-1, canales).mean(axis=1)
    if tasa != 16000 and len(x):
        nuevo = int(len(x) * 16000 / tasa)
        x = np.interp(np.linspace(0, len(x) - 1, nuevo), np.arange(len(x)), x).astype(np.float32)
    return x


def transcribir(audio_bytes):
    """Audio (WAV del micrófono) → texto en español. Lanza ErrorVoz si no se entiende nada."""
    try:
        audio = _wav_a_muestras(audio_bytes)
    except Exception:
        audio = io.BytesIO(audio_bytes)  # otro formato: lo decodifica faster-whisper
    if not isinstance(audio, io.BytesIO) and len(audio) < 16000 * 0.4:
        raise ErrorVoz("La grabación fue muy corta. Mantén pulsado un poco más mientras hablas.")
    segmentos, _ = _modelo().transcribe(audio, language="es", beam_size=5, vad_filter=True,
                                        initial_prompt=VOCABULARIO, condition_on_previous_text=False)
    texto = " ".join(s.text.strip() for s in segmentos).strip()
    if not texto:
        raise ErrorVoz("No se escuchó nada. Acércate al micrófono y vuelve a intentarlo.")
    return texto


# ---------------------------------------------------------------------------
# Comandos para moverse en la app
# ---------------------------------------------------------------------------
def normalizar(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9ñ ]", " ", sin_tildes)).strip()


# palabra clave (normalizada) -> página
PALABRAS_PAGINA = [
    (r"\bresumen\b|\binicio\b|\bprincipal\b|\bejecutivo\b", "resumen"),
    (r"\bocupacion\b|\bgrupos?\b", "ocupacion"),
    (r"\baulas?\b|\bhorarios?\b", "aulas"),
    (r"\bdocentes?\b|\bprofesor(es|a|as)?\b", "docentes"),
    (r"\btendencias?\b|\bevolucion\b", "tendencias"),
    (r"\bcalidad\b", "calidad"),
    (r"\basistente\b|\bchat\b", "asistente"),
    (r"\bperfil\b|\bmi cuenta\b|\bcuenta\b", "cuenta"),
    (r"\busuarios\b|\baccesos\b", "usuarios"),
]
VERBOS = (r"^(por favor )?(abre|abrir|abreme|ir|ve|vamos|vete|llevame|lleva|muestra|muestrame|mostrar|ensename|"
          r"ver|entra|entrar|pasa|pasar|cambia|cambiar|pon|poner|selecciona|seleccionar|regresa|regresar|vuelve|volver)\b")
PREGUNTA = r"^(que|cual|cuales|cuanto|cuantos|cuantas|como|donde|quien|quienes|por que|porque|compara|comparar|dime|hay)\b"
MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
         "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}


def _buscar_periodo(t, periodos):
    """Periodo AAAA-MM mencionado (por mes y, si lo dice, año), o 'anterior'/'siguiente' relativo."""
    if re.search(r"\bmes (anterior|pasado)\b", t):
        return "anterior"
    if re.search(r"\bmes siguiente\b|\bsiguiente mes\b|\bproximo mes\b", t):
        return "siguiente"
    if re.search(r"\b(ultimo|mas reciente|actual)\b", t) and re.search(r"\bmes\b|\bperiodo\b", t):
        return periodos[-1] if periodos else None
    for nombre, n in MESES.items():
        if re.search(rf"\b{nombre}\b", t):
            anio = re.search(r"\b(20\d\d)\b", t)
            candidatos = [p for p in periodos if int(p[5:]) == n and (not anio or p[:4] == anio.group(1))]
            return candidatos[-1] if candidatos else f"no:{nombre}"
    return None


def interpretar(texto, paginas, periodos):
    """Decide qué hacer con lo que dijo el usuario.

    paginas: claves de página que el rol puede ver (más 'cuenta'); periodos: ids AAAA-MM disponibles, en orden.
    Devuelve dict con tipo: 'navegar' | 'salir' | 'actualizar' | 'pregunta' | 'desconocido' y los datos necesarios.
    """
    t = normalizar(texto)
    palabras = t.split()
    if re.search(r"\bcerrar sesion\b|^(salir|cerrar)( de la app| de la aplicacion)?$", t):
        return {"tipo": "salir"}
    if re.search(r"^(actualizar?|actualiza|refrescar?|recargar?)( los)?( datos)?$", t):
        return {"tipo": "actualizar"}

    es_pregunta = "?" in texto or "¿" in texto or bool(re.search(PREGUNTA, t))
    es_orden = bool(re.search(VERBOS, t)) or len(palabras) <= 3
    if es_pregunta or not es_orden:
        return {"tipo": "pregunta", "texto": texto.strip()}

    pagina = next((p for patron, p in PALABRAS_PAGINA if re.search(patron, t)), None)
    periodo = _buscar_periodo(t, periodos)
    if not pagina and not periodo:
        return {"tipo": "pregunta", "texto": texto.strip()} if len(palabras) > 3 else {"tipo": "desconocido"}
    if pagina and pagina not in paginas:
        return {"tipo": "sin_permiso", "pagina": pagina}
    if isinstance(periodo, str) and periodo.startswith("no:"):
        return {"tipo": "sin_periodo", "mes": periodo[3:], "pagina": pagina}
    return {"tipo": "navegar", "pagina": pagina, "periodo": periodo}


# ---------------------------------------------------------------------------
# Texto → voz (edge-tts)
# ---------------------------------------------------------------------------
def limpiar_para_voz(texto):
    t = re.sub(r"```.*?```", "", texto, flags=re.S)
    t = re.sub(r"[*_#`>|]", "", t)
    t = re.sub(r"^\s*[-•]\s*", "", t, flags=re.M)
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)      # 2,105 -> 2105 (en español la coma es decimal)
    t = re.sub(r"(\d)\.(\d)", r"\1 punto \2", t)   # 65.7 -> 65 punto 7
    t = t.replace("%", " por ciento").replace(" vs.", " frente a").replace(" vs ", " frente a ")
    t = re.sub(r"\s+", " ", t).strip()
    return t[:1500]


def sintetizar(texto):
    """Respuesta en audio MP3 con voz peruana, o None si no hay internet o falta edge-tts."""
    try:
        import asyncio

        import edge_tts
    except ImportError:
        return None
    limpio = limpiar_para_voz(texto)
    if not limpio:
        return None

    async def _generar():
        datos = bytearray()
        com = edge_tts.Communicate(limpio, cfg.VOZ_TTS, rate=cfg.VOZ_VELOCIDAD)
        async for parte in com.stream():
            if parte["type"] == "audio":
                datos.extend(parte["data"])
        return bytes(datos)

    try:
        audio = asyncio.run(_generar())
        return audio or None
    except Exception:
        return None
