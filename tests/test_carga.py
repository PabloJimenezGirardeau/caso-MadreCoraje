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


# --- garantías del plan de carga (revisión del 06/12) -------------------------------------------

from types import SimpleNamespace

from madre_coraje import escenario1
from madre_coraje.rutas.heuristica import resolver_heuristica


def _siempre_lleno(i, minuto):
    p = np.zeros(101)
    p[100] = 1.0
    return p


def test_agotar_los_intentos_da_el_respaldo_fisico(e1, cfg):
    """Con todos los contenedores llenos, la ruta con pesos equivalentes no cabe y con un solo
    intento se agotan: debe salir el plan robusto, nunca la ruta que incumple."""
    r = cfg.residuos["TEX"]
    p = e1.problemas["TEX"]
    rc = carga.resolver(p, lambda q: resolver_heuristica(q, iteraciones=20, semilla=1), _siempre_lleno,
                        r.capacidad_contenedor_kg, r.carga_util_kg, 0.05, max_iteraciones=1)
    assert rc.metodo == "respaldo físico" and rc.avisos
    assert all(v.prob_exceso == 0.0 for v in rc.viajes)
    assert rc.resumen()["riesgo_carga_verificado"]
    # Problema y solución corresponden: cada viaje cabe con los kg del problema devuelto.
    assert rc.problema.residuo.carga_util_kg == r.carga_util_kg
    for v in rc.solucion.viajes:
        assert sum(rc.problema.por_id[i].kg for i in v) <= r.carga_util_kg + 1e-9
        assert len(v) <= int(r.carga_util_kg // r.capacidad_contenedor_kg)      # 6 de textil
    k = escenario1.indicadores(rc.solucion, e1.estimacion.estimaciones, r, rc)
    assert k["metodo_carga"] == "respaldo físico" and any("Respaldo" in a for a in k["avisos"])


def test_el_plan_del_dia_no_necesita_respaldo(e1):
    for rc in e1.cargas.values():
        assert rc.metodo == "probabilístico" and not rc.avisos and rc.resumen()["riesgo_carga_verificado"]


def test_exceso_justo_en_alfa_se_admite():
    p = np.zeros(101)
    p[50], p[100] = 0.95, 0.05                   # 100 kg con prob. 0,05 en un contenedor de 100 kg
    assert carga.prob_exceso([p], 100.0, 99.0) == pytest.approx(0.05)
    v = carga.CargaViaje(1, ["x"], 52.5, 100.0, carga.prob_exceso([p], 100.0, 99.0))
    assert carga._admisible(SimpleNamespace(fallos=[]), [v], 0.05)
    assert not carga._admisible(SimpleNamespace(fallos=[]), [v], 0.04)
    assert not carga._admisible(SimpleNamespace(fallos=["fuera de horario"]), [v], 0.05)


def test_viaje_vacio():
    assert carga.prob_exceso([], 220.0, 1400.0) == 0.0
    assert carga.cuantil_carga([], 220.0, 0.95) == 0.0
    s = SimpleNamespace(viajes=[], plan=SimpleNamespace(paradas=[]))
    assert carga.comprobar(s, _siempre_lleno, 220.0, 1400.0, 0.05) == ([], {})


def test_parametros_no_validos():
    with pytest.raises(ValueError):
        carga.equivalencia(np.array([100.0]), np.array([10.0]), 1400.0, 0.0)
    with pytest.raises(ValueError):
        carga.equivalencia(np.array([100.0]), np.array([10.0]), 1400.0, 0.5)
    with pytest.raises(ValueError):                      # incertidumbre enorme: Q equivalente ≤ 0
        carga.equivalencia(np.full(5, 100.0), np.full(5, 2000.0), 400.0, 0.05)
    with pytest.raises(ValueError):
        carga.validar_pmf(np.full(101, 0.02))           # no suma 1
    with pytest.raises(ValueError):
        carga.validar_pmf(np.r_[np.full(100, 0.0), np.nan])


def test_distribuciones_validas_y_sin_depender_del_orden(e1, e2, cfg):
    """El caché usa siempre el mismo instante (el minuto siguiente), pidan antes uno u otro."""
    from madre_coraje import escenario2
    for crear in (lambda: escenario1.distribucion_sensores(e1.estimacion, "TEX", cfg),
                  lambda: escenario2.distribucion_historico(e2.estimacion, "TEX", cfg)):
        a, b = crear(), crear()
        x1, x2 = a("TEX-001", 600.2), a("TEX-001", 600.7)
        y2, y1 = b("TEX-001", 600.7), b("TEX-001", 600.2)
        assert np.array_equal(x1, y1) and np.array_equal(x2, y2) and np.array_equal(x1, x2)
        for i in ("TEX-001", "TEX-023", "TEX-060"):
            carga.validar_pmf(a(i, 700.0), i)


def test_pesos_con_correlacion_son_condicion_suficiente():
    """Con correlación ρ, si Σ w_i ≤ Q_eq, entonces μ + z·√((1−ρ)Σσ² + ρ(Σσ)²) ≤ Q."""
    rng = np.random.default_rng(5)
    medias, desvs = rng.uniform(80, 200, 40), rng.uniform(5, 45, 40)
    for rho in (0.1, 0.3):
        eq = carga.equivalencia(medias, desvs, 1400.0, 0.05, rho)
        for _ in range(2000):
            v = rng.choice(40, size=rng.integers(2, 10), replace=False)
            if sum(eq.peso(medias[i], desvs[i]) for i in v) <= eq.carga_util_eq:
                var = (1 - rho) * (desvs[v] ** 2).sum() + rho * desvs[v].sum() ** 2
                assert medias[v].sum() + eq.z * math.sqrt(var) <= 1400.0 + 1e-9
    with pytest.raises(ValueError):
        carga.equivalencia(medias, desvs, 1400.0, 0.05, 1.0)


def test_copula_sin_correlacion_coincide_con_la_convolucion():
    rng = np.random.default_rng(6)
    pmfs = [_pmf_aleatoria(rng, m)[0] for m in (70, 85, 60, 90, 75, 80, 65)]
    exacta = carga.prob_exceso(pmfs, 220.0, 1200.0)
    simulada = (carga.simular_suma_correlada(pmfs, 220.0, 0.0, n=100_000) > 1200.0).mean()
    assert simulada == pytest.approx(exacta, abs=0.01)
    # Con correlación positiva la cola crece.
    assert (carga.simular_suma_correlada(pmfs, 220.0, 0.3, n=100_000) > 1200.0).mean() > simulada + 0.01
