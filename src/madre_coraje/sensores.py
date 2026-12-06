"""Paso 3. Estimación del llenado a partir de los sensores (escenario 1).

Para cada contenedor se mantiene la probabilidad de cada nivel posible, de 0 a 180 % en
pasos de un punto (filtro bayesiano en rejilla):

* cada día el nivel sube lo depositado, una gamma de media ritmo × factor del día de la
  semana y coeficiente de variación común a cada residuo;
* cada lectura corrige la distribución según el error del sensor, normal y truncado en 0 y
  100 (una lectura de 100 solo dice «100 o más»);
* una recogida vuelve el nivel a cero.

El ritmo de cada contenedor se estima por máxima verosimilitud sobre una rejilla de valores,
y se combina con una distribución común (bayes empírico) para no fiarse de pocos datos. La
probabilidad de desborde sale de proyectar la distribución hasta la siguiente ruta.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
import pandas as pd

from .config import Config
from .datos import Datos

TOPE = 180                                                  # nivel máximo representado (%)
G = np.arange(TOPE + 1, dtype=float)                        # niveles de la rejilla
LLENO = 100
RITMOS = np.exp(np.linspace(np.log(0.3), np.log(20.0), 32))  # puntos por día
CVS = (0.4, 0.55, 0.7, 0.85, 1.0)
PESO_MINIMO = 1e-6
_erf = np.vectorize(math.erf)


def fda_normal(z) -> np.ndarray:
    return 0.5 * (1.0 + _erf(np.asarray(z, dtype=float) / math.sqrt(2.0)))


@lru_cache(maxsize=None)
def nucleo(media: float, cv: float) -> np.ndarray:
    """Probabilidad de que se depositen 0, 1, 2... puntos (gamma discretizada).

    Cada valor x se reparte entre los dos enteros vecinos en proporción a la distancia, de modo
    que la media se conserva incluso cuando es menor que un punto (tramos de pocas horas).
    """
    if media <= 1e-9:
        return np.array([1.0])
    forma = 1.0 / cv**2
    escala = media / forma
    n = int(min(TOPE, media + 10.0 * media * cv + 6.0))
    paso = min(0.02, media / 50.0)
    x = np.arange(paso / 2, n, paso)
    masa = np.exp((forma - 1) * np.log(x) - x / escala - math.lgamma(forma) - forma * math.log(escala)) * paso
    masa /= masa.sum()
    abajo = np.floor(x).astype(int)
    arriba = x - abajo
    p = (np.bincount(abajo, weights=masa * (1.0 - arriba), minlength=n + 1)
         + np.bincount(abajo + 1, weights=masa * arriba, minlength=n + 1))[: n + 1]
    return p / p.sum()


def avanzar(b: np.ndarray, media: float, cv: float) -> np.ndarray:
    """Distribución del nivel tras depositarse una cantidad de media `media`."""
    r = np.convolve(b, nucleo(round(media, 6), cv))
    salida = r[: TOPE + 1].copy()
    salida[-1] += r[TOPE + 1:].sum()
    return salida


@lru_cache(maxsize=None)
def verosimilitud(lectura: float, sigma: float) -> np.ndarray:
    """Probabilidad de la lectura para cada nivel real (sin constantes)."""
    if lectura <= 0:
        v = fda_normal((0.0 - G) / sigma)
    elif lectura >= LLENO:
        v = 1.0 - fda_normal((LLENO - G) / sigma)
    else:
        v = np.exp(-0.5 * ((lectura - G) / sigma) ** 2)
    return np.maximum(v, 1e-300)


def prob_lectura_llena(b: np.ndarray, sigma: float) -> float:
    return float(b @ (1.0 - fda_normal((LLENO - G) / sigma)))


def nivel_medio(b: np.ndarray) -> float:
    return float(b @ np.minimum(G, LLENO))


def cuantil(b: np.ndarray, q: float) -> float:
    acumulada = np.cumsum(b)
    return float(min(LLENO, G[int(np.searchsorted(acumulada, q - 1e-12))]))


# --- datos de cada contenedor --------------------------------------------------------------

@dataclass
class Serie:
    id: str
    tipo: str
    fechas: pd.DatetimeIndex   # un día por posición
    lecturas: np.ndarray       # NaN si no llegó
    recogida: np.ndarray       # True si se vació ese día (antes de la lectura)
    empieza_vacio: bool        # se instaló dentro del periodo


def construir_series(datos: Datos) -> dict[str, Serie]:
    """Series diarias de lecturas. La lectura de un día de recogida ya sale vaciada."""
    lect = datos.lecturas.assign(dia=datos.lecturas["fecha_hora"].dt.normalize())
    tabla = lect.pivot(index="dia", columns="id", values="nivel_pct")
    dias = pd.date_range(tabla.index.min(), tabla.index.max(), freq="D")
    tabla = tabla.reindex(dias)
    recogidas = set(zip(datos.historico["id"], datos.historico["fecha"]))
    series = {}
    for i in tabla.columns:
        con_dato = tabla[i].notna() | tabla.index.isin([d for (j, d) in recogidas if j == i])
        alta = datos.contenedores.at[i, "fecha_alta"]
        desde = max(tabla.index[con_dato.argmax()], alta)
        fechas = tabla.index[tabla.index >= desde]
        series[i] = Serie(
            id=i, tipo=datos.contenedores.at[i, "tipo"], fechas=fechas,
            lecturas=tabla.loc[fechas, i].to_numpy(dtype=float),
            recogida=np.array([(i, d) in recogidas for d in fechas]),
            empieza_vacio=alta >= tabla.index.min(),
        )
    return series


def estimar_sigma(series: dict[str, Serie], hasta: pd.Timestamp | None = None) -> float:
    """Error del sensor: recién vaciado el nivel real es ~0 y la lectura es max(0, error).

    Con `hasta` solo se usan las lecturas hasta esa fecha (validación sin mirar el futuro)."""
    vacias = np.concatenate([
        s.lecturas[s.recogida & (True if hasta is None else s.fechas <= hasta)] for s in series.values()])
    vacias = vacias[~np.isnan(vacias)]
    return float(math.sqrt(2.0 * np.mean(vacias**2)))


def _subidas(series: dict[str, Serie], hasta: pd.Timestamp | None) -> pd.DataFrame:
    """Subidas de un día a otro sin recogida y lejos de los topes 0 y 100."""
    filas = []
    for s in series.values():
        y = s.lecturas
        for t in range(len(y) - 1):
            if hasta is not None and s.fechas[t + 1] > hasta:
                break
            if s.recogida[t + 1] or np.isnan(y[t]) or np.isnan(y[t + 1]):
                continue
            if 5 < y[t] < 88 and 5 < y[t + 1] < 92:
                filas.append((s.tipo, s.id, s.fechas[t].day_of_week, y[t + 1] - y[t]))
    return pd.DataFrame(filas, columns=["tipo", "id", "dia", "subida"])


FIN_DE_SEMANA = (5, 6)


def estimar_dias_semana(series: dict[str, Serie], hasta=None) -> dict[str, np.ndarray]:
    """Factor de cada día de la semana (0 = lunes), con media 1, por residuo.

    Con ocho semanas de lecturas, un factor por día sale demasiado ruidoso (en aceite iría de
    0,57 a 1,38). Se estiman solo dos: laborable y fin de semana.
    """
    subidas = _subidas(series, hasta)
    factores = {}
    for tipo, g in subidas.groupby("tipo"):
        relativa = g["subida"] / g["id"].map(g.groupby("id")["subida"].mean())
        finde = g["dia"].isin(FIN_DE_SEMANA)
        f = np.where(np.isin(np.arange(7), FIN_DE_SEMANA), relativa[finde].mean(), relativa[~finde].mean())
        factores[tipo] = f / f.mean()
    return factores


# --- filtro -----------------------------------------------------------------------------

def filtrar(s: Serie, ritmo: float, cv: float, dias: np.ndarray, sigma: float,
            hasta: int | None = None, guardar: set[int] | frozenset = frozenset()):
    """Recorre la serie y devuelve (log-verosimilitud hasta `hasta`, estado final,
    estados guardados en las posiciones `guardar`, nivel medio previsto antes de cada recogida)."""
    b = np.zeros(TOPE + 1)
    if s.empieza_vacio:
        b[0] = 1.0
    else:
        b[: 121] = 1.0 / 121
    logver = 0.0
    guardados, previstos = {}, {}
    for t in range(len(s.fechas)):
        if t:
            b = avanzar(b, ritmo * dias[s.fechas[t - 1].day_of_week], cv)
        if s.recogida[t]:
            previstos[t] = nivel_medio(b)
            b = np.zeros(TOPE + 1)
            b[0] = 1.0
        y = s.lecturas[t]
        if not np.isnan(y):
            b = b * verosimilitud(float(y), sigma)
            total = b.sum()
            if hasta is None or t <= hasta:
                logver += math.log(total)
            b /= total
        if t in guardar:
            guardados[t] = b.copy()
    return logver, b, guardados, previstos


@dataclass
class Ajuste:
    """Parámetros estimados de un residuo."""

    tipo: str
    sigma: float
    dias: np.ndarray
    cv: float
    pesos: dict[str, np.ndarray]           # peso de cada ritmo de RITMOS, por contenedor
    estados: dict[str, list[np.ndarray]]   # estado final con cada ritmo, por contenedor
    guardados: dict[str, list[dict]] = field(default_factory=dict)
    previstos: dict[str, list[dict]] = field(default_factory=dict)
    log_ritmo_medio: float = 0.0
    log_ritmo_desv: float = 0.0

    def ritmo(self, i: str) -> float:
        return float(self.pesos[i] @ RITMOS)

    def mezcla(self, i: str, estados: list[np.ndarray]) -> np.ndarray:
        return sum(w * b for w, b in zip(self.pesos[i], estados) if w > PESO_MINIMO)


def ajustar(series: dict[str, Serie], tipo: str, sigma: float, dias: np.ndarray,
            hasta: pd.Timestamp | None = None, guardar_fechas=()) -> Ajuste:
    """Estima el coeficiente de variación y el ritmo de cada contenedor de un residuo."""
    mias = {i: s for i, s in series.items() if s.tipo == tipo}

    def corte(s: Serie) -> int | None:
        return None if hasta is None else int(np.searchsorted(s.fechas, hasta, side="right")) - 1

    def guardar(s: Serie) -> set[int]:
        return {int(k) for k in np.searchsorted(s.fechas, list(guardar_fechas)) if k < len(s.fechas)}

    mejor = None
    for cv in CVS:
        resultados = {
            i: [filtrar(s, r, cv, dias, sigma, corte(s), guardar(s)) for r in RITMOS]
            for i, s in mias.items()
        }
        total = sum(max(x[0] for x in res) for res in resultados.values())
        if mejor is None or total > mejor[0]:
            mejor = (total, cv, resultados)
    _, cv, resultados = mejor

    # Bayes empírico: los ritmos de máxima verosimilitud de todos dan la distribución común.
    logver = {i: np.array([x[0] for x in res]) for i, res in resultados.items()}
    maximos = np.log([RITMOS[int(np.argmax(v))] for v in logver.values()])
    media, desv = float(maximos.mean()), max(float(maximos.std()), 0.1)
    previa = np.exp(-0.5 * ((np.log(RITMOS) - media) / desv) ** 2)
    pesos = {}
    for i, v in logver.items():
        w = np.exp(v - v.max()) * previa
        pesos[i] = w / w.sum()
    return Ajuste(
        tipo=tipo, sigma=sigma, dias=dias, cv=cv, pesos=pesos,
        estados={i: [x[1] for x in res] for i, res in resultados.items()},
        guardados={i: [x[2] for x in res] for i, res in resultados.items()},
        previstos={i: [x[3] for x in res] for i, res in resultados.items()},
        log_ritmo_medio=media, log_ritmo_desv=desv,
    )


# --- previsión ----------------------------------------------------------------------------

def proyectar(b: np.ndarray, ritmo: float, cv: float, dias: np.ndarray,
              desde: pd.Timestamp, horas: float) -> np.ndarray:
    """Distribución del nivel `horas` después de `desde` (fracciones de día proporcionales)."""
    t, restante = desde, horas / 24.0
    while restante > 1e-9:
        parte = min(1.0, restante)
        b = avanzar(b, ritmo * dias[t.day_of_week] * parte, cv)
        t += pd.Timedelta(days=1)
        restante -= parte
    return b


@dataclass(frozen=True)
class Estimacion:
    id: str
    lectura: float           # NaN si no llegó
    nivel: float             # % estimado a la hora de la lectura (hasta 100)
    ritmo: float             # puntos por día (media semanal)
    p_ya: float              # ya desbordado a la hora de la lectura
    p_no: float              # desbordado antes de la siguiente ruta si hoy NO se recoge
    p_si: float              # desborde nuevo aunque se recoja hoy (antes de llegar o al rellenarse)
    kg_esperado: float       # a la hora prevista de llegada del camión
    kg_desv: float           # su desviación típica (para la carga de cada viaje)
    dias_hasta_lleno: float
    p_antes: float = 0.0     # parte de p_si: se desborda antes de que llegue el camión
    p_relleno: float = 0.0   # parte de p_si: se vuelve a llenar entre la recogida y la siguiente ruta

    @property
    def p_evitable(self) -> float:
        """Desbordes nuevos que evita recogerlo hoy (el ya ocurrido no se deshace)."""
        return max(0.0, self.p_no - self.p_ya - self.p_si)


def a_niveles(b: np.ndarray) -> np.ndarray:
    """Distribución en la rejilla G → probabilidades de los niveles 0..100 (100 = lleno)."""
    return np.append(b[:LLENO], b[LLENO:].sum())


def distribucion_llegada(aj: Ajuste, i: str, origen: pd.Timestamp, horas: float) -> np.ndarray:
    """Nivel `horas` después de la lectura del día `origen`, en los niveles 0..100."""
    activos = [(w, r, b) for w, r, b in zip(aj.pesos[i], RITMOS, aj.estados[i]) if w > PESO_MINIMO]
    total = sum(w for w, _, _ in activos)
    return a_niveles(sum(w * proyectar(b, r, aj.cv, aj.dias, origen, max(horas, 0.0)) for w, r, b in activos) / total)


def estimar_contenedor(aj: Ajuste, i: str, lectura: float, origen: pd.Timestamp,
                       horas_horizonte: float, horas_recogida: float, capacidad: float) -> Estimacion:
    activos = [(w, r, b) for w, r, b in zip(aj.pesos[i], RITMOS, aj.estados[i]) if w > PESO_MINIMO]
    total = sum(w for w, _, _ in activos)
    ahora = sum(w * b for w, _, b in activos) / total
    llegada = sum(w * proyectar(b, r, aj.cv, aj.dias, origen, horas_recogida) for w, r, b in activos) / total
    final = sum(w * proyectar(b, r, aj.cv, aj.dias, origen, horas_horizonte) for w, r, b in activos) / total
    vacio = np.zeros(TOPE + 1)
    vacio[0] = 1.0
    # Tras vaciarlo, puede volver a llenarse antes de la siguiente ruta: desde la llegada del
    # camión (el mismo criterio que el escenario 2).
    desde = origen + pd.Timedelta(hours=horas_recogida)
    relleno = sum(w * proyectar(vacio, r, aj.cv, aj.dias, desde, max(0.0, horas_horizonte - horas_recogida))[LLENO:].sum()
                  for w, r, _ in activos) / total
    p_ya = float(ahora[LLENO:].sum())
    p_antes = max(0.0, float(llegada[LLENO:].sum()) - p_ya)
    ritmo = aj.ritmo(i) * float(aj.dias.mean())
    nivel = nivel_medio(ahora)
    kg = np.minimum(G, LLENO) / 100.0 * capacidad
    kg_medio = float(llegada @ kg)
    return Estimacion(
        id=i, lectura=lectura, nivel=nivel, ritmo=ritmo, p_ya=p_ya,
        p_no=float(final[LLENO:].sum()), p_si=min(1.0, p_antes + float(relleno)),
        kg_esperado=kg_medio,
        kg_desv=math.sqrt(max(0.0, float(llegada @ kg**2) - kg_medio**2)),
        dias_hasta_lleno=max(0.0, (LLENO - nivel) / ritmo) if ritmo > 0 else float("inf"),
        p_antes=p_antes, p_relleno=float(relleno),
    )


def horas_hasta(origen: pd.Timestamp, hora_lectura: int, siguiente, hora_salida: int) -> float:
    inicio = origen + pd.Timedelta(minutes=hora_lectura)
    fin = pd.Timestamp(siguiente) + pd.Timedelta(minutes=hora_salida)
    return (fin - inicio).total_seconds() / 3600.0


@dataclass
class ResultadoSensores:
    fecha: pd.Timestamp
    sigma: float
    ajustes: dict[str, Ajuste]
    estimaciones: pd.DataFrame


def estimar(datos: Datos, cfg: Config) -> ResultadoSensores:
    """Estado de los 90 contenedores en la fecha de planificación."""
    origen = pd.Timestamp(cfg.fecha_plan)
    series = construir_series(datos)
    sigma = estimar_sigma(series)
    dias = estimar_dias_semana(series)
    filas, ajustes = [], {}
    for tipo, residuo in cfg.residuos.items():
        aj = ajustar(series, tipo, sigma, dias[tipo])
        ajustes[tipo] = aj
        horizonte = horas_hasta(origen, cfg.planificacion.hora_lectura,
                                cfg.planificacion.siguiente_ruta(tipo, origen), cfg.jornada.inicio)
        for i in aj.pesos:
            s = series[i]
            if s.fechas[-1] != origen:
                raise ValueError(f"{i}: la última lectura no es del {origen.date()}")
            e = estimar_contenedor(aj, i, float(s.lecturas[-1]), origen, horizonte,
                                   cfg.planificacion.horas_hasta_recogida,
                                   residuo.capacidad_contenedor_kg)
            filas.append({**e.__dict__, "tipo": tipo, "p_evitable": e.p_evitable,
                          "horizonte_h": horizonte})
    tabla = pd.DataFrame(filas).set_index("id")
    return ResultadoSensores(origen, sigma, ajustes, tabla)


# --- validación ---------------------------------------------------------------------------

def validar(datos: Datos, cfg: Config) -> dict:
    """Ajusta con las lecturas hasta la fecha de corte y predice las de después.

    Desde cada día de ruta del residuo posterior al corte se predice la lectura del siguiente día
    de ruta (textil: 2 días, o 3 del viernes al lunes; aceite: 7), si entre medias no hay
    recogida, y se compara con lo leído. También se comparan los kg previstos al recoger con los
    pesados. Nada posterior al corte interviene en el ajuste, tampoco el error del sensor.
    """
    corte = pd.Timestamp(cfg.escenario1.fecha_corte_validacion)
    series = construir_series(datos)
    sigma = estimar_sigma(series, hasta=corte)
    dias = estimar_dias_semana(series, hasta=corte)
    fin = max(s.fechas[-1] for s in series.values())
    pesos_hist = datos.historico.set_index(["id", "fecha"])
    salida = {}
    for tipo, residuo in cfg.residuos.items():
        plan = cfg.planificacion
        origenes = [d for d in pd.date_range(corte + pd.Timedelta(days=1), fin)
                    if plan.es_dia_de_ruta(tipo, d) and plan.siguiente_ruta(tipo, d) <= fin]
        aj = ajustar(series, tipo, sigma, dias[tipo], hasta=corte, guardar_fechas=origenes)
        filas = []
        for i, s in series.items():
            if s.tipo != tipo:
                continue
            pos = {d: k for k, d in enumerate(s.fechas)}
            for o in origenes:
                destino = plan.siguiente_ruta(tipo, o)
                if o not in pos or destino not in pos:
                    continue
                t0, t1 = pos[o], pos[destino]
                h = (destino - o).days
                y0, y1 = s.lecturas[t0], s.lecturas[t1]
                if np.isnan(y1) or s.recogida[t0 + 1: t1 + 1].any():
                    continue
                b = aj.mezcla(i, [g[t0] for g in aj.guardados[i]])
                b = b / b.sum()
                prevista = sum(
                    w * proyectar(g[t0], r, aj.cv, aj.dias, o, 24.0 * h)
                    for w, r, g in zip(aj.pesos[i], RITMOS, aj.guardados[i]) if w > PESO_MINIMO
                ) / sum(w for w in aj.pesos[i] if w > PESO_MINIMO)
                # Referencia ingenua: última lectura + subida media diaria antes del corte.
                previas = s.lecturas[: int(np.searchsorted(s.fechas, corte, side="right"))]
                subida = np.nanmean(np.diff(previas)[np.diff(previas) > -10]) if len(previas) > 2 else 0.0
                filas.append({
                    "id": i, "origen": o, "dias": h, "lectura_origen": y0, "lectura_final": y1,
                    "prevista": nivel_medio(prevista), "p_llena": prob_lectura_llena(prevista, sigma),
                    "ingenua": min(100.0, (y0 if not np.isnan(y0) else nivel_medio(b)) + h * subida),
                })
        t = pd.DataFrame(filas)
        nivel = t[t["lectura_final"] < 95]
        sin_llenar = t[t["lectura_origen"] < 99.5]
        llena = sin_llenar["lectura_final"] >= 99.95
        tramos = pd.cut(sin_llenar["p_llena"], [-0.01, 0.1, 0.3, 0.5, 0.7, 0.9, 1.0])
        calibracion = sin_llenar.assign(llena=llena).groupby(tramos, observed=True).agg(
            casos=("llena", "size"), prevista=("p_llena", "mean"), observada=("llena", "mean"))
        # kg: nivel previsto antes de cada recogida posterior al corte frente a lo pesado
        errores_kg = []
        for i, s in series.items():
            if s.tipo != tipo:
                continue
            for k in aj.previstos[i][0]:
                fecha = s.fechas[k]
                if fecha <= corte:
                    continue
                fila = pesos_hist.loc[(i, fecha)]
                if pd.isna(fila["kg_recogidos"]) or fila["estado_observado"] == "desbordado":
                    continue
                medio = sum(w * p[k] for w, p in zip(aj.pesos[i], aj.previstos[i]) if w > PESO_MINIMO)
                medio /= sum(w for w in aj.pesos[i] if w > PESO_MINIMO)
                errores_kg.append(medio / 100.0 * residuo.capacidad_contenedor_kg - fila["kg_recogidos"])
        errores_kg = np.array(errores_kg)
        # Decisión con el 7 %: de las que se llenaron, cuántas se habrían recogido.
        umbral = cfg.residuos[tipo].min_vaciado / 60 * cfg.jornada.conductor_eur_h / residuo.coste_desborde_eur
        avisa = sin_llenar["p_llena"] > umbral
        avisa_ingenuo = sin_llenar["ingenua"] >= 100
        salida[tipo] = {
            "horizonte_dias": sorted(int(d) for d in t["dias"].unique()),
            "dias_de_ruta": len(origenes),
            "sigma": sigma,
            "umbral": umbral,
            "llenas_anticipadas": int((avisa & llena).sum()),
            "falsas_alarmas": int((avisa & ~llena).sum()),
            "llenas_anticipadas_ingenuo": int((avisa_ingenuo & llena).sum()),
            "falsas_alarmas_ingenuo": int((avisa_ingenuo & ~llena).sum()),
            "predicciones": len(t),
            "error_medio_puntos": float((nivel["prevista"] - nivel["lectura_final"]).abs().mean()),
            "error_medio_puntos_ingenuo": float((nivel["ingenua"] - nivel["lectura_final"]).abs().mean()),
            "casos_calibracion": int(len(sin_llenar)),
            "llenas_observadas": int(llena.sum()),
            "llenas_previstas": float(sin_llenar["p_llena"].sum()),
            "brier": float(((sin_llenar["p_llena"] - llena) ** 2).mean()),
            "brier_ingenuo": float((((sin_llenar["ingenua"] >= 100).astype(float) - llena) ** 2).mean()),
            "calibracion": [
                {"tramo": str(k), **{c: float(v) for c, v in fila.items()}}
                for k, fila in calibracion.iterrows()
            ],
            "recogidas_comparadas": int(len(errores_kg)),
            "error_medio_kg": float(np.abs(errores_kg).mean()) if len(errores_kg) else float("nan"),
            "sesgo_kg": float(errores_kg.mean()) if len(errores_kg) else float("nan"),
        }
    return salida
