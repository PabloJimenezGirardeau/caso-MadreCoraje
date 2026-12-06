"""Paso 3. Escenario 1: ruta del día de planificación con las lecturas de los sensores."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from . import carga, sensores
from .config import Config, Residuo, a_hora
from .datos import BASE, Datos
from .rutas.cpsat import resolver_exacto
from .rutas.problema import Candidato, Problema, Solucion


@dataclass
class Escenario1:
    fecha: str
    riesgo_max: float
    parametros: dict
    contenedores: pd.DataFrame
    soluciones: dict[str, Solucion]
    alternativas: dict[str, Solucion]   # solo coste: se recogen los ya desbordados y nada más obliga
    indicadores: dict[str, dict]
    indicadores_alternativa: dict[str, dict]
    hojas: dict[str, pd.DataFrame]
    validacion: dict
    problemas: dict[str, Problema]             # con la carga útil equivalente con que se resolvió
    cargas: dict[str, carga.ResultadoCarga]
    cargas_alternativa: dict[str, carga.ResultadoCarga]
    correlacion_contenedores: dict[str, float]
    estimacion: sensores.ResultadoSensores | None = None   # filtro del día (lo reutiliza el paso 5)


def crear_problema(est: pd.DataFrame, datos: Datos, residuo: Residuo, cfg: Config,
                   riesgo_max: float, rho: float = 0.0) -> Problema:
    """Problema del día. La carga entra con los pesos equivalentes de `carga`: así cada viaje
    cumple P(kg > carga útil) ≤ riesgo_carga_viaje (con la aproximación normal de la suma)."""
    cont = datos.contenedores
    e = est[est["tipo"] == residuo.tipo]
    eq = carga.equivalencia(e["kg_esperado"], e["kg_desv"], residuo.carga_util_kg,
                            cfg.planificacion.riesgo_carga_viaje, rho)
    candidatos = tuple(
        Candidato(
            id=i, kg=eq.peso(float(x.kg_esperado), float(x.kg_desv)), prob=float(x.p_evitable),
            dias_hasta_lleno=float(x.dias_hasta_lleno), restringido=bool(cont.at[i, "restringida"]),
            prob_servicio=float(x.p_no), kg_esperado=float(x.kg_esperado),
        )
        for i, x in e.iterrows()
    )
    return Problema(replace(residuo, carga_util_kg=eq.carga_util_eq), cfg.jornada, candidatos,
                    datos.distancias, riesgo_max)


def resolver(p: Problema, residuo: Residuo, cfg: Config, distribucion: carga.Distribucion,
             resolutor=resolver_exacto, rho: float = 0.0) -> carga.ResultadoCarga:
    """Ruta del día con la carga de cada viaje comprobada a la hora real de llegada."""
    return carga.resolver(p, resolutor, distribucion, residuo.capacidad_contenedor_kg,
                          residuo.carga_util_kg, cfg.planificacion.riesgo_carga_viaje, rho=rho)


def distribucion_sensores(sens: sensores.ResultadoSensores, tipo: str, cfg: Config) -> carga.Distribucion:
    memoria: dict = {}

    def f(i: str, minuto: float) -> np.ndarray:
        clave = (i, math.ceil(minuto - 1e-9))     # siempre el mismo instante: el minuto siguiente (más lleno)
        if clave not in memoria:
            horas = (clave[1] - cfg.planificacion.hora_lectura) / 60.0
            memoria[clave] = sensores.distribucion_llegada(sens.ajustes[tipo], i, sens.fecha, horas)
        return memoria[clave]
    return f


def solo_coste(p: Problema, est: pd.DataFrame) -> Problema:
    """Alternativa con la que se compara el riesgo máximo: solo son obligatorios los que
    probablemente ya se han desbordado; el resto se recoge únicamente si compensa en coste."""
    return replace(p, riesgo_max=0.5, contenedores=tuple(
        replace(c, prob_servicio=float(est.at[c.id, "p_ya"])) for c in p.contenedores))


RiesgoLlegada = Callable[[str, float], tuple[float, float]]
# (contenedor, minuto de llegada) → (prob. de desbordarse antes de que llegue el camión,
#                                     prob. de volver a llenarse antes de la siguiente ruta)


def riesgo_sensores(sens: sensores.ResultadoSensores, tipo: str, cfg: Config) -> RiesgoLlegada:
    """Riesgo de desborde de un contenedor recogido, a su hora real de llegada (modelo del escenario 1)."""
    aj, est = sens.ajustes[tipo], sens.estimaciones
    horizonte = float(est.loc[est["tipo"] == tipo, "horizonte_h"].iloc[0])

    def f(i: str, minuto: float) -> tuple[float, float]:
        e = sensores.estimar_contenedor(aj, i, np.nan, sens.fecha, horizonte,
                                        (minuto - cfg.planificacion.hora_lectura) / 60.0, 1.0)
        return e.p_antes, e.p_relleno
    return f


def indicadores(s: Solucion, est: pd.DataFrame, residuo: Residuo, rc: carga.ResultadoCarga | None = None,
                riesgo: RiesgoLlegada | None = None) -> dict:
    """Indicadores del día. Los desbordes ya ocurridos se cuentan aparte: no se pueden evitar.

    La selección se hace con la hora nominal de llegada (antes de tener la ruta no hay otra); con
    `riesgo`, los desbordes de los recogidos se evalúan después a la hora real de cada parada."""
    e = est[est["tipo"] == residuo.tipo]
    dentro = e.index.isin(s.visitados)
    no_recogidos = float((e.loc[~dentro, "p_no"] - e.loc[~dentro, "p_ya"]).sum())
    nominal = no_recogidos + float(e.loc[dentro, "p_si"].sum())
    if riesgo is not None:
        partes = [riesgo(x.id, x.llegada) for x in s.plan.paradas]
        antes, tras = sum(a for a, _ in partes), sum(b for _, b in partes)
        nuevos = no_recogidos + sum(min(1.0, a + b) for a, b in partes)
    else:
        antes = float(e.loc[dentro, "p_antes"].sum()) if "p_antes" in e else float("nan")
        tras = float(e.loc[dentro, "p_relleno"].sum()) if "p_relleno" in e else float("nan")
        nuevos = nominal
    cargas = rc.resumen() if rc is not None else {}
    return {
        "contenedores": len(s.visitados),
        "viajes": len(s.viajes),
        "km": s.plan.km,
        "hora_fin": a_hora(s.plan.fin),
        "horas": s.plan.horas,
        "kg_esperados": (sum(rc.kg_llegada.values()) if rc is not None
                         else float(e.loc[dentro, "kg_esperado"].sum())),
        **cargas,
        "coste_km": s.plan.coste_km,
        "coste_conductor": s.plan.coste_conductor,
        "coste_ruta": s.plan.coste,
        "desbordes_ya_ocurridos": float(e["p_ya"].sum()),
        "desbordes_nuevos_esperados": nuevos,
        "desbordes_no_recogidos": no_recogidos,          # de los que hoy no se recogen
        "desbordes_antes_de_llegar": antes,              # recogidos, pero llenos antes de llegar el camión
        "desbordes_tras_vaciar": tras,                   # recogidos que vuelven a llenarse antes de la siguiente ruta
        "desbordes_nuevos_hora_nominal": nominal,
        "criterio_temporal": "hora real de llegada" if riesgo is not None else "hora nominal",
        "coste_desbordes_esperado": nuevos * residuo.coste_desborde_eur,
        "coste_total_esperado": s.plan.coste + nuevos * residuo.coste_desborde_eur,
        "obligatorios": s.obligatorios,
        "opcionales": s.opcionales,
        "aplazados": s.aplazados,
        # Garantías, por separado: el solver certifica el óptimo del problema linealizado (pesos
        # equivalentes); el riesgo de carga se verifica después con la convolución.
        "estado": s.estado,
        "optimo_modelo_linealizado": s.optimo,
        "gap_modelo_linealizado_eur": max(0.0, s.objetivo - s.cota) if s.cota > float("-inf") else None,
        "horarios_validos": not s.fallos,
        "avisos": list(s.avisos) + (list(rc.avisos) if rc is not None else []),
    }


def hoja_de_ruta(s: Solucion, p: Problema, datos: Datos, est: pd.DataFrame,
                 rc: carga.ResultadoCarga | None = None) -> pd.DataFrame:
    """Lo que lleva el conductor: orden, contenedor, hora de llegada, kg esperados a esa hora,
    carga acumulada en el vehículo y, en cada descarga, el margen que queda y el riesgo de no caber."""
    cont, dist, j = datos.contenedores, datos.distancias, p.jornada
    filas, orden = [], 0
    paradas = iter(s.plan.paradas)
    for k, viaje in enumerate(s.viajes, start=1):
        ultima, acumulada = None, 0.0
        for _ in viaje:
            x = next(paradas)
            orden += 1
            e = est.loc[x.id]
            kg = rc.kg_llegada[x.id] if rc is not None else float(e.kg_esperado)
            acumulada += kg
            filas.append({
                "orden": orden, "viaje": k, "contenedor": x.id, "barrio": cont.at[x.id, "barrio"],
                "ubicacion": cont.at[x.id, "ubicacion"], "hora_llegada": a_hora(x.llegada),
                "kg_esperados": round(kg, 1), "carga_acumulada_kg": round(acumulada, 1),
                "nivel_estimado_pct": round(float(e.nivel), 1),
                "motivo": "obligatorio" if x.id in s.obligatorios else "opcional",
                "zona_centro": "sí" if x.id in datos.restringidos else "",
                "plan_carga": "", "kg_p95_viaje": "", "margen_kg": "", "prob_no_cabe": "",
            })
            ultima = x
        llegada = ultima.salida + j.minutos(float(dist.at[ultima.id, BASE]))
        v = rc.viajes[k - 1] if rc is not None else None
        filas.append({
            "orden": "", "viaje": k, "contenedor": BASE, "barrio": "Guadalcacín",
            "ubicacion": "descarga en la base", "hora_llegada": a_hora(llegada),
            "kg_esperados": round(acumulada, 1), "carga_acumulada_kg": round(acumulada, 1),
            "nivel_estimado_pct": "", "motivo": "", "zona_centro": "",
            "plan_carga": rc.metodo if rc is not None else "",
            "kg_p95_viaje": round(v.kg_p95, 1) if v else "",
            "margen_kg": round(rc.carga_util - v.kg_p95, 1) if v else "",
            "prob_no_cabe": round(v.prob_exceso, 4) if v else "",
        })
    return pd.DataFrame(filas)


def ejecutar(datos: Datos, cfg: Config) -> Escenario1:
    sens = sensores.estimar(datos, cfg)
    est = sens.estimaciones
    riesgo = cfg.escenario1.riesgo_max
    soluciones, alternativas, kpis, kpis_alt, hojas, problemas, cargas, cargas_alt = {}, {}, {}, {}, {}, {}, {}, {}
    for tipo, residuo in cfg.residuos.items():
        dist = distribucion_sensores(sens, tipo, cfg)
        p = crear_problema(est, datos, residuo, cfg, riesgo)
        rc = resolver(p, residuo, cfg, dist)
        alt = resolver(solo_coste(p, est), residuo, cfg, dist)
        riesgo_lleg = riesgo_sensores(sens, tipo, cfg)
        soluciones[tipo], alternativas[tipo], problemas[tipo] = rc.solucion, alt.solucion, rc.problema
        cargas[tipo], cargas_alt[tipo] = rc, alt
        kpis[tipo] = indicadores(rc.solucion, est, residuo, rc, riesgo_lleg)
        kpis_alt[tipo] = indicadores(alt.solucion, est, residuo, alt, riesgo_lleg)
        hojas[tipo] = hoja_de_ruta(rc.solucion, rc.problema, datos, est, rc)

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
    parametros = {
        "sigma_sensor_puntos": sens.sigma,
        **{f"{t}_cv_deposito": aj.cv for t, aj in sens.ajustes.items()},
        **{f"{t}_factor_fin_de_semana": float(aj.dias[5] / aj.dias[0]) for t, aj in sens.ajustes.items()},
        **{f"{t}_horizonte_horas": float(est.loc[est["tipo"] == t, "horizonte_h"].iloc[0])
           for t in cfg.residuos},
        "riesgo_carga_viaje": cfg.planificacion.riesgo_carga_viaje,
        "horas_hasta_recogida": cfg.planificacion.horas_hasta_recogida,
    }
    return Escenario1(
        fecha=cfg.fecha_plan, riesgo_max=riesgo, parametros=parametros, contenedores=tabla,
        soluciones=soluciones, alternativas=alternativas, indicadores=kpis,
        indicadores_alternativa=kpis_alt, hojas=hojas, validacion=sensores.validar(datos, cfg),
        problemas=problemas, cargas=cargas, cargas_alternativa=cargas_alt,
        correlacion_contenedores=carga.correlacion_subidas_sensores(datos.lecturas, datos.historico),
        estimacion=sens,
    )


def texto_avisos(indicadores: dict[str, dict]) -> list[str]:
    """Avisos del motor y del plan de carga (respaldo físico, aplazados): nunca se callan."""
    avisos = [f"- **{t}**: {a}" for t, k in indicadores.items() for a in k.get("avisos", [])]
    return ["", "**Avisos:**", ""] + avisos if avisos else []


def _num(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def informe(r: Escenario1) -> str:
    nombres = {"TEX": "Textil", "ACE": "Aceite"}
    lineas = [
        f"# Escenario 1 (con sensores): ruta del {r.fecha}",
        "",
        f"Riesgo máximo: {_num(100 * r.riesgo_max)} %. Se recoge todo contenedor con más probabilidad "
        "que esa de desbordarse antes de la siguiente ruta (ver docs/escenario1.md).",
        "",
        "| Indicador | Textil | Aceite |",
        "|---|---:|---:|",
    ]
    filas = [
        ("Contenedores recogidos", lambda k: str(k["contenedores"])),
        ("Viajes", lambda k: str(k["viajes"])),
        ("Km", lambda k: _num(k["km"], 1)),
        ("Hora de fin (descargado)", lambda k: k["hora_fin"]),
        ("Kg esperados", lambda k: _num(k["kg_esperados"])),
        ("Kg por viaje: esperados / percentil 95",
         lambda k: " · ".join(f"{_num(a)} / {_num(b)}" for a, b in zip(k["kg_esperados_por_viaje"], k["kg_p95_por_viaje"]))),
        ("Probabilidad de que un viaje no quepa (máx.)", lambda k: _num(100 * k["prob_exceso_max"], 1) + " %"),
        ("Coste de la ruta (€)", lambda k: _num(k["coste_ruta"], 2)),
        ("Desbordes ya ocurridos a las 06:00", lambda k: _num(k["desbordes_ya_ocurridos"], 2)),
        ("Desbordes nuevos esperados", lambda k: _num(k["desbordes_nuevos_esperados"], 2)),
        ("Coste total esperado (€)", lambda k: _num(k["coste_total_esperado"], 2)),
        ("Óptimo del modelo linealizado", lambda k: "sí" if k["optimo_modelo_linealizado"] else "no"),
        ("Riesgo de carga verificado (convolución)", lambda k: "sí" if k["riesgo_carga_verificado"] else "no"),
        ("Plan de carga", lambda k: k["metodo_carga"]),
        ("Aplazados", lambda k: ", ".join(k["aplazados"]) or "ninguno"),
    ]
    for titulo, f in filas:
        lineas.append(f"| {titulo} | {f(r.indicadores['TEX'])} | {f(r.indicadores['ACE'])} |")
    lineas += texto_avisos(r.indicadores)
    for tipo, s in r.soluciones.items():
        lineas += ["", f"## {nombres[tipo]}: viajes", ""]
        for k, v in enumerate(s.viajes, 1):
            lineas.append(f"- Viaje {k}: " + " → ".join(v))
        a = r.indicadores_alternativa[tipo]
        k = r.indicadores[tipo]
        lineas += [
            "",
            f"Recogiendo solo los ya desbordados y lo que compense en coste se recogerían {a['contenedores']} contenedores, con un coste total "
            f"esperado de {_num(a['coste_total_esperado'], 2)} € y {_num(a['desbordes_nuevos_esperados'], 2)} "
            f"desbordes nuevos esperados. Con el riesgo máximo: {_num(k['coste_total_esperado'], 2)} € y "
            f"{_num(k['desbordes_nuevos_esperados'], 2)}.",
        ]
    lineas += ["", "## Validación (ajuste hasta el corte, predicción después)", "",
               "| | Textil | Aceite |", "|---|---:|---:|"]
    v = r.validacion
    for titulo, f in [
        ("Horizonte (días hasta la siguiente ruta)", lambda x: " o ".join(map(str, x["horizonte_dias"]))),
        ("Días de ruta evaluados", lambda x: str(x["dias_de_ruta"])),
        ("Predicciones", lambda x: str(x["predicciones"])),
        ("Error medio del nivel (puntos)", lambda x: _num(x["error_medio_puntos"], 2)),
        ("Ídem, última lectura + subida media", lambda x: _num(x["error_medio_puntos_ingenuo"], 2)),
        ("Llenados observados", lambda x: str(x["llenas_observadas"])),
        ("Anticipados con el 7 %", lambda x: str(x["llenas_anticipadas"])),
        ("Falsas alarmas con el 7 %", lambda x: str(x["falsas_alarmas"])),
        ("Anticipados con la regla ingenua", lambda x: str(x["llenas_anticipadas_ingenuo"])),
        ("Error medio de los kg al recoger", lambda x: _num(x["error_medio_kg"], 1)),
    ]:
        lineas.append(f"| {titulo} | {f(v['TEX'])} | {f(v['ACE'])} |")
    return "\n".join(lineas) + "\n"


def guardar(r: Escenario1, carpeta: Path) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    resumen = {
        "fecha": r.fecha, "riesgo_max": r.riesgo_max, "parametros": r.parametros,
        "indicadores": r.indicadores, "indicadores_solo_coste": r.indicadores_alternativa,
        "viajes": {t: s.viajes for t, s in r.soluciones.items()}, "validacion": r.validacion,
        "correlacion_subidas_entre_contenedores": r.correlacion_contenedores,
    }
    (carpeta / "resumen.json").write_text(
        json.dumps(resumen, ensure_ascii=False, indent=2, default=float) + "\n",
        encoding="utf-8", newline="\n")
    (carpeta / "informe.md").write_text(informe(r), encoding="utf-8", newline="\n")
    r.contenedores.to_csv(carpeta / "contenedores.csv", float_format="%.4f", lineterminator="\n",
                          index_label="id")
    for tipo, hoja in r.hojas.items():
        hoja.to_csv(carpeta / f"hoja_de_ruta_{tipo}.csv", index=False, lineterminator="\n")
