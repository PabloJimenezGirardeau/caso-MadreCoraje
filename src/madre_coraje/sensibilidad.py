"""Paso 6. Análisis de sensibilidad.

La decisión del paso 5 depende de una diferencia: coste anual con sensores − sin sensores, por
residuo (positiva: los sensores no compensan). Aquí se ve cuánto la mueve cada parámetro y a partir
de qué valor cambia de signo.

- Sin volver a simular: precio del sensor y pago del conductor (se recalculan los costes del paso 5).
- Volviendo a simular el año (sin y con sensores, mismas réplicas): coste del desborde, duración de
  las rachas, efecto del fin de semana, error del sensor, lecturas perdidas y umbral de riesgo.
- Ruta del 23/11: correlación entre contenedores en la carga, y a y b del modelo sin sensores.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from . import carga, escenario1, escenario2, historico, simulacion
from .config import RAIZ, Config
from .datos import Datos

NOMBRES = {"TEX": "Textil", "ACE": "Aceite"}
SIN, CON = "sin sensores", "con sensores"
PARAMETROS = {
    "coste_desborde_factor": "Coste del desborde",
    "duracion_rachas_dias": "Duración de las rachas (días)",
    "fin_de_semana": "Entrega del fin de semana / laborable",
    "sigma_sensor": "Error del sensor (puntos)",
    "lecturas_perdidas": "Lecturas perdidas",
    "riesgo_max": "Umbral de riesgo",
}
BASE = {"duracion_rachas_dias": "60", "fin_de_semana": "medido", "sigma_sensor": "4,23",
        "lecturas_perdidas": "2 %", "riesgo_max": "7 %", "coste_desborde_factor": "×1"}


@dataclass
class Sensibilidad:
    precio: pd.DataFrame          # por política con sensores: ahorro por sensor y precios que lo igualan
    precio_tabla: pd.DataFrame    # diferencia con «sin sensores» según el precio de instalación
    mejor_precio: pd.DataFrame    # cuántos sensores conviene poner en cada tramo de precio
    conductor: pd.DataFrame       # costes pagando la jornada entera
    anual: pd.DataFrame           # variantes: una fila por variante, réplica, política y residuo
    diferencias: pd.DataFrame     # con − sin por variante y residuo (media, mín., máx.)
    tornado: pd.DataFrame         # rango de la diferencia por parámetro
    umbral_desborde: dict         # coste del desborde a partir del cual compensan los sensores
    correlacion: pd.DataFrame     # ruta del 23/11 con contenedores correlacionados
    modelo_ab: pd.DataFrame       # ruta sin sensores del 23/11 con a y b cambiados
    reutilizada: bool = False     # las simulaciones de las variantes se leyeron de disco


# --- 1. Sin volver a simular -------------------------------------------------------------------

def _emparejar(anual: pd.DataFrame, politica: str) -> pd.DataFrame:
    """Filas de `politica` con el coste de «sin sensores» de la misma réplica y residuo al lado."""
    sin = anual[anual["politica"] == SIN].set_index(["replica", "tipo"])
    g = anual[anual["politica"] == politica].copy()
    clave = g.set_index(["replica", "tipo"]).index
    for c in ("coste_total", "coste_conductor", "dias_de_ruta"):
        g[c + "_sin"] = sin[c].reindex(clave).to_numpy()
    return g


def precio_sensor(anual: pd.DataFrame, cfg: Config) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cuánto ahorra cada sensor al año en ruta y desbordes, y qué precio lo haría rentable."""
    s = cfg.sensor
    filas, tabla = [], []
    for pol in anual.loc[anual["sensores"] > 0, "politica"].unique():
        g = _emparejar(anual, pol)
        for tipo, h in g.groupby("tipo"):
            n = float(h["sensores"].iloc[0])
            operativo = h["coste_total_sin"] - (h["coste_total"] - h["coste_sensores"])   # ahorro sin contar sensores
            a = float(operativo.mean() / n)
            filas.append({
                "politica": pol, "tipo": tipo, "sensores": int(n), "ahorro_por_sensor_anio": a,
                "coste_anual_sensor": s.coste_anual_eur,
                "instalacion_que_iguala": (a - 12 * s.cuota_eur_mes) * s.vida_util_anios,
                "cuota_mes_que_iguala_con_165": (a - s.instalacion_eur / s.vida_util_anios) / 12,
            })
            for precio in cfg.sensibilidad.precio_instalacion_eur:
                coste = n * (precio / s.vida_util_anios + 12 * s.cuota_eur_mes)
                tabla.append({"politica": pol, "tipo": tipo, "instalacion_eur": precio,
                              "dif_vs_sin": float((coste - operativo).mean())})
    return pd.DataFrame(filas), pd.DataFrame(tabla)


