"""Los datos cargados coinciden con lo que dice el enunciado."""

import pandas as pd
import pytest


def test_red(datos):
    assert (datos.contenedores["tipo"] == "TEX").sum() == 60
    assert (datos.contenedores["tipo"] == "ACE").sum() == 30
    assert len(datos.restringidos) == 11
    assert set(datos.contenedores.loc[list(datos.restringidos), "barrio"]) == {"Centro"}
    assert datos.distancias.shape == (91, 91)


def test_historico(datos):
    h = datos.historico
    assert len(h) == 3689
    assert h["fecha"].min() == pd.Timestamp("2024-11-04")
    assert h["fecha"].max() == pd.Timestamp("2026-11-20")
    assert h["kg_recogidos"].isna().mean() == pytest.approx(0.04, abs=0.005)


def test_lecturas(datos):
    lecturas = datos.lecturas
    assert lecturas["fecha_hora"].max() == pd.Timestamp("2026-11-23 06:00")
    assert lecturas["id"].nunique() == 90
    assert lecturas["nivel_pct"].dropna().between(0, 100).all()


def test_coste_anual_del_sensor(cfg):
    assert cfg.sensor.coste_anual_eur == pytest.approx(54.60)


def test_calendario_de_rutas(cfg):
    plan = cfg.planificacion
    lunes = pd.Timestamp("2026-11-23")
    # Textil: lunes, miércoles y viernes. Del viernes al lunes hay 3 días.
    for origen, destino in [(0, 2), (2, 4), (4, 7), (5, 7), (6, 7)]:
        assert plan.siguiente_ruta("TEX", lunes + pd.Timedelta(days=origen)) == lunes + pd.Timedelta(days=destino)
    # Aceite: solo el lunes.
    assert plan.siguiente_ruta("ACE", lunes) == lunes + pd.Timedelta(days=7)
    assert plan.siguiente_ruta("ACE", lunes + pd.Timedelta(days=4)) == lunes + pd.Timedelta(days=7)
    assert [plan.es_dia_de_ruta("TEX", lunes + pd.Timedelta(days=k)) for k in range(7)] == \
        [True, False, True, False, True, False, False]
    assert [plan.es_dia_de_ruta("ACE", lunes + pd.Timedelta(days=k)) for k in range(7)] == \
        [True] + [False] * 6
