"""Paso 5: las políticas en el mundo simulado (un horizonte corto para que el test sea rápido)."""

from dataclasses import replace

import pandas as pd
import pytest

from madre_coraje import simulacion
from madre_coraje.config import Jornada, Residuo
from madre_coraje.politicas import ejecutar_plan
from madre_coraje.rutas.plan import construir_plan


@pytest.fixture(scope="module")
def corta(datos, cfg, e1, e2):
    sc = replace(cfg.simulacion, dias=21, replicas=2, replicas_piloto=1, fracciones_sensorizadas=(0.5,))
    c = replace(cfg, simulacion=sc)
    from madre_coraje import diagnostico
    return simulacion.ejecutar(datos, c, e2.estimacion.modelos, diagnostico.ejecutar(datos, c).indicadores,
                               e1.estimacion, e2.estimacion.estimaciones), c


def test_todas_las_politicas_y_replicas(corta):
    r, _ = corta
    esperadas = {"rutas fijas", "sin sensores", "con sensores", "sensores en el 50 %"}
    assert set(r.anual["politica"]) == esperadas
    assert r.anual.groupby(["politica", "tipo"]).size().eq(2).all()
    n = r.anual.set_index(["politica", "tipo"])["sensores"].groupby(level=[0, 1]).first()
    assert n[("con sensores", "TEX")] == 60 and n[("con sensores", "ACE")] == 30
    assert n[("sensores en el 50 %", "TEX")] == 30 and n[("sensores en el 50 %", "ACE")] == 15
    assert n[("sin sensores", "TEX")] == 0


def test_los_costes_cuadran(corta):
    r, cfg = corta
    a = r.anual
    assert (a["coste_total"] - a["coste_ruta"] - a["coste_desbordes"] - a["coste_sensores"]).abs().max() < 1e-6
    assert (a["coste_sensores"] - a["sensores"] * cfg.sensor.coste_anual_eur).abs().max() < 1e-6
    cd = a["tipo"].map({t: x.coste_desborde_eur for t, x in cfg.residuos.items()})
    assert (a["coste_desbordes"] - a["desbordes"] * cd).abs().max() < 1e-6
    assert (a["kg"] > 0).all() and (a["visitas"] > 0).all()
    # cada visita es de un día de ruta del calendario del residuo
    assert (a["dias_de_ruta"] <= 21).all()


def test_mismo_mundo_para_todas(corta):
    """Números aleatorios comunes: «sin sensores» frente a sí misma da 0 y el resumen lo refleja."""
    r, _ = corta
    s = r.resumen.set_index(["politica", "tipo"])
    assert s.loc[("sin sensores", "TEX"), "dif_vs_sin"] == 0
    assert (s["coste_total"] > 0).all()


def test_orden_y_decision(corta):
    r, _ = corta
    assert sorted(r.orden_sensores["TEX"]) == sorted(i for i in r.orden_sensores["TEX"] if i.startswith("TEX"))
    assert len(r.orden_sensores["TEX"]) <= 60 and len(r.orden_sensores["ACE"]) <= 30
    for tipo, d in r.decision.items():
        g = r.resumen[(r.resumen["tipo"] == tipo) & (r.resumen["politica"] != "rutas fijas")]
        assert d["coste_total"] == pytest.approx(g["coste_total"].min())


def test_se_guarda(corta, tmp_path):
    r, _ = corta
    simulacion.guardar(r, tmp_path)
    for f in ("anual_por_replica.csv", "resumen_politicas.csv", "valor_sensor_por_contenedor.csv", "decision.json"):
        assert (tmp_path / f).exists(), f
    assert "Un año con cada política" in (tmp_path / "informe.md").read_text(encoding="utf-8")
    assert not any(c.endswith("_por_contenedor") for c in pd.read_csv(tmp_path / "anual_por_replica.csv").columns)


def test_contingencia_si_no_cabe(datos, cfg, e1, e2):
    """Planificando casi con la media (α = 0,45) hay viajes que no caben: el camión descarga, se
    cobra el desvío y nunca circula con más de la carga útil."""
    sc = replace(cfg.simulacion, dias=28)
    c = replace(cfg, simulacion=sc, planificacion=replace(cfg.planificacion, riesgo_carga_viaje=0.45))
    ctx = simulacion.Contexto(datos, c, e2.estimacion.modelos,
                              e2.estimacion.estimaciones["ultimo_dia"].astype(float).to_dict(),
                              e1.estimacion.ajustes, e1.estimacion.sigma,
                              simulacion.sensores.estimar_dias_semana(simulacion.sensores.construir_series(datos)),
                              {t: (m.bandas.t1, m.bandas.t2) for t, m in e2.estimacion.modelos.items()})
    simulacion._iniciar(ctx)
    filas = {f["tipo"]: f for f in simulacion._replica((3, "sin sensores", frozenset()))}
    tex = filas["TEX"]
    assert tex["descargas_extra"] >= 1
    r, j = cfg.residuos["TEX"], cfg.jornada
    # Cada descarga extra cuesta al menos el tiempo de descarga, y algo de km.
    assert tex["coste_descargas_extra"] / tex["descargas_extra"] > r.min_descarga / 60 * j.conductor_eur_h
    # La ruta que se cuenta es la realizada: el coste de ruta es solo km + conductor (desvíos dentro).
    assert tex["km"] > 0 and tex["coste_km"] == pytest.approx(tex["km"] * r.coste_eur_km)


