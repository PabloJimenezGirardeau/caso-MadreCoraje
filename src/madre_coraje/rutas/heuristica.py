"""Heurística de rutas: inserción más barata, búsqueda local y destrucción-reparación.

Se usa en la simulación anual, donde hay que resolver miles de rutas, y como punto de
partida del modelo exacto. Cuánto se aleja del óptimo se mide en validacion_motor.py.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from itertools import permutations, product

from ..datos import BASE
from .problema import MAX_VIAJES_CENTRO_PERMUTADOS, Problema, Solucion, cerrar_solucion

EPS = 1e-7


class _Instancia:
    """Copia del problema en listas y números enteros (0 = base) para ir más rápido."""

    def __init__(self, p: Problema):
        self.p = p
        self.candidatos = p.candidatos
        nodos = [BASE] + [c.id for c in self.candidatos]
        self.n = len(self.candidatos)
        self.d = p.dist.loc[nodos, nodos].to_numpy(dtype=float).tolist()
        self.kg = [0.0] + [c.kg for c in self.candidatos]
        self.pen = [0.0] + [c.prob * p.residuo.coste_desborde_eur for c in self.candidatos]
        self.oblig = [False] + [c.servicio > p.riesgo_max for c in self.candidatos]
        self.centro = [False] + [c.restringido for c in self.candidatos]
        self.Q = p.residuo.carga_util_kg
        self.t_km = 60.0 / p.jornada.velocidad_kmh
        self.t_vac = p.residuo.min_vaciado
        self.t_desc = p.residuo.min_descarga
        self.T = p.jornada.fin - p.jornada.inicio
        self.C = p.jornada.centro_fin - p.jornada.inicio
        self.eur_km, self.eur_viaje, self.eur_visita = p.eur_km, p.eur_viaje, p.eur_visita

    # --- evaluación -----------------------------------------------------------------
    def km(self, v: Sequence[int]) -> float:
        d, pos, total = self.d, 0, 0.0
        for i in v:
            total += d[pos][i]
            pos = i
        return total + d[pos][0]

    def carga(self, v: Sequence[int]) -> float:
        return sum(self.kg[i] for i in v)

    def minutos(self, v: Sequence[int]) -> float:
        return self.km(v) * self.t_km + len(v) * self.t_vac + self.t_desc

    def coste(self, viajes) -> float:
        dentro = {i for v in viajes for i in v}
        ruta = sum(self.km(v) * self.eur_km + self.eur_viaje for v in viajes)
        return (ruta + len(dentro) * self.eur_visita
                + sum(self.pen[i] for i in range(1, self.n + 1) if i not in dentro))

    def _centro_a_tiempo(self, viajes) -> bool:
        reloj = 0.0
        for v in viajes:
            pos = 0
            for i in v:
                reloj += self.d[pos][i] * self.t_km + self.t_vac
                if self.centro[i] and reloj > self.C + EPS:
                    return False
                pos = i
            reloj += self.d[pos][0] * self.t_km + self.t_desc
        return True

    def factible(self, viajes) -> bool:
        """Jornada y ventana del Centro (la carga se controla al insertar)."""
        total = sum(self.minutos(v) for v in viajes)
        if total >= self.T - EPS:
            return False
        con = [v for v in viajes if any(self.centro[i] for i in v)]
        if not con or total - self.t_desc <= self.C:
            return True
        # Los viajes sin Centro pueden ir siempre al final. Se prueban los mismos órdenes que
        # al presentar la ruta (problema._mejor_presentacion).
        ordenes = permutations(con) if len(con) <= MAX_VIAJES_CENTRO_PERMUTADOS else [con]
        return any(
            self._centro_a_tiempo([v[::s] for v, s in zip(orden, sentidos)])
            for orden in ordenes
            for sentidos in product((1, -1), repeat=len(con))
        )

    # --- construcción ---------------------------------------------------------------
    def insertar(self, viajes, i: int, solo_si_compensa: bool):
        """Mejor inserción factible de i, o None si no hay (o no compensa)."""
        if self.kg[i] > self.Q + EPS:
            return None  # no cabe ni en un viaje vacío
        d = self.d
        opciones = []
        for k, v in enumerate(viajes):
            if self.carga(v) + self.kg[i] > self.Q + EPS:
                continue
            anterior = 0
            for pos in range(len(v) + 1):
                siguiente = v[pos] if pos < len(v) else 0
                delta = d[anterior][i] + d[i][siguiente] - d[anterior][siguiente]
                opciones.append((delta * self.eur_km, k, pos))
                anterior = siguiente
        opciones.append((2 * d[0][i] * self.eur_km + self.eur_viaje, len(viajes), 0))
        opciones.sort()
        for delta, k, pos in opciones:
            if solo_si_compensa and delta + self.eur_visita >= self.pen[i] - EPS:
                return None
            nuevos = [list(v) for v in viajes]
            if k == len(viajes):
                nuevos.append([i])
            else:
                nuevos[k].insert(pos, i)
            if self.factible(nuevos):
                return nuevos
        return None

    def completar(self, viajes, orden: Sequence[int], forzar: bool = False):
        """Inserta en `orden` los que falten: primero obligatorios, luego opcionales.

        Abrir un viaje para un solo opcional casi nunca compensa, aunque para varios juntos
        sí. Con `forzar` se insertan todos y la búsqueda local quita después los que sobran.
        """
        dentro = {i for v in viajes for i in v}
        faltan = [i for i in orden if i not in dentro]
        for i in [i for i in faltan if self.oblig[i]] + [i for i in faltan if not self.oblig[i]]:
            nuevos = self.insertar(viajes, i, solo_si_compensa=not (forzar or self.oblig[i]))
            if nuevos is not None:
                viajes = nuevos
        return viajes

    # --- búsqueda local -------------------------------------------------------------
    def _vecinos(self, viajes):
        """Soluciones vecinas que ya cumplen la carga."""
        kg, Q = self.kg, self.Q
        cargas = [self.carga(v) for v in viajes]
        for k, v in enumerate(viajes):
            if not any(self.oblig[i] for i in v):  # suprimir un viaje entero de opcionales
                yield {k: []}, v
            for a in range(len(v) - 1):  # invertir un tramo (2-opt)
                for b in range(a + 1, len(v)):
                    yield {k: v[:a] + v[a:b + 1][::-1] + v[b + 1:]}, None
        for k, v in enumerate(viajes):
            for a, i in enumerate(v):
                sin = v[:a] + v[a + 1:]
                if not self.oblig[i]:  # dejar de visitar un opcional
                    yield {k: sin}, [i]
                for pos in range(len(sin) + 1):  # mover dentro del viaje
                    if pos != a:
                        yield {k: sin[:pos] + [i] + sin[pos:]}, None
                for m, w in enumerate(viajes):
                    if m == k:
                        continue
                    if cargas[m] + kg[i] <= Q + EPS:  # mover a otro viaje
                        for pos in range(len(w) + 1):
                            yield {k: sin, m: w[:pos] + [i] + w[pos:]}, None
                    if m > k:  # intercambiar entre viajes
                        for b, j in enumerate(w):
                            if (cargas[k] - kg[i] + kg[j] <= Q + EPS
                                    and cargas[m] - kg[j] + kg[i] <= Q + EPS):
                                yield {k: v[:a] + [j] + v[a + 1:], m: w[:b] + [i] + w[b + 1:]}, None

    def mejorar(self, viajes):
        while True:
            cambio = False
            costes = [self.km(v) * self.eur_km + self.eur_viaje for v in viajes]
            mejor_delta, mejor = -EPS, None
            for cambios, fuera in self._vecinos(viajes):
                delta = 0.0
                for k, v in cambios.items():
                    delta += (self.km(v) * self.eur_km + self.eur_viaje if v else 0.0) - costes[k]
                if fuera is not None:
                    delta += sum(self.pen[i] - self.eur_visita for i in fuera)
                if delta < mejor_delta:
                    nuevos = [cambios.get(k, v) for k, v in enumerate(viajes)]
                    nuevos = [v for v in nuevos if v]
                    if self.factible(nuevos):
                        mejor_delta, mejor = delta, nuevos
            if mejor is not None:
                viajes, cambio = mejor, True
            dentro = {i for v in viajes for i in v}
            for i in range(1, self.n + 1):
                if i not in dentro:
                    nuevos = self.insertar(viajes, i, solo_si_compensa=not self.oblig[i])
                    if nuevos is not None:
                        viajes, cambio = nuevos, True
            if not cambio:
                return viajes

    # --- algoritmo completo ---------------------------------------------------------
    def prioridad(self, viajes) -> tuple:
        """Vector de obligatorios no visitados, del más al menos urgente (menor es mejor)."""
        dentro = {i for v in viajes for i in v}
        return tuple(i not in dentro for i in range(1, self.n + 1) if self.oblig[i])

    def resolver(self, iteraciones: int, semilla: int):
        # Los candidatos ya vienen del más al menos urgente, así que la primera
        # construcción reserva sitio por orden de urgencia.
        urgentes = list(range(1, self.n + 1))
        lejanos = sorted(urgentes, key=lambda i: -self.d[0][i])
        mejor, clave = None, None
        for orden, forzar in product((urgentes, lejanos), (False, True)):
            viajes = self.mejorar(self.completar([], orden, forzar))
            c = (self.prioridad(viajes), self.coste(viajes))
            if clave is None or c < clave:
                mejor, clave = viajes, c
        azar = random.Random(semilla)
        for _ in range(iteraciones if self.n > 2 else 0):
            dentro = [i for v in mejor for i in v]
            quitar = set(azar.sample(dentro, azar.randint(min(1, len(dentro)), (len(dentro) + 1) // 2)))
            resto = [[i for i in v if i not in quitar] for v in mejor]
            orden = urgentes[:]
            azar.shuffle(orden)
            forzar = azar.random() < 0.5
            viajes = self.mejorar(self.completar([v for v in resto if v], orden, forzar))
            c = (self.prioridad(viajes), self.coste(viajes))
            if c[0] < clave[0] or (c[0] == clave[0] and c[1] < clave[1] - EPS):
                mejor, clave = viajes, c
        return mejor

    def a_ids(self, viajes) -> list[list[str]]:
        return [[self.candidatos[i - 1].id for i in v] for v in viajes]


def resolver_heuristica(p: Problema, iteraciones: int = 30, semilla: int = 0) -> Solucion:
    inst = _Instancia(p)
    viajes = inst.a_ids(inst.resolver(iteraciones, semilla)) if inst.n else []
    solucion = cerrar_solucion(p, "heurística", viajes, cota=float("-inf"))
    if solucion.fallos:
        # La heurística solo acepta soluciones factibles: esto sería un error de programación.
        raise RuntimeError(f"la heurística ha producido una ruta inválida: {solucion.fallos}")
    return solucion
