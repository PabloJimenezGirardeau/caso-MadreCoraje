"""Carga de cada viaje con kg inciertos: riesgo máximo de que no quepa en el vehículo.

Restricción de cada viaje v:  P(Σ_{i∈v} K_i > Q) ≤ α,  con K_i los kg que hay en el contenedor i
cuando llega el camión. Los contenedores se tratan como independientes: la correlación medida
entre contenedores del mismo día es prácticamente nula (`correlacion_entre_contenedores`).

Para el optimizador la restricción se hace lineal. Con la aproximación normal de la suma,
μ_v + z·√S_v ≤ Q (S_v = Σ σ_i²), y como √S ≤ (S + c²)/(2c) para cualquier c > 0 (tangente de la
raíz en S = c²), basta con

    Σ_{i∈v} w_i ≤ Q − z·c/2,    w_i = μ_i + z·σ_i² / (2c).

Es una condición suficiente y casi exacta si c es la desviación típica de un viaje lleno. El
motor de rutas no cambia: recibe w_i como kg y Q − z·c/2 como carga útil.

Después se comprueba cada viaje con la distribución de la suma (convolución) a la hora real de
llegada a cada contenedor. La convolución es exacta para las distribuciones discretizadas (niveles
de 1 punto) y bajo independencia; no es «la distribución real». Si algún viaje pasa de α, se
reduce la carga útil equivalente y se vuelve a resolver; si no se consigue, se usa el respaldo
físico (cada contenedor lleno, carga útil real).

Qué garantiza cada cosa: el solver certifica el óptimo del problema linealizado que recibe, no del
problema original con restricciones probabilísticas (que dependen del orden de las visitas, y la
linealización puede descartar rutas que sí cumplirían). Lo que se verifica después es el riesgo de
carga de la ruta elegida. α es por viaje: con dos viajes, el riesgo de que alguno no quepa es como
mucho 2α (1 − (1 − α)² si son independientes).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from statistics import NormalDist
from typing import Callable

import numpy as np
import pandas as pd

from .rutas.problema import Problema, Solucion

NIVELES = np.arange(101)          # % de la capacidad; el último es «lleno» (incluye lo que no cabe)
MAX_ITERACIONES = 6

Distribucion = Callable[[str, float], np.ndarray]   # (contenedor, minuto del día) → P(nivel = k)


def pmf_desde_cdf(rejilla: np.ndarray, cdf: np.ndarray) -> np.ndarray:
    """Probabilidades en NIVELES a partir de una CDF del nivel (cortado en 100).

    La masa de (k−1, k] se asigna a k: se redondea hacia arriba, del lado prudente."""
    c = np.interp(NIVELES, rejilla, cdf)
    c[-1] = 1.0
    return np.diff(c, prepend=0.0).clip(min=0.0)


def validar_pmf(pmf: np.ndarray, nombre: str = "") -> np.ndarray:
    """Una distribución de nivel: finita, no negativa, en los niveles 0..100 y que suma 1."""
    pmf = np.asarray(pmf, float)
    if pmf.shape != NIVELES.shape or not np.isfinite(pmf).all() or (pmf < -1e-12).any()             or abs(pmf.sum() - 1.0) > 1e-6:
        raise ValueError(f"distribución de nivel no válida {nombre}: forma {pmf.shape}, suma {pmf.sum():.6f}")
    return pmf


def momentos(pmf: np.ndarray, capacidad: float) -> tuple[float, float]:
    kg = NIVELES / 100.0 * capacidad
    media = float(pmf @ kg)
    return media, math.sqrt(max(0.0, float(pmf @ kg**2) - media**2))


def suma(pmfs: list[np.ndarray]) -> np.ndarray:
    """Distribución de la suma de niveles independientes (en puntos de capacidad)."""
    total = np.array([1.0])
    for p in pmfs:
        total = np.convolve(total, p)
    return total


def prob_exceso(pmfs: list[np.ndarray], capacidad: float, carga_util: float) -> float:
    s = suma(pmfs)
    kg = np.arange(len(s)) / 100.0 * capacidad
    return float(s[kg > carga_util + 1e-9].sum())


def cuantil_carga(pmfs: list[np.ndarray], capacidad: float, q: float) -> float:
    s = np.cumsum(suma(pmfs))
    return float(np.searchsorted(s, q - 1e-12) / 100.0 * capacidad)


@dataclass(frozen=True)
class Equivalencia:
    """Pesos equivalentes de la restricción lineal."""

    alfa: float
    z: float
    c: float               # desviación típica de un viaje lleno (punto de tangencia)
    carga_util: float      # Q real
    carga_util_eq: float   # Q − z·√(1−ρ)·c/2
    rho: float = 0.0       # correlación supuesta entre contenedores (sensibilidad; base 0)

    def peso(self, media: float, desv: float) -> float:
        """Con correlación ρ: Var(Σ) = (1−ρ)Σσ² + ρ(Σσ)², y √(x+y) ≤ √x + √y da
        z·√Var ≤ z·√(1−ρ)·√(Σσ²) + z·√ρ·Σσ: el primer término con la tangente, el segundo ya es lineal."""
        r = self.rho
        return media + self.z * (math.sqrt(1.0 - r) * desv**2 / (2.0 * self.c) + math.sqrt(r) * desv)


def equivalencia(medias: np.ndarray, desvs: np.ndarray, carga_util: float, alfa: float,
                 rho: float = 0.0) -> Equivalencia:
    """c: desviación típica de un viaje lleno con los contenedores más cargados (los que se recogen)."""
    if not 0.0 < alfa < 0.5:
        raise ValueError(f"el riesgo de carga por viaje debe estar entre 0 y 0,5 (es {alfa})")
    z = NormalDist().inv_cdf(1.0 - alfa)
    orden = np.argsort(-np.asarray(medias, float))
    m, d = np.asarray(medias, float)[orden], np.asarray(desvs, float)[orden]
    n = min(len(m), int(np.searchsorted(np.cumsum(m), carga_util)) + 1)
    c = max(math.sqrt(float((d[:n] ** 2).sum())), 1e-6)
    if not 0.0 <= rho < 1.0:
        raise ValueError(f"la correlación debe estar en [0, 1) (es {rho})")
    eq = carga_util - z * math.sqrt(1.0 - rho) * c / 2.0
    if eq <= 0:
        raise ValueError(f"carga útil equivalente no positiva ({eq:.1f} kg): la incertidumbre de un viaje "
                         f"lleno (c = {c:.1f} kg) es demasiado grande para la carga útil")
    return Equivalencia(alfa, z, c, carga_util, eq, rho)


@dataclass
class CargaViaje:
    viaje: int
    contenedores: list[str]
    kg_esperados: float
    kg_p95: float
    prob_exceso: float


@dataclass
class ResultadoCarga:
    solucion: Solucion
    problema: Problema
    viajes: list[CargaViaje]
    kg_llegada: dict[str, float]            # kg esperados a la hora real de llegada
    iteraciones: int
    carga_util: float                       # la real del vehículo
    avisos: list[str] = field(default_factory=list)
    metodo: str = "probabilístico"          # o «respaldo físico»
    alfa: float = 0.05                      # riesgo máximo por viaje con el que se comprobó

    def resumen(self) -> dict:
        return {
            "metodo_carga": self.metodo,
            "riesgo_carga_verificado": all(v.prob_exceso <= self.alfa + 1e-9 for v in self.viajes),
            "avisos_carga": list(self.avisos),
            "carga_util_equivalente": self.problema.residuo.carga_util_kg,
            "iteraciones": self.iteraciones,
            "kg_esperados_por_viaje": [v.kg_esperados for v in self.viajes],
            "kg_p95_por_viaje": [v.kg_p95 for v in self.viajes],
            "prob_exceso_por_viaje": [v.prob_exceso for v in self.viajes],
            "prob_exceso_max": max((v.prob_exceso for v in self.viajes), default=0.0),
        }


def simular_suma_correlada(pmfs: list[np.ndarray], capacidad: float, rho: float, n: int = 40_000,
                           semilla: int = 0) -> np.ndarray:
    """Kg de un viaje con los contenedores correlacionados: cópula gaussiana con correlación ρ entre
    las normales latentes (un factor común, p. ej. un día de mucha entrega en toda la ciudad) y la
    distribución de cada contenedor como marginal."""
    rng = np.random.default_rng(semilla)
    comun = rng.standard_normal(n)
    total = np.zeros(n)
    phi = np.frompyfunc(lambda z: 0.5 * (1.0 + math.erf(z / math.sqrt(2.0))), 1, 1)
    for p in pmfs:
        z = math.sqrt(rho) * comun + math.sqrt(1.0 - rho) * rng.standard_normal(n)
        u = phi(z).astype(float)
        nivel = np.minimum(np.searchsorted(np.cumsum(p), u), 100)
        total += nivel / 100.0 * capacidad
    return total


def comprobar(s: Solucion, distribucion: Distribucion, capacidad: float, carga_util: float,
              alfa: float, rho: float = 0.0) -> tuple[list[CargaViaje], dict[str, float]]:
    """Con ρ = 0, convolución; con ρ > 0, trayectorias conjuntas (cópula gaussiana)."""
    viajes, kg_llegada = [], {}
    for k in range(1, len(s.viajes) + 1):
        paradas = [x for x in s.plan.paradas if x.viaje == k]
        pmfs = [validar_pmf(distribucion(x.id, x.llegada), x.id) for x in paradas]
        for x, p in zip(paradas, pmfs):
            kg_llegada[x.id] = momentos(p, capacidad)[0]
        if rho > 0 and pmfs:
            kg = simular_suma_correlada(pmfs, capacidad, rho, semilla=k)
            p95, pex = float(np.quantile(kg, 1.0 - alfa)), float((kg > carga_util + 1e-9).mean())
        else:
            p95 = cuantil_carga(pmfs, capacidad, 1.0 - alfa) if alfa > 0 else float("nan")
            pex = prob_exceso(pmfs, capacidad, carga_util)
        viajes.append(CargaViaje(
            viaje=k, contenedores=[x.id for x in paradas],
            kg_esperados=sum(kg_llegada[x.id] for x in paradas), kg_p95=p95, prob_exceso=pex,
        ))
    return viajes, kg_llegada


class SinRutaAdmisible(RuntimeError):
    """Ni la ruta probabilística ni el respaldo físico cumplen horarios y carga."""


def respaldo_fisico(p: Problema, capacidad: float, carga_util: float) -> Problema:
    """Cada contenedor pesa lo que cabe en él (lleno) y el vehículo lleva su carga útil real:
    ningún viaje puede pasarse, pase lo que pase. Es el plan robusto (6 contenedores de textil o 4
    de aceite por viaje). Si los obligatorios no caben, el motor aplaza los menos urgentes."""
    return replace(p, residuo=replace(p.residuo, carga_util_kg=carga_util),
                   contenedores=tuple(replace(c, kg=capacidad) for c in p.contenedores))


def _admisible(s: Solucion, viajes: list[CargaViaje], alfa: float) -> bool:
    return not s.fallos and all(v.prob_exceso <= alfa + 1e-9 for v in viajes)


def resolver(p: Problema, resolutor: Callable[[Problema], Solucion], distribucion: Distribucion,
             capacidad: float, carga_util: float, alfa: float,
             max_iteraciones: int = MAX_ITERACIONES, rho: float = 0.0) -> ResultadoCarga:
    """Resuelve con la carga equivalente y comprueba cada viaje con la convolución a la hora real
    de llegada. Si algún viaje pasa de α, baja la carga útil equivalente lo que le sobra al peor
    viaje (en su percentil 1 − α) y vuelve a resolver.

    Solo se devuelve una ruta que cumple horarios y P(no cabe) ≤ α en cada viaje, junto con el
    problema con el que se obtuvo. Si se agotan los intentos (o la carga equivalente llegaría a
    cero), se usa el respaldo físico. Si tampoco es admisible, se lanza SinRutaAdmisible."""
    if not 0.0 < alfa < 0.5:
        raise ValueError(f"el riesgo de carga por viaje debe estar entre 0 y 0,5 (es {alfa})")
    peor = None
    for it in range(1, max_iteraciones + 1):
        s = resolutor(p)
        viajes, kg_llegada = comprobar(s, distribucion, capacidad, carga_util, alfa, rho)
        if _admisible(s, viajes, alfa):
            return ResultadoCarga(s, p, viajes, kg_llegada, it, carga_util, alfa=alfa)
        if s.fallos:
            break
        peor = max(viajes, key=lambda v: v.prob_exceso)
        nueva = p.residuo.carga_util_kg - max(peor.kg_p95 - carga_util, 1.0)
        if nueva <= 0:
            break
        p = replace(p, residuo=replace(p.residuo, carga_util_kg=nueva))

    motivo = (f"la ruta incumple horarios ({'; '.join(s.fallos)})" if s.fallos else
              f"tras {it} intentos el viaje {peor.viaje} seguía sin caber con probabilidad "
              f"{peor.prob_exceso:.3f} > {alfa}")
    pr = respaldo_fisico(p, capacidad, carga_util)
    s = resolutor(pr)
    viajes, kg_llegada = comprobar(s, distribucion, capacidad, carga_util, alfa, rho)
    if not _admisible(s, viajes, alfa):
        raise SinRutaAdmisible(f"{motivo}; el respaldo físico tampoco es admisible: {s.fallos}")
    avisos = [f"Respaldo físico (cada contenedor lleno y la carga útil real): {motivo}."]
    if s.aplazados:
        avisos.append("Aplazados por capacidad en el respaldo: " + ", ".join(s.aplazados) + ".")
    return ResultadoCarga(s, pr, viajes, kg_llegada, it + 1, carga_util, avisos, metodo="respaldo físico",
                          alfa=alfa)


# --- ¿son independientes los contenedores? ------------------------------------------------------

def correlacion_intraclase(valores: pd.Series, grupos: pd.Series) -> float:
    """Correlación media entre observaciones del mismo grupo (ANOVA de un factor)."""
    df = pd.DataFrame({"v": valores.to_numpy(float), "g": grupos.to_numpy()}).dropna()
    g = df.groupby("g")["v"]
    k, m = g.size(), g.mean()
    n, a = len(df), len(k)
    if a < 2 or n <= a:
        return float("nan")
    msb = float((k * (m - df["v"].mean()) ** 2).sum()) / (a - 1)
    msw = float(((df["v"] - df["g"].map(m)) ** 2).sum()) / (n - a)
    k0 = (n - float((k**2).sum()) / n) / (a - 1)
    return (msb - msw) / (msb + (k0 - 1) * msw)


def correlacion_subidas_sensores(lecturas: pd.DataFrame, historico: pd.DataFrame) -> dict[str, float]:
    """Subidas diarias de cada contenedor, sin recogida y lejos de 0 y 100, quitando su media y el
    efecto del día de la semana: ¿se mueven juntas las de distintos contenedores el mismo día?"""
    tabla = lecturas.assign(dia=lecturas["fecha_hora"].dt.normalize()).pivot(
        index="dia", columns="id", values="nivel_pct")
    recogidas = set(zip(historico["id"], historico["fecha"]))
    filas = []
    for i in tabla.columns:
        y = tabla[i].to_numpy()
        for t in range(1, len(y)):
            a, b = y[t - 1], y[t]
            if np.isnan(a) or np.isnan(b) or a < 8 or b > 92 or (i, tabla.index[t]) in recogidas:
                continue
            filas.append((i, i[:3], tabla.index[t], b - a))
    s = pd.DataFrame(filas, columns=["id", "tipo", "dia", "subida"])
    s["dds"] = s["dia"].dt.day_of_week
    media_tipo = s.groupby("tipo")["subida"].transform("mean")
    esperada = (s.groupby("id")["subida"].transform("mean")
                * s.groupby(["tipo", "dds"])["subida"].transform("mean") / media_tipo)
    s["residuo"] = s["subida"] - esperada
    return {t: correlacion_intraclase(g["residuo"], g["dia"]) for t, g in s.groupby("tipo")}


def correlacion_recogidas(validacion: pd.DataFrame) -> dict[str, float]:
    """Residuos (log kg pesados / previstos) de las recogidas posteriores al corte, agrupados por
    día: ¿se desvían a la vez los contenedores recogidos el mismo día?"""
    v = validacion[(~validacion["desbordado"]) & validacion["kg"].notna()]
    v = v.assign(residuo=np.log(v["kg"] / v["kg_previstos"]))
    return {t: correlacion_intraclase(g["residuo"], g["fecha"]) for t, g in v.groupby("tipo")}
