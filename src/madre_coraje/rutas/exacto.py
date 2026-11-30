"""Rutas óptimas por programación dinámica para pocos contenedores (hasta unos 12).

1. Held-Karp calcula el ciclo más corto base -> S -> base de TODOS los subconjuntos S.
2. Otra recurrencia sobre subconjuntos reparte los contenedores en viajes:

       C(S) = min { c_km * L(T) + c_viaje + C(S - T) : T subconjunto de S, kg(T) <= Q }

   con T obligado a contener el primer elemento de S para no repetir repartos.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd

MAX_NODOS = 14


class CiclosOptimos:
    """Ciclos más cortos de todos los subconjuntos de `nodos` (Held-Karp)."""

    def __init__(self, nodos: Sequence[str], dist: pd.DataFrame, base: str):
        self.nodos = list(nodos)
        n = len(self.nodos)
        if n > MAX_NODOS:
            raise ValueError(f"{n} contenedores son demasiados para la recurrencia exacta")
        self._d = dist.loc[self.nodos, self.nodos].to_numpy(dtype=float)
        self._b = dist.loc[base, self.nodos].to_numpy(dtype=float)
        total = 1 << n
        f = np.full((total, n), np.inf)  # f[S, j]: base -> ... -> j visitando S
        for j in range(n):
            f[1 << j, j] = self._b[j]
        for S in range(1, total):
            if S & (S - 1) == 0:  # un solo contenedor: ya inicializado
                continue
            for j in range(n):
                if S >> j & 1:
                    f[S, j] = (f[S ^ (1 << j)] + self._d[:, j]).min()
        self._f = f
        self.largo = np.zeros(total)
        if n:
            self.largo[1:] = (f[1:] + self._b).min(axis=1)

    def orden(self, S: int) -> list[str]:
        """Contenedores de S en el orden del ciclo óptimo."""
        if S == 0:
            return []
        j = int(np.argmin(self._f[S] + self._b))
        inverso = [j]
        while S != 1 << j:
            S ^= 1 << j
            j = int(np.argmin(self._f[S] + self._d[:, j]))
            inverso.append(j)
        return [self.nodos[k] for k in reversed(inverso)]


class RepartoEnViajes:
    """Reparto en viajes de coste mínimo de todos los subconjuntos de contenedores.

    No impone jornada ni ventana del Centro, así que sus costes son cotas inferiores
    de los de cualquier ruta que respete todas las restricciones.
    """

    def __init__(
        self,
        ciclos: CiclosOptimos,
        kg: Mapping[str, float],
        carga_util: float,
        eur_km: float,
        eur_viaje: float,
    ):
        self.ciclos = ciclos
        total = 1 << len(ciclos.nodos)
        peso = [0.0] * total
        for S in range(1, total):
            bajo = S & -S
            peso[S] = peso[S ^ bajo] + kg[ciclos.nodos[bajo.bit_length() - 1]]
        coste_viaje = (ciclos.largo * eur_km + eur_viaje).tolist()
        self.coste = [0.0] + [float("inf")] * (total - 1)
        self._eleccion = [0] * total
        for S in range(1, total):
            bajo = S & -S
            resto = S ^ bajo
            R = resto
            while True:  # T = bajo + cualquier subconjunto R de resto
                T = R | bajo
                if peso[T] <= carga_util:
                    coste = coste_viaje[T] + self.coste[S ^ T]
                    if coste < self.coste[S]:
                        self.coste[S], self._eleccion[S] = coste, T
                if R == 0:
                    break
                R = (R - 1) & resto

    def viajes(self, S: int) -> list[list[str]]:
        """Viajes óptimos del subconjunto S."""
        if self.coste[S] == float("inf"):
            raise ValueError("algún contenedor supera por sí solo la carga útil")
        viajes = []
        while S:
            viajes.append(self.ciclos.orden(self._eleccion[S]))
            S ^= self._eleccion[S]
        return viajes


def repartir_en_viajes(
    ciclos: CiclosOptimos,
    kg: Mapping[str, float],
    carga_util: float,
    eur_km: float,
    eur_viaje: float,
) -> list[list[str]]:
    """Reparto en viajes de coste mínimo visitando todos los contenedores."""
    reparto = RepartoEnViajes(ciclos, kg, carga_util, eur_km, eur_viaje)
    return reparto.viajes((1 << len(ciclos.nodos)) - 1)


def viajes_orden_fijo(
    orden: Sequence[str], kg: Mapping[str, float], carga_util: float
) -> list[list[str]]:
    """Recorre `orden` y vuelve a descargar cuando no cabe el siguiente contenedor."""
    viajes: list[list[str]] = []
    actual: list[str] = []
    carga = 0.0
    for nodo in orden:
        if actual and carga + kg[nodo] > carga_util:
            viajes.append(actual)
            actual, carga = [], 0.0
        actual.append(nodo)
        carga += kg[nodo]
    if actual:
        viajes.append(actual)
    return viajes
