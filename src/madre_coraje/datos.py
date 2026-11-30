"""Carga y comprobación de los datos originales (data/raw no se modifica nunca)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .config import RAIZ, Config

CARPETA_RAW = RAIZ / "data" / "raw"
BASE = "BASE"
ESTADOS = ("casi vacío", "medio", "lleno", "desbordado")


@dataclass(frozen=True)
class Datos:
    contenedores: pd.DataFrame  # índice: id (sin la base)
    historico: pd.DataFrame     # una fila por visita
    lecturas: pd.DataFrame      # una fila por lectura de sensor
    distancias: pd.DataFrame    # km; índice y columnas: id (base incluida)
    base: dict                  # lat y lon de la base

    @property
    def restringidos(self) -> set[str]:
        return set(self.contenedores.index[self.contenedores["restringida"]])


def _exigir(condicion: bool, mensaje: str) -> None:
    if not condicion:
        raise ValueError(f"Datos incoherentes: {mensaje}")


def cargar_datos(cfg: Config, carpeta: Path = CARPETA_RAW) -> Datos:
    cont = pd.read_csv(carpeta / "contenedores.csv", parse_dates=["fecha_alta"]).set_index("id")
    hist = pd.read_csv(carpeta / "historico_recogidas.csv", parse_dates=["fecha"])
    lect = pd.read_csv(carpeta / "lecturas_sensores.csv", parse_dates=["fecha_hora"])
    dist = pd.read_csv(carpeta / "matriz_distancias.csv", index_col=0)

    base = {"lat": float(cont.at[BASE, "lat"]), "lon": float(cont.at[BASE, "lon"])}
    cont = cont.drop(index=BASE)
    cont["restringida"] = cont["zona_restringida"].eq("si")

    _exigir(cont.index.is_unique, "ids de contenedor repetidos")
    _exigir(set(cont["tipo"]) == set(cfg.residuos), "tipos de residuo inesperados")
    for tipo, residuo in cfg.residuos.items():
        capacidades = set(cont.loc[cont["tipo"] == tipo, "capacidad_kg"])
        _exigir(
            capacidades == {residuo.capacidad_contenedor_kg},
            f"capacidad de {tipo} distinta de la configurada: {capacidades}",
        )
    _exigir(set(hist["id"]) <= set(cont.index), "visitas a contenedores desconocidos")
    _exigir(not hist.duplicated(["fecha", "id"]).any(), "visitas repetidas el mismo día")
    _exigir(set(hist["estado_observado"]) <= set(ESTADOS), "estados desconocidos")
    _exigir(set(lect["id"]) <= set(cont.index), "lecturas de contenedores desconocidos")
    _exigir(list(dist.index) == list(dist.columns), "la matriz no tiene los mismos ejes")
    _exigir(set(dist.index) == set(cont.index) | {BASE}, "faltan puntos en la matriz")
    _exigir(np.allclose(dist.values, dist.values.T), "la matriz no es simétrica")

    # La columna dias_desde_ultima debe coincidir con las fechas (o con el alta).
    hist = hist.sort_values(["id", "fecha"], kind="stable").reset_index(drop=True)
    previa = hist.groupby("id")["fecha"].shift()
    previa = previa.fillna(hist["id"].map(cont["fecha_alta"]))
    _exigir(
        bool(((hist["fecha"] - previa).dt.days == hist["dias_desde_ultima"]).all()),
        "dias_desde_ultima no cuadra con las fechas",
    )

    hist = hist.merge(
        cont[["barrio", "ubicacion", "sector_actual"]],
        left_on="id", right_index=True, how="left",
    )
    return Datos(cont, hist, lect, dist, base)