def mejor_por_precio(precio: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Cuántos sensores conviene poner según el precio de instalación P, entre las cantidades simuladas.

    No es lo mismo que el precio que iguala cada cantidad con no poner ninguno (`precio_sensor`):
    aquí se comparan todas a la vez. Frente a «sin sensores», n sensores cuestan al año
    ΔC_n(P) = n·(P / vida + 12·cuota) − A_n, con A_n el ahorro medio de ruta y desbordes de las
    réplicas. Son rectas en P; la mejor opción es la más baja (n = 0: ΔC = 0). Los cortes son
    exactos para esas medias, no para el mundo real: heredan su incertidumbre."""
    s = cfg.sensor
    filas = []
    for tipo, g in precio.groupby("tipo", sort=False):
        opciones = [(0, "sin sensores", 0.0)] + [
            (int(f.sensores), f.politica, float(f.sensores * f.ahorro_por_sensor_anio)) for f in g.itertuples()]
        recta = lambda n, a, P: n * (P / s.vida_util_anios + 12 * s.cuota_eur_mes) - a
        cortes = sorted({0.0} | {
            (a2 - a1) / (n2 - n1) * s.vida_util_anios - 12 * s.cuota_eur_mes * s.vida_util_anios
            for k, (n1, _, a1) in enumerate(opciones) for n2, _, a2 in opciones[k + 1:] if n1 != n2})
        cortes = [c for c in cortes if c >= 0.0] + [np.inf]
        tramos: list[dict] = []
        for desde, hasta in zip(cortes, cortes[1:]):
            medio = desde + 1.0 if np.isinf(hasta) else (desde + hasta) / 2
            n, pol, a = min(opciones, key=lambda o: recta(o[0], o[2], medio))
            if tramos and tramos[-1]["sensores"] == n:
                tramos[-1]["hasta_eur"] = hasta
            else:
                tramos.append({"tipo": tipo, "desde_eur": desde, "hasta_eur": hasta, "sensores": n, "politica": pol})
        filas += tramos
    t = pd.DataFrame(filas)
    t["hasta_eur"] = t["hasta_eur"].replace(np.inf, np.nan)       # sin tope
    t["incluye_precio_actual"] = (t["desde_eur"] <= s.instalacion_eur) & (
        t["hasta_eur"].isna() | (s.instalacion_eur < t["hasta_eur"]))
    return t


def conductor_jornada(anual: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Si al conductor se le paga la jornada entera cada día de ruta, acortar rutas ahorra menos."""
    j = cfg.jornada
    horas = (j.fin - j.inicio) / 60.0
    a = anual.copy()
    a["coste_conductor_jornada"] = a["dias_de_ruta"] * horas * j.conductor_eur_h
    a["coste_total_jornada"] = a["coste_total"] - a["coste_conductor"] + a["coste_conductor_jornada"]
    base = a[a["politica"] == SIN].set_index(["replica", "tipo"])["coste_total_jornada"]
    a["dif_vs_sin"] = a["coste_total_jornada"] - a.set_index(["replica", "tipo"]).index.map(base)
    return (a.groupby(["politica", "tipo"], sort=False)
             .agg(dias_de_ruta=("dias_de_ruta", "mean"), coste_total=("coste_total", "mean"),
                  coste_total_jornada=("coste_total_jornada", "mean"), dif_vs_sin=("dif_vs_sin", "mean"))
             .reset_index())


# --- 2. Volviendo a simular el año ------------------------------------------------------------

def variantes(cfg: Config) -> list[tuple[str, float]]:
    s = cfg.sensibilidad
    return [(p, float(v)) for p in PARAMETROS for v in getattr(s, p)]


def _huella_archivos(carpetas: list[Path], patron: str) -> str:
    """Huella del contenido de los archivos (y de sus nombres) de esas carpetas."""
    h = hashlib.sha256()
    for carpeta in carpetas:
        for ruta in sorted(carpeta.rglob(patron)):
            h.update(ruta.relative_to(carpeta).as_posix().encode())
            h.update(ruta.read_bytes().replace(b"\r\n", b"\n"))   # igual en Windows y en Linux
    return h.hexdigest()


def _huella(cfg: Config, raiz: Path = RAIZ) -> str:
    """Identifica con qué se simularon las variantes, para reutilizarlas solo si nada ha cambiado:
    toda la configuración, los datos de entrada y el código del proyecto."""
    texto = json.dumps([asdict(cfg), _huella_archivos([raiz / "data" / "raw"], "*.csv"),
                        _huella_archivos([raiz / "src" / "madre_coraje"], "*.py")], sort_keys=True, default=str)
    return hashlib.sha256(texto.encode()).hexdigest()[:16]


def simular_variantes(ctx: simulacion.Contexto) -> pd.DataFrame:
    cfg = ctx.cfg
    semillas = range(cfg.simulacion.semilla, cfg.simulacion.semilla + cfg.sensibilidad.replicas)
    todos = frozenset(ctx.datos.contenedores.index)
    # Primero las de «con sensores», que tardan más: el reparto entre núcleos queda más igualado.
    tareas = [(s, pol, conj, ((p, v),)) for pol, conj in ((CON, todos), (SIN, frozenset()))
              for p, v in variantes(cfg) for s in semillas]
    filas = simulacion._correr(ctx, tareas)
    a = pd.DataFrame(filas)
    a["parametro"] = [v[0][0] for v in a["variante"]]
    a["valor"] = [v[0][1] for v in a["variante"]]
    planas = [c for c in a.columns if not c.endswith("_por_contenedor") and c != "variante"]
    return a[planas]


def costear(a: pd.DataFrame, ctx: simulacion.Contexto) -> pd.DataFrame:
    """Costes de cada variante con su propia configuración (p. ej. su coste del desborde)."""
    partes = []
    for (p, v), g in a.groupby(["parametro", "valor"], sort=False):
        cfg = simulacion.aplicar(ctx, ((p, v),)).cfg
        partes.append(simulacion.costes(g.drop(columns=[c for c in g.columns if c.startswith("coste_")
                                                         and c not in ("coste_km", "coste_conductor",
                                                                       "coste_descargas_extra")]), cfg))
    return pd.concat(partes, ignore_index=True)


def diferencias(variantes_: pd.DataFrame, base: pd.DataFrame) -> pd.DataFrame:
    """Con − sin sensores, réplica a réplica, por variante y residuo. La base usa las mismas réplicas."""
    b = base[base["politica"].isin([SIN, CON]) & base["replica"].isin(variantes_["replica"].unique())]
    todo = pd.concat([variantes_, b.assign(parametro="base", valor=np.nan)], ignore_index=True)
    filas = []
    for (p, v, tipo), g in todo.groupby(["parametro", "valor", "tipo"], dropna=False, sort=False):
        piv = g.pivot_table(index="replica", columns="politica",
                            values=["coste_total", "coste_ruta", "coste_desbordes", "desbordes", "visitas"])
        d = piv["coste_total"][CON] - piv["coste_total"][SIN]
        filas.append({
            "parametro": p, "valor": v, "tipo": tipo, "replicas": len(d),
            "dif_media": float(d.mean()), "dif_min": float(d.min()), "dif_max": float(d.max()),
            "ahorro_ruta": float((piv["coste_ruta"][SIN] - piv["coste_ruta"][CON]).mean()),
            "ahorro_desbordes": float((piv["coste_desbordes"][SIN] - piv["coste_desbordes"][CON]).mean()),
            "desbordes_sin": float(piv["desbordes"][SIN].mean()), "desbordes_con": float(piv["desbordes"][CON].mean()),
            "total_sin": float(piv["coste_total"][SIN].mean()), "total_con": float(piv["coste_total"][CON].mean()),
        })
    return pd.DataFrame(filas)


def tornado(dif: pd.DataFrame) -> pd.DataFrame:
    base = dif[dif["parametro"] == "base"].set_index("tipo")["dif_media"]
    filas = []
    for (p, tipo), g in dif[dif["parametro"] != "base"].groupby(["parametro", "tipo"], sort=False):
        lo, hi = g.loc[g["dif_media"].idxmin()], g.loc[g["dif_media"].idxmax()]
        cambia = g[np.sign(g["dif_media"]) != np.sign(base[tipo])]
        filas.append({"parametro": p, "tipo": tipo, "base": float(base[tipo]),
                      "minimo": float(lo["dif_media"]), "valor_minimo": float(lo["valor"]),
                      "maximo": float(hi["dif_media"]), "valor_maximo": float(hi["valor"]),
                      "rango": float(hi["dif_media"] - lo["dif_media"]),
                      "cambia_la_decision": not cambia.empty,
                      "valores_que_la_cambian": [float(x) for x in cambia["valor"]]})
    return pd.DataFrame(filas).sort_values(["tipo", "rango"], ascending=[False, False]).reset_index(drop=True)


def umbral_coste_desborde(dif: pd.DataFrame, cfg: Config) -> dict:
    """Coste del desborde (€) con el que con y sin sensores cuestan lo mismo (interpolación lineal)."""
    salida = {}
    for tipo in cfg.residuos:
        g = dif[(dif["tipo"] == tipo) & dif["parametro"].isin(["base", "coste_desborde_factor"])].copy()
        g["factor"] = g["valor"].fillna(1.0)
        g = g.sort_values("factor")
        x = (g["factor"] * cfg.residuos[tipo].coste_desborde_eur).to_numpy()
        y = g["dif_media"].to_numpy()
        cruce = None
        for k in range(len(x) - 1):
            if y[k] > 0 >= y[k + 1] or y[k] < 0 <= y[k + 1]:
                cruce = float(x[k] + (x[k + 1] - x[k]) * y[k] / (y[k] - y[k + 1]))
                break
        salida[tipo] = {"coste_desborde_que_iguala": cruce, "probado_hasta": float(x.max()),
                        "dif_con_el_maximo": float(y[-1])}
    return salida


# --- 3. La ruta del 23/11 ---------------------------------------------------------------------

def _misma_ruta(a, b) -> bool:
    return [sorted(v) for v in a.viajes] == [sorted(v) for v in b.viajes]


def correlacion(datos: Datos, cfg: Config, e1: escenario1.Escenario1, e2: escenario2.Escenario2) -> pd.DataFrame:
    """Con contenedores correlacionados (ρ): ¿el plan del 23/11 sigue cumpliendo el 5 % comprobado
    con trayectorias conjuntas? ¿Y qué costaría planificar con la cota lineal prudente con ρ?"""
    filas = []
    alfa = cfg.planificacion.riesgo_carga_viaje
    for esc, e, est, riesgo in (("con sensores", e1, e1.estimacion.estimaciones, cfg.escenario1.riesgo_max),
                                ("sin sensores", e2, e2.estimacion.estimaciones, cfg.escenario2.riesgo_max)):
        for tipo, residuo in cfg.residuos.items():
            dist = (escenario1.distribucion_sensores(e1.estimacion, tipo, cfg) if e is e1
                    else escenario2.distribucion_historico(e2.estimacion, tipo, cfg))
            plan = e.cargas[tipo]
            for rho in (0.0,) + tuple(cfg.sensibilidad.correlacion):
                viajes, _ = carga.comprobar(plan.solucion, dist, residuo.capacidad_contenedor_kg,
                                            residuo.carga_util_kg, alfa, rho)
                if rho == 0.0:
                    rc = plan
                else:
                    p = escenario1.crear_problema(est, datos, residuo, cfg, riesgo, rho)
                    rc = escenario1.resolver(p, residuo, cfg, dist, rho=rho)
                filas.append({
                    "escenario": esc, "tipo": tipo, "rho": rho,
                    "prob_exceso_plan_actual": max((v.prob_exceso for v in viajes), default=0.0),
                    "plan_actual_cumple": all(v.prob_exceso <= alfa + 1e-9 for v in viajes),
                    "contenedores": len(rc.solucion.visitados), "viajes": len(rc.solucion.viajes),
                    "km": rc.solucion.plan.km, "coste_ruta": rc.solucion.plan.coste,
                    "prob_exceso_nuevo_plan": rc.resumen()["prob_exceso_max"],
                    "misma_ruta": _misma_ruta(rc.solucion, plan.solucion),
                    "coste_extra": rc.solucion.plan.coste - plan.solucion.plan.coste,
                    "metodo_carga": rc.metodo,
                })
    return pd.DataFrame(filas)


def estimaciones_dia(m: historico.Modelo, ultimos: pd.Series, datos: Datos, cfg: Config, tipo: str) -> pd.DataFrame:
    """Estimaciones del escenario 2 para el día del plan con un modelo dado (el bucle de historico.ejecutar)."""
    fecha = pd.Timestamp(cfg.fecha_plan)
    pos = historico.posiciones(cfg, tipo, fecha, cfg.planificacion.siguiente_ruta(tipo, fecha))
    cal = m.calendario
    cap = cfg.residuos[tipo].capacidad_contenedor_kg
    filas = []
    for i in m.ids:
        f = historico.estimar_contenedor(m, i, int(ultimos[i]), pos, cap, cal)
        f.update(ultimo_dia=int(ultimos[i]), tipo=tipo, horizonte_h=(pos["horizonte"] - pos["lectura"]) * 24)
        filas.append(f)
    est = pd.DataFrame(filas).set_index("id")
    est["p_evitable"] = (est["p_no"] - est["p_ya"] - est["p_si"]).clip(lower=0.0)
    return est


def modelo_ab(datos: Datos, cfg: Config, e1: escenario1.Escenario1, e2: escenario2.Escenario2) -> pd.DataFrame:
    """Ruta sin sensores del 23/11 con a (variabilidad persistente) y b (ruido de cada recogida)
    multiplicados. Se recalcula la posterior de cada contenedor con los nuevos valores."""
    res = e2.estimacion
    fecha = pd.Timestamp(cfg.fecha_plan)
    hist = datos.historico[datos.historico["fecha"] < fecha]
    ultimos = res.estimaciones["ultimo_dia"]
    filas = []
    casos = [(1.0, 1.0)] + [(f, 1.0) for f in cfg.sensibilidad.factor_a_b] + [(1.0, f) for f in cfg.sensibilidad.factor_a_b]
    for tipo, residuo in cfg.residuos.items():
        obs = historico.observaciones(hist, datos.contenedores, tipo)
        solo_sensores = set(e1.soluciones[tipo].visitados) - set(e2.soluciones[tipo].visitados)
        for fa, fb in casos:
            m = historico.con_parametros(res.modelos[tipo], obs, fa, fb)
            r2 = replace(res, modelos={**res.modelos, tipo: m})
            est = estimaciones_dia(m, ultimos, datos, cfg, tipo)
            p = escenario1.crear_problema(est, datos, residuo, cfg, cfg.escenario2.riesgo_max)
            rc = escenario1.resolver(p, residuo, cfg, escenario2.distribucion_historico(r2, tipo, cfg))
            k = escenario1.indicadores(rc.solucion, est, residuo, rc, escenario2.riesgo_historico(r2, tipo, cfg))
            ks = escenario1.indicadores(rc.solucion, e1.contenedores, residuo,
                                        riesgo=escenario1.riesgo_sensores(e1.estimacion, tipo, cfg))
            filas.append({
                "tipo": tipo, "factor_a": fa, "factor_b": fb, "a": m.a, "b": m.b,
                "cv_14_dias": m.cv(14), "contenedores": k["contenedores"], "viajes": k["viajes"],
                "km": k["km"], "coste_ruta": k["coste_ruta"],
                "desbordes_modelo": k["desbordes_nuevos_esperados"],
                "desbordes_segun_sensores": ks["desbordes_nuevos_esperados"],
                "coste_total_segun_sensores": ks["coste_total_esperado"],
                "recoge_de_los_que_solo_ve_el_sensor": sorted(set(rc.solucion.visitados) & solo_sensores),
            })
    return pd.DataFrame(filas)


# --- todo junto -------------------------------------------------------------------------------

ARCHIVO_VARIANTES = "anual_variantes.csv"


def ejecutar(datos: Datos, cfg: Config, sim: simulacion.Simulacion, e1: escenario1.Escenario1,
             e2: escenario2.Escenario2, carpeta: Path | None = None, reutilizar: bool = False) -> Sensibilidad:
    """`reutilizar`: si en `carpeta` hay simulaciones de las variantes hechas con esta misma
    configuración, se leen en lugar de repetirlas (python run.py --rapido)."""
    precio, precio_tabla = precio_sensor(sim.anual, cfg)
    mejor = mejor_por_precio(precio, cfg)
    cond = conductor_jornada(sim.anual, cfg)
    ctx = simulacion.contexto(datos, cfg, e2.estimacion.modelos, e1.estimacion, e2.estimacion.estimaciones,
                              sim.dias_semana)
    crudas, usada = None, False
    if reutilizar and carpeta is not None and (carpeta / ARCHIVO_VARIANTES).exists():
        meta = carpeta / "huella.json"
        if meta.exists() and json.loads(meta.read_text(encoding="utf-8")).get("huella") == _huella(cfg):
            crudas, usada = pd.read_csv(carpeta / ARCHIVO_VARIANTES), True
        else:
            print("  Las simulaciones guardadas son de otra configuración: se repiten.", flush=True)
    if crudas is None:
        crudas = simular_variantes(ctx)
    else:
        print("  Simulaciones de las variantes leídas de results/sensibilidad (misma configuración).", flush=True)
    var = costear(crudas, ctx)
    dif = diferencias(var, sim.anual)
    return Sensibilidad(precio, precio_tabla, mejor, cond, var, dif, tornado(dif), umbral_coste_desborde(dif, cfg),
                        correlacion(datos, cfg, e1, e2), modelo_ab(datos, cfg, e1, e2), usada)


def _num(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _dif(x: float) -> str:
    return ("+" if round(x) > 0 else "−" if round(x) < 0 else "") + _num(abs(x))


def etiqueta(p: str, v: float, tipo: str | None = None, cfg: Config | None = None) -> str:
    if p == "base" or (isinstance(v, float) and np.isnan(v)):
        return "base"
    if p == "coste_desborde_factor":
        return f"{_num(v * cfg.residuos[tipo].coste_desborde_eur)} €" if cfg and tipo else f"×{_num(v, 2)}"
    if p in ("lecturas_perdidas", "riesgo_max"):
        return f"{_num(100 * v)} %"
    if p == "fin_de_semana":
        return "sin efecto" if v == 1.0 else f"×{_num(v, 2)}"
    if p == "sigma_sensor":
        return _num(v, 1)
    return _num(v)


def informe(r: Sensibilidad, cfg: Config) -> str:
    L = ["# Paso 6. Análisis de sensibilidad", "",
         "Diferencia de coste anual **con sensores − sin sensores** (€/año; positiva: los sensores no "
         "compensan). Mismas réplicas y la misma demanda para las dos políticas.", ""]

    L += ["## Qué parámetros mueven la decisión", "",
          "| Residuo | Parámetro | Base | Mínimo (valor) | Máximo (valor) | ¿Cambia la decisión? |",
          "|---|---|---:|---:|---:|---|"]
    for _, f in r.tornado.iterrows():
        t = f["tipo"]
        cambia = ("sí, con " + ", ".join(etiqueta(f["parametro"], v, t, cfg) for v in f["valores_que_la_cambian"])
                  if f["cambia_la_decision"] else "no")
        L.append(f"| {NOMBRES[t]} | {PARAMETROS[f['parametro']]} | {_dif(f['base'])} | "
                 f"{_dif(f['minimo'])} ({etiqueta(f['parametro'], f['valor_minimo'], t, cfg)}) | "
                 f"{_dif(f['maximo'])} ({etiqueta(f['parametro'], f['valor_maximo'], t, cfg)}) | {cambia} |")

    L += ["", "## Todas las variantes", "",
          "| Residuo | Parámetro | Valor | Con − sin (mín. a máx.) | Ahorro de ruta | Ahorro en desbordes | Desbordes sin / con |",
          "|---|---|---:|---:|---:|---:|---:|"]
    for _, f in r.diferencias.iterrows():
        t, p = f["tipo"], f["parametro"]
        L.append(f"| {NOMBRES[t]} | {PARAMETROS.get(p, 'Base')} | {etiqueta(p, f['valor'], t, cfg)} | "
                 f"{_dif(f['dif_media'])} ({_dif(f['dif_min'])} a {_dif(f['dif_max'])}) | {_num(f['ahorro_ruta'])} | "
                 f"{_num(f['ahorro_desbordes'])} | {_num(f['desbordes_sin'], 1)} / {_num(f['desbordes_con'], 1)} |")

    L += ["", "## Coste del desborde con el que compensan los sensores", "",
          "Sensores en todos los contenedores frente a ninguno. Interpolación lineal entre los costes "
          "probados: es aproximado, y con desbordes caros las réplicas se separan mucho.", ""]
    for t, u in r.umbral_desborde.items():
        if u["coste_desborde_que_iguala"] is None:
            L.append(f"- {NOMBRES[t]}: no se cruza hasta {_num(u['probado_hasta'])} € "
                     f"(con ese coste, los sensores aún cuestan {_dif(u['dif_con_el_maximo'])} €/año más).")
        else:
            L.append(f"- {NOMBRES[t]}: unos **{_num(u['coste_desborde_que_iguala'])} €** por desborde "
                     f"(hoy {_num(cfg.residuos[t].coste_desborde_eur)} €).")

    s = cfg.sensor
    L += ["", "## Precio del sensor", "",
          f"Hoy: {_num(s.instalacion_eur)} € de instalación en {_num(s.vida_util_anios)} años + "
          f"{_num(s.cuota_eur_mes, 2)} €/mes = {_num(s.coste_anual_eur, 2)} € por sensor y año.", "",
          "Cada cantidad de sensores frente a no poner ninguno: el ahorro de ruta y desbordes que da cada "
          "sensor y el precio con el que esa cantidad sale a la par con ninguno.", "",
          f"| Política | Residuo | Sensores | Ahorro por sensor y año | Instalación con la que iguala a ninguno | "
          f"Cuota con la que iguala (con {_num(s.instalacion_eur)} €) |",
          "|---|---|---:|---:|---:|---:|"]
    for _, f in r.precio.iterrows():
        inst = (f"{_num(f['instalacion_que_iguala'])} €" if f["instalacion_que_iguala"] > 0
                else "ninguna: no cubre ni la cuota")
        cuota = (f"{_num(f['cuota_mes_que_iguala_con_165'], 2)} €/mes" if f["cuota_mes_que_iguala_con_165"] > 0
                 else "ninguna")
        L.append(f"| {f['politica']} | {NOMBRES[f['tipo']]} | {f['sensores']} | {_num(f['ahorro_por_sensor_anio'], 1)} € | "
                 f"{inst} | {cuota} |")
    L += ["", "### Cuántos sensores conviene poner según el precio", "",
          "Ese precio de equilibrio no dice cuántos poner: para eso hay que comparar todas las cantidades a "
          "la vez y quedarse con la más barata (también no poner ninguno). Solo entre las cantidades "
          "simuladas, con las medias de las réplicas.", "",
          "| Residuo | Instalación por sensor | Lo más barato |", "|---|---|---|"]
    for _, f in r.mejor_precio.iterrows():
        tramo = (f"desde {_num(f['desde_eur'])} €" if pd.isna(f["hasta_eur"]) else
                 f"menos de {_num(f['hasta_eur'])} €" if f["desde_eur"] == 0 else
                 f"de {_num(f['desde_eur'])} a {_num(f['hasta_eur'])} €")
        hoy = " (hoy)" if f["incluye_precio_actual"] else ""
        que = "ningún sensor" if f["sensores"] == 0 else f"{f['sensores']} sensores"
        L.append(f"| {NOMBRES[f['tipo']]} | {tramo}{hoy} | {que} |")
    L += ["", "| Política | Residuo | " + " | ".join(f"Instalación {_num(p)} €" for p in cfg.sensibilidad.precio_instalacion_eur) + " |",
          "|---|---|" + "---:|" * len(cfg.sensibilidad.precio_instalacion_eur)]
    for (pol, t), g in r.precio_tabla.groupby(["politica", "tipo"], sort=False):
        L.append(f"| {pol} | {NOMBRES[t]} | " + " | ".join(_dif(x) for x in g["dif_vs_sin"]) + " |")

    L += ["", "## Pagando la jornada entera al conductor", "",
          "| Política | Residuo | Días de ruta | Total (horas de ruta) | Total (jornada entera) | Frente a sin sensores |",
          "|---|---|---:|---:|---:|---:|"]
    for _, f in r.conductor.iterrows():
        L.append(f"| {f['politica']} | {NOMBRES[f['tipo']]} | {_num(f['dias_de_ruta'])} | {_num(f['coste_total'])} | "
                 f"{_num(f['coste_total_jornada'])} | {_dif(f['dif_vs_sin'])} |")

    L += ["", "## Ruta del 23/11 con contenedores correlacionados", "",
          "Plan actual comprobado con trayectorias conjuntas (cópula gaussiana); a la derecha, la ruta que "
          "saldría planificando con la cota lineal prudente para ese ρ.", "",
          "| Escenario | Residuo | ρ | P(no cabe) del plan actual | ¿Cumple el 5 %? | Cota prudente: viajes | Ruta | Coste extra |",
          "|---|---|---:|---:|---|---:|---:|---:|"]
    for _, f in r.correlacion.iterrows():
        L.append(f"| {f['escenario']} | {NOMBRES[f['tipo']]} | {_num(f['rho'], 1)} | "
                 f"{_num(100 * f['prob_exceso_plan_actual'], 1)} % | {'sí' if f['plan_actual_cumple'] else 'no'} | "
                 f"{f['viajes']} | {_num(f['coste_ruta'], 2)} € | {_num(f['coste_extra'], 2)} € |")

    L += ["", "## Ruta sin sensores del 23/11 con otros a y b", "",
          "| Residuo | a | b | CV a 14 días | Contenedores | Ruta | Desbordes (modelo) | Desbordes (sensores) | Total según sensores | Recoge de los que solo ve el sensor |",
          "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for _, f in r.modelo_ab.iterrows():
        L.append(f"| {NOMBRES[f['tipo']]} | {_num(f['a'], 4)} | {_num(f['b'], 3)} | {_num(f['cv_14_dias'], 2)} | "
                 f"{f['contenedores']} | {_num(f['coste_ruta'], 2)} € | {_num(f['desbordes_modelo'], 2)} | "
                 f"{_num(f['desbordes_segun_sensores'], 2)} | {_num(f['coste_total_segun_sensores'], 2)} € | "
                 f"{', '.join(f['recoge_de_los_que_solo_ve_el_sensor']) or 'ninguno'} |")
    return "\n".join(L) + "\n"


def guardar(r: Sensibilidad, cfg: Config, carpeta: Path) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    w = dict(index=False, lineterminator="\n")
    (carpeta / "informe.md").write_text(informe(r, cfg), encoding="utf-8", newline="\n")
    crudas = [c for c in r.anual.columns if not c.startswith("coste_") or c in
              ("coste_km", "coste_conductor", "coste_descargas_extra")]
    crudas = [c for c in crudas if c not in ("pct_casi_vacios",)]
    r.anual[crudas].to_csv(carpeta / ARCHIVO_VARIANTES, **w)     # sin redondear: se reutiliza tal cual
    (carpeta / "huella.json").write_text(json.dumps({"huella": _huella(cfg)}), encoding="utf-8", newline="\n")
    r.diferencias.round(4).to_csv(carpeta / "diferencias.csv", **w)
    r.tornado.round(4).to_csv(carpeta / "tornado.csv", **w)
    r.precio.round(4).to_csv(carpeta / "precio_sensor.csv", **w)
    r.precio_tabla.round(4).to_csv(carpeta / "precio_instalacion.csv", **w)
    r.mejor_precio.round(4).to_csv(carpeta / "precio_mejor_opcion.csv", **w)
    r.conductor.round(4).to_csv(carpeta / "conductor_jornada.csv", **w)
    r.correlacion.round(6).to_csv(carpeta / "correlacion.csv", **w)
    r.modelo_ab.round(6).to_csv(carpeta / "modelo_a_b.csv", **w)
    (carpeta / "umbral_desborde.json").write_text(json.dumps(r.umbral_desborde, indent=2), encoding="utf-8",
                                                 newline="\n")
