"""Ejecuta todos los pasos del proyecto en orden."""

from __future__ import annotations

import sys

from madre_coraje import diagnostico, escenario1, escenario2, sensibilidad, simulacion
from madre_coraje.config import RAIZ, cargar_config
from madre_coraje.datos import cargar_datos
from madre_coraje.rutas import validacion_motor

RESULTADOS = RAIZ / "results"


def main() -> None:
    rapido = "--rapido" in sys.argv[1:]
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

    print("\nPaso 3. Escenario 1: ruta con sensores\n", flush=True)
    e1 = escenario1.ejecutar(datos, cfg)
    escenario1.guardar(e1, RESULTADOS / "escenario1")
    print(escenario1.informe(e1))

    print("\nPaso 4. Escenario 2: ruta sin sensores\n", flush=True)
    e2 = escenario2.ejecutar(datos, cfg, e1)
    escenario2.guardar(e2, RESULTADOS / "escenario2")
    print(escenario2.informe(e2))

    print("\nPaso 5. Simulación de un año\n", flush=True)
    sim = simulacion.ejecutar(datos, cfg, e2.estimacion.modelos, diag.indicadores, e1.estimacion,
                              e2.estimacion.estimaciones)
    simulacion.guardar(sim, RESULTADOS / "simulacion")
    print(simulacion.informe(sim))

    print("\nPaso 6. Análisis de sensibilidad\n", flush=True)
    carpeta = RESULTADOS / "sensibilidad"
    sens = sensibilidad.ejecutar(datos, cfg, sim, e1, e2, carpeta, reutilizar=rapido)
    sensibilidad.guardar(sens, cfg, carpeta)
    print(sensibilidad.informe(sens, cfg))

    print(f"\nResultados guardados en {RESULTADOS.relative_to(RAIZ).as_posix()}/")


if __name__ == "__main__":
    main()
