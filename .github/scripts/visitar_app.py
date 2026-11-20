"""Abre la app web con un navegador real; si está dormida, pulsa el botón para despertarla."""

import os
import re
import sys

from playwright.sync_api import sync_playwright

url = os.environ.get("APP_URL", "").strip()
if not url:
    sys.exit("Falta la variable APP_URL (Settings → Secrets and variables → Actions → Variables).")

with sync_playwright() as p:
    navegador = p.chromium.launch()
    pagina = navegador.new_page()
    pagina.goto(url, wait_until="domcontentloaded", timeout=90_000)
    pagina.wait_for_timeout(10_000)

    despertar = pagina.get_by_role("button", name=re.compile(r"get this app back up|wake", re.I))
    if despertar.count():
        print("La app estaba dormida: despertándola…")
        despertar.first.click()
        pagina.wait_for_timeout(120_000)  # le da tiempo a arrancar
    else:
        pagina.wait_for_timeout(30_000)   # una visita normal, con la sesión abierta un rato

    print("Visitada:", url, "·", pagina.title())
    navegador.close()
