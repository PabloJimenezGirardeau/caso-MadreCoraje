"""Paso 5: las políticas en el mundo simulado (un horizonte corto para que el test sea rápido)."""

from dataclasses import replace

import pandas as pd
import pytest

from madre_coraje import simulacion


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
