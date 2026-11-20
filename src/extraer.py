"""Paso 1: leer las fuentes y sacar las filas crudas de cursos.

Formatos aceptados:
  * Páginas de la lista de cursos de Q10 guardadas como .html / .htm
  * Notebooks .ipynb con el HTML pegado en la variable html_inputs
  * Papelitos ya procesados: notebooks .ipynb con la variable salida_texto,
    o archivos .txt con una línea por curso, por ejemplo:
        8:30-10:00AM M-W-F         Barbara Cubas BST/201/29
        8:30-10:00AM (M-W-F)       Barbara Cubas BST/201/29
"""

import ast
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

from . import config as cfg


# ---------------------------------------------------------------------------
# Lectura de archivos
# ---------------------------------------------------------------------------
def _cadenas_de_notebook(ruta, variable):
    """Textos asignados a `variable` en las celdas de un notebook (sin ejecutarlo)."""
    nb = json.loads(Path(ruta).read_text(encoding="utf-8"))
    textos = []
    for celda in nb.get("cells", []):
        if celda.get("cell_type") != "code":
            continue
        codigo = celda["source"]
        if isinstance(codigo, list):
            codigo = "".join(codigo)
        try:
            arbol = ast.parse(codigo)
        except SyntaxError:
            continue
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == variable for t in nodo.targets
            ):
                try:
                    valor = ast.literal_eval(nodo.value)
                except ValueError:
                    continue
                if isinstance(valor, str):
                    valor = [valor]
                textos.extend(v for v in valor if isinstance(v, str) and v.strip())
    return textos


def _archivos(rutas):
    for r in rutas:
        p = Path(r)
        if p.is_dir():
            yield from sorted(a for a in p.iterdir() if a.is_file())
        elif p.exists():
            yield p
        else:
            print(f"[aviso] No se encontró: {r}", file=sys.stderr)


def leer_entradas(rutas):
    """Devuelve (bloques_html, lineas_papelitos) a partir de carpetas o archivos."""
    htmls, papelitos = [], []
    for a in _archivos(rutas):
        ext = a.suffix.lower()
        if ext in (".html", ".htm"):
            htmls.append(a.read_text(encoding="utf-8", errors="ignore"))
        elif ext == ".ipynb":
            htmls.extend(_cadenas_de_notebook(a, "html_inputs"))
            for texto in _cadenas_de_notebook(a, "salida_texto"):
                papelitos.extend(texto.splitlines())
        elif ext == ".txt":
            papelitos.extend(a.read_text(encoding="utf-8", errors="ignore").splitlines())
    return htmls, papelitos


def periodo_desde_rutas(rutas):
    """Busca un periodo AAAA-MM (o AAAA-M) en los nombres de carpeta o archivo."""
    for r in rutas:
        for parte in reversed(Path(r).resolve().parts):
            m = re.fullmatch(r"(\d{4})-(\d{1,2})", parte)
            if m and 1 <= int(m.group(2)) <= 12:
                return f"{m.group(1)}-{int(m.group(2)):02d}"
    return None


# ---------------------------------------------------------------------------
# Formato 1: HTML de Q10
# ---------------------------------------------------------------------------
def extraer_filas(bloques):
    """Una fila (dict) por curso, con los textos tal como vienen del sistema."""
    cursos = {}
    for html in bloques:
        soup = BeautifulSoup(html, "html.parser")
        for fila in soup.find_all("tr"):
            tds = fila.find_all("td", recursive=False)
            if len(tds) < 7:
                continue
            enlace = tds[0].find("a", class_="opendetails")
            if not enlace:
                continue

            nombre = enlace.get_text(" ", strip=True)
            m_id = re.search(r"/Curso/(\d+)/", enlace.get("href", ""))
            codigo = tds[0].find("span", class_="content")
            m_alum = re.match(r"\s*(\d+)\s*(?:\((\d+)\))?", tds[1].get_text())
            fechas = re.findall(r"\d{1,2}/\d{1,2}/\d{4}", tds[2].get_text())

            id_curso = m_id.group(1) if m_id else nombre
            cursos[id_curso] = {
                "id_curso": id_curso,
                "codigo_curso": codigo.get_text(strip=True) if codigo else "",
                "nombre_curso": nombre,
                "alumnos": int(m_alum.group(1)) if m_alum else 0,
                "valor_parentesis": int(m_alum.group(2)) if m_alum and m_alum.group(2) else None,
                "fecha_desde": fechas[0] if fechas else "",
                "fecha_hasta": fechas[1] if len(fechas) > 1 else "",
                "periodo": tds[3].get_text(strip=True),
                "docente": tds[4].get_text(strip=True),
                "nivel": tds[5].get_text(strip=True),
                "aula_asignada_texto": tds[6].get_text(" ", strip=True),
                "fuente": "Q10 (HTML)",
            }
    return list(cursos.values())


