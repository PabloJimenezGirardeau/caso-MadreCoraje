"""Paso 7. Datos de la página de resultados.

La página (front/index.html) no calcula nada: dibuja lo que los pasos 1 a 6 guardaron en results/.
Este módulo junta esos archivos, los contenedores y los parámetros en un solo front/datos.js, que
la página carga con una etiqueta <script>. Así se abre con doble clic, sin servidor.
"""

from __future__ import annotations

import json
import math
import tomllib
from pathlib import Path

import pandas as pd

from madre_coraje.config import RAIZ, RUTA_CONFIG

RESULTADOS = RAIZ / "results"
FRONT = RAIZ / "front"

# Archivos grandes que la página no usa.
EXCLUIDOS = {
    "escenario2/validacion_recogidas.csv",
    "sensibilidad/anual_variantes.csv",
    "diagnostico/dias.csv",
}


def _limpio(x):
    """NaN e infinitos no existen en JSON: pasan a null."""
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, dict):
        return {k: _limpio(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_limpio(v) for v in x]
    return x


def _tabla(ruta: Path) -> list[dict]:
    df = pd.read_csv(ruta, keep_default_na=True)
    return _limpio(df.astype(object).where(df.notna(), None).to_dict(orient="records"))


def reunir(resultados: Path = RESULTADOS, config: Path = RUTA_CONFIG) -> dict:
    """Todo lo que dibuja la página, por carpeta y archivo de results/."""
    datos: dict = {}
    for ruta in sorted(resultados.rglob("*")):
        relativa = ruta.relative_to(resultados).as_posix()
        if relativa in EXCLUIDOS or ruta.suffix not in (".csv", ".json"):
            continue
        carpeta, nombre = ruta.parent.name, ruta.stem
        if ruta.suffix == ".csv":
            contenido = _tabla(ruta)
        else:
            contenido = _limpio(json.loads(ruta.read_text(encoding="utf-8")))
        datos.setdefault(carpeta, {})[nombre] = contenido
    crudos = RAIZ / "data" / "raw"
    datos["contenedores"] = _tabla(crudos / "contenedores.csv")
    historico = pd.read_csv(crudos / "historico_recogidas.csv", usecols=["fecha"])
    lecturas = pd.read_csv(crudos / "lecturas_sensores.csv")
    datos["recuento"] = {
        "recogidas": len(historico),
        "recogidas_desde": str(historico["fecha"].min()),
        "recogidas_hasta": str(historico["fecha"].max()),
        "lecturas": len(lecturas),
    }
    with open(config, "rb") as fichero:
        datos["parametros"] = tomllib.load(fichero)
    return datos


def guardar(datos: dict, carpeta: Path = FRONT) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / "datos.js"
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    destino.write_text(
        "// Generado por src/madre_coraje/front.py a partir de results/. No editar a mano.\n"
        f"window.DATOS = {texto};\n",
        encoding="utf-8",
    )
    return destino


def ejecutar() -> Path:
    return guardar(reunir())


if __name__ == "__main__":
    print(ejecutar())
