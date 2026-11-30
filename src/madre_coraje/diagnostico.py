"""Paso 1. Diagnóstico de la política actual de rutas fijas (pregunta 1 del caso).

Los km no figuran en el histórico. Cada día de ruta se reconstruye de dos maneras:

* realista: el conductor sigue siempre el mismo orden dentro del sector y vuelve a
  descargar cuando no le cabe el siguiente contenedor;
* mínima: la ruta más barata posible conociendo los pesos de antemano (cota inferior).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .config import Config, Residuo, a_hora
from .datos import BASE, Datos
from .rutas.exacto import CiclosOptimos, repartir_en_viajes, viajes_orden_fijo
from .rutas.plan import construir_plan, validar_plan

N_PEORES = 10


@dataclass
class Diagnostico:
    anio: int
    indicadores: dict[str, dict]
    desequilibrio: dict[str, dict]
    dias: pd.DataFrame
    contenedores: pd.DataFrame
    meses: pd.DataFrame


def completar_pesos(visitas: pd.DataFrame) -> pd.DataFrame:
    """Estima los pesos que no registró la báscula.

    Se usa la media del mismo contenedor en el mismo estado observado y, si no hay
    ninguna visita así, la del tipo de residuo en ese estado.
    """
    visitas = visitas.copy()
    propia = visitas.groupby(["id", "estado_observado"])["kg_recogidos"].transform("mean")
    general = visitas.groupby(["tipo", "estado_observado"])["kg_recogidos"].transform("mean")
    visitas["peso_estimado"] = visitas["kg_recogidos"].isna()
    visitas["kg"] = visitas["kg_recogidos"].fillna(propia).fillna(general)
    return visitas


def orden_sector(datos: Datos, sector: str) -> list[str]:
    """Orden fijo del sector: el ciclo más corto por todos sus contenedores."""
    ids = list(datos.contenedores.index[datos.contenedores["sector_actual"] == sector])
    ciclos = CiclosOptimos(ids, datos.distancias, BASE)
    return ciclos.orden((1 << len(ids)) - 1)


def _rutas_realistas(dias: list[tuple], orden: list[str], datos: Datos, residuo: Residuo,
                     cfg: Config) -> list[dict]:
    filas = []
    for fecha, kg in dias:
        viajes = viajes_orden_fijo([i for i in orden if i in kg], kg, residuo.carga_util_kg)
        plan = construir_plan(viajes, kg, datos.distancias, residuo, cfg.jornada)
        fallos = validar_plan(plan, kg, datos.distancias, datos.restringidos, residuo, cfg.jornada)
        filas.append({
            "fecha": fecha, "viajes": len(viajes), "km": plan.km, "horas": plan.horas,
            "fin": a_hora(plan.fin), "coste": plan.coste, "fallos": fallos,
        })
    return filas


def reconstruir_sector(visitas: pd.DataFrame, sector: str, datos: Datos, residuo: Residuo,
                       cfg: Config) -> pd.DataFrame:
    """Una fila por día de ruta del sector, con la ruta realista y la mínima."""
    dias = [(fecha, dict(zip(g["id"], g["kg"]))) for fecha, g in visitas.groupby("fecha")]

    # El sector se puede recorrer en los dos sentidos: se toma el que mejor respeta la
    # ventana del Centro y, en igualdad, el que hace menos km en el año.
    orden = orden_sector(datos, sector)
    candidatos = [_rutas_realistas(dias, o, datos, residuo, cfg) for o in (orden, orden[::-1])]
    realistas = min(
        candidatos,
        key=lambda filas: (sum(len(f["fallos"]) for f in filas), sum(f["km"] for f in filas)),
    )

    eur_km = residuo.coste_eur_km + cfg.jornada.conductor_eur_h / cfg.jornada.velocidad_kmh
    eur_viaje = residuo.min_descarga / 60.0 * cfg.jornada.conductor_eur_h
    cache: dict[tuple, CiclosOptimos] = {}
    filas = []
    for (fecha, kg), real in zip(dias, realistas):
        clave = tuple(sorted(kg))
        if clave not in cache:
            cache[clave] = CiclosOptimos(clave, datos.distancias, BASE)
        viajes = repartir_en_viajes(cache[clave], kg, residuo.carga_util_kg, eur_km, eur_viaje)
        minima = construir_plan(viajes, kg, datos.distancias, residuo, cfg.jornada)
        filas.append({
            "fecha": fecha, "tipo": residuo.tipo, "sector": sector,
            "contenedores": len(kg), "kg": sum(kg.values()),
            "viajes": real["viajes"], "km": real["km"], "horas": real["horas"],
            "fin": real["fin"], "coste": real["coste"], "fallos": "; ".join(real["fallos"]),
            "viajes_min": len(viajes), "km_min": minima.km, "horas_min": minima.horas,
            "coste_min": minima.coste,
        })
    return pd.DataFrame(filas)


def calcular_indicadores(visitas: pd.DataFrame, dias: pd.DataFrame, residuo: Residuo) -> dict:
    estados = visitas["estado_observado"].value_counts()
    n = len(visitas)
    desbordes = int(estados.get("desbordado", 0))
    kg = float(visitas["kg"].sum())
    coste = float(dias["coste"].sum())
    coste_min = float(dias["coste_min"].sum())
    coste_desbordes = desbordes * residuo.coste_desborde_eur
    return {
        "visitas": n,
        "dias_de_ruta": int(visitas["fecha"].nunique()),
        "kg_pesados": float(visitas["kg_recogidos"].sum()),
        "visitas_sin_peso": int(visitas["peso_estimado"].sum()),
        "kg": kg,
        "casi_vacios": int(estados.get("casi vacío", 0)),
        "pct_casi_vacios": 100.0 * estados.get("casi vacío", 0) / n,
        "pct_medios": 100.0 * estados.get("medio", 0) / n,
        "pct_llenos": 100.0 * estados.get("lleno", 0) / n,
        "desbordes": desbordes,
        "pct_desbordes": 100.0 * desbordes / n,
        "viajes": int(dias["viajes"].sum()),
        "dias_con_mas_de_un_viaje": int((dias["viajes"] > 1).sum()),
        "km": float(dias["km"].sum()),
        "km_min": float(dias["km_min"].sum()),
        "horas": float(dias["horas"].sum()),
        "horas_max_dia": float(dias["horas"].max()),
        "coste_rutas": coste,
        "coste_rutas_min": coste_min,
        "coste_desbordes": coste_desbordes,
        "eur_kg": coste / kg,
        "eur_kg_min": coste_min / kg,
        "eur_kg_con_desbordes": (coste + coste_desbordes) / kg,
        "eur_kg_con_desbordes_min": (coste_min + coste_desbordes) / kg,
        "dias_con_incumplimientos": int((dias["fallos"] != "").sum()),
    }


def resumen_contenedores(visitas: pd.DataFrame, datos: Datos, cfg: Config) -> pd.DataFrame:
    v = visitas.assign(
        desborde=visitas["estado_observado"].eq("desbordado"),
        casi_vacio=visitas["estado_observado"].eq("casi vacío"),
        llenado=visitas["kg"] / visitas["tipo"].map(
            {t: r.capacidad_contenedor_kg for t, r in cfg.residuos.items()}
        ),
    )
    tabla = v.groupby("id").agg(
        visitas=("fecha", "size"), kg=("kg", "sum"), dias=("dias_desde_ultima", "sum"),
        llenado_medio=("llenado", "mean"), desbordes=("desborde", "sum"),
        casi_vacios=("casi_vacio", "sum"),
    )
    info = datos.contenedores[["tipo", "barrio", "ubicacion", "sector_actual", "capacidad_kg"]]
    tabla = info.join(tabla, how="inner")
    # Con desbordes, los kg recogidos son una cota inferior de lo depositado: el ritmo
    # real es mayor y el contenedor tarda en llenarse menos de lo que sale aquí.
    tabla["kg_dia_minimo"] = tabla["kg"] / tabla["dias"]
    tabla["dias_hasta_llenarse_max"] = tabla["capacidad_kg"] / tabla["kg_dia_minimo"]
    return tabla.reset_index()


def analizar_desequilibrio(visitas: pd.DataFrame, tabla: pd.DataFrame, residuo: Residuo) -> dict:
    """Cifras que explican por qué hay a la vez desbordes y visitas inútiles."""
    desborde = visitas["estado_observado"].eq("desbordado")
    vacio = visitas["estado_observado"].eq("casi vacío")
    largo = visitas["dias_desde_ultima"] > residuo.frecuencia_dias
    verano = visitas["fecha"].dt.month.isin([7, 8, 9])
    nunca = tabla[tabla["desbordes"] == 0]
    peores = tabla.nlargest(N_PEORES, "desbordes")
    return {
        "contenedores": len(tabla),
        "peores": list(peores["id"]),
        "desbordes_de_los_peores": int(peores["desbordes"].sum()),
        "pct_desbordes_de_los_peores": 100.0 * peores["desbordes"].sum() / desborde.sum(),
        "sin_desbordes": len(nunca),
        "sin_desbordes_visitas": int(nunca["visitas"].sum()),
        "sin_desbordes_pct_visitas": 100.0 * nunca["visitas"].sum() / len(visitas),
        "sin_desbordes_llenado_medio": 100.0 * float(nunca["llenado_medio"].mean()),
        "con_desbordes_y_casi_vacios": int(((tabla["desbordes"] > 0) & (tabla["casi_vacios"] > 0)).sum()),
        "dias_hasta_llenarse_min": float(tabla["dias_hasta_llenarse_max"].min()),
        "dias_hasta_llenarse_max": float(tabla["dias_hasta_llenarse_max"].max()),
        "casi_vacios_jul_sep": int((vacio & verano).sum()),
        "pct_casi_vacios_jul_sep": 100.0 * (vacio & verano).sum() / vacio.sum(),
        "visitas_intervalo_largo": int(largo.sum()),
        "pct_visitas_intervalo_largo": 100.0 * largo.mean(),
        "desbordes_intervalo_largo": int((largo & desborde).sum()),
        "pct_desbordes_intervalo_largo": 100.0 * (largo & desborde).sum() / desborde.sum(),
    }


def resumen_meses(visitas: pd.DataFrame) -> pd.DataFrame:
    v = visitas.assign(
        mes=visitas["fecha"].dt.month,
        desborde=visitas["estado_observado"].eq("desbordado"),
        casi_vacio=visitas["estado_observado"].eq("casi vacío"),
    )
    return v.groupby(["tipo", "mes"]).agg(
        visitas=("id", "size"), kg=("kg", "sum"),
        casi_vacios=("casi_vacio", "sum"), desbordes=("desborde", "sum"),
    ).reset_index()


def ejecutar(datos: Datos, cfg: Config) -> Diagnostico:
    h = datos.historico
    visitas = completar_pesos(h[h["fecha"].dt.year == cfg.anio_diagnostico])
    tabla = resumen_contenedores(visitas, datos, cfg)
    indicadores, desequilibrio, dias = {}, {}, []
    for tipo, residuo in cfg.residuos.items():
        v = visitas[visitas["tipo"] == tipo]
        d = pd.concat(
            [reconstruir_sector(g, s, datos, residuo, cfg) for s, g in v.groupby("sector_actual")],
            ignore_index=True,
        ).sort_values("fecha")
        dias.append(d)
        indicadores[tipo] = calcular_indicadores(v, d, residuo)
        desequilibrio[tipo] = analizar_desequilibrio(v, tabla[tabla["tipo"] == tipo], residuo)
    return Diagnostico(
        anio=cfg.anio_diagnostico, indicadores=indicadores, desequilibrio=desequilibrio,
        dias=pd.concat(dias, ignore_index=True), contenedores=tabla, meses=resumen_meses(visitas),
    )


def _num(x: float, decimales: int = 0) -> str:
    """Número con formato español: 1.234,5"""
    return f"{x:,.{decimales}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def informe(r: Diagnostico) -> str:
    """Informe en Markdown; todas sus cifras salen del cálculo."""
    tex, ace = r.indicadores["TEX"], r.indicadores["ACE"]

    def fila(titulo: str, formato) -> str:
        return f"| {titulo} | {formato(tex)} | {formato(ace)} |"

    lineas = [
        f"# Diagnóstico de las rutas fijas en {r.anio}",
        "",
        "| Indicador | Textil | Aceite |",
        "|---|---:|---:|",
        fila("Visitas", lambda i: _num(i["visitas"])),
        fila("Kg pesados", lambda i: _num(i["kg_pesados"])),
        fila("Visitas sin peso (kg estimados)",
             lambda i: f"{i['visitas_sin_peso']} ({_num(i['kg'] - i['kg_pesados'])})"),
        fila("Kg recogidos (completados)", lambda i: _num(i["kg"])),
        fila("Visitas a contenedores casi vacíos",
             lambda i: f"{i['casi_vacios']} ({_num(i['pct_casi_vacios'], 1)} %)"),
        fila("Desbordamientos", lambda i: f"{i['desbordes']} ({_num(i['pct_desbordes'], 1)} %)"),
        fila("Viajes", lambda i: _num(i["viajes"])),
        fila("Días de ruta (con más de un viaje)",
             lambda i: f"{i['dias_de_ruta']} ({i['dias_con_mas_de_un_viaje']})"),
        fila("Km, ruta realista", lambda i: _num(i["km"])),
        fila("Km, ruta mínima", lambda i: _num(i["km_min"])),
        fila("Jornada más larga (h)", lambda i: _num(i["horas_max_dia"], 1)),
        fila("Coste de rutas (€)", lambda i: _num(i["coste_rutas"])),
        fila("Coste de desbordamientos (€)", lambda i: _num(i["coste_desbordes"])),
        fila("€/kg, solo rutas", lambda i: _num(i["eur_kg"], 4)),
        fila("€/kg, con desbordamientos", lambda i: _num(i["eur_kg_con_desbordes"], 4)),
        fila("€/kg, solo rutas, ruta mínima", lambda i: _num(i["eur_kg_min"], 4)),
        fila("Días que incumplen alguna restricción", lambda i: str(i["dias_con_incumplimientos"])),
        "",
        "## Por qué hay a la vez desbordes y visitas inútiles",
        "",
    ]
    for tipo, nombre in (("TEX", "Textil"), ("ACE", "Aceite")):
        d, i = r.desequilibrio[tipo], r.indicadores[tipo]
        lineas += [
            f"**{nombre}**",
            "",
            f"- Los {len(d['peores'])} contenedores con más desbordes causan "
            f"{d['desbordes_de_los_peores']} de {i['desbordes']} "
            f"({_num(d['pct_desbordes_de_los_peores'])} %).",
            f"- {d['sin_desbordes']} de {d['contenedores']} no se desbordan nunca: se recogen de media "
            f"al {_num(d['sin_desbordes_llenado_medio'])} % y reciben el "
            f"{_num(d['sin_desbordes_pct_visitas'])} % de las visitas.",
            f"- Contenedores con desbordes y visitas casi vacías en el mismo año: "
            f"{d['con_desbordes_y_casi_vacios']}.",
            f"- Un contenedor tarda en llenarse entre menos de {_num(d['dias_hasta_llenarse_min'])} y "
            f"unos {_num(d['dias_hasta_llenarse_max'])} días, según cuál sea.",
            f"- El {_num(d['pct_casi_vacios_jul_sep'])} % de las visitas casi vacías son de julio a septiembre.",
            f"- Las visitas tras una ruta cancelada (intervalo más largo de lo normal) son el "
            f"{_num(d['pct_visitas_intervalo_largo'], 1)} % y concentran el "
            f"{_num(d['pct_desbordes_intervalo_largo'])} % de los desbordes.",
            "",
        ]
    return "\n".join(lineas)


def guardar(r: Diagnostico, carpeta: Path) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    resumen = {"anio": r.anio, "indicadores": r.indicadores, "desequilibrio": r.desequilibrio}
    (carpeta / "resumen.json").write_text(
        json.dumps(resumen, ensure_ascii=False, indent=2, default=float) + "\n",
        encoding="utf-8", newline="\n",
    )
    (carpeta / "informe.md").write_text(informe(r), encoding="utf-8", newline="\n")
    for nombre, tabla in (("dias", r.dias), ("contenedores", r.contenedores), ("meses", r.meses)):
        tabla.to_csv(carpeta / f"{nombre}.csv", index=False, float_format="%.4f",
                     date_format="%Y-%m-%d", lineterminator="\n")
