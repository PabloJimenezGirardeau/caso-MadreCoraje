"""Paso 2. Cuánto se aleja la heurística del óptimo, en problemas aleatorios sobre la red real."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import Config
from ..datos import Datos
from .cpsat import resolver_exacto
from .heuristica import resolver_heuristica
from .problema import Candidato, Problema

TAMANOS = (6, 9, 12, 15)
REPETICIONES = 5
ITERACIONES = (0, 30)
LIMITE_S = 60.0


def problema_aleatorio(datos: Datos, cfg: Config, tipo: str, n: int, semilla: int) -> Problema:
    """n contenedores de la red real con nivel y riesgo al azar."""
    rng = np.random.default_rng([semilla, n, ord(tipo[0])])
    residuo = cfg.residuos[tipo]
    cont = datos.contenedores[datos.contenedores["tipo"] == tipo]
    ids = rng.choice(cont.index.to_numpy(), size=n, replace=False)
    nivel = rng.uniform(0.5, 1.0, size=n)
    # El riesgo crece con el nivel, con ruido, y uno de cada cuatro ya está desbordado.
    prob = np.clip((nivel - 0.6) / 0.4 + rng.normal(0, 0.2, size=n), 0.0, 1.0)
    lleno = rng.random(n) < 0.25
    nivel[lleno], prob[lleno] = 1.0, 1.0
    riesgo_max = float(rng.choice([0.07, 0.3, 1.0]))
    return Problema(
        residuo, cfg.jornada,
        tuple(
            Candidato(str(i), float(k * residuo.capacidad_contenedor_kg), float(q),
                      restringido=bool(cont.at[i, "restringida"]))
            for i, k, q in zip(ids, nivel, prob)
        ),
        datos.distancias, riesgo_max,
    )


def ejecutar(datos: Datos, cfg: Config) -> pd.DataFrame:
    filas = []
    for tipo in cfg.residuos:
        for n in TAMANOS:
            for semilla in range(REPETICIONES):
                p = problema_aleatorio(datos, cfg, tipo, n, semilla)
                inicio = time.perf_counter()
                exacta = resolver_exacto(p, LIMITE_S)
                fila = {
                    "tipo": tipo, "contenedores": n, "semilla": semilla,
                    "candidatos": len(p.candidatos), "visitados": len(exacta.visitados),
                    "viajes": len(exacta.viajes), "exacto": exacta.objetivo,
                    "optimo_demostrado": exacta.optimo,
                    "valida": not exacta.fallos,
                    "s_exacto": time.perf_counter() - inicio,
                }
                for it in ITERACIONES:
                    inicio = time.perf_counter()
                    h = resolver_heuristica(p, iteraciones=it)
                    fila[f"heuristica_{it}"] = h.objetivo
                    fila[f"s_heuristica_{it}"] = time.perf_counter() - inicio
                    fila["valida"] &= not h.fallos
                    fila[f"misma_prioridad_{it}"] = set(h.aplazados) == set(exacta.aplazados)
                filas.append(fila)
    return marcar_comparables(pd.DataFrame(filas))


def marcar_comparables(tabla: pd.DataFrame, iteraciones=ITERACIONES) -> pd.DataFrame:
    """Solo se comparan objetivos si el óptimo está demostrado, las dos aplazan lo mismo (si no,
    resuelven prioridades distintas) y la referencia no es cero. Si no, el exceso queda vacío."""
    tabla = tabla.copy()
    for it in iteraciones:
        comparable = (tabla["optimo_demostrado"] & tabla[f"misma_prioridad_{it}"]
                      & (tabla["exacto"].abs() > 1e-6))
        tabla[f"comparable_{it}"] = comparable
        tabla[f"exceso_pct_{it}"] = (100.0 * (tabla[f"heuristica_{it}"] / tabla["exacto"] - 1.0)).where(comparable)
    return tabla


def resumen_texto(t: pd.DataFrame) -> str:
    lineas = [
        f"{len(t)} problemas; óptimo demostrado en {int(t['optimo_demostrado'].sum())}; "
        f"soluciones válidas en {int(t['valida'].sum())}.",
        f"Exacto: {t['s_exacto'].median():.2f} s de mediana, {t['s_exacto'].max():.1f} s como mucho.",
    ]
    for it in ITERACIONES:
        e, s = t[f"exceso_pct_{it}"].dropna(), t[f"s_heuristica_{it}"]
        mejor = int((e < -0.001).sum())          # mejor que un óptimo demostrado: sería un error
        lineas.append(
            f"Heurística con {it} iteraciones: {len(e)} de {len(t)} comparables con el óptimo; coincide "
            f"en {int((e.abs() < 0.001).sum())}; exceso medio {e.mean():.2f} %, máximo {e.max():.2f} %"
            + (f"; ¡{mejor} por debajo del óptimo!" if mejor else "")
            + f"; {1000 * s.median():.0f} ms de mediana."
        )
    return "\n".join(lineas)


def guardar(t: pd.DataFrame, carpeta: Path) -> None:
    """Guarda los resultados sin los tiempos, que cambian en cada ejecución."""
    carpeta.mkdir(parents=True, exist_ok=True)
    columnas = [c for c in t.columns if not c.startswith("s_")]
    t[columnas].to_csv(carpeta / "heuristica_vs_exacto.csv", index=False,
                       float_format="%.4f", lineterminator="\n")
