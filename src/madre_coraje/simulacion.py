"""Paso 5. Simulación de un año: el mundo simulado, sus comprobaciones y las políticas comparadas."""

from __future__ import annotations

import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from . import mundo, politicas, sensores
from .config import Config
from .datos import Datos
from .historico import Modelo

NOMBRES = {"TEX": "Textil", "ACE": "Aceite"}


@dataclass
class Simulacion:
    dias_semana: dict[str, np.ndarray]
    comprobacion_2025: pd.DataFrame
    comprobacion_sensores: pd.DataFrame
    orden_sensores: dict[str, list[str]] = None     # qué contenedores sensorizar primero (réplicas piloto)
    valor_piloto: pd.DataFrame = None               # ahorro por contenedor en las réplicas piloto
    anual: pd.DataFrame = None                      # una fila por réplica, política y residuo
    resumen: pd.DataFrame = None                    # media e intervalo por política y residuo
    decision: dict = None
    riesgo_carga_viaje: float = None                # el de la planificación, para el informe


# --- el año con cada política, en paralelo -----------------------------------------------------

@dataclass
class Contexto:
    """Lo que necesita cada réplica (se envía a cada proceso)."""

    datos: Datos
    cfg: Config
    modelos: dict[str, Modelo]
    ultimos: dict[str, float]
    ajustes: dict
    sigma: float
    dias_semana: dict[str, np.ndarray]
    bandas: dict[str, tuple[float, float]]


_CTX: Contexto | None = None


def _iniciar(ctx: Contexto) -> None:
    global _CTX
    _CTX = ctx


def _nivel_inicial(m: mundo.Mundo, ajustes: dict, rng: np.random.Generator) -> np.ndarray:
    """Nivel real a las 00:00 del primer día: se sortea de lo que daban los sensores a las 06:00."""
    n0 = np.empty(len(m.ids))
    for k, i in enumerate(m.ids):
        aj = ajustes[m.tipo[k]]
        r = rng.choice(len(aj.pesos[i]), p=aj.pesos[i] / aj.pesos[i].sum())
        b = aj.estados[i][r]
        n0[k] = rng.choice(len(b), p=b / b.sum()) + rng.uniform(-0.5, 0.5) - 0.25 * m.deposito[k, 0]
    return np.maximum(n0, 0.0)


Variante = tuple[tuple[str, float], ...]    # cambios sobre la base, p. ej. (("sigma", 2.0),)


def factores_fin_de_semana(cociente: float) -> np.ndarray:
    """Factores de día de la semana con media 1 y fin de semana = `cociente` × laborable."""
    f = np.where(np.arange(7) >= 5, cociente, 1.0)
    return f / f.mean()


def aplicar(ctx: Contexto, variante: Variante) -> Contexto:
    """El contexto con los cambios de una variante del análisis de sensibilidad (paso 6)."""
    cfg, dias, sigma = ctx.cfg, ctx.dias_semana, ctx.sigma
    for clave, valor in variante:
        if clave == "coste_desborde_factor":
            cfg = replace(cfg, residuos={t: replace(r, coste_desborde_eur=r.coste_desborde_eur * valor)
                                         for t, r in cfg.residuos.items()})
        elif clave == "duracion_rachas_dias":
            cfg = replace(cfg, simulacion=replace(cfg.simulacion, duracion_rachas_dias=valor))
        elif clave == "fin_de_semana":          # solo el mundo: las políticas siguen con lo que midieron
            dias = {t: factores_fin_de_semana(valor) for t in dias}
        elif clave == "sigma_sensor":           # el sensor y el filtro que lo interpreta
            sigma = valor
        elif clave == "lecturas_perdidas":
            cfg = replace(cfg, sensor=replace(cfg.sensor, lecturas_perdidas=valor))
        elif clave == "riesgo_max":
            cfg = replace(cfg, escenario1=replace(cfg.escenario1, riesgo_max=valor),
                          escenario2=replace(cfg.escenario2, riesgo_max=valor))
        else:
            raise KeyError(f"variante desconocida: {clave}")
    return replace(ctx, cfg=cfg, dias_semana=dias, sigma=sigma)


