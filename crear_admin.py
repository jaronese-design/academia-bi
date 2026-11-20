"""Crea el primer usuario (o cualquier otro) en Supabase desde la terminal.

Uso:  python crear_admin.py
      python crear_admin.py --usuario admin --nombre "Ana Pérez" --rol Administrador
La contraseña se pide sin mostrarse en pantalla.
"""

import argparse
import getpass

from src import config as cfg
from src import seguridad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--usuario")
    ap.add_argument("--nombre")
    ap.add_argument("--rol", choices=list(cfg.ROLES), default="Administrador")
    ap.add_argument("--contrasena", help="Solo para pruebas; mejor deja que el programa la pida")
    a = ap.parse_args()
    usuario = a.usuario or input("Usuario (sin espacios): ")
    nombre = a.nombre or input("Nombre completo: ")
    clave = a.contrasena
    while not clave:
        clave = getpass.getpass("Contraseña (mín. 8, letras y números): ")
        if getpass.getpass("Repite la contraseña: ") != clave:
            print("No coinciden, intenta otra vez.")
            clave = None
    try:
        creado = seguridad.crear_usuario(usuario, nombre, a.rol, clave)
        print(f"Usuario «{creado}» creado con rol {a.rol}. Ya puedes ingresar con: streamlit run app.py")
    except ValueError as e:
        print(f"No se creó el usuario: {e}")


if __name__ == "__main__":
    main()
