"""Plan de un día: horarios, km y coste de una lista de viajes, y su validación."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import pandas as pd

from ..config import Jornada, Residuo
from ..datos import BASE

TOL = 1e-6


@dataclass
class Parada:
    id: str
    viaje: int
    llegada: float  # minutos desde medianoche
    salida: float
    kg: float


@dataclass
class Plan:
    tipo: str
    viajes: list[list[str]]
    paradas: list[Parada] = field(default_factory=list)
    km: float = 0.0
    fin: float = 0.0  # hora de regreso ya descargado
    horas: float = 0.0
    coste_km: float = 0.0
    coste_conductor: float = 0.0

    @property
    def kg(self) -> float:
        return sum(p.kg for p in self.paradas)

    @property
    def coste(self) -> float:
        return self.coste_km + self.coste_conductor


def construir_plan(
    viajes: Sequence[Sequence[str]],
    kg: Mapping[str, float],
    dist: pd.DataFrame,
    residuo: Residuo,
    jornada: Jornada,
) -> Plan:
    """Cronometra los viajes, uno detrás de otro, desde la hora de salida."""
    plan = Plan(residuo.tipo, [list(v) for v in viajes])
    reloj = float(jornada.inicio)
    for numero, viaje in enumerate(plan.viajes, start=1):
        pos = BASE
        for nodo in viaje:
            tramo = float(dist.at[pos, nodo])
            plan.km += tramo
            reloj += jornada.minutos(tramo)
            llegada = reloj
            reloj += residuo.min_vaciado
            plan.paradas.append(Parada(nodo, numero, llegada, reloj, float(kg[nodo])))
            pos = nodo
        tramo = float(dist.at[pos, BASE])
        plan.km += tramo
        reloj += jornada.minutos(tramo) + residuo.min_descarga
    plan.fin = reloj
    plan.horas = (reloj - jornada.inicio) / 60.0
    plan.coste_km = plan.km * residuo.coste_eur_km
    plan.coste_conductor = plan.horas * jornada.conductor_eur_h
    return plan


def validar_plan(
    plan: Plan,
    kg: Mapping[str, float],
    dist: pd.DataFrame,
    restringidos: set[str],
    residuo: Residuo,
    jornada: Jornada,
) -> list[str]:
    """Comprueba las restricciones recalculando todo desde cero a partir de los viajes.

    Devuelve la lista de incumplimientos (vacía si el plan es válido).
    """
    fallos: list[str] = []
    visitados = [n for viaje in plan.viajes for n in viaje]
    if len(visitados) != len(set(visitados)):
        fallos.append("hay contenedores visitados más de una vez")
    minutos = 0.0
    for i, viaje in enumerate(plan.viajes, start=1):
        if not viaje:
            fallos.append(f"viaje {i} vacío")
            continue
        carga = sum(kg[n] for n in viaje)
        if carga > residuo.carga_util_kg + TOL:
            fallos.append(f"viaje {i}: {carga:.1f} kg superan la carga útil")
        puntos = [BASE, *viaje, BASE]
        for a, b in zip(puntos, puntos[1:]):
            minutos += float(dist.loc[a, b]) * 60.0 / jornada.velocidad_kmh
            if b == BASE:
                minutos += residuo.min_descarga
                continue
            llegada = jornada.inicio + minutos
            minutos += residuo.min_vaciado
            salida = jornada.inicio + minutos
            if b in restringidos and (
                llegada < jornada.centro_inicio - TOL or salida > jornada.centro_fin + TOL
            ):
                fallos.append(f"{b}: fuera de la ventana del Centro")
    fin = jornada.inicio + minutos
    if plan.viajes and fin >= jornada.fin:
        fallos.append("el vehículo no está de vuelta antes del fin de la jornada")
    if abs(fin - plan.fin) > TOL:
        fallos.append("la hora de fin del plan no coincide con la recalculada")
    return fallos
