"""Paso 5. Mundo simulado: llenado «real» de los 90 contenedores, día a día.

Sirve para comparar políticas de recogida con la misma demanda. Lo depositado por el
contenedor i el día t (en % de su capacidad) es

    D_it = r_i · F_t · w_dds(t) · exp(x_it − v/2) · ε_it

- r_i: ritmo del contenedor, sorteado de su distribución a posteriori del paso 4 (cada réplica
  es un mundo posible compatible con el histórico).
- F_t: estacionalidad mensual y tendencia del paso 4.
- w: factor del día de la semana medido con los sensores (paso 3). El histórico no lo ve.
- x_it: rachas del contenedor (semanas fuertes o flojas), un AR(1) con duración típica de
  `DURACION_RACHAS` días. Su varianza se fija para que la variabilidad que dura todo un intervalo
  de 14 días sea la `a` estimada en el paso 4.
- ε_it: ruido diario, gamma de media 1 y CV² = b (el `b` del paso 4).

Con esto, lo depositado en n días tiene la media y la variabilidad (a + b/n) del modelo del
paso 4, y el reparto entre días de la semana que midieron los sensores.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import historico
from .historico import RITMOS, Calendario, Modelo

DURACION_RACHAS = 60.0       # días; el histórico (intervalos de 14 y 28) no permite fijarla mejor
LLENO = 100.0


@dataclass
class Mundo:
    ids: list[str]
    tipo: np.ndarray            # por contenedor
    capacidad: np.ndarray       # kg
    fechas: pd.DatetimeIndex    # un día por columna
    deposito: np.ndarray        # (contenedores, días): % de la capacidad depositado cada día
    ritmo: np.ndarray           # r_i sorteado

    def columna(self, fecha) -> int:
        return int(self.fechas.get_loc(pd.Timestamp(fecha).normalize()))


def _factor_rachas(a: float, n: float, phi: float) -> float:
    """Varianza de la media de un AR(1) de varianza 1 sobre n días: g(n)."""
    k = np.arange(1, int(n))
    return float((n + 2 * np.sum((n - k) * phi**k)) / n**2)


def crear(modelos: dict[str, Modelo], dias_semana: dict[str, np.ndarray], contenedores: pd.DataFrame,
          desde, hasta, semilla: int, duracion_rachas: float = DURACION_RACHAS) -> Mundo:
    """Un mundo posible entre `desde` y `hasta` (incluidos)."""
    rng = np.random.default_rng(semilla)
    fechas = pd.date_range(pd.Timestamp(desde).normalize(), pd.Timestamp(hasta).normalize(), freq="D")
    ids, tipos, caps, filas, ritmos = [], [], [], [], []
    phi = math.exp(-1.0 / duracion_rachas)
    paso_log = np.diff(np.log(RITMOS)).mean()
    for tipo, m in modelos.items():
        d0, d1 = historico.dia(fechas[0]), historico.dia(fechas[-1]) + 1
        cal = Calendario.crear(m.esp, m.estacional, m.beta, min(d0, m.d0), d1)
        F = cal.factor[d0 - cal.d0: d1 - cal.d0]
        w = dias_semana[tipo][fechas.day_of_week]
        v = m.a / _factor_rachas(m.a, 14, phi)
        for i in m.ids:
            if i not in contenedores.index:
                continue
            k = rng.choice(len(RITMOS), p=m.pesos[i] / m.pesos[i].sum())
            r = float(RITMOS[k] * math.exp(rng.uniform(-0.5, 0.5) * paso_log))
            x = np.empty(len(fechas))
            x[0] = rng.normal(0.0, math.sqrt(v))
            ruido = rng.normal(0.0, math.sqrt(v * (1 - phi**2)), len(fechas))
            for t in range(1, len(fechas)):
                x[t] = phi * x[t - 1] + ruido[t]
            eps = rng.gamma(1.0 / m.b, m.b, len(fechas))
            filas.append(r * F * w * np.exp(x - v / 2) * eps)
            ids.append(i)
            tipos.append(tipo)
            caps.append(float(contenedores.at[i, "capacidad_kg"]))
            ritmos.append(r)
    return Mundo(ids, np.array(tipos), np.array(caps), fechas, np.vstack(filas), np.array(ritmos))


# --- comprobación 1: el año 2025 con las recogidas reales ------------------------------------

def estado_observado(nivel: float, t1: float, t2: float) -> str:
    if nivel >= LLENO:
        return "desbordado"
    return "lleno" if nivel >= t2 else "medio" if nivel >= t1 else "casi vacío"


def reproducir_recogidas(mundo: Mundo, historico_df: pd.DataFrame, hora: float = 9 / 24) -> pd.DataFrame:
    """Vacía cada contenedor en las fechas reales del histórico (a la hora de llegada) y anota lo que
    habría encontrado el camión. Cada contenedor empieza vacío en su primera recogida."""
    filas = []
    acumulado = np.concatenate([np.zeros((len(mundo.ids), 1)), np.cumsum(mundo.deposito, axis=1)], axis=1)
    for k, i in enumerate(mundo.ids):
        fechas = historico_df.loc[historico_df["id"] == i, "fecha"].sort_values()
        fechas = fechas[(fechas >= mundo.fechas[0]) & (fechas <= mundo.fechas[-1])]
        anterior = None
        for f in fechas:
            c = mundo.columna(f)
            ahora = acumulado[k, c] + hora * mundo.deposito[k, c]       # nivel acumulado a las 09:00
            if anterior is not None:
                nivel = ahora - anterior
                filas.append({"id": i, "tipo": mundo.tipo[k], "fecha": f, "nivel": nivel,
                              "kg": min(nivel, LLENO) / 100 * mundo.capacidad[k]})
            anterior = ahora
    return pd.DataFrame(filas)


def comprobar_2025(modelos: dict[str, Modelo], dias_semana: dict[str, np.ndarray], contenedores: pd.DataFrame,
                   historico_df: pd.DataFrame, diagnostico: dict, replicas: int, semilla: int = 2025,
                   duracion_rachas: float = DURACION_RACHAS) -> pd.DataFrame:
    """Indicadores de 2025 en el mundo simulado (recogidas en las fechas reales) frente al diagnóstico."""
    inicio, fin = historico_df["fecha"].min(), pd.Timestamp("2025-12-31")
    real = historico_df[(historico_df["fecha"].dt.year == 2025)]
    filas = []
    for rep in range(replicas):
        mundo = crear(modelos, dias_semana, contenedores, inicio, fin, semilla + rep, duracion_rachas)
        r = reproducir_recogidas(mundo, historico_df)
        r = r[r["fecha"].dt.year == 2025]
        for tipo, g in r.groupby("tipo"):
            m = modelos[tipo]
            est = g["nivel"].map(lambda y: estado_observado(y, m.bandas.t1, m.bandas.t2))
            por_cont = (est == "desbordado").groupby(g["id"]).mean()
            real_cont = (real[real["tipo"] == tipo].groupby("id")["estado_observado"]
                         .apply(lambda s: (s == "desbordado").mean()))
            comunes = por_cont.index.intersection(real_cont.index)
            filas.append({
                "replica": rep, "tipo": tipo, "visitas": len(g), "kg": float(g["kg"].sum()),
                "kg_medio_visita": float(g["kg"].mean()), "kg_desv_visita": float(g["kg"].std()),
                "pct_casi_vacios": 100 * float((est == "casi vacío").mean()),
                "pct_medios": 100 * float((est == "medio").mean()),
                "pct_llenos": 100 * float((est == "lleno").mean()),
                "pct_desbordes": 100 * float((est == "desbordado").mean()),
                "corr_desbordes_por_contenedor": float(np.corrcoef(por_cont[comunes], real_cont[comunes])[0, 1]),
            })
    sim = pd.DataFrame(filas)
    salida = []
    for tipo, g in sim.groupby("tipo"):
        d = diagnostico[tipo]
        kg_real = real.loc[real["tipo"] == tipo, "kg_recogidos"]
        referencia = {"visitas": d["visitas"], "kg": d["kg"], "kg_medio_visita": d["kg"] / d["visitas"],
                      "kg_desv_visita": float(kg_real.std()),
                      "pct_casi_vacios": d["pct_casi_vacios"], "pct_medios": d["pct_medios"],
                      "pct_llenos": d["pct_llenos"], "pct_desbordes": d["pct_desbordes"],
                      "corr_desbordes_por_contenedor": 1.0}
        for c, ref in referencia.items():
            salida.append({"tipo": tipo, "indicador": c, "real_2025": ref, "simulado_media": g[c].mean(),
                           "simulado_min": g[c].min(), "simulado_max": g[c].max()})
    return pd.DataFrame(salida)


# --- comprobación 2: la dinámica diaria frente a los sensores -------------------------------

def comprobar_sensores(modelos: dict[str, Modelo], dias_semana: dict[str, np.ndarray], contenedores: pd.DataFrame,
                       historico_df: pd.DataFrame, lecturas: pd.DataFrame, sigma: float, replicas: int,
                       semilla: int = 926, duracion_rachas: float = DURACION_RACHAS) -> pd.DataFrame:
    """Subidas diarias del periodo con sensores (28/09–23/11/2026): las leídas frente a las simuladas
    con las recogidas reales y el error del sensor. Es una comprobación de la calibración, no una
    validación independiente: el error del sensor y los factores de día de la semana del mundo salen de
    estas mismas lecturas. Los ritmos vienen del modelo del paso 4, que nunca vio las lecturas."""
    tabla = lecturas.assign(dia=lecturas["fecha_hora"].dt.normalize()).pivot(
        index="dia", columns="id", values="nivel_pct")
    recogidas = set(zip(historico_df["id"], historico_df["fecha"]))

    def subidas(niveles: pd.DataFrame) -> pd.DataFrame:
        filas = []
        for i in niveles.columns:
            y = niveles[i].to_numpy()
            for t in range(1, len(y)):
                if (i, niveles.index[t]) in recogidas or np.isnan(y[t - 1]) or np.isnan(y[t]):
                    continue
                if 8 <= y[t - 1] and y[t] <= 92:                     # lejos de los topes del sensor
                    filas.append((i[:3], niveles.index[t].day_of_week >= 5, y[t] - y[t - 1]))
        return pd.DataFrame(filas, columns=["tipo", "fin_de_semana", "subida"])

    def resumen(s: pd.DataFrame, fuente: str, rep: int) -> list[dict]:
        out = []
        for tipo, g in s.groupby("tipo"):
            lab, fin = g.loc[~g["fin_de_semana"], "subida"], g.loc[g["fin_de_semana"], "subida"]
            out.append({"fuente": fuente, "replica": rep, "tipo": tipo, "subidas": len(g),
                        "media_laborable": lab.mean(), "media_fin_de_semana": fin.mean(),
                        "desv": g["subida"].std(), "p10": g["subida"].quantile(0.1), "p90": g["subida"].quantile(0.9)})
        return out

    filas = resumen(subidas(tabla), "sensores", -1)
    inicio = historico_df["fecha"].min()
    for rep in range(replicas):
        rng = np.random.default_rng(semilla + rep)
        mundo = crear(modelos, dias_semana, contenedores, inicio, tabla.index[-1], semilla + rep, duracion_rachas)
        niveles = {}
        dias = np.arange(len(mundo.fechas))
        for k, i in enumerate(mundo.ids):
            # cum[t]: lo depositado antes del día t. Como en los datos, la lectura de un día de
            # recogida ya sale vaciada: el nivel del día t cuenta desde el último vaciado ≤ t.
            cum = np.concatenate([[0.0], np.cumsum(mundo.deposito[k])])
            vaciados = np.array(sorted(mundo.columna(f) for f in historico_df.loc[historico_df["id"] == i, "fecha"]
                                       if f <= tabla.index[-1]))
            pos = np.searchsorted(vaciados, dias, side="right") - 1
            ultimo = np.where(pos >= 0, vaciados[np.maximum(pos, 0)], 0)
            niveles[i] = cum[dias] - cum[ultimo]
        sim = pd.DataFrame(niveles, index=mundo.fechas).loc[tabla.index]
        lect = np.clip(sim + rng.normal(0.0, sigma, sim.shape), 0.0, 100.0)
        lect = lect.where(~tabla.isna())                                 # mismas lecturas perdidas
        filas += resumen(subidas(lect), "simulado", rep)
    r = pd.DataFrame(filas)
    agg = r.groupby(["fuente", "tipo"]).mean(numeric_only=True).drop(columns="replica").reset_index()
    return agg