def _replica(tarea: tuple) -> list[dict]:
    """Un año de una política en el mundo de la réplica `semilla` (con una variante, si la hay)."""
    semilla, nombre, con_sensor = tarea[:3]
    variante = tarea[3] if len(tarea) > 3 else ()
    ctx = aplicar(_CTX, variante) if variante else _CTX
    cfg, sc = ctx.cfg, ctx.cfg.simulacion
    inicio = pd.Timestamp(cfg.fecha_plan)
    fin = inicio + pd.Timedelta(days=sc.dias - 1)
    m = mundo.crear(ctx.modelos, ctx.dias_semana, ctx.datos.contenedores, inicio, fin + pd.Timedelta(days=10),
                    semilla, sc.duracion_rachas_dias)
    n0 = _nivel_inicial(m, ctx.ajustes, np.random.default_rng(semilla + 1))
    if nombre == "rutas fijas":
        pol = politicas.Fijas(cfg, ctx.datos.historico, inicio)
    else:
        pol = politicas.Dinamica(nombre, set(con_sensor), cfg, ctx.modelos, ctx.ultimos, ctx.ajustes, ctx.sigma,
                                 inicio, fin)
    cuentas = politicas.simular(pol, m, n0, ctx.datos, cfg, ctx.sigma, ctx.bandas, semilla + 2, sc.dias)
    filas = []
    for tipo, c in cuentas.items():
        ids = [i for i, t in zip(m.ids, m.tipo) if t == tipo]
        filas.append({"replica": semilla, "politica": nombre, "tipo": tipo,
                      "sensores": sum(i in con_sensor for i in ids), "variante": variante, **c.__dict__})
    return filas


def _correr(ctx: Contexto, tareas: list[tuple]) -> list[dict]:
    procesos = ctx.cfg.simulacion.procesos or os.cpu_count() or 1
    if procesos <= 1:
        _iniciar(ctx)
        return [f for t in tareas for f in _replica(t)]
    with ProcessPoolExecutor(procesos, initializer=_iniciar, initargs=(ctx,)) as ex:
        return [f for filas in ex.map(_replica, tareas) for f in filas]


def ordenar_por_valor(piloto: pd.DataFrame, cfg: Config,
                      contenedores: pd.DataFrame) -> tuple[dict[str, list[str]], pd.DataFrame]:
    """Qué contenedores ganan más con un sensor, según las réplicas piloto (no las de evaluación).

    Valor de un sensor en i ≈ desbordes que evita · coste del desborde + visitas que ahorra · coste
    medio de una visita, comparando «sin sensores» con «con sensores» réplica a réplica."""
    filas = []
    for tipo, g in piloto.groupby("tipo"):
        cd = cfg.residuos[tipo].coste_desborde_eur
        sin, con = g[g["politica"] == "sin sensores"], g[g["politica"] == "con sensores"]
        coste_visita = float((sin["coste_km"] + sin["coste_conductor"]).sum() / sin["visitas"].sum())
        ids = sorted(contenedores.index[contenedores["tipo"] == tipo])
        for i in ids:
            media = lambda df, col: float(np.mean([d.get(i, 0) for d in df[col]]))
            ddesb = media(sin, "desbordes_por_contenedor") - media(con, "desbordes_por_contenedor")
            dvis = media(sin, "visitas_por_contenedor") - media(con, "visitas_por_contenedor")
            filas.append({"tipo": tipo, "id": i, "desbordes_evitados": ddesb, "visitas_ahorradas": dvis,
                          "valor_eur": ddesb * cd + dvis * coste_visita})
    v = pd.DataFrame(filas).sort_values(["tipo", "valor_eur"], ascending=[True, False])
    return {t: list(g["id"]) for t, g in v.groupby("tipo")}, v


