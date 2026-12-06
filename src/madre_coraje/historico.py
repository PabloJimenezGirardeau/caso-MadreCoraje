"""Escenario 2: estimación del llenado sin sensores, solo con el histórico de recogidas.

Las funciones de este módulo reciben únicamente el histórico y el inventario: nunca las lecturas
de los sensores. Las lecturas solo se usan después, en `escenario2`, para medir la calidad.

Modelo. Lo depositado en un contenedor desde que se vacía hasta un instante es una gamma:

    K ~ Gamma(media = r_i · E,  CV² = a + b / n)

- r_i: ritmo del contenedor (% de la capacidad en un día medio del año).
- E: exposición, la suma de los factores de los días transcurridos (estacionalidad y tendencia).
- n: días transcurridos. `a` es la variabilidad que persiste en todo el intervalo (semanas flojas
  o fuertes) y `b / n` la que se compensa día a día.

Cada recogida aporta según lo que se sabe de ella: el peso (densidad), «desbordado» (K ≥ 100,
dato censurado) o, si falta el peso, el tramo de su estado. Los ritmos de los contenedores siguen
una lognormal por tipo de ubicación (bayes empírico), así que un contenedor con poco histórico se
acerca a los parecidos.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from . import carga
from .config import Config

LLENO = 100.0
RITMOS = np.exp(np.linspace(np.log(0.3), np.log(25.0), 64))   # % de la capacidad por día
ATIPICO = 0.005                       # probabilidad de un peso anómalo (uniforme entre 0 y 120 %)
BANDAS = ("casi vacío", "medio", "lleno")
DESBORDADO = "desbordado"
REJILLA_Q = np.arange(0.0, LLENO + 1e-9, 0.5)
EPOCA = pd.Timestamp("2024-01-01")
T0 = pd.Timestamp("2026-01-01")       # la tendencia se mide desde aquí
ESTACIONALIDADES = ("ninguna", "armonica", "mensual")


def dia(fecha) -> int:
    return int((pd.Timestamp(fecha) - EPOCA).days)


# --- funciones especiales (sin scipy) -------------------------------------------------------

def gammaln(z) -> np.ndarray:
    """log Γ(z) para z > 0 (Stirling desplazado; error < 1e-10)."""
    z = np.asarray(z, dtype=float)
    x = z + 6.0
    s = ((x - 0.5) * np.log(x) - x + 0.5 * math.log(2 * math.pi)
         + 1 / (12 * x) - 1 / (360 * x**3) + 1 / (1260 * x**5) - 1 / (1680 * x**7))
    return s - np.log(z * (z + 1) * (z + 2) * (z + 3) * (z + 4) * (z + 5))


def gamma_reg(a, x) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """P(a, x), Q(a, x) = 1 − P y log Q de la gamma incompleta regularizada (vectorizadas).

    Serie si x < a + 1 y fracción continua (Lentz) si no. Los elementos que convergen se
    apartan cada pocas iteraciones para no seguir calculándolos."""
    a, x = np.asarray(a, dtype=float), np.asarray(x, dtype=float)
    lg = gammaln(a)                      # antes de expandir: suele ir una forma por fila
    forma = np.broadcast_shapes(a.shape, x.shape)
    a, x, lg = (v.ravel() for v in np.broadcast_arrays(a, x, lg))
    P, Q, logQ = np.zeros(x.size), np.ones(x.size), np.zeros(x.size)
    pos = x > 0
    pre = np.zeros(x.size)
    pre[pos] = -x[pos] + a[pos] * np.log(x[pos]) - lg[pos]

    idx = np.flatnonzero(pos & (x < a + 1))
    if idx.size:
        aa, xx = a[idx], x[idx]
        ap, term = aa.copy(), 1.0 / aa
        suma = term.copy()
        for it in range(2000):
            ap += 1
            term *= xx / ap
            suma += term
            if it % 8 == 7 or it == 1999:
                hecho = (term < suma * 1e-14) | (it == 1999)
                if hecho.any():
                    j = idx[hecho]
                    p = np.minimum(np.exp(pre[j]) * suma[hecho], 1.0)
                    P[j], Q[j], logQ[j] = p, 1 - p, np.log(np.maximum(1 - p, 1e-300))
                    seguir = ~hecho
                    idx, aa, xx, ap, term, suma = idx[seguir], aa[seguir], xx[seguir], ap[seguir], term[seguir], suma[seguir]
                    if not idx.size:
                        break

    idx = np.flatnonzero(pos & (x >= a + 1))
    if idx.size:
        aa, xx = a[idx], x[idx]
        tiny = 1e-300
        b = xx + 1 - aa
        c = np.full(b.shape, 1 / tiny)
        d = 1 / b
        h = d.copy()
        for i in range(1, 2000):
            an = -i * (i - aa)
            b = b + 2
            d = an * d + b
            d = np.where(np.abs(d) < tiny, tiny, d)
            c = b + an / c
            c = np.where(np.abs(c) < tiny, tiny, c)
            d = 1 / d
            delta = d * c
            h = h * delta
            if i % 8 == 0 or i == 1999:
                hecho = (np.abs(delta - 1) < 1e-14) | (i == 1999)
                if hecho.any():
                    j = idx[hecho]
                    lq = pre[j] + np.log(h[hecho])
                    Q[j], logQ[j] = np.exp(lq), lq
                    P[j] = 1 - Q[j]
                    seguir = ~hecho
                    idx, aa, b, c, d, h = idx[seguir], aa[seguir], b[seguir], c[seguir], d[seguir], h[seguir]
                    if not idx.size:
                        break
    return (np.clip(P, 0, 1).reshape(forma), np.clip(Q, 0, 1).reshape(forma), logQ.reshape(forma))


def logsumexp(x: np.ndarray, axis: int) -> np.ndarray:
    m = np.max(x, axis=axis, keepdims=True)
    return np.squeeze(m, axis=axis) + np.log(np.sum(np.exp(x - m), axis=axis))


def sigmoide(z):
    return 0.5 * (1 + np.tanh(0.5 * np.asarray(z, dtype=float)))


def minimizar(f, x0, max_iter: int = 300, tol: float = 1e-8) -> tuple[np.ndarray, float]:
    """BFGS con gradiente por diferencias y búsqueda lineal con retroceso."""
    x = np.asarray(x0, dtype=float).copy()
    n = len(x)
    fx = f(x)

    def gradiente(x, fx):
        g = np.empty(n)
        for i in range(n):
            h = 1e-6 * max(1.0, abs(x[i]))
            xi = x.copy()
            xi[i] += h
            g[i] = (f(xi) - fx) / h
        return g

    g = gradiente(x, fx)
    H = np.eye(n)
    quietas = 0
    for _ in range(max_iter):
        p = -H @ g
        if g @ p >= 0:
            H, p = np.eye(n), -g
        norma = np.linalg.norm(p)
        if norma > 2.0:
            p *= 2.0 / norma
        t = 1.0
        while True:
            xn = x + t * p
            fn = f(xn)
            if fn <= fx + 1e-4 * t * (g @ p) or t < 1e-8:
                break
            t *= 0.5
        if fn > fx:
            break
        gn = gradiente(xn, fn)
        s, yv = xn - x, gn - g
        sy = s @ yv
        if sy > 1e-12:
            rho = 1.0 / sy
            identidad = np.eye(n)
            H = (identidad - rho * np.outer(s, yv)) @ H @ (identidad - rho * np.outer(yv, s)) + rho * np.outer(s, s)
        mejora = fx - fn
        x, fx, g = xn, fn, gn
        quietas = quietas + 1 if mejora < tol * (1 + abs(fx)) else 0
        if quietas >= 2 or np.max(np.abs(g)) < 1e-3:
            break
    return x, fx


# --- datos ------------------------------------------------------------------------------------

@dataclass
class Observaciones:
    """Recogidas de un residuo como intervalos desde el vaciado anterior, ordenadas por contenedor."""

    id: np.ndarray
    inicio: np.ndarray        # día del vaciado anterior
    fin: np.ndarray           # día de la recogida
    y: np.ndarray             # kg en % de la capacidad (NaN si falta)
    estado: np.ndarray

    def __len__(self) -> int:
        return len(self.id)

    def filtrar(self, mascara: np.ndarray) -> Observaciones:
        return Observaciones(*(v[mascara] for v in (self.id, self.inicio, self.fin, self.y, self.estado)))


def observaciones(historico: pd.DataFrame, contenedores: pd.DataFrame, tipo: str) -> Observaciones:
    h = historico[historico["tipo"] == tipo].sort_values(["id", "fecha"])
    fin = ((h["fecha"] - EPOCA).dt.days).to_numpy()
    cap = h["id"].map(contenedores["capacidad_kg"]).to_numpy(dtype=float)
    y = 100.0 * h["kg_recogidos"].to_numpy(dtype=float) / cap
    return Observaciones(
        id=h["id"].to_numpy(dtype=object), inicio=fin - h["dias_desde_ultima"].to_numpy(), fin=fin,
        y=np.where(np.isnan(y), np.nan, np.maximum(y, 0.05)), estado=h["estado_observado"].to_numpy(dtype=object),
    )


# --- tramos del estado observado (mejora 4) ---------------------------------------------------

@dataclass(frozen=True)
class Bandas:
    """Fronteras borrosas entre «casi vacío», «medio» y «lleno» (logística ordinal)."""

    t1: float
    t2: float
    escala: float

    def prob(self, estado: str, y: np.ndarray) -> np.ndarray:
        a, b = sigmoide((self.t1 - y) / self.escala), sigmoide((self.t2 - y) / self.escala)
        return {"casi vacío": a, "medio": b - a, "lleno": 1 - b}[estado]


def ajustar_bandas(obs: Observaciones) -> Bandas:
    m = ~np.isnan(obs.y) & np.isin(obs.estado, BANDAS)
    y, e = obs.y[m], obs.estado[m]

    def menos_logver(th):
        b = Bandas(th[0], th[1], math.exp(th[2]))
        return -sum(np.log(np.maximum(b.prob(s, y[e == s]), 1e-300)).sum() for s in BANDAS)

    th, _ = minimizar(menos_logver, [25.0, 75.0, 0.0])
    return Bandas(float(th[0]), float(th[1]), float(math.exp(th[2])))


# --- modelo ---------------------------------------------------------------------------------

@dataclass
class Especificacion:
    estacionalidad: str = "armonica"
    tendencia: bool = False

    @property
    def nombre(self) -> str:
        return self.estacionalidad + (" + tendencia" if self.tendencia else "")

    def n_estacional(self) -> int:
        return {"ninguna": 0, "armonica": 2, "mensual": 11}[self.estacionalidad]


@dataclass
class Calendario:
    """Factor de cada día (estacionalidad y tendencia) y su suma acumulada."""

    d0: int
    factor: np.ndarray
    acumulado: np.ndarray

    @classmethod
    def crear(cls, esp: Especificacion, est: np.ndarray, beta: float, d0: int, d1: int) -> Calendario:
        fechas = EPOCA + pd.to_timedelta(np.arange(d0, d1), unit="D")
        f = _estacional(esp, est, fechas)
        if esp.tendencia:
            f = f * np.exp(beta * (fechas - T0).days.to_numpy() / 365.25)
        return cls(d0, f, np.concatenate([[0.0], np.cumsum(f)]))

    def exposicion(self, desde, hasta) -> np.ndarray:
        return self._E(np.asarray(hasta, dtype=float)) - self._E(np.asarray(desde, dtype=float))

    def _E(self, pos: np.ndarray) -> np.ndarray:
        i = np.floor(pos).astype(int) - self.d0
        return self.acumulado[i] + (pos - np.floor(pos)) * self.factor[i]


def _estacional(esp: Especificacion, est: np.ndarray, fechas: pd.DatetimeIndex) -> np.ndarray:
    if esp.estacionalidad == "ninguna":
        return np.ones(len(fechas))
    if esp.estacionalidad == "armonica":
        def onda(doy):
            ang = 2 * np.pi * doy / 365.25
            return np.exp(est[0] * np.cos(ang) + est[1] * np.sin(ang))
        return onda(fechas.day_of_year.to_numpy()) / onda(np.arange(1, 366)).mean()
    m = np.concatenate([[0.0], est])
    dias_mes = np.array([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
    return np.exp(m[fechas.month.to_numpy() - 1]) / (dias_mes @ np.exp(m) / 365.0)


@dataclass
class Modelo:
    """Modelo ajustado de un residuo."""

    tipo: str
    esp: Especificacion
    grupos: list[str]
    grupo_de: dict[str, int]
    ids: list[str]
    theta: np.ndarray
    bandas: Bandas
    d0: int
    d1: int
    pesos: dict[str, np.ndarray] = field(default_factory=dict)   # posterior del ritmo por contenedor
    logver: float = float("nan")
    n_obs: dict[str, int] = field(default_factory=dict)

    # parámetros
    @property
    def mu(self) -> np.ndarray:
        return self.theta[: len(self.grupos)]

    @property
    def tau(self) -> float:
        return float(math.exp(self.theta[len(self.grupos)]))

    @property
    def a(self) -> float:
        return float(math.exp(self.theta[len(self.grupos) + 1]))

    @property
    def b(self) -> float:
        return float(math.exp(self.theta[len(self.grupos) + 2]))

    @property
    def estacional(self) -> np.ndarray:
        k = len(self.grupos) + 3
        return self.theta[k: k + self.esp.n_estacional()]

    @property
    def beta(self) -> float:
        return float(self.theta[-1]) if self.esp.tendencia else 0.0

    def cv(self, n_dias: float) -> float:
        return math.sqrt(self.a + self.b / n_dias)

    @property
    def calendario(self) -> Calendario:
        return Calendario.crear(self.esp, self.estacional, self.beta, self.d0, self.d1)

    def log_previa(self, ids) -> np.ndarray:
        mu = self.mu[[self.grupo_de[i] for i in ids]]
        lp = -0.5 * ((np.log(RITMOS)[None, :] - mu[:, None]) / self.tau) ** 2
        return lp - logsumexp(lp, axis=1)[:, None]

    # verosimilitud
    def matriz(self, obs: Observaciones, cal: Calendario | None = None) -> np.ndarray:
        """Log-verosimilitud de cada recogida (filas) con cada ritmo de RITMOS (columnas)."""
        cal = cal or self.calendario
        n = (obs.fin - obs.inicio).astype(float)
        k = 1.0 / (self.a + self.b / n)
        unidad = cal.exposicion(obs.inicio, obs.fin) / k        # escala = ritmo · unidad
        inv_r, log_r = 1.0 / RITMOS, np.log(RITMOS)
        out = np.empty((len(obs), len(RITMOS)))
        desb = obs.estado == DESBORDADO
        peso = ~desb & ~np.isnan(obs.y)
        banda = ~desb & np.isnan(obs.y)
        if peso.any():
            kk, u, y = k[peso], unidad[peso], obs.y[peso]
            lpdf = (((kk - 1) * np.log(y) - gammaln(kk) - kk * np.log(u))[:, None]
                    - np.outer(y / u, inv_r) - np.outer(kk, log_r))
            out[peso] = np.logaddexp(math.log1p(-ATIPICO) + lpdf, math.log(ATIPICO / 120.0))
        if desb.any():
            kk = k[desb][:, None]
            out[desb] = gamma_reg(kk, np.outer(LLENO / unidad[desb], inv_r))[2]
        if banda.any():
            # Las fronteras estimadas son nítidas (transición de ~0,5 puntos): P(t_inf < K < t_sup).
            lim = {"casi vacío": (0.0, self.bandas.t1), "medio": (self.bandas.t1, self.bandas.t2),
                   "lleno": (self.bandas.t2, LLENO)}
            inf, sup = np.array([[*lim[e]] for e in obs.estado[banda]]).T
            kk = k[banda][:, None]
            u = unidad[banda]
            p_sup = gamma_reg(kk, np.outer(sup / u, inv_r))[0]
            p_inf = gamma_reg(kk, np.outer(inf / u, inv_r))[0]
            out[banda] = np.log(np.maximum(p_sup - p_inf, 1e-300))
        return out

    def predictiva(self, obs: Observaciones) -> np.ndarray:
        """Log-densidad predictiva de cada recogida con la posterior del ritmo."""
        M = self.matriz(obs)
        W = np.log(np.maximum(np.stack([self.pesos[i] for i in obs.id]), 1e-300))
        return logsumexp(M + W, axis=1)

    # previsión
    def _escalas(self, i: str, desde: float, hasta: float, cal: Calendario) -> tuple[float, np.ndarray]:
        n = hasta - desde
        k = 1.0 / (self.a + self.b / n)
        return k, RITMOS * float(cal.exposicion(desde, hasta)) / k

    def prob_lleno(self, i: str, desde: float, hasta: float, cal: Calendario | None = None) -> float:
        if hasta - desde <= 1e-9:
            return 0.0
        k, s = self._escalas(i, desde, hasta, cal or self.calendario)
        return float(self.pesos[i] @ gamma_reg(k, LLENO / s)[1])

    def cdf(self, i: str, desde: float, hasta: float, cal: Calendario | None = None) -> np.ndarray:
        """P(nivel ≤ y) en REJILLA_Q (el nivel se corta en 100)."""
        if hasta - desde <= 1e-9:
            return np.ones(len(REJILLA_Q))
        k, s = self._escalas(i, desde, hasta, cal or self.calendario)
        P = gamma_reg(k, REJILLA_Q[None, :] / s[:, None])[0]
        c = self.pesos[i] @ P
        c[-1] = 1.0
        return c

    def ritmo(self, i: str) -> float:
        return float(self.pesos[i] @ RITMOS)

    def desv_log_ritmo(self, i: str) -> float:
        lr = np.log(RITMOS)
        m = self.pesos[i] @ lr
        return float(math.sqrt(max(self.pesos[i] @ (lr - m) ** 2, 0.0)))


def media_cdf(c: np.ndarray) -> float:
    """Nivel medio a partir de la función de distribución en REJILLA_Q."""
    return float(np.trapezoid(1.0 - c, REJILLA_Q))


def cuantil_cdf(c: np.ndarray, q: float) -> float:
    """Cuantil q interpolando entre los puntos de REJILLA_Q (la CDF puede tener tramos planos).

    El último punto es la masa en 100 (desbordado): ahí no se interpola, el cuantil es 100."""
    k = int(np.searchsorted(c, q - 1e-12))
    if k == 0:
        return float(REJILLA_Q[0])
    if k >= len(c) - 1:
        return float(REJILLA_Q[-1])
    f = (q - c[k - 1]) / (c[k] - c[k - 1])            # c[k-1] < q <= c[k]
    return float(REJILLA_Q[k - 1] + min(max(f, 0.0), 1.0) * (REJILLA_Q[k] - REJILLA_Q[k - 1]))


# --- ajuste ---------------------------------------------------------------------------------

def grupos_ubicacion(contenedores: pd.DataFrame, tipo: str, minimo: int) -> dict[str, str]:
    c = contenedores[contenedores["tipo"] == tipo]
    tam = c["ubicacion"].value_counts()
    return {i: (u if tam[u] >= minimo else "otros") for i, u in c["ubicacion"].items()}


def con_parametros(m: Modelo, obs: Observaciones, factor_a: float = 1.0, factor_b: float = 1.0) -> Modelo:
    """Copia del modelo con a y b multiplicados (sensibilidad) y la posterior de cada contenedor
    recalculada con ellos. El resto de parámetros, como se estimaron."""
    G = len(m.grupos)
    theta = m.theta.copy()
    theta[G + 1] += math.log(factor_a)
    theta[G + 2] += math.log(factor_b)
    nuevo = replace(m, theta=theta, pesos={}, n_obs=dict(m.n_obs))
    con_obs, inicios = np.unique(obs.id, return_index=True)
    orden = np.argsort(inicios)
    con_obs, inicios = con_obs[orden], inicios[orden]
    post = np.add.reduceat(nuevo.matriz(obs), inicios, axis=0) + nuevo.log_previa(con_obs)
    post = np.exp(post - post.max(axis=1, keepdims=True))
    nuevo.pesos = {i: w / w.sum() for i, w in zip(con_obs, post)}
    previa = np.exp(nuevo.log_previa(m.ids))
    for j, i in enumerate(m.ids):
        nuevo.pesos.setdefault(i, previa[j])
    return nuevo


def ajustar(obs: Observaciones, contenedores: pd.DataFrame, tipo: str, esp: Especificacion,
            cfg: Config, d1: int, inicial: Modelo | None = None) -> Modelo:
    """Máxima verosimilitud marginal (integrando el ritmo de cada contenedor)."""
    grupo = grupos_ubicacion(contenedores, tipo, cfg.escenario2.min_contenedores_grupo)
    grupos = sorted(set(grupo.values()))
    ids = list(grupo)
    con_obs, inicios = np.unique(obs.id, return_index=True)
    orden = np.argsort(inicios)
    con_obs, inicios = con_obs[orden], inicios[orden]

    if inicial is not None and inicial.esp.nombre == esp.nombre:
        theta0 = inicial.theta.copy()
    else:
        tasas = pd.Series(obs.y / np.maximum(obs.fin - obs.inicio, 1), index=obs.id).dropna()
        lt = np.log(tasas.groupby(level=0).mean())
        mu0 = [float(lt[[i for i in lt.index if grupo[i] == g]].mean()) for g in grupos]
        theta0 = np.concatenate([mu0, [math.log(0.5), math.log(0.05), 0.0], np.zeros(esp.n_estacional()),
                                 [0.0] if esp.tendencia else []])
        if inicial is not None:
            theta0[: len(grupos) + 3] = inicial.theta[: len(grupos) + 3]

    modelo = Modelo(tipo=tipo, esp=esp, grupos=grupos, grupo_de={i: grupos.index(g) for i, g in grupo.items()},
                    ids=ids, theta=theta0, bandas=ajustar_bandas(obs), d0=int(obs.inicio.min()) - 1, d1=d1)

    G = len(grupos)
    cache: dict = {}

    def menos_logver(th):
        th = np.clip(th, -12, 12)
        modelo.theta = th
        # Las medias por grupo y tau solo entran en la previa: la matriz se reutiliza.
        clave = th[G + 1:].tobytes()
        if clave not in cache:
            cache.clear()
            cache[clave] = np.add.reduceat(modelo.matriz(obs), inicios, axis=0)
        return -float(logsumexp(cache[clave] + modelo.log_previa(con_obs), axis=1).sum())

    th, valor = minimizar(menos_logver, theta0)
    modelo.theta = np.clip(th, -12, 12)
    L = np.add.reduceat(modelo.matriz(obs), inicios, axis=0)
    post = L + modelo.log_previa(con_obs)
    post = np.exp(post - post.max(axis=1, keepdims=True))
    modelo.pesos = {i: w / w.sum() for i, w in zip(con_obs, post)}
    previa = np.exp(modelo.log_previa(ids))
    for j, i in enumerate(ids):
        modelo.pesos.setdefault(i, previa[j])
    modelo.logver = -valor
    modelo.n_obs = {i: int((obs.id == i).sum()) for i in ids}
    return modelo


# --- selección y validación -----------------------------------------------------------------

def seleccionar(obs: Observaciones, contenedores, tipo: str, cfg: Config, d1: int) -> tuple[Especificacion, pd.DataFrame]:
    """Mejora 3: se elige la estacionalidad (y si hay tendencia) por la verosimilitud predictiva
    en mayo-agosto de 2026, ajustando hasta el 30/04. Ningún dato posterior al 31/08 interviene."""
    corte, fin = dia(cfg.escenario2.fecha_corte_seleccion), dia(cfg.escenario2.fecha_corte_entrenamiento)
    entreno, prueba = obs.filtrar(obs.fin <= corte), obs.filtrar((obs.fin > corte) & (obs.fin <= fin))
    filas, previo = [], None

    def probar(esp):
        nonlocal previo
        m = ajustar(entreno, contenedores, tipo, esp, cfg, d1, previo)
        previo = m
        filas.append({"tipo": tipo, "modelo": esp.nombre, "parametros": len(m.theta),
                      "logver_entreno": m.logver, "logver_prueba_media": float(m.predictiva(prueba).mean()),
                      "recogidas_prueba": len(prueba)})
        return filas[-1]["logver_prueba_media"]

    puntos = {e: probar(Especificacion(e, False)) for e in ESTACIONALIDADES}
    mejor = max(puntos, key=puntos.get)
    con_tendencia = probar(Especificacion(mejor, True))
    esp = Especificacion(mejor, con_tendencia > puntos[mejor])
    tabla = pd.DataFrame(filas)
    tabla["elegido"] = tabla["modelo"] == esp.nombre
    return esp, tabla


def validar(modelo: Modelo, obs: Observaciones, contenedores: pd.DataFrame, entreno: Observaciones,
            riesgo: float) -> tuple[dict, pd.DataFrame]:
    """Recogidas posteriores al corte: error en kg, desbordes anticipados y falsas alarmas.

    Se conoce la fecha del vaciado anterior (eso se sabe sin sensores) y nada más.
    Regla ingenua: kg medios por día del contenedor en el entrenamiento; avisa de desborde si el
    contenedor se desbordó en más del `riesgo` de sus recogidas."""
    cal = modelo.calendario
    cap = contenedores["capacidad_kg"]
    tasa_ing = pd.Series(np.minimum(np.nan_to_num(entreno.y, nan=np.nan), 100.0)
                         / (entreno.fin - entreno.inicio), index=entreno.id).dropna()
    tasa_ing = tasa_ing.groupby(level=0).mean()
    frec = pd.Series(entreno.estado == DESBORDADO, index=entreno.id).groupby(level=0).mean()
    tasa_media, frec_media = float(tasa_ing.mean()), float(frec.mean())
    logpred = modelo.predictiva(obs)
    filas = []
    for j in range(len(obs)):
        i = obs.id[j]
        c = modelo.cdf(i, obs.inicio[j], obs.fin[j], cal)
        nivel = media_cdf(c)
        p = modelo.prob_lleno(i, obs.inicio[j], obs.fin[j], cal)
        n = obs.fin[j] - obs.inicio[j]
        y = obs.y[j]
        # Nivel recuperable min(K, 100): el peso, o 100 si estaba desbordado (aunque no se pesara).
        recuperable = LLENO if obs.estado[j] == DESBORDADO else min(y, LLENO)
        q10, q25, q75, q90 = (cuantil_cdf(c, q) for q in (0.1, 0.25, 0.75, 0.9))
        filas.append({
            "id": i, "fecha": EPOCA + pd.Timedelta(days=int(obs.fin[j])), "dias": int(n),
            "estado": obs.estado[j], "kg": y * cap[i] / 100, "kg_previstos": nivel * cap[i] / 100,
            "kg_ingenuo": min(LLENO, tasa_ing.get(i, tasa_media) * n) * cap[i] / 100,
            "p_desborde": p, "frec_desborde_ingenua": float(frec.get(i, frec_media)),
            "desbordado": obs.estado[j] == DESBORDADO, "nivel_recuperable": recuperable,
            "p10": q10, "p25": q25, "p75": q75, "p90": q90,
            "log_predictiva": float(logpred[j]),
        })
    r = pd.DataFrame(filas)
    con_kg = r.dropna(subset=["kg"])
    err, err_ing = (con_kg["kg_previstos"] - con_kg["kg"]).abs(), (con_kg["kg_ingenuo"] - con_kg["kg"]).abs()
    aviso, aviso_ing = r["p_desborde"] > riesgo, r["frec_desborde_ingenua"] > riesgo
    tramos = pd.cut(r["p_desborde"], [-0.01, 0.1, 0.3, 0.5, 0.7, 0.9, 1.0])
    calib = r.groupby(tramos, observed=True).agg(casos=("desbordado", "size"), prevista=("p_desborde", "mean"),
                                                 observada=("desbordado", "mean")).reset_index()
    calib["tramo"] = calib["p_desborde"].astype(str)
    # Cobertura de los intervalos centrales del nivel recuperable, en todas las recogidas en que se
    # conoce: con peso o desbordadas. min(K, 100) tiene masa en 100: un desbordado cae dentro del
    # intervalo si su límite superior llega a 100.
    conocido = r.dropna(subset=["nivel_recuperable"])
    dentro = lambda lo, hi: ((conocido[lo] - 1e-9 <= conocido["nivel_recuperable"])
                             & (conocido["nivel_recuperable"] <= conocido[hi] + 1e-9))
    resumen = {
        "recogidas": len(r), "con_peso": len(con_kg),
        "error_medio_kg": float(err.mean()), "error_medio_kg_ingenuo": float(err_ing.mean()),
        "sesgo_kg": float((con_kg["kg_previstos"] - con_kg["kg"]).mean()),
        "desbordes_observados": int(r["desbordado"].sum()),
        "desbordes_previstos": float(r["p_desborde"].sum()),
        "anticipados": int((aviso & r["desbordado"]).sum()),
        "falsas_alarmas": int((aviso & ~r["desbordado"]).sum()),
        "anticipados_ingenuo": int((aviso_ing & r["desbordado"]).sum()),
        "falsas_alarmas_ingenuo": int((aviso_ing & ~r["desbordado"]).sum()),
        "sin_desborde": int((~r["desbordado"]).sum()),
        "brier": float(((r["p_desborde"] - r["desbordado"]) ** 2).mean()),
        "brier_ingenuo": float(((r["frec_desborde_ingenua"] - r["desbordado"]) ** 2).mean()),
        "cobertura_casos": len(conocido),
        "cobertura_80": float(dentro("p10", "p90").mean()),
        "cobertura_50": float(dentro("p25", "p75").mean()),
        "cobertura_80_desbordados": float(dentro("p10", "p90")[conocido["desbordado"]].mean()),
        "cobertura_80_resto": float(dentro("p10", "p90")[~conocido["desbordado"]].mean()),
        "log_predictiva_media": float(r["log_predictiva"].mean()),
        "calibracion": calib[["tramo", "casos", "prevista", "observada"]].to_dict("records"),
    }
    return resumen, r


# --- contenedores nuevos (comprobación 5) ---------------------------------------------------

def canibalizacion(historico: pd.DataFrame, contenedores: pd.DataFrame, distancias: pd.DataFrame,
                   radio_km: float, ventana_dias: int = 120) -> pd.DataFrame:
    """¿Bajó el ritmo de los vecinos al instalar un contenedor nuevo?

    Diferencias en diferencias: cambio del ritmo de los vecinos (a menos de `radio_km` por
    carretera) entre los `ventana_dias` anteriores y posteriores al alta, menos el cambio en el
    resto de contenedores del mismo residuo en esas mismas fechas."""
    h = historico.dropna(subset=["kg_recogidos"]).copy()
    h["tasa"] = 100 * h["kg_recogidos"] / h["id"].map(contenedores["capacidad_kg"]) / h["dias_desde_ultima"]
    inicio = h["fecha"].min()
    nuevos = contenedores[contenedores["fecha_alta"] > inicio + pd.Timedelta(days=ventana_dias)]
    filas = []
    for n, fila in nuevos.iterrows():
        alta = fila["fecha_alta"]
        mismos = contenedores[(contenedores["tipo"] == fila["tipo"]) & ~contenedores.index.isin(nuevos.index)].index
        d = np.minimum(distancias.loc[n, mismos], distancias.loc[mismos, n])
        vecinos = list(d[d <= radio_km].index)
        antes = h[(h["fecha"] >= alta - pd.Timedelta(days=ventana_dias)) & (h["fecha"] < alta)]
        despues = h[(h["fecha"] >= alta) & (h["fecha"] < alta + pd.Timedelta(days=ventana_dias))]
        cambio = np.log(despues.groupby("id")["tasa"].mean() / antes.groupby("id")["tasa"].mean()).dropna()
        cambio = cambio[cambio.index.isin(mismos)]
        v, c = cambio[cambio.index.isin(vecinos)], cambio[~cambio.index.isin(vecinos)]
        if len(v) == 0 or len(c) < 2:
            continue
        efecto = float(v.mean() - c.mean())
        ee = float(math.sqrt((v.var(ddof=1) if len(v) > 1 else c.var(ddof=1)) / len(v) + c.var(ddof=1) / len(c)))
        filas.append({
            "nuevo": n, "alta": alta.date().isoformat(), "dias_despues": int((min(despues["fecha"].max(), alta + pd.Timedelta(days=ventana_dias)) - alta).days),
            "vecinos": ", ".join(vecinos), "n_vecinos": len(v),
            "cambio_vecinos_pct": 100 * (math.exp(v.mean()) - 1), "cambio_resto_pct": 100 * (math.exp(c.mean()) - 1),
            "efecto_pct": 100 * (math.exp(efecto) - 1),
            "ic95_pct": (100 * (math.exp(efecto - 1.96 * ee) - 1), 100 * (math.exp(efecto + 1.96 * ee) - 1)),
        })
    return pd.DataFrame(filas)


# --- todo junto -----------------------------------------------------------------------------

@dataclass
class ResultadoHistorico:
    seleccion: pd.DataFrame
    especificaciones: dict[str, Especificacion]
    modelos_entreno: dict[str, Modelo]      # ajustados hasta el 31/08: validación
    modelos: dict[str, Modelo]              # ajustados con todo el histórico: plan del día
    validacion: dict[str, dict]
    validacion_recogidas: pd.DataFrame
    estimaciones: pd.DataFrame
    canibalizacion: pd.DataFrame


def posiciones(cfg: Config, tipo: str, fecha: pd.Timestamp, siguiente: pd.Timestamp) -> dict[str, float]:
    """Instantes en días. Una recogida histórica del día d se toma a la hora de llegada del camión."""
    llegada = cfg.planificacion.hora_lectura + 60 * cfg.planificacion.horas_hasta_recogida
    return {
        "lectura": dia(fecha) + (cfg.planificacion.hora_lectura - llegada) / 1440,
        "llegada": float(dia(fecha)),
        "horizonte": dia(siguiente) + (cfg.jornada.inicio - llegada) / 1440,
    }


def momentos_cdf(c: np.ndarray) -> tuple[float, float]:
    """Media y desviación típica del nivel (cortado en 100) a partir de su CDF en REJILLA_Q."""
    media = float(np.trapezoid(1.0 - c, REJILLA_Q))
    segundo = float(np.trapezoid(2.0 * REJILLA_Q * (1.0 - c), REJILLA_Q))
    return media, math.sqrt(max(0.0, segundo - media**2))


def distribucion_llegada(m: Modelo, i: str, ultimo: float, t: float, cal: Calendario) -> np.ndarray:
    """Nivel en el instante t (días), en los niveles 0..100 (100 = lleno)."""
    return carga.pmf_desde_cdf(REJILLA_Q, m.cdf(i, ultimo, t, cal))


def estimar_contenedor(m: Modelo, i: str, ultimo: int, pos: dict[str, float], capacidad: float,
                       cal: Calendario) -> dict:
    c_lectura = m.cdf(i, ultimo, pos["lectura"], cal)
    c_llegada = m.cdf(i, ultimo, pos["llegada"], cal)
    p_ya = m.prob_lleno(i, ultimo, pos["lectura"], cal)
    p_llegada = m.prob_lleno(i, ultimo, pos["llegada"], cal)
    p_no = max(p_ya, m.prob_lleno(i, ultimo, pos["horizonte"], cal))
    relleno = m.prob_lleno(i, pos["llegada"], pos["horizonte"], cal)
    dias_semana = np.arange(int(pos["llegada"]), int(pos["llegada"]) + 7) - cal.d0
    ritmo = m.ritmo(i) * float(cal.factor[dias_semana].mean())
    nivel = media_cdf(c_lectura)
    k, _ = m._escalas(i, ultimo, pos["llegada"], cal)
    kg_medio, kg_desv = (v / 100 * capacidad for v in momentos_cdf(c_llegada))
    return {
        "id": i, "lectura": np.nan, "nivel": nivel, "ritmo": ritmo, "p_ya": p_ya, "p_no": p_no,
        "p_si": min(1.0, max(0.0, p_llegada - p_ya) + relleno),
        "p_antes": max(0.0, p_llegada - p_ya), "p_relleno": relleno,
        "kg_esperado": kg_medio,
        "kg_desv": kg_desv,
        "dias_hasta_lleno": max(0.0, (LLENO - nivel) / ritmo) if ritmo > 0 else float("inf"),
        "ultimo_vaciado": (EPOCA + pd.Timedelta(days=int(ultimo))).date().isoformat(),
        "dias_desde_vaciado": pos["llegada"] - ultimo,
        "cv_llegada": float(math.sqrt(1.0 / k)),
        "desv_log_ritmo": m.desv_log_ritmo(i),
        "recogidas_usadas": m.n_obs.get(i, 0),
    }


def ejecutar(historico: pd.DataFrame, contenedores: pd.DataFrame, distancias: pd.DataFrame,
             cfg: Config) -> ResultadoHistorico:
    """Selección del modelo, validación con corte el 31/08 y estimación para el día del plan.

    Solo recibe el histórico, el inventario y las distancias."""
    fecha = pd.Timestamp(cfg.fecha_plan)
    historico = historico[historico["fecha"] < fecha]
    corte = dia(cfg.escenario2.fecha_corte_entrenamiento)
    d1 = dia(fecha) + 60
    seleccion, especificaciones, entreno_m, finales, validacion, registros, filas = [], {}, {}, {}, {}, [], []
    for tipo, residuo in cfg.residuos.items():
        obs = observaciones(historico, contenedores, tipo)
        esp, tabla = seleccionar(obs, contenedores, tipo, cfg, d1)
        seleccion.append(tabla)
        especificaciones[tipo] = esp
        entreno = obs.filtrar(obs.fin <= corte)
        m_ent = ajustar(entreno, contenedores, tipo, esp, cfg, d1)
        entreno_m[tipo] = m_ent
        resumen, r = validar(m_ent, obs.filtrar(obs.fin > corte), contenedores, entreno, cfg.escenario2.riesgo_max)
        validacion[tipo] = resumen
        registros.append(r.assign(tipo=tipo))
        m = ajustar(obs, contenedores, tipo, esp, cfg, d1, m_ent)
        finales[tipo] = m
        cal = m.calendario
        pos = posiciones(cfg, tipo, fecha, cfg.planificacion.siguiente_ruta(tipo, fecha))
        ultimos = pd.Series(obs.fin, index=obs.id).groupby(level=0).max()
        for i in m.ids:
            alta = dia(contenedores.at[i, "fecha_alta"])
            fila = estimar_contenedor(m, i, int(ultimos.get(i, alta)), pos, residuo.capacidad_contenedor_kg, cal)
            fila["ultimo_dia"] = int(ultimos.get(i, alta))
            fila["tipo"] = tipo
            fila["horizonte_h"] = (pos["horizonte"] - pos["lectura"]) * 24
            filas.append(fila)
    est = pd.DataFrame(filas).set_index("id")
    est["p_evitable"] = (est["p_no"] - est["p_ya"] - est["p_si"]).clip(lower=0.0)
    return ResultadoHistorico(
        seleccion=pd.concat(seleccion, ignore_index=True), especificaciones=especificaciones,
        modelos_entreno=entreno_m, modelos=finales, validacion=validacion,
        validacion_recogidas=pd.concat(registros, ignore_index=True), estimaciones=est,
        canibalizacion=canibalizacion(historico, contenedores, distancias, cfg.escenario2.radio_vecinos_km),
    )