# --- ejecución de un plan, con casos calculados a mano ----------------------------------------
# A 60 km/h un km es un minuto. Base-A 10 km, Base-B 20, A-B 15. Salida a las 08:00 (480).
# Vaciar 6 min, descargar 15. Los dos contenedores llenos (220 kg) no caben juntos en 300 kg.

NODOS = ["BASE", "A", "B"]
DIST = pd.DataFrame([[0, 10, 20], [10, 0, 15], [20, 15, 0]], index=NODOS, columns=NODOS, dtype=float)
RES = Residuo("TEX", "Textil", 220.0, 300.0, 0.5, 6.0, 15.0, 30.0, 14)
LLENOS = lambda i, minuto: 100.0
CAP = {"A": 220.0, "B": 220.0}


def jornada(fin=900, centro_inicio=480, centro_fin=660):
    return Jornada(inicio=480, fin=fin, centro_inicio=centro_inicio, centro_fin=centro_fin, velocidad_kmh=60.0,
                   conductor_eur_h=20.0)


def test_sin_incidencias_es_el_plan():
    j = jornada()
    medios = lambda i, minuto: 30.0
    r = ejecutar_plan([["A", "B"]], medios, CAP, RES, j, DIST, set())
    plan = construir_plan([["A", "B"]], {"A": 66.0, "B": 66.0}, DIST, RES, j)
    assert r.km == pytest.approx(plan.km) and r.fin == pytest.approx(plan.fin)
    assert [v.llegada for v in r.visitas] == [p.llegada for p in plan.paradas]
    assert (r.viajes, r.descargas_extra, r.perdidas) == (1, 0, 0)


def test_desvio_a_descargar():
    """A a las 08:10, sale 08:16; B a las 08:31 no cabe: base 08:51 + 15 = 09:06; B de nuevo a las
    09:26, sale 09:32; vuelta 09:52 + 15 = 10:07 (607)."""
    r = ejecutar_plan([["A", "B"]], LLENOS, CAP, RES, jornada(), DIST, set())
    assert [(v.id, v.llegada) for v in r.visitas] == [("A", 490.0), ("B", 566.0)]
    assert r.fin == pytest.approx(607.0)
    assert r.km == pytest.approx(10 + 15 + 20 + 20 + 20)      # el planificado era 45
    assert r.km_desvios == pytest.approx(40.0) and r.min_desvios == pytest.approx(20 + 15 + 20)
    assert (r.viajes, r.descargas_extra, r.perdidas) == (2, 1, 0)


def test_desvio_que_deja_la_parada_fuera_del_centro():
    """B está en el Centro, que cierra a las 09:30 (570): tras descargar llegaría a las 09:26 y
    terminaría a las 09:32. Se pierde y el camión ya está en la base (09:06)."""
    r = ejecutar_plan([["A", "B"]], LLENOS, CAP, RES, jornada(centro_fin=570), DIST, {"B"})
    assert [v.id for v in r.visitas] == ["A"]
    assert r.perdidas == 1 and r.fin == pytest.approx(546.0)
    assert r.km == pytest.approx(10 + 15 + 20)               # no vuelve a B


def test_espera_a_que_abra_el_centro():
    """B en el Centro, que abre a las 09:00: llega a las 08:31 y espera."""
    medios = lambda i, minuto: 30.0
    r = ejecutar_plan([["A", "B"]], medios, CAP, RES, jornada(centro_inicio=540), DIST, {"B"})
    assert [(v.id, v.llegada) for v in r.visitas] == [("A", 490.0), ("B", 540.0)]
    assert r.fin == pytest.approx(540 + 6 + 20 + 15)


def test_desvio_en_la_ultima_parada_y_fin_de_jornada():
    """Jornada hasta las 10:00 (600): volver a B tras descargar acabaría a las 10:07."""
    r = ejecutar_plan([["A", "B"]], LLENOS, CAP, RES, jornada(fin=600), DIST, set())
    assert [v.id for v in r.visitas] == ["A"] and r.perdidas == 1
    assert r.fin <= 600


def test_ninguna_visita_fuera_de_horario():
    """Con cualquier orden y horario, el camión nunca termina fuera de la jornada ni del Centro."""
    for fin in (560, 600, 640, 900):
        for centro_inicio, centro_fin in ((480, 520), (480, 560), (540, 600), (540, 640)):
            j = jornada(fin=fin, centro_inicio=centro_inicio, centro_fin=centro_fin)
            for viajes in ([["A", "B"]], [["B", "A"]], [["A"], ["B"]]):
                r = ejecutar_plan(viajes, LLENOS, CAP, RES, j, DIST, {"B"})
                assert r.fin <= fin + 1e-9
                for v in r.visitas:
                    if v.id == "B":
                        assert j.centro_inicio <= v.llegada and v.llegada + RES.min_vaciado <= centro_fin + 1e-9
