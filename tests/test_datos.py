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
