"""Paso 5: el mundo simulado reproduce el modelo, 2025 y los sensores."""

import numpy as np
import pandas as pd
import pytest

from madre_coraje import historico, mundo, sensores, simulacion


@pytest.fixture(scope="module")
def dias(datos):
    return sensores.estimar_dias_semana(sensores.construir_series(datos))


@pytest.fixture(scope="module")
def sim(datos, cfg, e2):
    from madre_coraje import diagnostico
    return simulacion.ejecutar(datos, cfg, e2.estimacion.modelos, diagnostico.ejecutar(datos, cfg).indicadores,
                               None, None, anio=False)


def test_misma_semilla_mismo_mundo(e2, dias, datos):
    a = mundo.crear(e2.estimacion.modelos, dias, datos.contenedores, "2027-01-01", "2027-03-01", 7)
    b = mundo.crear(e2.estimacion.modelos, dias, datos.contenedores, "2027-01-01", "2027-03-01", 7)
    assert np.array_equal(a.deposito, b.deposito) and len(a.ids) == 90
    assert (a.deposito >= 0).all()


@pytest.mark.parametrize("tipo", ["TEX", "ACE"])
def test_lo_depositado_en_14_dias_sigue_el_modelo(e2, dias, datos, tipo):
    """Media r·E y variabilidad a + b/14 del paso 4 (con los días de la semana completos)."""
    m = e2.estimacion.modelos[tipo]
    w = mundo.crear(e2.estimacion.modelos, dias, datos.contenedores, "2027-01-04", "2030-01-04", 11)
    filas = w.tipo == tipo
    d0 = historico.dia(w.fechas[0])
    cal = historico.Calendario.crear(m.esp, m.estacional, m.beta, d0, d0 + len(w.fechas))
    n = 14
    bloques = len(w.fechas) // n
    suma = w.deposito[filas, : bloques * n].reshape(filas.sum(), bloques, n).sum(axis=2)
    esperada = w.ritmo[filas, None] * cal.factor[: bloques * n].reshape(bloques, n).sum(axis=1)[None, :]
    ratio = suma / esperada
    assert ratio.mean() == pytest.approx(1.0, abs=0.02)
    assert ratio.var() == pytest.approx(m.a + m.b / n, rel=0.2)


def test_reproduce_el_diagnostico_de_2025(sim):
    c = sim.comprobacion_2025.set_index(["tipo", "indicador"])
    for tipo in ("TEX", "ACE"):
        assert c.at[(tipo, "kg"), "simulado_media"] == pytest.approx(c.at[(tipo, "kg"), "real_2025"], rel=0.03)
        for ind in ("pct_desbordes", "pct_casi_vacios", "pct_llenos"):
            assert abs(c.at[(tipo, ind), "simulado_media"] - c.at[(tipo, ind), "real_2025"]) < 2.0, (tipo, ind)
        assert c.at[(tipo, "corr_desbordes_por_contenedor"), "simulado_media"] > 0.9


def test_subidas_diarias_como_las_de_los_sensores(sim):
    s = sim.comprobacion_sensores.set_index(["tipo", "fuente"])
    for tipo in ("TEX", "ACE"):
        leida, simulada = s.loc[(tipo, "sensores")], s.loc[(tipo, "simulado")]
        media = lambda x: (5 * x["media_laborable"] + 2 * x["media_fin_de_semana"]) / 7
        assert media(simulada) == pytest.approx(media(leida), rel=0.1), tipo
        assert simulada["desv"] == pytest.approx(leida["desv"], rel=0.15), tipo
