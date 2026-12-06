"""Estimador sin sensores (paso 4): piezas numéricas, recuperación de parámetros y datos reales."""

import inspect
import math

import numpy as np
import pandas as pd
import pytest

from madre_coraje import historico as H


# --- funciones especiales y optimizador (no hay scipy) --------------------------------------

def test_gammaln():
    z = np.array([0.05, 0.5, 1.0, 2.5, 7.0, 30.0, 400.0])
    assert np.allclose(H.gammaln(z), [math.lgamma(v) for v in z], atol=1e-9)


@pytest.mark.parametrize("x", [0.01, 0.5, 1.0, 3.0, 10.0, 60.0])
def test_gamma_incompleta_casos_cerrados(x):
    P, Q, logQ = H.gamma_reg(1.0, x)
    assert P == pytest.approx(1 - math.exp(-x), abs=1e-10)
    assert logQ == pytest.approx(-x, abs=1e-9)
    assert H.gamma_reg(2.0, x)[1] == pytest.approx((1 + x) * math.exp(-x), abs=1e-10)


def test_gamma_incompleta_cola_lejana_en_logaritmo():
    # Q(10, 100) ≈ 1e-31: se pide en logaritmo para que «desbordado» nunca dé log(0).
    asintotica = -100 + 9 * math.log(100) - math.lgamma(10) + math.log(1 + 9 / 100 + 72 / 1e4)
    assert H.gamma_reg(10.0, 100.0)[2] == pytest.approx(asintotica, abs=1e-3)


def test_gamma_incompleta_monte_carlo():
    rng = np.random.default_rng(0)
    m = rng.gamma(5.3, 2.1, 1_000_000)
    for umbral in (3.0, 9.0, 20.0):
        assert H.gamma_reg(5.3, umbral / 2.1)[0] == pytest.approx((m < umbral).mean(), abs=2e-3)


def test_gamma_incompleta_conserva_la_forma():
    P = H.gamma_reg(np.full((3, 1), 4.0), np.ones((1, 5)))[0]
    assert P.shape == (3, 5)


def test_minimizar_cuadratica():
    A = np.array([[3.0, 1.0], [1.0, 2.0]])
    x, f = H.minimizar(lambda v: float((v - [1, -2]) @ A @ (v - [1, -2])) + 5, [10.0, 10.0])
    assert x == pytest.approx([1, -2], abs=1e-3) and f == pytest.approx(5, abs=1e-6)


# --- recuperación de parámetros con datos simulados ------------------------------------------

def _historico_simulado(ritmos, a, b, n_recogidas=40, cada=14, seed=3):
    rng = np.random.default_rng(seed)
    filas = []
    for i, r in ritmos.items():
        fecha = pd.Timestamp("2025-01-06")
        for _ in range(n_recogidas):
            fecha += pd.Timedelta(days=cada)
            cv2 = a + b / cada
            k = rng.gamma(1 / cv2, r * cada * cv2)
            estado = ("desbordado" if k >= 100 else "lleno" if k >= 75 else "medio" if k >= 25 else "casi vacío")
            kg = min(k, 100.0) * 2.2
            if rng.random() < 0.05:
                kg = np.nan
            filas.append((fecha, i, "TEX", kg, estado, cada))
    return pd.DataFrame(filas, columns=["fecha", "id", "tipo", "kg_recogidos", "estado_observado", "dias_desde_ultima"])


def test_recupera_ritmos_y_variabilidad(cfg):
    verdad = {f"X{j:02d}": r for j, r in enumerate(np.exp(np.linspace(np.log(2), np.log(8), 12)))}
    hist = _historico_simulado(verdad, a=0.02, b=0.4)
    cont = pd.DataFrame({"tipo": "TEX", "ubicacion": "calle", "capacidad_kg": 220.0,
                         "fecha_alta": pd.Timestamp("2025-01-06")}, index=list(verdad))
    obs = H.observaciones(hist, cont, "TEX")
    assert (obs.estado == "desbordado").mean() > 0.1           # hay censura que corregir
    m = H.ajustar(obs, cont, "TEX", H.Especificacion("ninguna", False), cfg, H.dia("2026-12-31"))
    estimados = np.array([m.ritmo(i) for i in verdad])
    assert np.allclose(estimados, list(verdad.values()), rtol=0.12)
    assert m.cv(14) == pytest.approx(math.sqrt(0.02 + 0.4 / 14), rel=0.2)
    assert m.bandas.t1 == pytest.approx(25, abs=1.5) and m.bandas.t2 == pytest.approx(75, abs=1.5)


