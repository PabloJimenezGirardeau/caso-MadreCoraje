"""Paso 5. Simulación de un año: el mundo simulado, sus comprobaciones y (después) las políticas."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import mundo, sensores
from .config import Config
from .datos import Datos
from .historico import Modelo

NOMBRES = {"TEX": "Textil", "ACE": "Aceite"}


@dataclass
class Simulacion:
    dias_semana: dict[str, np.ndarray]
    comprobacion_2025: pd.DataFrame
    comprobacion_sensores: pd.DataFrame


def ejecutar(datos: Datos, cfg: Config, modelos: dict[str, Modelo], diagnostico: dict[str, dict]) -> Simulacion:
    """`modelos`: los del paso 4 ajustados con todo el histórico (e2.estimacion.modelos).
    `diagnostico`: indicadores de 2025 del paso 1."""
    series = sensores.construir_series(datos)
    dias = sensores.estimar_dias_semana(series)
    sc = cfg.simulacion
    c25 = mundo.comprobar_2025(modelos, dias, datos.contenedores, datos.historico, diagnostico, sc.replicas_comprobacion,
                               sc.semilla, sc.duracion_rachas_dias)
    csen = mundo.comprobar_sensores(modelos, dias, datos.contenedores, datos.historico, datos.lecturas,
                                    sensores.estimar_sigma(series), sc.replicas_comprobacion, sc.semilla + 500,
                                    sc.duracion_rachas_dias)
    return Simulacion(dias, c25, csen)


# --- informe --------------------------------------------------------------------------------

def _num(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


ETIQUETAS = {
    "kg": ("Kg recogidos", 0), "kg_medio_visita": ("Kg por visita, media", 1),
    "kg_desv_visita": ("Kg por visita, desviación", 1), "pct_casi_vacios": ("% casi vacíos", 1),
    "pct_medios": ("% medios", 1), "pct_llenos": ("% llenos", 1), "pct_desbordes": ("% desbordados", 1),
    "corr_desbordes_por_contenedor": ("Correlación de los desbordes por contenedor", 2),
}


def informe(r: Simulacion) -> str:
    L = ["# Paso 5. Simulación de un año", "", "## Mundo simulado: comprobación con 2025", "",
         "Recogidas en las fechas reales de 2025; lo que habría encontrado el camión en el mundo simulado "
         "frente al diagnóstico. Media de las réplicas y, entre paréntesis, la mínima y la máxima.", ""]
    for tipo in NOMBRES:
        g = r.comprobacion_2025[r.comprobacion_2025["tipo"] == tipo]
        L += [f"### {NOMBRES[tipo]}", "", "| | Real 2025 | Simulado |", "|---|---:|---:|"]
        for _, f in g.iterrows():
            if f["indicador"] not in ETIQUETAS:
                continue
            nombre, d = ETIQUETAS[f["indicador"]]
            real = "—" if f["indicador"].startswith("corr") else _num(f["real_2025"], d)
            L.append(f"| {nombre} | {real} | {_num(f['simulado_media'], d)} "
                     f"({_num(f['simulado_min'], d)}–{_num(f['simulado_max'], d)}) |")
        L.append("")
    L += ["## Mundo simulado: comprobación con los sensores", "",
          "Subidas diarias de las lecturas (28/09–23/11/2026) frente a las del mundo simulado con las mismas "
          "recogidas, el error del sensor y las mismas lecturas perdidas. El modelo del paso 4 no vio las "
          "lecturas.", "",
          "| Residuo | Fuente | Subidas | Media laborable | Media fin de semana | Desviación | P10 | P90 |",
          "|---|---|---:|---:|---:|---:|---:|---:|"]
    for _, f in r.comprobacion_sensores.sort_values(["tipo", "fuente"], ascending=[False, True]).iterrows():
        L.append(f"| {NOMBRES[f['tipo']]} | {f['fuente']} | {_num(f['subidas'])} | {_num(f['media_laborable'], 2)} | "
                 f"{_num(f['media_fin_de_semana'], 2)} | {_num(f['desv'], 2)} | {_num(f['p10'], 2)} | "
                 f"{_num(f['p90'], 2)} |")
    return "\n".join(L) + "\n"


def guardar(r: Simulacion, carpeta: Path) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "informe.md").write_text(informe(r), encoding="utf-8", newline="\n")
    r.comprobacion_2025.round(4).to_csv(carpeta / "comprobacion_2025.csv", index=False, lineterminator="\n")
    r.comprobacion_sensores.round(4).to_csv(carpeta / "comprobacion_sensores.csv", index=False, lineterminator="\n")