def costes(anual: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    a = anual.copy()
    a["coste_ruta"] = a["coste_km"] + a["coste_conductor"]       # ruta realizada: desvíos incluidos
    a["coste_desbordes"] = a["desbordes"] * a["tipo"].map({t: r.coste_desborde_eur for t, r in cfg.residuos.items()})
    a["coste_sensores"] = a["sensores"] * cfg.sensor.coste_anual_eur
    a["coste_total"] = a["coste_ruta"] + a["coste_desbordes"] + a["coste_sensores"]
    a["pct_casi_vacios"] = 100 * a["casi_vacios"] / a["visitas"].clip(lower=1)
    return a


COLUMNAS = ["sensores", "dias_de_ruta", "viajes", "visitas", "km", "km_planificados", "kg", "pct_casi_vacios", "desbordes",
            "descargas_extra", "perdidas_por_retraso", "coste_km", "coste_conductor", "coste_descargas_extra", "coste_ruta",
            "coste_desbordes", "coste_sensores", "coste_total"]


def resumir(a: pd.DataFrame) -> pd.DataFrame:
    """Media y percentiles 5 y 95 entre réplicas; y la diferencia con «sin sensores» en la misma réplica."""
    base = a[a["politica"] == "sin sensores"].set_index(["replica", "tipo"])["coste_total"]
    a = a.assign(dif_vs_sin=a["coste_total"] - a.set_index(["replica", "tipo"]).index.map(base))
    filas = []
    for (pol, tipo), g in a.groupby(["politica", "tipo"], sort=False):
        f = {"politica": pol, "tipo": tipo, "replicas": len(g)}
        for c in COLUMNAS + ["dif_vs_sin"]:
            f[c] = float(g[c].mean())
        for c in ("coste_total", "desbordes", "dif_vs_sin"):
            f[c + "_p5"], f[c + "_p95"] = float(g[c].quantile(0.05)), float(g[c].quantile(0.95))
        planificados = g["viajes"].sum() - g["descargas_extra"].sum()      # sin las vueltas imprevistas
        f["descargas_extra_por_100_viajes"] = 100 * float(g["descargas_extra"].sum() / max(planificados, 1))
        filas.append(f)
    return pd.DataFrame(filas)


def decidir(res: pd.DataFrame, cfg: Config) -> dict:
    """Por residuo: la política dinámica de menor coste total y lo que tarda en pagarse la inversión."""
    salida = {}
    for tipo, g in res[res["politica"] != "rutas fijas"].groupby("tipo"):
        mejor = g.loc[g["coste_total"].idxmin()]
        sin = g[g["politica"] == "sin sensores"].iloc[0]
        n = int(round(mejor["sensores"]))
        cuotas = n * 12 * cfg.sensor.cuota_eur_mes
        ahorro_operativo = float(sin["coste_total"] - (mejor["coste_total"] - mejor["coste_sensores"]))
        neto = ahorro_operativo - cuotas
        salida[tipo] = {
            "politica": mejor["politica"], "sensores": n, "coste_total": float(mejor["coste_total"]),
            "ahorro_frente_a_sin_sensores": float(sin["coste_total"] - mejor["coste_total"]),
            "inversion": n * cfg.sensor.instalacion_eur, "ahorro_operativo": ahorro_operativo,
            "cuotas": cuotas, "anios_para_recuperar": (n * cfg.sensor.instalacion_eur / neto) if neto > 0 and n else None,
        }
    return salida


def simular_anio(ctx: Contexto) -> tuple:
    sc, cfg = ctx.cfg.simulacion, ctx.cfg
    todos = frozenset(ctx.datos.contenedores.index)
    piloto = [s for s in range(sc.semilla + 10_000, sc.semilla + 10_000 + sc.replicas_piloto)]
    filas = _correr(ctx, [(s, n, c) for s in piloto for n, c in (("sin sensores", frozenset()), ("con sensores", todos))])
    orden, valor = ordenar_por_valor(pd.DataFrame(filas), cfg, ctx.datos.contenedores)
    politicas_eval = [("rutas fijas", frozenset()), ("sin sensores", frozenset()), ("con sensores", todos)]
    for f in sc.fracciones_sensorizadas:
        elegidos = frozenset(i for t, ids in orden.items() for i in ids[: math.ceil(f * len(ids))])
        politicas_eval.append((f"sensores en el {round(100 * f)} %", elegidos))
    semillas = range(sc.semilla, sc.semilla + sc.replicas)
    anual = costes(pd.DataFrame(_correr(ctx, [(s, n, c) for s in semillas for n, c in politicas_eval])), cfg)
    res = resumir(anual)
    return orden, valor, anual, res, decidir(res, cfg)


def contexto(datos: Datos, cfg: Config, modelos: dict[str, Modelo], sensores_dia: sensores.ResultadoSensores,
             estimaciones_historico: pd.DataFrame, dias: dict[str, np.ndarray] | None = None) -> Contexto:
    if dias is None:
        dias = sensores.estimar_dias_semana(sensores.construir_series(datos))
    return Contexto(datos, cfg, modelos, estimaciones_historico["ultimo_dia"].astype(float).to_dict(),
                    sensores_dia.ajustes, sensores_dia.sigma, dias,
                    {t: (m.bandas.t1, m.bandas.t2) for t, m in modelos.items()})


def ejecutar(datos: Datos, cfg: Config, modelos: dict[str, Modelo], diagnostico: dict[str, dict],
             sensores_dia: sensores.ResultadoSensores, estimaciones_historico: pd.DataFrame,
             anio: bool = True) -> Simulacion:
    """`modelos`: los del paso 4 ajustados con todo el histórico. `diagnostico`: indicadores de 2025
    (paso 1). `sensores_dia`: el filtro del paso 3 el día del plan. `estimaciones_historico`: las del
    paso 4 ese día (fecha del último vaciado de cada contenedor)."""
    series = sensores.construir_series(datos)
    dias = sensores.estimar_dias_semana(series)
    sc = cfg.simulacion
    c25 = mundo.comprobar_2025(modelos, dias, datos.contenedores, datos.historico, diagnostico, sc.replicas_comprobacion,
                               sc.semilla, sc.duracion_rachas_dias)
    csen = mundo.comprobar_sensores(modelos, dias, datos.contenedores, datos.historico, datos.lecturas,
                                    sensores.estimar_sigma(series), sc.replicas_comprobacion, sc.semilla + 500,
                                    sc.duracion_rachas_dias)
    r = Simulacion(dias, c25, csen, riesgo_carga_viaje=cfg.planificacion.riesgo_carga_viaje)
    if anio:
        ctx = contexto(datos, cfg, modelos, sensores_dia, estimaciones_historico, dias)
        r.orden_sensores, r.valor_piloto, r.anual, r.resumen, r.decision = simular_anio(ctx)
    return r


# --- informe --------------------------------------------------------------------------------

def _num(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


ETIQUETAS = {
    "kg": ("Kg recogidos", 0), "kg_medio_visita": ("Kg por visita, media", 1),
    "kg_desv_visita": ("Kg por visita, desviación", 1), "pct_casi_vacios": ("% casi vacíos", 1),
    "pct_medios": ("% medios", 1), "pct_llenos": ("% llenos", 1), "pct_desbordes": ("% desbordados", 1),
    "corr_desbordes_por_contenedor": ("Correlación de los desbordes por contenedor", 2),
}


def _dif(x: float) -> str:
    """Diferencia con signo: +1.373 / −110."""
    return ("+" if round(x) > 0 else "−" if round(x) < 0 else "") + _num(abs(x))


def informe(r: Simulacion) -> str:
    L = ["# Paso 5. Simulación de un año", "", "## Mundo simulado: comprobación con 2025", "",
         "Recogidas en las fechas reales de 2025; lo que habría encontrado el camión en el mundo simulado "
         "frente al diagnóstico. Media de las réplicas y, entre paréntesis, la mínima y la máxima.", ""]
    for tipo in NOMBRES:
        g = r.comprobacion_2025[r.comprobacion_2025["tipo"] == tipo]
        L += [f"### {NOMBRES[tipo]}", "", "| | Real 2025 | Simulado |", "|---|---:|---:|"]
        for _, f in g.iterrows():
            if f["indicador"] not in ETIQUETAS:
                continue
            nombre, d = ETIQUETAS[f["indicador"]]
            real = "—" if f["indicador"].startswith("corr") else _num(f["real_2025"], d)
            L.append(f"| {nombre} | {real} | {_num(f['simulado_media'], d)} "
                     f"({_num(f['simulado_min'], d)}–{_num(f['simulado_max'], d)}) |")
        L.append("")
    L += ["## Mundo simulado: comprobación de la calibración con los sensores", "",
          "Subidas diarias de las lecturas (28/09–23/11/2026) frente a las del mundo simulado con las mismas "
          "recogidas, el error del sensor y las mismas lecturas perdidas. No es una validación independiente "
          "del mundo: su error del sensor y sus factores de día de la semana salen de estas lecturas. Sí lo es "
          "para los ritmos, que vienen del modelo del paso 4, que no vio las lecturas.", "",
          "| Residuo | Fuente | Subidas | Media laborable | Media fin de semana | Desviación | P10 | P90 |",
          "|---|---|---:|---:|---:|---:|---:|---:|"]
    for _, f in r.comprobacion_sensores.sort_values(["tipo", "fuente"], ascending=[False, True]).iterrows():
        L.append(f"| {NOMBRES[f['tipo']]} | {f['fuente']} | {_num(f['subidas'])} | {_num(f['media_laborable'], 2)} | "
                 f"{_num(f['media_fin_de_semana'], 2)} | {_num(f['desv'], 2)} | {_num(f['p10'], 2)} | "
                 f"{_num(f['p90'], 2)} |")
    if r.resumen is not None:
        L += [""] + informe_politicas(r)
    return "\n".join(L) + "\n"


def informe_politicas(r: Simulacion) -> list[str]:
    n = int(r.resumen["replicas"].max())
    L = ["## Un año con cada política", "",
         f"{n} réplicas del año desde el 23/11/2026, la misma demanda para todas las políticas. Costes en € al "
         "año: ruta = km + conductor de la ruta que hace el camión, con las descargas imprevistas; desbordes a su coste unitario; sensores = instalación "
         "repartida en su vida útil + cuotas. Diferencia con «sin sensores» en la misma réplica: media y, "
         "entre paréntesis, percentiles 5 y 95.", ""]
    for tipo in NOMBRES:
        g = r.resumen[r.resumen["tipo"] == tipo]
        L += [f"### {NOMBRES[tipo]}", "",
              "| Política | Sensores | Visitas | Km | % casi vacíos | Desbordes | Ruta | Desbordes € | Sensores € "
              "| Total | Frente a sin sensores |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for _, f in g.iterrows():
            dif = "—" if f["politica"] == "sin sensores" else (
                f"{_dif(f['dif_vs_sin'])} ({_dif(f['dif_vs_sin_p5'])} a {_dif(f['dif_vs_sin_p95'])})")
            L.append(f"| {f['politica']} | {_num(f['sensores'])} | {_num(f['visitas'])} | {_num(f['km'])} | "
                     f"{_num(f['pct_casi_vacios'], 1)} | {_num(f['desbordes'], 1)} | {_num(f['coste_ruta'])} | "
                     f"{_num(f['coste_desbordes'])} | {_num(f['coste_sensores'])} | {_num(f['coste_total'])} | {dif} |")
        dinamicas = g[g["politica"] != "rutas fijas"]["descargas_extra_por_100_viajes"]
        L += ["", f"Viajes que no cupieron en el camión (descarga imprevista en la base): entre "
                  f"{_num(dinamicas.min(), 1)} y {_num(dinamicas.max(), 1)} de cada 100 en las políticas dinámicas. "
                  f"La planificación admite hasta {_num(100 * r.riesgo_carga_viaje)} con la aproximación normal."]
        d = r.decision[tipo]
        L += ["", f"Política más barata entre las dinámicas: **{d['politica']}** ({d['sensores']} sensores)."]
        if d["sensores"]:
            anios = d["anios_para_recuperar"]
            L.append(f"Inversión {_num(d['inversion'])} €; ahorro de ruta y desbordes {_num(d['ahorro_operativo'])} €/año "
                     f"menos {_num(d['cuotas'])} € de cuotas; se recupera en "
                     f"{'—' if anios is None else _num(anios, 1)} años.")
        primeros = r.orden_sensores[tipo][:6]
        L += [f"Primeros contenedores a sensorizar (réplicas piloto): {', '.join(primeros)}.", ""]
    return L


def guardar(r: Simulacion, carpeta: Path) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "informe.md").write_text(informe(r), encoding="utf-8", newline="\n")
    r.comprobacion_2025.round(4).to_csv(carpeta / "comprobacion_2025.csv", index=False, lineterminator="\n")
    r.comprobacion_sensores.round(4).to_csv(carpeta / "comprobacion_sensores.csv", index=False, lineterminator="\n")
    if r.resumen is None:
        return
    planas = [c for c in r.anual.columns if not c.endswith("_por_contenedor") and c != "variante"]
    r.anual[planas].round(4).to_csv(carpeta / "anual_por_replica.csv", index=False, lineterminator="\n")
    r.resumen.round(4).to_csv(carpeta / "resumen_politicas.csv", index=False, lineterminator="\n")
    r.valor_piloto.round(4).to_csv(carpeta / "valor_sensor_por_contenedor.csv", index=False, lineterminator="\n")
    (carpeta / "decision.json").write_text(json.dumps(r.decision, indent=2, ensure_ascii=False, default=float),
                                           encoding="utf-8", newline="\n")