def test_desbordado_no_se_toma_como_lleno(cfg):
    """Si «desbordado» se tratara como 100 %, el ritmo de un contenedor rápido saldría bajo."""
    hist = _historico_simulado({"R": 12.0, "L": 3.0}, a=0.02, b=0.4)
    cont = pd.DataFrame({"tipo": "TEX", "ubicacion": "calle", "capacidad_kg": 220.0,
                         "fecha_alta": pd.Timestamp("2025-01-06")}, index=["R", "L"])
    m = H.ajustar(H.observaciones(hist, cont, "TEX"), cont, "TEX", H.Especificacion("ninguna", False),
                  cfg, H.dia("2026-12-31"))
    ingenuo = (hist[hist.id == "R"]["kg_recogidos"] / 2.2 / 14).mean()
    assert ingenuo < 7.5                                        # el peso no pasa de la capacidad
    assert m.ritmo("R") == pytest.approx(12.0, rel=0.15)


# --- datos reales ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def res(e2):
    return e2.estimacion


def test_el_estimador_no_recibe_las_lecturas():
    for f in (H.ejecutar, H.ajustar, H.seleccionar, H.validar, H.canibalizacion):
        assert "lecturas" not in inspect.signature(f).parameters
    fuente = inspect.getsource(H)
    assert ".lecturas" not in fuente and "Datos" not in fuente     # ni las lecturas ni el objeto con todo


def test_seleccion_sin_mirar_despues_del_corte(res, cfg):
    s = res.seleccion
    assert s.groupby("tipo")["elegido"].sum().eq(1).all()
    for tipo, g in s.groupby("tipo"):
        elegido = g[g["elegido"]].iloc[0]
        assert elegido["logver_prueba_media"] == g["logver_prueba_media"].max()
        assert res.especificaciones[tipo].nombre == elegido["modelo"]


def test_validacion_mejor_que_la_regla_ingenua(res):
    for tipo, v in res.validacion.items():
        assert v["error_medio_kg"] < v["error_medio_kg_ingenuo"], tipo
        assert v["brier"] < v["brier_ingenuo"], tipo
        assert v["anticipados"] >= 0.9 * v["desbordes_observados"], tipo
        assert v["desbordes_previstos"] == pytest.approx(v["desbordes_observados"], rel=0.25), tipo


def test_intervalos_calibrados_en_textil(res):
    v = res.validacion["TEX"]
    assert 0.72 <= v["cobertura_80"] <= 0.88
    # Se cuentan todas las recogidas con kg conocidos, también las desbordadas.
    assert v["cobertura_casos"] == v["con_peso"] + int(
        (res.validacion_recogidas.query("tipo == 'TEX'")["desbordado"]
         & res.validacion_recogidas.query("tipo == 'TEX'")["kg"].isna()).sum())


def test_riesgo_crece_con_el_horizonte(res):
    # Las probabilidades de la cola tienen que ser coherentes: esperar más nunca baja el riesgo.
    for tipo, m in res.modelos.items():
        for i in m.ids:
            t0 = H.dia("2026-10-01")
            p = [m.prob_lleno(i, t0, t0 + n) for n in np.linspace(0.5, 50, 40)]
            assert np.all(np.diff(p) >= -1e-12), i


def test_cuantil_interpolado():
    c = np.clip(H.REJILLA_Q / 80.0, 0, 1)          # uniforme en [0, 80]
    assert H.cuantil_cdf(c, 0.5) == pytest.approx(40.0)
    assert H.cuantil_cdf(c, 0.9) == pytest.approx(72.0)
    # Con un 30 % de masa en 100 (desbordado), el percentil 90 es 100, no un punto del salto.
    c = np.minimum(H.REJILLA_Q / 100.0 * 0.7 / 0.995, 0.7)
    c[-1] = 1.0
    assert H.cuantil_cdf(c, 0.9) == 100.0


def test_estimaciones_del_dia(res, datos):
    est = res.estimaciones
    assert set(est.index) == set(datos.contenedores.index)
    for col in ("p_ya", "p_no", "p_si", "p_evitable"):
        assert est[col].between(0, 1).all(), col
    assert (est["p_no"] >= est["p_ya"]).all()
    capacidad = est["tipo"].map({"TEX": 220.0, "ACE": 130.0})
    assert (est["kg_esperado"] <= capacidad + 1e-9).all() and (est["kg_desv"] > 0).all()
    assert (est["kg_desv"] <= capacidad / 2 + 1e-9).all()
    assert est["lectura"].isna().all()                          # ninguna lectura
    ultimo = datos.historico.groupby("id")["fecha"].max()
    assert (pd.to_datetime(est["ultimo_vaciado"]) == ultimo.reindex(est.index)).all()


def test_contenedor_nuevo_con_mas_incertidumbre(res):
    est = res.estimaciones
    tex = est[est["tipo"] == "TEX"]
    assert tex.at["TEX-060", "desv_log_ritmo"] > 2 * tex["desv_log_ritmo"].median()


def test_contenedores_nuevos_no_restan_carga(res):
    c = res.canibalizacion
    assert set(c["nuevo"]) == {"TEX-021", "TEX-032", "TEX-060"}
    for lo, hi in c["ic95_pct"]:
        assert lo < 0 < hi
