"""Paso 5. Un año de recogidas en el mundo simulado con cada política.

Todas las políticas ven el mismo mundo (la misma demanda). Cada mañana deciden con lo que saben, el
camión ejecuta el plan en el mundo simulado y se apunta lo que pasa de verdad: kg, km, horas,
desbordes y descargas extra cuando un viaje no cabe.

Políticas:
- `Fijas`: la situación actual. Cada contenedor se recoge cada 14 días (textil) o 28 (aceite),
  en la misma fase que en el histórico.
- `Dinamica(con_sensor)`: rutas del paso 2 los días de ruta (textil L-X-V, aceite L) con el riesgo
  máximo del 7 %. Los contenedores de `con_sensor` se estiman con el filtro del paso 3 a partir de
  lecturas simuladas (±σ, 2 % perdidas); el resto, con el modelo del paso 4, que aprende de lo que
  se pesa en cada recogida. Con todos es el escenario 1; con ninguno, el escenario 2.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from . import escenario1, historico, sensores
from .config import Config
from .datos import BASE, Datos
from .mundo import LLENO, Mundo, estado_observado
from .rutas.heuristica import resolver_heuristica

ITERACIONES = 20          # heurística: en el paso 2 se quedó a un 0,01 % del óptimo de media


# --- lo que sabe cada política -------------------------------------------------------------

class EstimadorHistorico:
    """Modelo del paso 4 por contenedor, con la posterior del ritmo actualizada en cada recogida."""

    def __init__(self, modelo: historico.Modelo, ultimos: dict[str, float], hasta: pd.Timestamp):
        self.m = replace(modelo, d1=historico.dia(hasta) + 30, pesos={i: w.copy() for i, w in modelo.pesos.items()})
        self.cal = self.m.calendario
        self.ultimo = dict(ultimos)

    REJILLA = np.arange(0.0, LLENO + 1e-9, 2.0)      # más gruesa que la del paso 4: basta para medias

    def _gamma(self, i: str, desde: float, hasta: float, x: np.ndarray) -> np.ndarray:
        """P(K ≤ x) mezclando solo los ritmos con peso apreciable."""
        if hasta - desde <= 1e-9:
            return np.ones(len(x))
        w = self.m.pesos[i]
        act = w > 1e-8
        k, s = self.m._escalas(i, desde, hasta, self.cal)
        P = historico.gamma_reg(k, x[None, :] / s[act][:, None])[0]
        return (w[act] @ P) / w[act].sum()

    def estimar(self, i: str, pos: dict, capacidad: float) -> dict:
        """Lo mismo que `historico.estimar_contenedor`, más rápido (ver REJILLA)."""
        u, x = self.ultimo[i], self.REJILLA
        lleno = np.array([LLENO])
        p = lambda desde, hasta: 1.0 - float(self._gamma(i, desde, hasta, lleno)[0])
        c_lect, c_lleg = self._gamma(i, u, pos["lectura"], x), self._gamma(i, u, pos["llegada"], x)
        c_lect[-1] = c_lleg[-1] = 1.0
        nivel = float(np.trapezoid(1.0 - c_lect, x))
        media = float(np.trapezoid(1.0 - c_lleg, x))
        segundo = float(np.trapezoid(2.0 * x * (1.0 - c_lleg), x))
        p_ya, p_lleg = p(u, pos["lectura"]), p(u, pos["llegada"])
        ritmo = self.m.ritmo(i) * float(self.cal.factor[int(pos["llegada"]) - self.cal.d0])
        return {
            "nivel": nivel, "p_ya": p_ya, "p_no": max(p_ya, p(u, pos["horizonte"])),
            "p_si": min(1.0, max(0.0, p_lleg - p_ya) + p(pos["llegada"], pos["horizonte"])),
            "kg_esperado": media / 100 * capacidad,
            "kg_desv": math.sqrt(max(0.0, segundo - media**2)) / 100 * capacidad,
            "dias_hasta_lleno": max(0.0, (LLENO - nivel) / ritmo) if ritmo > 0 else float("inf"),
        }

    def vaciado(self, i: str, posicion: float, nivel: float, estado: str) -> None:
        obs = historico.Observaciones(np.array([i], dtype=object), np.array([self.ultimo[i]]), np.array([posicion]),
                                      np.array([max(min(nivel, LLENO), 0.05)]), np.array([estado], dtype=object))
        ll = self.m.matriz(obs, self.cal)[0]
        w = self.m.pesos[i] * np.exp(ll - ll.max())
        self.m.pesos[i] = w / w.sum()
        self.ultimo[i] = posicion


def _verosimilitud(lectura: float, sigma: float) -> np.ndarray:
    G = sensores.G
    if lectura <= 0:
        v = sensores.fda_normal((0.0 - G) / sigma)
    elif lectura >= LLENO:
        v = 1.0 - sensores.fda_normal((LLENO - G) / sigma)
    else:
        v = np.exp(-0.5 * ((lectura - G) / sigma) ** 2)
    return np.maximum(v, 1e-300)


class EstimadorSensor:
    """Filtro del paso 3, día a día: cada ritmo posible con su distribución del nivel."""

    def __init__(self, aj: sensores.Ajuste, ids: list[str], momento: pd.Timestamp, sigma: float):
        self.aj = replace(aj, pesos={i: aj.pesos[i].copy() for i in ids},
                          estados={i: [b.copy() for b in aj.estados[i]] for i in ids})
        self.momento = {i: momento for i in ids}
        self.sigma = sigma

    def _activos(self, i: str) -> list[int]:
        return [k for k, w in enumerate(self.aj.pesos[i]) if w > sensores.PESO_MINIMO]

    def lectura(self, i: str, momento: pd.Timestamp, y: float) -> None:
        horas = (momento - self.momento[i]).total_seconds() / 3600
        est, w = self.aj.estados[i], self.aj.pesos[i]
        v = None if np.isnan(y) else _verosimilitud(y, self.sigma)
        for k in self._activos(i):
            b = sensores.proyectar(est[k], sensores.RITMOS[k], self.aj.cv, self.aj.dias, self.momento[i], horas)
            if v is not None:
                b = b * v
                total = b.sum()
                w[k] *= total
                b = b / max(total, 1e-300)
            est[k] = b
        w[w <= sensores.PESO_MINIMO] = 0.0
        self.aj.pesos[i] = w / w.sum()
        self.momento[i] = momento

    def vaciado(self, i: str, momento: pd.Timestamp) -> None:
        vacio = np.zeros(sensores.TOPE + 1)
        vacio[0] = 1.0
        self.aj.estados[i] = [vacio.copy() for _ in sensores.RITMOS]
        self.momento[i] = momento

    def estimar(self, i: str, origen: pd.Timestamp, horas_horizonte: float, horas_recogida: float,
                capacidad: float) -> dict:
        e = sensores.estimar_contenedor(self.aj, i, np.nan, origen, horas_horizonte, horas_recogida, capacidad)
        return {"nivel": e.nivel, "p_ya": e.p_ya, "p_no": e.p_no, "p_si": e.p_si, "kg_esperado": e.kg_esperado,
                "kg_desv": e.kg_desv, "dias_hasta_lleno": e.dias_hasta_lleno}


# --- políticas ---------------------------------------------------------------------------

class Dinamica:
    def __init__(self, nombre: str, con_sensor: set[str], cfg: Config, modelos: dict[str, historico.Modelo],
                 ultimos: dict[str, float], ajustes: dict[str, sensores.Ajuste], sigma: float,
                 inicio: pd.Timestamp, fin: pd.Timestamp):
        self.nombre, self.con_sensor, self.cfg = nombre, set(con_sensor), cfg
        self.hist = {t: EstimadorHistorico(m, ultimos, fin) for t, m in modelos.items()}
        momento = inicio + pd.Timedelta(minutes=cfg.planificacion.hora_lectura)
        self.sens = {t: EstimadorSensor(aj, [i for i in aj.pesos if i in self.con_sensor], momento, sigma)
                     for t, aj in ajustes.items()}

    def es_dia_de_ruta(self, tipo: str, fecha: pd.Timestamp) -> bool:
        return self.cfg.planificacion.es_dia_de_ruta(tipo, fecha)

    def lectura(self, tipo: str, i: str, momento: pd.Timestamp, y: float) -> None:
        if i in self.con_sensor:
            self.sens[tipo].lectura(i, momento, y)

    def estimaciones(self, tipo: str, fecha: pd.Timestamp, ids: list[str], capacidad: dict[str, float]) -> pd.DataFrame:
        plan = self.cfg.planificacion
        siguiente = plan.siguiente_ruta(tipo, fecha)
        pos = historico.posiciones(self.cfg, tipo, fecha, siguiente)
        horizonte = sensores.horas_hasta(fecha, plan.hora_lectura, siguiente, self.cfg.jornada.inicio)
        filas = {}
        for i in ids:
            if i in self.con_sensor:
                filas[i] = self.sens[tipo].estimar(i, fecha, horizonte, plan.horas_hasta_recogida, capacidad[i])
            else:
                filas[i] = self.hist[tipo].estimar(i, pos, capacidad[i])
        est = pd.DataFrame.from_dict(filas, orient="index")
        est["tipo"] = tipo
        est["p_evitable"] = (est["p_no"] - est["p_ya"] - est["p_si"]).clip(lower=0.0)
        return est

    def vaciado(self, tipo: str, i: str, momento: pd.Timestamp, nivel: float, estado: str) -> None:
        if i in self.con_sensor:
            self.sens[tipo].vaciado(i, momento)
        else:
            pos = historico.dia(momento.normalize()) + (momento.hour * 60 + momento.minute - 540) / 1440
            self.hist[tipo].vaciado(i, pos, nivel, estado)


class Fijas:
    """Rutas fijas actuales: cada contenedor cada `frecuencia_dias`, en la fase del histórico."""

    nombre = "rutas fijas"
    con_sensor: set[str] = set()

    def __init__(self, cfg: Config, historico_df: pd.DataFrame, inicio: pd.Timestamp):
        self.cfg = cfg
        self.proxima, self.kg_medio, self.kg_desv = {}, {}, {}
        for i, g in historico_df.groupby("id"):
            cada = cfg.residuos[g["tipo"].iloc[0]].frecuencia_dias
            f = g["fecha"].max() + pd.Timedelta(days=cada)
            while f < inicio:
                f += pd.Timedelta(days=cada)
            self.proxima[i] = f
            self.kg_medio[i] = float(g["kg_recogidos"].mean())
            self.kg_desv[i] = float(np.nan_to_num(g["kg_recogidos"].std(), nan=0.0))

    def es_dia_de_ruta(self, tipo: str, fecha: pd.Timestamp) -> bool:
        return fecha.day_of_week < 5

    def lectura(self, *args) -> None:
        pass

    def estimaciones(self, tipo: str, fecha: pd.Timestamp, ids: list[str], capacidad: dict[str, float]) -> pd.DataFrame:
        toca = {i: float(self.proxima[i] <= fecha) for i in ids}
        est = pd.DataFrame({
            "nivel": 0.0, "p_ya": 0.0, "p_no": pd.Series(toca), "p_si": 0.0, "p_evitable": 0.0,
            "kg_esperado": pd.Series(self.kg_medio), "kg_desv": pd.Series(self.kg_desv), "dias_hasta_lleno": 0.0,
        }, index=ids)
        est["tipo"] = tipo
        return est

    def vaciado(self, tipo: str, i: str, momento: pd.Timestamp, nivel: float, estado: str) -> None:
        self.proxima[i] = momento.normalize() + pd.Timedelta(days=self.cfg.residuos[tipo].frecuencia_dias)


# --- el año -------------------------------------------------------------------------------

@dataclass
class Cuenta:
    """Lo que pasa de verdad con un residuo a lo largo del año."""

    dias_de_ruta: int = 0
    viajes: int = 0
    visitas: int = 0
    km: float = 0.0
    coste_km: float = 0.0
    coste_conductor: float = 0.0
    kg: float = 0.0
    casi_vacios: int = 0
    desbordes: int = 0
    descargas_extra: int = 0
    coste_descargas_extra: float = 0.0
    aplazados: int = 0                 # obligatorios que el plan ya no metía en la jornada
    perdidas_por_retraso: int = 0      # paradas que la descarga extra deja fuera de la jornada o del Centro
    visitas_por_contenedor: dict = field(default_factory=dict)
    desbordes_por_contenedor: dict = field(default_factory=dict)


def simular(politica, mundo: Mundo, nivel_inicial: np.ndarray, datos: Datos, cfg: Config, sigma: float,
            bandas: dict[str, tuple[float, float]], semilla: int, dias: int | None = None) -> dict[str, Cuenta]:
    """Recorre el año. `nivel_inicial`: lo depositado desde el último vaciado a las 00:00 del primer día.
    El primer día no hay lectura simulada: el filtro ya parte de la lectura real de ese día."""
    rng = np.random.default_rng(semilla)               # lecturas: igual para todas las políticas
    n_dias = len(mundo.fechas) if dias is None else dias
    nivel = nivel_inicial.astype(float).copy()
    en_desborde = nivel >= LLENO
    idx = {i: k for k, i in enumerate(mundo.ids)}
    capacidad = dict(zip(mundo.ids, mundo.capacidad))
    por_tipo = {t: [i for i in mundo.ids if mundo.tipo[idx[i]] == t] for t in cfg.residuos}
    cuentas = {t: Cuenta() for t in cfg.residuos}
    hora_lectura = cfg.planificacion.hora_lectura / 1440
    j = cfg.jornada
    restringidos = datos.restringidos

    for t in range(n_dias):
        fecha = mundo.fechas[t]
        dep = mundo.deposito[:, t]
        # 06:00: lecturas de los sensores (error σ y un 2 % que no llega)
        ruido = rng.normal(0.0, sigma, len(nivel))
        perdida = rng.random(len(nivel)) < cfg.sensor.lecturas_perdidas
        momento = fecha + pd.Timedelta(minutes=cfg.planificacion.hora_lectura)
        for tipo, ids in por_tipo.items():
            for i in ids:
                if t > 0 and i in politica.con_sensor:
                    k = idx[i]
                    y = np.nan if perdida[k] else float(np.clip(nivel[k] + hora_lectura * dep[k] + ruido[k], 0.0, 100.0))
                    politica.lectura(tipo, i, momento, y)

        vaciado_a = {}                                  # contenedor -> fracción del día en que se vacía
        for tipo, residuo in cfg.residuos.items():
            if not politica.es_dia_de_ruta(tipo, fecha):
                continue
            est = politica.estimaciones(tipo, fecha, por_tipo[tipo], capacidad)
            p = escenario1.crear_problema(est, datos, residuo, cfg, cfg.escenario1.riesgo_max)
            s = resolver_heuristica(p, iteraciones=ITERACIONES, semilla=t)
            c = cuentas[tipo]
            if not s.viajes:
                continue
            c.dias_de_ruta += 1
            c.viajes += len(s.viajes)
            c.km += s.plan.km
            c.coste_km += s.plan.coste_km
            c.coste_conductor += s.plan.coste_conductor
            c.aplazados += len(s.aplazados)
            # Contingencia (el vehículo nunca va sobrecargado): al llegar, el conductor ve el nivel
            # (en aceite, por la boca del contenedor) y, si no cabe en lo que le queda, va a la base a
            # descargar y vuelve a por él. El desvío se cobra y retrasa el resto del día; una parada
            # que ya no llega a tiempo (jornada o ventana del Centro) se pierde y el contenedor sigue
            # llenándose. Los km planificados se cobran igual (lado prudente).
            carga_viaje: dict[int, float] = {}
            retraso = 0.0
            for x in s.plan.paradas:
                k = idx[x.id]
                llegada = x.llegada + retraso
                vuelta = j.minutos(float(datos.distancias.at[x.id, BASE]))
                limite = (j.centro_fin if x.id in restringidos
                          else j.fin - residuo.min_vaciado - vuelta - residuo.min_descarga)
                if retraso > 0 and llegada > limite:
                    c.perdidas_por_retraso += 1
                    continue
                kg = min(nivel[k] + llegada / 1440 * dep[k], LLENO) / 100 * capacidad[x.id]
                antes = carga_viaje.get(x.viaje, 0.0)
                if antes + kg > residuo.carga_util_kg + 1e-9:
                    km = float(datos.distancias.at[x.id, BASE] + datos.distancias.at[BASE, x.id])
                    desvio = j.minutos(km) + residuo.min_descarga
                    c.descargas_extra += 1
                    c.coste_descargas_extra += (km * (residuo.coste_eur_km + j.conductor_eur_h / j.velocidad_kmh)
                                                + residuo.min_descarga / 60 * j.conductor_eur_h)
                    retraso += desvio
                    llegada += desvio
                    antes = 0.0
                tau = llegada / 1440
                ahora = nivel[k] + tau * dep[k]
                if ahora >= LLENO and not en_desborde[k]:
                    c.desbordes += 1
                    c.desbordes_por_contenedor[x.id] = c.desbordes_por_contenedor.get(x.id, 0) + 1
                kg = min(ahora, LLENO) / 100 * capacidad[x.id]
                carga_viaje[x.viaje] = antes + kg
                c.visitas += 1
                c.visitas_por_contenedor[x.id] = c.visitas_por_contenedor.get(x.id, 0) + 1
                c.kg += kg
                estado = estado_observado(ahora, *bandas[tipo])
                c.casi_vacios += estado == "casi vacío"
                politica.vaciado(tipo, x.id, fecha + pd.Timedelta(minutes=llegada), ahora, estado)
                vaciado_a[k] = tau

        # Final del día: lo que queda depositado y los desbordes nuevos.
        for k in range(len(nivel)):
            if k in vaciado_a:
                nivel[k] = (1 - vaciado_a[k]) * dep[k]
                en_desborde[k] = False
            else:
                nivel[k] += dep[k]
            if nivel[k] >= LLENO and not en_desborde[k]:
                en_desborde[k] = True
                c, i = cuentas[mundo.tipo[k]], mundo.ids[k]
                c.desbordes += 1
                c.desbordes_por_contenedor[i] = c.desbordes_por_contenedor.get(i, 0) + 1
    return cuentas
