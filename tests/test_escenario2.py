"""Escenario 2: ruta del 23/11/2026 sin sensores (paso 4)."""

import pytest

from madre_coraje import escenario1
from madre_coraje.datos import BASE
from madre_coraje.rutas.plan import validar_plan

TIPOS = ("TEX", "ACE")


@pytest.mark.parametrize("tipo", TIPOS)
def test_ruta_valida_y_cumple_el_riesgo(e2, datos, cfg, tipo):
    est = e2.estimacion.estimaciones
    p, s = e2.problemas[tipo], e2.soluciones[tipo]
    kg = {c.id: c.kg for c in p.contenedores}
    assert validar_plan(s.plan, kg, datos.distancias, datos.restringidos, p.residuo, p.jornada) == []
    riesgo = est[(est["tipo"] == tipo) & (est["p_no"] > e2.riesgo_max)].index
    assert set(riesgo) <= set(s.visitados)
    assert not s.aplazados and s.optimo
    assert all(v.prob_exceso <= cfg.planificacion.riesgo_carga_viaje + 1e-9 for v in e2.cargas[tipo].viajes)


@pytest.mark.parametrize("tipo", TIPOS)
def test_hoja_de_ruta(e2, tipo):
    h = e2.hojas[tipo]
    paradas = h[h["contenedor"] != BASE]
    assert list(paradas["contenedor"]) == e2.soluciones[tipo].visitados
    assert (paradas.loc[paradas["zona_centro"] == "sí", "hora_llegada"] < "11:00").all()


@pytest.mark.parametrize("tipo", TIPOS)
def test_curva_de_riesgo_en_estos_datos(e2, tipo):
    c = e2.curva[e2.curva["tipo"] == tipo].sort_values("riesgo_max")
    # Comprobación de estos datos, no una propiedad general: al relajar el riesgo no está
    # garantizado que baje el coste de la ruta (el objetivo incluye los desbordes, y fuera del 7 %
    # se usa la heurística). Lo que sí debe cumplir cada punto de la curva: carga y horarios.
    assert c["contenedores"].is_monotonic_decreasing
    assert c["riesgo_carga_verificado"].all() and c["horarios_validos"].all()
    assert (c["prob_exceso_max"] <= 0.05 + 1e-9).all()
    plan = c[c["riesgo_max"] == e2.riesgo_max].iloc[0]
    assert plan["coste_ruta"] == pytest.approx(e2.indicadores[tipo]["coste_ruta"])


def test_comparacion_con_el_escenario1(e2, e1):
    for tipo in TIPOS:
        c = e2.comparacion[tipo]
        a, b = set(e1.soluciones[tipo].visitados), set(e2.soluciones[tipo].visitados)
        assert set(c["solo_con_sensores"]) == a - b and set(c["solo_sin_sensores"]) == b - a
        assert c["error_medio_nivel_vs_sensores"] < 10
        assert c["error_medio_nivel_vs_lectura"] < 10
    # Lecturas que llegaron el 23/11 a las 06:00.
    assert e2.comparacion["TEX"]["lecturas_disponibles"] == 59
    assert e2.comparacion["ACE"]["lecturas_disponibles"] == 28
    # Sin sensores, el mismo nivel de servicio sale más caro una vez juzgado con los sensores.
    assert e2.indicadores_sensores["TEX"]["coste_total_esperado"] > e1.indicadores["TEX"]["coste_total_esperado"]


def test_comprobacion_con_sensores(e2):
    for tipo, s in e2.sensores.items():
        assert s["error_medio_nivel"] < s["error_medio_nivel_ingenuo"], tipo
        assert s["anticipados"] >= 0.9 * s["desbordes"], tipo
        assert s["falsas_alarmas"] < s["falsas_alarmas_ingenuo"], tipo


def test_tabla_de_contenedores(e2):
    t = e2.contenedores
    assert len(t) == 90
    for col in ("decision", "decision_con_sensores", "lectura_sensor", "cv_llegada",
                "frecuencia_desborde_historica", "no_anticipados_sensor"):
        assert col in t.columns
    recogidos = {i for s in e2.soluciones.values() for i in s.visitados}
    assert set(t.index[t["decision"].isin(["obligatorio", "opcional"])]) == recogidos


def test_comprobacion_con_el_calendario_real(e2):
    assert e2.sensores["TEX"]["horizonte_dias"] == [2, 3]
    assert e2.sensores["ACE"]["horizonte_dias"] == [7]
    for s in e2.sensores.values():
        assert s["llenos_al_origen"] + s["llenados_nuevos"] == s["desbordes"]
        assert s["no_evaluables"] >= 0


def test_evitable_sin_truncar(e2):
    est = e2.estimacion.estimaciones
    assert (est["p_no"] - est["p_ya"] - est["p_si"]).min() >= -1e-9
