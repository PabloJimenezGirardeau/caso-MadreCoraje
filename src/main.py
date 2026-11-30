"""Ejecuta todos los pasos del proyecto en orden."""

from __future__ import annotations

from madre_coraje import diagnostico
from madre_coraje.config import RAIZ, cargar_config
from madre_coraje.datos import cargar_datos


def main() -> None:
    cfg = cargar_config()
    datos = cargar_datos(cfg)

    print("Paso 1. Diagnóstico de las rutas fijas\n")
    resultado = diagnostico.ejecutar(datos, cfg)
    carpeta = RAIZ / "results" / "diagnostico"
    diagnostico.guardar(resultado, carpeta)
    print(diagnostico.informe(resultado))
    print(f"Resultados guardados en {carpeta.relative_to(RAIZ).as_posix()}/")


if __name__ == "__main__":
    main()
