"""Carga de cada viaje con kg inciertos (revisión del paso 4)."""

import math

import numpy as np
import pandas as pd
import pytest

from madre_coraje import carga


def _pmf_aleatoria(rng, media):
    """Nivel de un contenedor: gamma cortada en 100, en los niveles 0..100."""
    x = np.minimum(rng.gamma(6.0, media / 6.0, 200_000), 100.0)
    return np.bincount(np.ceil(x).astype(int), minlength=101)[:101] / len(x), x


def test_pmf_desde_cdf_suma_uno_y_redondea_hacia_arriba():
    rejilla = np.arange(0.0, 100.5, 0.5)
    cdf = np.clip(rejilla / 80.0, 0, 1)              # uniforme en [0, 80]
    p = carga.pmf_desde_cdf(rejilla, cdf)
    assert p.sum() == pytest.approx(1.0)
    media, _ = carga.momentos(p, 100.0)
    assert 40.0 <= media <= 40.5 + 1e-9                # 40 exacto; el redondeo solo puede subirla


def test_suma_exacta_frente_a_monte_carlo():
    rng = np.random.default_rng(1)
    pmfs, muestras = zip(*[_pmf_aleatoria(rng, m) for m in (70, 85, 60, 90, 75, 80, 65)])
    kg = 220.0 * np.sum(muestras, axis=0) / 100.0
    for Q in (1100.0, 1200.0, 1300.0):
        # La pmf redondea cada nivel hacia arriba: la probabilidad exacta queda por encima.
        assert carga.prob_exceso(list(pmfs), 220.0, Q) >= (kg > Q).mean() - 0.002
        assert carga.prob_exceso(list(pmfs), 220.0, Q) == pytest.approx((kg > Q).mean(), abs=0.03)


def test_pesos_equivalentes_son_condicion_suficiente():
    """Si Σ w_i ≤ Q − z·c/2, entonces μ + z·σ ≤ Q para cualquier viaje (tangente de la raíz)."""
    rng = np.random.default_rng(2)
    medias, desvs = rng.uniform(80, 200, 40), rng.uniform(5, 45, 40)
    eq = carga.equivalencia(medias, desvs, 1400.0, 0.05)
    assert eq.z == pytest.approx(1.6449, abs=1e-4)
    for _ in range(2000):
        v = rng.choice(40, size=rng.integers(2, 10), replace=False)
        if sum(eq.peso(medias[i], desvs[i]) for i in v) <= eq.carga_util_eq:
            assert medias[v].sum() + eq.z * math.sqrt((desvs[v] ** 2).sum()) <= 1400.0 + 1e-9


def test_correlacion_intraclase_recupera_un_valor_conocido():
    rng = np.random.default_rng(3)
    grupos = np.repeat(np.arange(300), 8)
    comun = rng.normal(0, math.sqrt(0.3), 300)[grupos]
    v = comun + rng.normal(0, math.sqrt(0.7), len(grupos))
    assert carga.correlacion_intraclase(pd.Series(v), pd.Series(grupos)) == pytest.approx(0.3, abs=0.05)


def test_contenedores_independientes_en_los_datos(e1, e2):
    # Justifica sumar varianzas: lo que se deposita en distintos contenedores no se mueve a la vez.
    for r in (e1.correlacion_contenedores, e2.correlacion_contenedores):
        assert all(abs(v) < 0.1 for v in r.values())
