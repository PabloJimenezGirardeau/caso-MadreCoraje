"""Escenario 1: ruta del 23/11/2026 con sensores (paso 3)."""

import pytest

from madre_coraje import escenario1
from madre_coraje.datos import BASE
from madre_coraje.rutas.plan import validar_plan


TIPOS = ("TEX", "ACE")


@pytest.mark.parametrize("tipo", TIPOS)
def test_ruta_valida(e1, datos, cfg, tipo):
    for rc in (e1.cargas[tipo], e1.cargas_alternativa[tipo]):
        p, s = rc.problema, rc.solucion
        kg = {c.id: c.kg for c in p.contenedores}
        assert validar_plan(s.plan, kg, datos.distancias, datos.restringidos, p.residuo, p.jornada) == []
        assert not s.fallos
        # Carga: cada viaje cabe con la probabilidad pedida, a la hora real de llegada.
        assert all(v.prob_exceso <= cfg.planificacion.riesgo_carga_viaje + 1e-9 for v in rc.viajes)
        assert not rc.avisos


@pytest.mark.parametrize("tipo", TIPOS)
def test_se_recoge_todo_lo_que_supera_el_riesgo_maximo(e1, tipo):
    est = e1.contenedores
    s = e1.soluciones[tipo]
    riesgo = est[(est["tipo"] == tipo) & (est["p_no"] > e1.riesgo_max)].index
    assert set(riesgo) <= set(s.visitados)
    assert not s.aplazados
    assert s.optimo


@pytest.mark.parametrize("tipo", TIPOS)
def test_ya_desbordados_se_recogen_aunque_no_eviten_nada(e1, tipo):
    est = e1.contenedores
    ya = est[(est["tipo"] == tipo) & (est["p_ya"] > 0.5)]
    assert len(ya) > 0
    for s in (e1.soluciones[tipo], e1.alternativas[tipo]):
        assert set(ya.index) <= set(s.visitados)


def test_valor_esperado_de_lo_evitable(e1):
    est = e1.contenedores
    # TEX-028 desborda siempre: recogerlo hoy apenas evita desbordes nuevos.
    assert est.at["TEX-028", "p_ya"] > 0.9
    assert est.at["TEX-028", "p_evitable"] < 0.1


def test_riesgo_maximo_cuesta_mas_ruta_y_evita_desbordes(e1):
    a, b = e1.indicadores["TEX"], e1.indicadores_alternativa["TEX"]
    assert a["coste_ruta"] >= b["coste_ruta"] - 1e-6
    assert a["desbordes_nuevos_esperados"] <= b["desbordes_nuevos_esperados"] + 1e-9
    # La alternativa solo de coste es la de menor coste total esperado.
    assert b["coste_total_esperado"] <= a["coste_total_esperado"] + 1e-6


@pytest.mark.parametrize("tipo", TIPOS)
def test_indicadores_cuadran(e1, tipo):
    k = e1.indicadores[tipo]
    assert k["coste_ruta"] == pytest.approx(k["coste_km"] + k["coste_conductor"])
    assert sum(k["kg_esperados_por_viaje"]) == pytest.approx(k["kg_esperados"])
    assert all(a <= b + 1e-6 for a, b in zip(k["kg_esperados_por_viaje"], k["kg_p95_por_viaje"]))
    assert k["hora_fin"] < "15:00"


@pytest.mark.parametrize("tipo", TIPOS)
def test_hoja_de_ruta(e1, tipo):
    h = e1.hojas[tipo]
    s = e1.soluciones[tipo]
    paradas = h[h["contenedor"] != BASE]
    assert list(paradas["contenedor"]) == s.visitados
    assert (h["contenedor"] == BASE).sum() == len(s.viajes)
    assert list(paradas["hora_llegada"]) == sorted(paradas["hora_llegada"])
    centro = paradas[paradas["zona_centro"] == "sí"]
    assert (centro["hora_llegada"] < "11:00").all()
    # La descarga lleva lo acumulado en el viaje y el margen que queda en el vehículo.
    for k, v in enumerate(e1.cargas[tipo].viajes, 1):
        filas = h[h["viaje"] == k]
        assert filas["carga_acumulada_kg"].iloc[-1] == pytest.approx(filas["carga_acumulada_kg"].iloc[-2])
        assert float(filas["margen_kg"].iloc[-1]) >= 0


def test_tabla_de_decisiones(e1):
    t = e1.contenedores
    assert len(t) == 90
    recogidos = {i for s in e1.soluciones.values() for i in s.visitados}
    assert set(t.index[t["decision"].isin(["obligatorio", "opcional"])]) == recogidos
    assert (t.loc[t["decision"] == "no se recoge", "p_no"] <= e1.riesgo_max).all()


def test_evitable_sin_truncar(e1):
    # p_evitable se trunca en 0; comprobamos que nunca hace falta, así el objetivo del motor
    # coincide con el coste esperado de los indicadores.
    est = e1.contenedores
    assert (est["p_no"] - est["p_ya"] - est["p_si"]).min() >= -1e-9


def test_validacion_con_el_calendario_real(e1):
    # Textil: 2 días, o 3 del viernes al lunes. Aceite: de lunes a lunes.
    assert e1.validacion["TEX"]["horizonte_dias"] == [2, 3]
    assert e1.validacion["ACE"]["horizonte_dias"] == [7]
