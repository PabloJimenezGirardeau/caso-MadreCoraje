"""Problema de rutas de un día y su solución (la formulación está en docs/modelo_rutas.md)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from itertools import permutations, product

import pandas as pd

from ..config import Jornada, Residuo
from ..datos import BASE
from .plan import TOL, Plan, construir_plan, validar_plan

# Máximo de viajes con contenedores del Centro cuyo orden se prueba por completo. Más allá se
# conserva el orden recibido. La heurística aplica el mismo tope, así que lo que ella da por
# factible también lo es al presentar la ruta.
MAX_VIAJES_CENTRO_PERMUTADOS = 5


@dataclass(frozen=True)
class Candidato:
    """Un contenedor visto desde la planificación de hoy."""

    id: str
    kg: float                     # kg con los que se planifica la carga del vehículo
    prob: float                   # desborde que se evita recogiéndolo hoy (entra en el coste)
    dias_hasta_lleno: float = 0.0  # desempata la urgencia entre probabilidades iguales
    restringido: bool = False
    prob_servicio: float | None = None  # desborde antes de la siguiente ruta si no se recoge,
    #                                     contando el ya ocurrido (regla 4); si falta, = prob
    kg_esperado: float | None = None    # kg medios esperados, para los indicadores

    @property
    def servicio(self) -> float:
        return self.prob if self.prob_servicio is None else self.prob_servicio

    @property
    def urgencia(self) -> tuple:
        """Clave de orden: primero el más urgente."""
        return (-self.servicio, -self.prob, self.dias_hasta_lleno, self.id)


@dataclass(frozen=True)
class Problema:
    residuo: Residuo
    jornada: Jornada
    contenedores: tuple[Candidato, ...]
    dist: pd.DataFrame
    riesgo_max: float  # se recoge obligatoriamente todo lo que supere este riesgo

    @property
    def eur_km(self) -> float:
        return self.residuo.coste_eur_km + self.jornada.conductor_eur_h / self.jornada.velocidad_kmh

    @property
    def eur_viaje(self) -> float:
        return self.residuo.min_descarga / 60.0 * self.jornada.conductor_eur_h

    @property
    def eur_visita(self) -> float:
        return self.residuo.min_vaciado / 60.0 * self.jornada.conductor_eur_h

    @property
    def umbral_coste(self) -> float:
        """Probabilidad por debajo de la cual visitar cuesta seguro más de lo que ahorra."""
        return self.eur_visita / self.residuo.coste_desborde_eur

    @property
    def por_id(self) -> dict[str, Candidato]:
        return {c.id: c for c in self.contenedores}

    @property
    def obligatorios(self) -> list[Candidato]:
        """Del más al menos urgente."""
        return sorted((c for c in self.contenedores if c.servicio > self.riesgo_max),
                      key=lambda c: c.urgencia)

    @property
    def candidatos(self) -> list[Candidato]:
        """Obligatorios y opcionales que podrían compensar; el resto se descarta sin pérdida."""
        return sorted(
            (c for c in self.contenedores
             if c.servicio > self.riesgo_max or c.prob > self.umbral_coste),
            key=lambda c: c.urgencia,
        )

    def riesgo_eur(self, visitados: Iterable[str]) -> float:
        visitados = set(visitados)
        return self.residuo.coste_desborde_eur * sum(
            c.prob for c in self.contenedores if c.id not in visitados
        )


@dataclass
class Solucion:
    metodo: str
    plan: Plan
    objetivo: float        # coste de la ruta + coste esperado de los desbordes no evitados
    cota: float            # ninguna solución baja de aquí (-inf si no se conoce)
    obligatorios: list[str]
    opcionales: list[str]  # visitados sin ser obligatorios
    aplazados: list[str]   # obligatorios que no caben, del más al menos urgente
    desbordes_esperados: float
    fallos: list[str] = field(default_factory=list)
    estado: str = ""       # óptimo, factible o heurística
    prioridad_certificada: bool = True  # False si no se pudo comprobar qué obligatorios caben
    avisos: list[str] = field(default_factory=list)

    @property
    def viajes(self) -> list[list[str]]:
        return self.plan.viajes

    @property
    def visitados(self) -> list[str]:
        return [n for v in self.viajes for n in v]

    @property
    def optimo(self) -> bool:
        """Óptimo demostrado: ruta válida, prioridad comprobada y objetivo igual a la cota."""
        return (
            not self.fallos
            and self.prioridad_certificada
            and self.cota > float("-inf")
            and abs(self.objetivo - self.cota) <= 1e-4
        )

    def clave(self, p: "Problema") -> tuple:
        """Para comparar soluciones: primero no aplazar lo urgente, luego el coste."""
        aplazados = set(self.aplazados)
        return tuple(c.id in aplazados for c in p.obligatorios), round(self.objetivo, 6)


def cerrar_solucion(p: Problema, metodo: str, viajes: Sequence[Sequence[str]], cota: float,
                    estado: str = "") -> Solucion:
    """Ordena los viajes, los cronometra, calcula el coste y valida las restricciones."""
    por_id = p.por_id
    visitados = {n for v in viajes for n in v}
    kg = {n: por_id[n].kg for n in visitados}
    plan = _mejor_presentacion(p, viajes, kg)
    obligatorios = [c.id for c in p.obligatorios]
    return Solucion(
        metodo=metodo,
        plan=plan,
        objetivo=plan.coste + p.riesgo_eur(visitados),
        cota=cota,
        obligatorios=obligatorios,
        opcionales=sorted(visitados - set(obligatorios)),
        aplazados=[i for i in obligatorios if i not in visitados],
        desbordes_esperados=sum(c.prob for c in p.contenedores if c.id not in visitados),
        fallos=validar_plan(plan, kg, p.dist, _restringidos(p), p.residuo, p.jornada),
        estado=estado or metodo,
    )


def _restringidos(p: Problema) -> set[str]:
    return {c.id for c in p.contenedores if c.restringido}


def _mejor_presentacion(p: Problema, viajes, kg) -> Plan:
    """Orden y sentido de los viajes.

    Cambiar el orden de los viajes o el sentido de uno no altera km ni coste. Entre las
    opciones que respetan la ventana del Centro se elige la que llega antes a lo más urgente.
    Con hasta cuatro viajes se prueban todas. Con más, los viajes con contenedores del Centro
    van primero (en todos sus órdenes, hasta MAX_VIAJES_CENTRO_PERMUTADOS) y el resto detrás.
    """
    por_id = p.por_id
    restringidos = _restringidos(p)
    viajes = [list(v) for v in viajes]
    if len(viajes) <= 4:
        ordenes = list(permutations(viajes))
    else:
        con = [v for v in viajes if restringidos.intersection(v)]
        sin = [v for v in viajes if not restringidos.intersection(v)]
        primeros = permutations(con) if len(con) <= MAX_VIAJES_CENTRO_PERMUTADOS else [con]
        ordenes = [tuple(o) + tuple(sin) for o in primeros]
    mejor, mejor_clave = None, None
    for orden in ordenes:
        # El sentido solo importa en los viajes del Centro y, para desempatar, en los primeros.
        variables = [k for k, v in enumerate(orden) if restringidos.intersection(v) or k < 4]
        for elegidos in product((1, -1), repeat=len(variables)):
            sentidos = [1] * len(orden)
            for k, s in zip(variables, elegidos):
                sentidos[k] = s
            plan = construir_plan([v[::s] for v, s in zip(orden, sentidos)], kg, p.dist,
                                  p.residuo, p.jornada)
            tarde = sum(
                max(0.0, x.salida - p.jornada.centro_fin) for x in plan.paradas
                if x.id in restringidos
            )
            espera = sum(por_id[x.id].servicio * x.llegada for x in plan.paradas)
            clave = (tarde > TOL, round(espera, 6), [x.id for x in plan.paradas])
            if mejor_clave is None or clave < mejor_clave:
                mejor, mejor_clave = plan, clave
    return mejor


def max_viajes(p: Problema, ids: Sequence[str]) -> int:
    """Nº de viajes que puede necesitar una solución óptima que visite parte de `ids`.

    Si dos viajes seguidos caben juntos en el vehículo, unirlos ahorra km y una descarga y
    adelanta todo lo posterior. En el óptimo, por tanto, dos viajes seguidos suman más que
    la carga útil Q, y con K viajes los kg superan floor(K/2)·Q.
    """
    por_id = p.por_id
    total = sum(por_id[i].kg for i in ids)
    k = 1
    while k < len(ids) and ((k + 1) // 2) * p.residuo.carga_util_kg < total:
        k += 1
    # Además, los viajes tienen que caber en la jornada.
    if ids:
        minimo = (
            p.residuo.min_descarga + p.residuo.min_vaciado
            + p.jornada.minutos(2 * min(float(p.dist.at[BASE, i]) for i in ids))
        )
        k = min(k, max(1, int((p.jornada.fin - p.jornada.inicio) / minimo)))
    return max(k, 1)
