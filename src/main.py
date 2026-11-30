"""Ejecuta todos los pasos del proyecto en orden."""

from __future__ import annotations

from madre_coraje import diagnostico
from madre_coraje.config import RAIZ, cargar_config
from madre_coraje.datos import cargar_datos
from madre_coraje.rutas import validacion_motor

RESULTADOS = RAIZ / "results"


def main() -> None:
    cfg = cargar_config()
    datos = cargar_datos(cfg)

    print("Paso 1. Diagnóstico de las rutas fijas\n", flush=True)
    diag = diagnostico.ejecutar(datos, cfg)
    diagnostico.guardar(diag, RESULTADOS / "diagnostico")
    print(diagnostico.informe(diag))

    print("Paso 2. Motor de rutas: heurística frente a solución exacta\n", flush=True)
    comparacion = validacion_motor.ejecutar(datos, cfg)
    validacion_motor.guardar(comparacion, RESULTADOS / "motor")
    print(validacion_motor.resumen_texto(comparacion))

    print(f"\nResultados guardados en {RESULTADOS.relative_to(RAIZ).as_posix()}/")


if __name__ == "__main__":
    main()
