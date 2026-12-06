"""Paso 4. Escenario 2: ruta del día sin sensores, con el llenado estimado a partir del histórico.

La estimación (`historico`) no ve las lecturas. Aquí se usan solo para medir: comprobación de
las decisiones con sensores y comparación con el escenario 1.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from . import carga, escenario1, historico
from .config import Config, Residuo
from .datos import Datos
from .rutas.heuristica import resolver_heuristica
from .rutas.problema import Solucion

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


@dataclass
class Escenario2:
    fecha: str
    riesgo_max: float
    estimacion: historico.ResultadoHistorico
    contenedores: pd.DataFrame
    soluciones: dict[str, Solucion]
    indicadores: dict[str, dict]
    indicadores_sensores: dict[str, dict]      # el mismo plan, juzgado con lo que dicen los sensores
    hojas: dict[str, pd.DataFrame]
    curva: pd.DataFrame
    sensores: dict[str, dict]
    sensores_por_contenedor: pd.DataFrame
    comparacion: dict[str, dict]
    problemas: dict = None                     # con la carga útil equivalente con que se resolvió
    cargas: dict = None                        # carga.ResultadoCarga por residuo
    correlacion_contenedores: dict = None      # residuos de recogidas del mismo día


# --- comprobación con los sensores (mejora 2) -----------------------------------------------

def validar_con_sensores(res: historico.ResultadoHistorico, datos: Datos, cfg: Config) -> tuple[dict, pd.DataFrame]:
    """Decisiones del modelo sin sensores (ajustado hasta el 31/08) en cada día de ruta del
    periodo con sensores, frente a lo que marcaron las lecturas.

    En cada día de ruta D y para cada contenedor que no se recogió entre D y la siguiente ruta,
    se compara su probabilidad de desborde con lo ocurrido: alguna lectura de 100 hasta la
    siguiente ruta (2 días, 3 del viernes al lunes; 7 en aceite, que solo tiene ruta el lunes).
    Los que sí se recogieron no se pueden comprobar (no se sabe qué habría pasado). Si no llegó
    ninguna lectura de 100 y falta la última, el caso queda «no evaluable»: que falte una lectura
    no es evidencia de que no se llenara.

    La etiqueta es la lectura saturada (≥ 99,95), no un desborde confirmado: el sensor tiene error.
    """
    riesgo = cfg.escenario2.riesgo_max
    lect = datos.lecturas.assign(dia=datos.lecturas["fecha_hora"].dt.normalize()).pivot(
        index="dia", columns="id", values="nivel_pct")
    recogidas = datos.historico.groupby("id")["fecha"].apply(lambda s: np.sort(s.to_numpy()))
    corte = pd.Timestamp(cfg.escenario2.fecha_corte_entrenamiento)
    plan = cfg.planificacion
    resumen, filas = {}, []
    for tipo in cfg.residuos:
        m = res.modelos_entreno[tipo]
        cal = m.calendario
        entreno = datos.historico[(datos.historico["tipo"] == tipo) & (datos.historico["fecha"] <= corte)]
        cap = entreno["id"].map(datos.contenedores["capacidad_kg"])
        tasa = (100 * entreno["kg_recogidos"] / cap / entreno["dias_desde_ultima"]).groupby(entreno["id"]).mean()
        frec = (entreno["estado_observado"] == historico.DESBORDADO).groupby(entreno["id"]).mean()
        for D in lect.index:
            if not plan.es_dia_de_ruta(tipo, D) or plan.siguiente_ruta(tipo, D) > lect.index.max():
                continue
            fin = plan.siguiente_ruta(tipo, D)
            pos = historico.posiciones(cfg, tipo, D, fin)
            for i in m.ids:
                r = recogidas.get(i, np.array([], dtype="datetime64[us]"))
                if ((r >= np.datetime64(D)) & (r <= np.datetime64(fin))).any():
                    continue
                antes = r[r < np.datetime64(D)]
                alta = datos.contenedores.at[i, "fecha_alta"]
                if len(antes) == 0 and alta >= D:
                    continue
                ultimo = historico.dia(antes[-1]) if len(antes) else historico.dia(alta)
                serie = lect.loc[D:fin, i]
                if (serie >= 99.95).any():
                    desborda = 1.0
                elif fin in serie.index and not np.isnan(serie[fin]):
                    desborda = 0.0
                else:
                    desborda = np.nan
                nivel = historico.media_cdf(m.cdf(i, ultimo, pos["lectura"], cal))
                filas.append({
                    "tipo": tipo, "origen": D, "dias": (fin - D).days, "id": i, "lectura": lect.at[D, i],
                    "nivel": nivel,
                    "nivel_ingenuo": min(100.0, float(tasa.get(i, tasa.mean())) * (pos["lectura"] - ultimo)),
                    "p_no": m.prob_lleno(i, ultimo, pos["horizonte"], cal),
                    "frec_ingenua": float(frec.get(i, frec.mean())),
                    "lleno_al_origen": bool(lect.at[D, i] >= 99.95), "desborda": desborda,
                })
    todos = pd.DataFrame(filas)
    r = todos.dropna(subset=["desborda"]).astype({"desborda": bool})
    r["aviso"] = r["p_no"] > riesgo
    r["aviso_ingenuo"] = r["frec_ingenua"] > riesgo
    for tipo, g in r.groupby("tipo"):
        con = todos[(todos["tipo"] == tipo)].dropna(subset=["lectura"])
        resumen[tipo] = {
            "casos": len(g), "no_evaluables": int(todos.loc[todos["tipo"] == tipo, "desborda"].isna().sum()),
            "dias_de_ruta": int(g["origen"].nunique()),
            "horizonte_dias": sorted(int(d) for d in g["dias"].unique()),
            "error_medio_nivel": float((con["nivel"] - con["lectura"]).abs().mean()),
            "error_medio_nivel_ingenuo": float((con["nivel_ingenuo"] - con["lectura"]).abs().mean()),
            "llenos_al_origen": int(g["lleno_al_origen"].sum()),
            "llenados_nuevos": int((g["desborda"] & ~g["lleno_al_origen"]).sum()),
            "desbordes": int(g["desborda"].sum()), "desbordes_previstos": float(g["p_no"].sum()),
            "anticipados": int((g["aviso"] & g["desborda"]).sum()),
            "falsas_alarmas": int((g["aviso"] & ~g["desborda"]).sum()),
            "anticipados_ingenuo": int((g["aviso_ingenuo"] & g["desborda"]).sum()),
            "falsas_alarmas_ingenuo": int((g["aviso_ingenuo"] & ~g["desborda"]).sum()),
            "sin_desborde": int((~g["desborda"]).sum()),
            "brier": float(((g["p_no"] - g["desborda"]) ** 2).mean()),
            "brier_ingenuo": float(((g["frec_ingenua"] - g["desborda"]) ** 2).mean()),
        }
    por_contenedor = r.groupby("id").agg(
        casos_sensor=("desborda", "size"),
        error_nivel_sensor=("nivel", lambda s: float((s - r.loc[s.index, "lectura"]).abs().mean())),
        desbordes_sensor=("desborda", "sum"),
        no_anticipados_sensor=("desborda", lambda s: int((s & ~r.loc[s.index, "aviso"]).sum())),
        falsas_alarmas_sensor=("desborda", lambda s: int((~s & r.loc[s.index, "aviso"]).sum())),
    )
    return resumen, por_contenedor


# --- plan del día ---------------------------------------------------------------------------

def distribucion_historico(res: historico.ResultadoHistorico, tipo: str, cfg: Config) -> carga.Distribucion:
    """Nivel de cada contenedor a la hora real de llegada del camión, con el modelo del histórico."""
    m = res.modelos[tipo]
    ultimo = res.estimaciones["ultimo_dia"]
    nominal = cfg.planificacion.hora_lectura + 60 * cfg.planificacion.horas_hasta_recogida
    d0 = historico.dia(cfg.fecha_plan)
    memoria: dict = {}

    def f(i: str, minuto: float) -> np.ndarray:
        clave = (i, math.ceil(minuto - 1e-9))     # siempre el mismo instante: el minuto siguiente (más lleno)
        if clave not in memoria:
            memoria[clave] = historico.distribucion_llegada(m, i, float(ultimo[i]), d0 + (clave[1] - nominal) / 1440,
                                                            m.calendario)
        return memoria[clave]
    return f


def riesgo_historico(res: historico.ResultadoHistorico, tipo: str, cfg: Config) -> escenario1.RiesgoLlegada:
    """Riesgo de desborde de un contenedor recogido, a su hora real de llegada (modelo del histórico)."""
    m = res.modelos[tipo]
    ultimo = res.estimaciones["ultimo_dia"]
    fecha = pd.Timestamp(cfg.fecha_plan)
    pos0 = historico.posiciones(cfg, tipo, fecha, cfg.planificacion.siguiente_ruta(tipo, fecha))
    nominal = cfg.planificacion.hora_lectura + 60 * cfg.planificacion.horas_hasta_recogida

    def f(i: str, minuto: float) -> tuple[float, float]:
        pos = {**pos0, "llegada": pos0["llegada"] + (minuto - nominal) / 1440}
        e = historico.estimar_contenedor(m, i, int(ultimo[i]), pos, 1.0, m.calendario)
        return e["p_antes"], e["p_relleno"]
    return f


def curva_riesgo(est: pd.DataFrame, datos: Datos, residuo: Residuo, cfg: Config,
                 est_sensores: pd.DataFrame | None, plan: carga.ResultadoCarga,
                 dist: carga.Distribucion, riesgo_h: escenario1.RiesgoLlegada | None = None,
                 riesgo_s: escenario1.RiesgoLlegada | None = None) -> list[dict]:
    """Coste y desbordes con distintos riesgos máximos (el enunciado permite aceptar riesgo).

    Con el riesgo del plan se reutiliza la solución exacta; con los demás, la heurística
    (en el paso 2 se desvió del óptimo un 0,01 % de media)."""
    filas = []
    base = escenario1.crear_problema(est, datos, residuo, cfg, cfg.escenario2.riesgo_max)
    for riesgo in cfg.escenario2.riesgos_curva:
        if abs(riesgo - cfg.escenario2.riesgo_max) < 1e-12:
            rc = plan
        else:
            rc = escenario1.resolver(replace(base, riesgo_max=riesgo), residuo, cfg, dist,
                                     lambda p: resolver_heuristica(p, iteraciones=60))
        s = rc.solucion
        k = escenario1.indicadores(s, est, residuo, rc, riesgo_h)
        fila = {"tipo": residuo.tipo, "riesgo_max": riesgo, "metodo": s.metodo, "contenedores": k["contenedores"],
                "viajes": k["viajes"], "km": k["km"], "hora_fin": k["hora_fin"], "coste_ruta": k["coste_ruta"],
                "desbordes_nuevos_esperados": k["desbordes_nuevos_esperados"],
                "coste_total_esperado": k["coste_total_esperado"], "aplazados": len(k["aplazados"]),
                "optimo_modelo_linealizado": k["optimo_modelo_linealizado"],
                "gap_modelo_linealizado_eur": k["gap_modelo_linealizado_eur"],
                "prob_exceso_max": k["prob_exceso_max"], "metodo_carga": k["metodo_carga"],
                "riesgo_carga_verificado": k["riesgo_carga_verificado"], "horarios_validos": k["horarios_validos"]}
        if est_sensores is not None:
            ks = escenario1.indicadores(s, est_sensores, residuo, riesgo=riesgo_s)
            fila["desbordes_nuevos_segun_sensores"] = ks["desbordes_nuevos_esperados"]
            fila["coste_total_segun_sensores"] = ks["coste_total_esperado"]
        filas.append(fila)
    return filas


def comparar(e2_est: pd.DataFrame, e1: escenario1.Escenario1, soluciones: dict[str, Solucion]) -> dict[str, dict]:
    """Día del plan: estimación sin sensores frente a la lectura real de las 06:00 y frente al
    nivel filtrado del escenario 1. Ninguno es la verdad exacta: la lectura tiene ±4 puntos de
    error y se satura en 100; el filtro es una estimación que combina todas las lecturas."""
    salida = {}
    for tipo, s2 in soluciones.items():
        s1 = e1.soluciones[tipo]
        a, b = set(s1.visitados), set(s2.visitados)
        x = e2_est[e2_est["tipo"] == tipo]
        n1 = e1.contenedores.loc[x.index, "nivel"]
        lectura = e1.contenedores.loc[x.index, "lectura"].dropna()
        dif = x.loc[lectura.index, "nivel"] - lectura
        salida[tipo] = {
            "lecturas_disponibles": int(len(lectura)), "contenedores": int(len(x)),
            "error_medio_nivel_vs_lectura": float(dif.abs().mean()),
            "sesgo_nivel_vs_lectura": float(dif.mean()),
            "error_medio_nivel_vs_sensores": float((x["nivel"] - n1).abs().mean()),
            "sesgo_nivel_vs_sensores": float((x["nivel"] - n1).mean()),
            "en_ambos": sorted(a & b),
            "solo_con_sensores": sorted(a - b),
            "solo_sin_sensores": sorted(b - a),
            "p_no_sensores_de_los_que_deja": {i: float(e1.contenedores.at[i, "p_no"]) for i in sorted(a - b)},
        }
    return salida


def factores_mensuales(m: historico.Modelo) -> list[float]:
    fechas = pd.date_range("2025-01-01", "2025-12-31", freq="D")
    f = pd.Series(historico._estacional(m.esp, m.estacional, fechas), index=fechas)
    return [float(v) for v in f.groupby(f.index.month).mean()]


def ejecutar(datos: Datos, cfg: Config, e1: escenario1.Escenario1 | None = None) -> Escenario2:
    res = historico.ejecutar(datos.historico, datos.contenedores, datos.distancias, cfg)
    est = res.estimaciones
    est_s = e1.contenedores if e1 is not None else None
    riesgo = cfg.escenario2.riesgo_max
    soluciones, kpis, kpis_s, hojas, curva, problemas, cargas = {}, {}, {}, {}, [], {}, {}
    for tipo, residuo in cfg.residuos.items():
        dist = distribucion_historico(res, tipo, cfg)
        p = escenario1.crear_problema(est, datos, residuo, cfg, riesgo)
        rc = escenario1.resolver(p, residuo, cfg, dist)
        soluciones[tipo], problemas[tipo], cargas[tipo] = rc.solucion, rc.problema, rc
        r_h = riesgo_historico(res, tipo, cfg)
        r_s = escenario1.riesgo_sensores(e1.estimacion, tipo, cfg) if e1 is not None and e1.estimacion else None
        kpis[tipo] = escenario1.indicadores(rc.solucion, est, residuo, rc, r_h)
        if est_s is not None:
            kpis_s[tipo] = escenario1.indicadores(rc.solucion, est_s, residuo, riesgo=r_s)
        hojas[tipo] = escenario1.hoja_de_ruta(rc.solucion, rc.problema, datos, est, rc)
        curva += curva_riesgo(est, datos, residuo, cfg, est_s, rc, dist, r_h, r_s)

    sensores, por_contenedor = validar_con_sensores(res, datos, cfg)
    errores_kg = res.validacion_recogidas.assign(err=lambda d: (d["kg_previstos"] - d["kg"]).abs()).groupby("id").agg(
        error_kg_validacion=("err", "mean"), recogidas_validacion=("err", "size"))
    tasa_hist = (datos.historico["estado_observado"] == historico.DESBORDADO).groupby(datos.historico["id"]).mean()

    tabla = datos.contenedores[["tipo", "barrio", "ubicacion", "lat", "lon", "zona_restringida"]].join(
        est.drop(columns="tipo"))
    viaje_de = {i: k for s in soluciones.values() for k, v in enumerate(s.viajes, 1) for i in v}
    obligatorios = {i for s in soluciones.values() for i in s.obligatorios}
    aplazados = {i for s in soluciones.values() for i in s.aplazados}
    tabla["decision"] = [
        "aplazado" if i in aplazados else
        "obligatorio" if i in viaje_de and i in obligatorios else
        "opcional" if i in viaje_de else "no se recoge"
        for i in tabla.index
    ]
    tabla["viaje"] = [viaje_de.get(i, "") for i in tabla.index]
    tabla["frecuencia_desborde_historica"] = tasa_hist.reindex(tabla.index)
    tabla = tabla.join(errores_kg).join(por_contenedor)
    if e1 is not None:
        tabla["nivel_con_sensores"] = e1.contenedores["nivel"]
        tabla["lectura_sensor"] = e1.contenedores["lectura"]
        tabla["decision_con_sensores"] = e1.contenedores["decision"]
    return Escenario2(
        fecha=cfg.fecha_plan, riesgo_max=riesgo, estimacion=res, contenedores=tabla, soluciones=soluciones,
        indicadores=kpis, indicadores_sensores=kpis_s, hojas=hojas, curva=pd.DataFrame(curva),
        sensores=sensores, sensores_por_contenedor=por_contenedor,
        comparacion=comparar(est, e1, soluciones) if e1 is not None else {},
        problemas=problemas, cargas=cargas,
        correlacion_contenedores=carga.correlacion_recogidas(res.validacion_recogidas),
    )


# --- informe --------------------------------------------------------------------------------

def _num(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(x: float, d: int = 0) -> str:
    return _num(100 * x, d) + " %"


def informe(r: Escenario2) -> str:
    res = r.estimacion
    tipos = list(r.indicadores)
    L = [f"# Escenario 2 (sin sensores): ruta del {r.fecha}", ""]
    L += ["Llenado estimado solo con el histórico de recogidas; las lecturas solo se usan para medir. "
          f"Riesgo máximo: {_pct(r.riesgo_max)}, el mismo que con sensores.", ""]

    L += ["## Modelo", "", "Elección por verosimilitud predictiva media en may-ago 2026 (ajuste hasta el 30/04):", "",
          "| Residuo | Modelo | Parámetros | Log-verosimilitud media | Elegido |", "|---|---|---:|---:|:---:|"]
    for _, f in res.seleccion.iterrows():
        L.append(f"| {f['tipo']} | {f['modelo']} | {f['parametros']} | {_num(f['logver_prueba_media'], 3)} | "
                 f"{'sí' if f['elegido'] else ''} |")
    L += ["", "| | " + " | ".join(tipos) + " |", "|---|" + "---:|" * len(tipos)]
    ms = [res.modelos[t] for t in tipos]
    L.append("| CV de lo depositado en 14 días | " + " | ".join(_num(m.cv(14), 2) for m in ms) + " |")
    L.append("| CV en 28 días | " + " | ".join(_num(m.cv(28), 2) for m in ms) + " |")
    L.append("| Tendencia anual | " + " | ".join(_pct(np.exp(m.beta) - 1, 1) for m in ms) + " |")
    L.append("| Dispersión de ritmos entre contenedores (log) | " + " | ".join(_num(m.tau, 2) for m in ms) + " |")
    L += ["", "Factor de cada mes (media 1):", "", "| | " + " | ".join(MESES) + " |", "|---|" + "---:|" * 12]
    for t, m in zip(tipos, ms):
        L.append(f"| {t} | " + " | ".join(_num(v, 2) for v in factores_mensuales(m)) + " |")

    L += ["", "## Validación (ajuste hasta el 31/08, recogidas posteriores)", "",
          "| | " + " | ".join(tipos) + " |", "|---|" + "---:|" * len(tipos)]
    v = [res.validacion[t] for t in tipos]
    filas = [
        ("Recogidas", lambda x: str(x["recogidas"])),
        ("Error medio de los kg", lambda x: _num(x["error_medio_kg"], 1)),
        ("Ídem, kg medios por día × días", lambda x: _num(x["error_medio_kg_ingenuo"], 1)),
        ("Desbordes observados / previstos", lambda x: f"{x['desbordes_observados']} / {_num(x['desbordes_previstos'], 1)}"),
        ("Anticipados con el 7 %", lambda x: f"{x['anticipados']} de {x['desbordes_observados']}"),
        ("Falsas alarmas con el 7 %", lambda x: f"{x['falsas_alarmas']} de {x['sin_desborde']}"),
        ("Anticipados / falsas alarmas, regla ingenua", lambda x: f"{x['anticipados_ingenuo']} / {x['falsas_alarmas_ingenuo']}"),
        ("Brier (ingenua)", lambda x: f"{_num(x['brier'], 3)} ({_num(x['brier_ingenuo'], 3)})"),
        ("Recogidas con kg conocidos (pesadas o desbordadas)", lambda x: str(x["cobertura_casos"])),
        ("… dentro del intervalo del 80 % / 50 %", lambda x: f"{_pct(x['cobertura_80'])} / {_pct(x['cobertura_50'])}"),
        ("… del 80 %: desbordadas / resto",
         lambda x: f"{_pct(x['cobertura_80_desbordados'])} / {_pct(x['cobertura_80_resto'])}"),
    ]
    for nombre, f in filas:
        L.append(f"| {nombre} | " + " | ".join(f(x) for x in v) + " |")
    L += ["", "Regla ingenua: kg medios por día del contenedor; avisa si se desbordó en más del 7 % de sus recogidas.", ""]

    if r.sensores:
        L += ["## Comprobación con las lecturas de los sensores (mismo modelo, sin reajustar)", "",
              "| | " + " | ".join(tipos) + " |", "|---|" + "---:|" * len(tipos)]
        s = [r.sensores[t] for t in tipos]
        for nombre, f in [
            ("Días de ruta", lambda x: str(x["dias_de_ruta"])),
            ("Días hasta la siguiente ruta", lambda x: " o ".join(map(str, x["horizonte_dias"]))),
            ("Casos (contenedor sin recoger hasta la siguiente ruta)", lambda x: str(x["casos"])),
            ("No evaluables (falta la última lectura)", lambda x: str(x["no_evaluables"])),
            ("Error medio del nivel (puntos)", lambda x: _num(x["error_medio_nivel"], 1)),
            ("Ídem, regla ingenua", lambda x: _num(x["error_medio_nivel_ingenuo"], 1)),
            ("Llegaron a 100 antes de la siguiente ruta", lambda x: str(x["desbordes"])),
            ("… ya estaban a 100 el día de ruta / se llenaron después",
             lambda x: f"{x['llenos_al_origen']} / {x['llenados_nuevos']}"),
            ("Anticipados con el 7 %", lambda x: f"{x['anticipados']} de {x['desbordes']}"),
            ("Falsas alarmas con el 7 %", lambda x: f"{x['falsas_alarmas']} de {x['sin_desborde']}"),
            ("Anticipados / falsas alarmas, regla ingenua", lambda x: f"{x['anticipados_ingenuo']} / {x['falsas_alarmas_ingenuo']}"),
        ]:
            L.append(f"| {nombre} | " + " | ".join(f(x) for x in s) + " |")
        L.append("")

    if not res.canibalizacion.empty:
        L += ["## ¿Los contenedores nuevos restan carga a sus vecinos?", "",
              "| Nuevo | Alta | Días observados después | Vecinos (≤ 1 km) | Cambio vecinos | Cambio resto | Efecto | IC 95 % |",
              "|---|---|---:|---:|---:|---:|---:|---|"]
        for _, f in res.canibalizacion.iterrows():
            L.append(f"| {f['nuevo']} | {f['alta']} | {f['dias_despues']} | {f['n_vecinos']} | "
                     f"{_num(f['cambio_vecinos_pct'], 1)} % | "
                     f"{_num(f['cambio_resto_pct'], 1)} % | {_num(f['efecto_pct'], 1)} % | "
                     f"{_num(f['ic95_pct'][0], 0)} a {_num(f['ic95_pct'][1], 0)} % |")
        L += ["", "Análisis exploratorio: no se usa para ajustar el modelo. Un intervalo que cruza el 0 dice que "
              "no se detecta un efecto con estos datos, no que no lo haya.", ""]

    L += ["## Plan del día", "", "| Indicador | " + " | ".join(tipos) + " |", "|---|" + "---:|" * len(tipos)]
    k = [r.indicadores[t] for t in tipos]
    for nombre, f in [
        ("Contenedores recogidos", lambda x: str(x["contenedores"])),
        ("Viajes", lambda x: str(x["viajes"])),
        ("Km", lambda x: _num(x["km"], 1)),
        ("Hora de fin (descargado)", lambda x: x["hora_fin"]),
        ("Kg esperados", lambda x: _num(x["kg_esperados"])),
        ("Kg por viaje: esperados / percentil 95",
         lambda x: " · ".join(f"{_num(a)} / {_num(b)}" for a, b in zip(x["kg_esperados_por_viaje"], x["kg_p95_por_viaje"]))),
        ("Probabilidad de que un viaje no quepa (máx.)", lambda x: _pct(x["prob_exceso_max"], 1)),
        ("Coste de la ruta (€)", lambda x: _num(x["coste_ruta"], 2)),
        ("Desbordes nuevos esperados (modelo)", lambda x: _num(x["desbordes_nuevos_esperados"], 2)),
        ("Coste total esperado (€)", lambda x: _num(x["coste_total_esperado"], 2)),
        ("Óptimo del modelo linealizado", lambda x: "sí" if x["optimo_modelo_linealizado"] else "no"),
        ("Riesgo de carga verificado (convolución)", lambda x: "sí" if x["riesgo_carga_verificado"] else "no"),
        ("Plan de carga", lambda x: x["metodo_carga"]),
    ]:
        L.append(f"| {nombre} | " + " | ".join(f(x) for x in k) + " |")
    if r.indicadores_sensores:
        ks = [r.indicadores_sensores[t] for t in tipos]
        L.append("| Desbordes nuevos esperados según los sensores | " + " | ".join(
            _num(x["desbordes_nuevos_esperados"], 2) for x in ks) + " |")
    L += escenario1.texto_avisos(r.indicadores)
    for t in tipos:
        L += ["", f"### {t}: viajes", ""]
        L += [f"- Viaje {j}: " + " → ".join(v) for j, v in enumerate(r.soluciones[t].viajes, 1)]

    if r.comparacion:
        L += ["", "## Frente al escenario 1 (con sensores)", ""]
        for t in tipos:
            c = r.comparacion[t]
            deja = ", ".join(f"{i} ({_pct(p)})" for i, p in c["p_no_sensores_de_los_que_deja"].items()) or "ninguno"
            L += [f"- **{t}**: error medio del nivel frente a la lectura de las 06:00 "
                  f"{_num(c['error_medio_nivel_vs_lectura'], 1)} puntos ({c['lecturas_disponibles']} de "
                  f"{c['contenedores']} lecturas; sesgo {_num(c['sesgo_nivel_vs_lectura'], 1)}) y frente al nivel "
                  f"filtrado con sensores {_num(c['error_medio_nivel_vs_sensores'], 1)}. "
                  f"Deja sin recoger (riesgo según sensores): {deja}. Recoge de más: "
                  f"{', '.join(c['solo_sin_sensores']) or 'ninguno'}."]

    L += ["", "## Curva de riesgo", "", "| Residuo | Riesgo máx. | Contenedores | Km | Ruta (€) | Desbordes (modelo) | "
          "Desbordes (sensores) | Total según sensores (€) |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for _, f in r.curva.iterrows():
        L.append(f"| {f['tipo']} | {_pct(f['riesgo_max'])} | {f['contenedores']} | {_num(f['km'], 1)} | "
                 f"{_num(f['coste_ruta'], 2)} | {_num(f['desbordes_nuevos_esperados'], 2)} | "
                 f"{_num(f.get('desbordes_nuevos_segun_sensores', float('nan')), 2)} | "
                 f"{_num(f.get('coste_total_segun_sensores', float('nan')), 2)} |")
    return "\n".join(L) + "\n"


def _json(x):
    if isinstance(x, dict):
        return {str(k): _json(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_json(v) for v in x]
    if isinstance(x, (np.floating, np.integer)):
        return x.item()
    if isinstance(x, pd.Timestamp):
        return x.date().isoformat()
    return x


def guardar(r: Escenario2, carpeta: Path) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    res = r.estimacion
    resumen = {
        "fecha": r.fecha, "riesgo_max": r.riesgo_max,
        "modelo": {t: {"especificacion": m.esp.nombre, "cv_14_dias": m.cv(14), "cv_28_dias": m.cv(28),
                       "a": m.a, "b": m.b, "tendencia_anual": float(np.exp(m.beta) - 1), "tau": m.tau,
                       "factores_mensuales": factores_mensuales(m), "grupos": m.grupos,
                       "ritmo_mediano_grupo": [float(v) for v in np.exp(m.mu)],
                       "bandas_estado": {"t1": m.bandas.t1, "t2": m.bandas.t2, "escala": m.bandas.escala}}
                   for t, m in res.modelos.items()},
        "validacion": res.validacion, "comprobacion_sensores": r.sensores,
        "indicadores": r.indicadores, "indicadores_segun_sensores": r.indicadores_sensores,
        "viajes": {t: s.viajes for t, s in r.soluciones.items()},
        "comparacion_escenario1": r.comparacion,
        "correlacion_recogidas_entre_contenedores": r.correlacion_contenedores,
        "canibalizacion": res.canibalizacion.to_dict("records"),
    }
    (carpeta / "resumen.json").write_text(json.dumps(_json(resumen), ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8", newline="\n")
    (carpeta / "informe.md").write_text(informe(r), encoding="utf-8", newline="\n")
    csv = {"lineterminator": "\n"}
    r.contenedores.round(4).to_csv(carpeta / "contenedores.csv", index_label="id", **csv)
    r.curva.round(4).to_csv(carpeta / "curva_riesgo.csv", index=False, **csv)
    res.seleccion.round(4).to_csv(carpeta / "seleccion_modelo.csv", index=False, **csv)
    res.validacion_recogidas.assign(fecha=res.validacion_recogidas["fecha"].dt.date).round(4).to_csv(
        carpeta / "validacion_recogidas.csv", index=False, **csv)
    for t, h in r.hojas.items():
        h.to_csv(carpeta / f"hoja_de_ruta_{t}.csv", index=False, **csv)
