"""Filtro de niveles con sensores (paso 3)."""

import math

import numpy as np
import pandas as pd
import pytest

from madre_coraje import sensores as S


@pytest.fixture(scope="session")
def series(datos):
    return S.construir_series(datos)


@pytest.fixture(scope="session")
def resultado(datos, cfg):
    return S.estimar(datos, cfg)


# --- piezas del filtro --------------------------------------------------------------------

@pytest.mark.parametrize("media,cv", [(0.5, 0.7), (3.0, 0.55), (12.0, 1.0)])
def test_nucleo_tiene_la_media_pedida(media, cv):
    p = S.nucleo(media, cv)
    assert p.sum() == pytest.approx(1.0)
    assert p @ np.arange(len(p)) == pytest.approx(media, abs=0.05)


def test_avanzar_conserva_la_probabilidad_y_acumula_en_el_tope():
    b = np.zeros(S.TOPE + 1)
    b[S.TOPE - 2] = 1.0
    r = S.avanzar(b, 10.0, 0.7)
    assert r.sum() == pytest.approx(1.0)
    assert r[-1] > 0.9


def test_verosimilitud_censurada_en_los_extremos():
    sigma = 4.0
    cero, cien = S.verosimilitud(0.0, sigma), S.verosimilitud(100.0, sigma)
    # Leer 0 es casi seguro con el contenedor vacío e imposible lleno; leer 100, al revés.
    assert cero[0] == pytest.approx(0.5) and cero[30] < 1e-12
    assert cien[150] == pytest.approx(1.0) and cien[100] == pytest.approx(0.5) and cien[70] < 1e-12


def test_cuantil_y_nivel_medio():
    b = np.zeros(S.TOPE + 1)
    b[[20, 40, 60, 120]] = 0.25
    assert S.cuantil(b, 0.5) == 40
    assert S.cuantil(b, 0.9) == 100          # por encima de 100 cuenta como lleno
    assert S.nivel_medio(b) == pytest.approx((20 + 40 + 60 + 100) / 4)


def test_filtro_recupera_un_ritmo_conocido():
    """Serie sintética: depósitos gamma de 4 puntos al día, ruido del sensor y vaciados."""
    rng = np.random.default_rng(7)
    ritmo, cv, sigma, n = 4.0, 0.7, 4.2, 120
    fechas = pd.date_range("2026-01-05", periods=n, freq="D")
    recogida = np.zeros(n, dtype=bool)
    recogida[::9] = True
    nivel, lecturas = 0.0, []
    for t in range(n):
        if t:
            nivel += rng.gamma(1 / cv**2, ritmo * cv**2)
        if recogida[t]:
            nivel = 0.0
        lecturas.append(float(np.clip(nivel + rng.normal(0, sigma), 0, 100)))
    s = S.Serie("X", "TEX", fechas, np.array(lecturas), recogida, empieza_vacio=True)
    dias = np.ones(7)
    logver = [S.filtrar(s, r, cv, dias, sigma)[0] for r in S.RITMOS]
    estimado = S.RITMOS[int(np.argmax(logver))]
    assert estimado == pytest.approx(ritmo, rel=0.15)


def test_estimacion_es_coherente():
    e = S.Estimacion("X", 90.0, 90.0, 5.0, p_ya=0.2, p_no=0.9, p_si=0.1,
                     kg_esperado=1.0, kg_desv=1.0, dias_hasta_lleno=2.0)
    assert e.p_evitable == pytest.approx(0.6)
    assert S.Estimacion("X", 0, 0, 0, 0.5, 0.5, 0.2, 0, 0, 0).p_evitable == 0.0


def test_horas_hasta_la_siguiente_ruta():
    origen = pd.Timestamp("2026-11-23")
    assert S.horas_hasta(origen, 6 * 60, "2026-11-25", 8 * 60) == 50
    assert S.horas_hasta(origen, 6 * 60, "2026-11-30", 8 * 60) == 170


# --- datos reales -------------------------------------------------------------------------

def test_lectura_de_dia_de_recogida_ya_sale_vaciada(series):
    vacias = np.concatenate([s.lecturas[s.recogida] for s in series.values()])
    vacias = vacias[~np.isnan(vacias)]
    assert len(vacias) == 282
    assert vacias.max() < 15


def test_sigma_del_sensor(series):
    # El «±4» del enunciado es una desviación típica.
    assert S.estimar_sigma(series) == pytest.approx(4.23, abs=0.01)


def test_fin_de_semana_se_deposita_mas(series):
    for tipo, f in S.estimar_dias_semana(series).items():
        assert f.mean() == pytest.approx(1.0)
        assert f[5] == f[6] and f[0] == f[4]
        assert f[5] > f[0], tipo


def test_estimaciones_de_los_90_contenedores(resultado, datos):
    est = resultado.estimaciones
    assert set(est.index) == set(datos.contenedores.index)
    for col in ("p_ya", "p_no", "p_si"):
        assert est[col].between(0, 1).all()
    assert (est["p_no"] >= est["p_ya"] - 1e-9).all()
    capacidad = est["tipo"].map({"TEX": 220.0, "ACE": 130.0})
    assert (est["kg_esperado"] <= capacidad + 1e-9).all() and (est["kg_desv"] >= 0).all()
    assert (est["kg_desv"] <= capacidad / 2 + 1e-9).all()        # cota de cualquier variable en [0, capacidad]


def test_lectura_que_falta_no_se_toma_como_vacio(resultado):
    est = resultado.estimaciones
    faltan = est[est["lectura"].isna()]
    assert set(faltan.index) == {"TEX-022", "ACE-012", "ACE-013"}
    assert (faltan["nivel"] > 15).all()


def test_contenedores_que_siempre_desbordan(resultado):
    est = resultado.estimaciones
    assert est.at["TEX-028", "p_ya"] > 0.9
    # ACE-017 estaba al 44 % el lunes, pero en 7 días puede desbordarse: es obligatorio.
    assert 0.07 < est.at["ACE-017", "p_no"] < 0.9


def test_lectura_de_100_no_es_desborde_seguro(resultado):
    e = resultado.estimaciones.loc["TEX-059"]
    assert e.lectura == 100
    assert 0.5 < e.p_ya < 0.95
    assert math.isclose(e.p_no, 1.0, abs_tol=0.01)
