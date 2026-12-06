"""Punto de entrada único del proyecto.

    python run.py            instala lo necesario, calcula y guarda los resultados (~16 min)
    python run.py --rapido   lo mismo, pero reutiliza las simulaciones guardadas del análisis de
                             sensibilidad si se hicieron con la misma configuración (~6 min)
    python run.py --front    solo regenera los datos de la página (front/index.html) con lo que ya hay en results/
    python run.py --tests    instala lo necesario y pasa las pruebas

La primera vez crea un entorno propio en .venv e instala requirements.txt; las
siguientes reutiliza ese entorno mientras requirements.txt no cambie.
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
VENV = RAIZ / ".venv"
MARCA = VENV / ".requirements.sha256"


def python_del_entorno() -> Path:
    if sys.platform == "win32":
        return VENV / "Scripts" / "python.exe"
    return VENV / "bin" / "python"


def preparar_entorno() -> Path:
    if sys.version_info < (3, 12):
        sys.exit(f"Hace falta Python 3.12 o superior (tienes {sys.version.split()[0]}).")
    python = python_del_entorno()
    if not python.exists():
        print("Creando el entorno virtual en .venv ...", flush=True)
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    requisitos = RAIZ / "requirements.txt"
    huella = hashlib.sha256(requisitos.read_bytes()).hexdigest()
    if not MARCA.exists() or MARCA.read_text() != huella:
        print("Instalando dependencias ...", flush=True)
        subprocess.run(
            [str(python), "-m", "pip", "install", "-q", "--disable-pip-version-check",
             "-r", str(requisitos)],
            check=True,
        )
        MARCA.write_text(huella)
    return python


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--tests", action="store_true", help="pasa las pruebas automáticas")
    parser.add_argument("--front", action="store_true",
                        help="solo regenera los datos de la página de resultados a partir de results/")
    parser.add_argument("--rapido", action="store_true",
                        help="reutiliza las simulaciones guardadas del análisis de sensibilidad")
    opciones = parser.parse_args()

    python = preparar_entorno()
    if opciones.tests:
        orden = [str(python), "-m", "pytest", "-q"]
    else:
        orden = [str(python), "-X", "utf8", str(RAIZ / "src" / "main.py")] + (["--rapido"] if opciones.rapido else []) + (["--front"] if opciones.front else [])
    return subprocess.run(orden, cwd=RAIZ).returncode


if __name__ == "__main__":
    sys.exit(main())
