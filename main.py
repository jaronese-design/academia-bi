"""
Proyecto academia-bi: extrae los cursos del sistema y arma el modelo para Power BI.

Uso:
    python main.py entrada/2026-10             # carpeta con .html, .ipynb o papelitos .txt del mes
    python main.py pagina1.html pagina2.html   # archivos sueltos
    python main.py archivo.ipynb --periodo 2026-07   # si el periodo no está en el nombre de la carpeta
    python main.py --solo-modelo               # vuelve a subir a Supabase todo el historial existente
"""

import argparse
import re
import sys
from datetime import datetime

from src import config as cfg
from src.exportar import guardar_historico, guardar_papelitos, leer_historico
from src.extraer import extraer_filas, filas_desde_papelitos, leer_entradas, periodo_desde_rutas
from src.transformar import construir_modelo, limpiar
from src import nube


def main():
    ap = argparse.ArgumentParser(description="Extrae cursos y actualiza el modelo de Power BI.")
    ap.add_argument("entradas", nargs="*", help="Carpetas, .html, .ipynb o .txt del mes a cargar")
    ap.add_argument("--periodo", help="Periodo AAAA-MM; necesario para papelitos si la carpeta no lo indica")
    ap.add_argument("--sin-nube", action="store_true", help="No sube los datos a Supabase en esta ejecución")
    ap.add_argument("--solo-modelo", action="store_true",
                    help="No carga nada nuevo; reconstruye el modelo desde datos/historico y lo sube a Supabase")
    args = ap.parse_args()

    if not args.entradas and not args.solo_modelo:
        ap.print_help()
        sys.exit(1)

    if args.entradas:
        htmls, lineas = leer_entradas(args.entradas)
        filas = extraer_filas(htmls)

        if lineas:
            periodo_pap = args.periodo or periodo_desde_rutas(args.entradas)
            if not periodo_pap or not re.fullmatch(r"\d{4}-\d{2}", periodo_pap):
                print("Se encontraron papelitos, pero no se sabe de qué mes son.\n"
                      "Pon el archivo en una carpeta AAAA-MM (por ejemplo entrada/2026-07) "
                      "o usa --periodo 2026-07.")
                sys.exit(1)
            filas += filas_desde_papelitos(lineas, periodo_pap)

        if not filas:
            print("No se encontraron cursos en las entradas.")
            sys.exit(1)

        df = limpiar(filas, fecha_extraccion=datetime.now().replace(microsecond=0))
        periodo = args.periodo or df["periodo_id"].mode()[0]
        descartados = int((df["periodo_id"] != periodo).sum())
        df = df[df["periodo_id"] == periodo]
        if descartados:
            print(f"Cursos de otro mes : {descartados} (se cargarán con su propio mes)")

        ruta_hist = guardar_historico(df, periodo)
        ruta_pap = guardar_papelitos(df, periodo)

        print(f"Periodo            : {periodo}")
        print(f"Fuente             : {', '.join(sorted(df['fuente'].unique()))}")
        print(f"Cursos             : {len(df)}")
        print(f"Alumnos            : {int(df['alumnos'].sum())}")
        print(f"Sin docente        : {int(df['sin_docente'].sum())}")
        if df["valor_parentesis"].isna().all():
            print("Cupo               : no disponible en esta fuente (la ocupación no se calcula para este mes)")
        for r in df[df["aviso"] != ""].itertuples():
            print(f"  [aviso] {r.codigo_curso}: {r.aviso}")
        print(f"\nHistorial guardado : {ruta_hist.relative_to(cfg.RAIZ)}")
        print(f"Papelitos          : {ruta_pap.relative_to(cfg.RAIZ)}")

    hist = leer_historico()
    if hist.empty:
        print("El historial está vacío; carga al menos un mes primero.")
        sys.exit(1)
    tablas = construir_modelo(hist)
    periodos = ", ".join(tablas["dim_periodo"]["periodo_id"])
    print(f"Modelo             : {len(tablas['fact_cursos'])} cursos (periodos: {periodos})")

    if args.sin_nube:
        print("Supabase           : omitido (--sin-nube). Power BI y la app no verán este cambio hasta subirlo.")
        return
    if not nube.configurada():
        print("Supabase           : no configurado (crea el archivo .env a partir de .env.ejemplo)")
        return
    try:
        filas = nube.subir_modelo(tablas)
        print(f"Supabase           : actualizado ({filas['fact_cursos']} cursos, "
              f"{len(filas) - 1} dimensiones)")
    except Exception as e:  # la carga local ya quedó guardada; solo falló la nube
        print(f"Supabase           : ERROR al subir ({type(e).__name__}: {e})")
        print("                     El historial local sí se guardó; corre `python main.py --solo-modelo` cuando tengas conexión.")


if __name__ == "__main__":
    main()