# ---------------------------------------------------------------------------
# Formato 2: papelitos (texto ya procesado)
# ---------------------------------------------------------------------------
_LINEA_PAPELITO = re.compile(
    r"^\s*(?P<hora>\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\s*[AP]M)\s+"
    r"\(?(?P<frec>[A-Za-z-]+)\)?\s+"
    r"(?P<docente>.+?)\s+"
    r"(?P<nivel>[A-Z]+\d*)/(?P<aula>\d+)/(?P<alumnos>\d+)\s*$",
    re.I,
)

# Código corto -> texto de nivel que la limpieza vuelve a convertir en el mismo código.
_TEXTO_NIVEL = [
    ("BST", "Basic Start"),
    ("MET", "Methodology"),
    ("PI", "Pre Intermediate"),
    ("PA", "Pre Advanced"),
    ("B", "Basic"),
    ("I", "Intermediate"),
    ("A", "Advanced"),
]


def _codigo_nivel(codigo):
    """Unifica variantes: BStart -> BST, M05 -> MET05."""
    up = codigo.upper()
    if up in ("BSTART", "BS"):
        return "BST"
    m = re.fullmatch(r"M(\d+)", up)
    if m:
        return f"MET{m.group(1)}"
    return up


def _docente(nombre):
    """'Carlos SALAZAR' -> 'Carlos Salazar'; nombres de relleno -> vacío."""
    nombre = " ".join(nombre.split())
    if nombre.lower().replace("-", " ") in cfg.DOCENTES_VACIOS:
        return ""
    if any(p.isupper() and len(p) > 1 for p in nombre.split()):
        nombre = " ".join(p.capitalize() for p in nombre.split())
    return nombre


def _nivel_texto(codigo):
    for prefijo, nombre in _TEXTO_NIVEL:
        if codigo.startswith(prefijo):
            numero = codigo[len(prefijo):]
            return f"{nombre} {numero}".strip()
    return codigo


def filas_desde_papelitos(lineas, periodo_id):
    """Convierte las líneas de papelitos al mismo formato crudo que extraer_filas.

    Los papelitos no traen cupo, fechas, público ni el número de curso de Q10:
    esos campos quedan vacíos y se genera un identificador propio.
    """
    anio, mes = periodo_id.split("-")
    periodo_texto = f"{anio}-{cfg.NOMBRE_MES[int(mes)]}"
    filas, ignoradas = [], 0
    for linea in lineas:
        if not linea.strip():
            continue
        m = _LINEA_PAPELITO.match(linea)
        if not m:
            ignoradas += 1
            continue
        hora = m["hora"].replace(" ", "")
        frec = m["frec"].upper()
        docente = _docente(m["docente"])
        nivel = _codigo_nivel(m["nivel"])
        aula = m["aula"]
        sin_aula = int(aula) == 0
        n = len(filas) + 1
        filas.append({
            "id_curso": f"P{anio}{mes}-{n:03d}",
            "codigo_curso": f"{nivel}-{frec}-{hora}-{aula}",
            "nombre_curso": f"{_nivel_texto(nivel)} {hora} ({frec})",
            "alumnos": int(m["alumnos"]),
            "valor_parentesis": None,
            "fecha_desde": "",
            "fecha_hasta": "",
            "periodo": periodo_texto,
            "docente": docente,
            "nivel": _nivel_texto(nivel),
            "aula_asignada_texto": "" if sin_aula else f"Aula {aula}",
            "fuente": "Papelitos (texto)",
        })
    if ignoradas:
        print(f"[aviso] {ignoradas} líneas de papelitos no tienen el formato esperado y se omitieron",
              file=sys.stderr)
    return filas
