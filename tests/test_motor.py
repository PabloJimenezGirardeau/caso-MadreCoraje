"""El motor de rutas da el óptimo (contra fuerza bruta y contra programación dinámica)."""

import itertools
from dataclasses import replace

import pytest

from madre_coraje.datos import BASE
from madre_coraje.rutas.cpsat import resolver_exacto
from madre_coraje.rutas.exacto import CiclosOptimos, RepartoEnViajes
from madre_coraje.rutas.heuristica import resolver_heuristica
from madre_coraje.rutas.plan import construir_plan, validar_plan
from madre_coraje.rutas.problema import Candidato, Problema, max_viajes
from madre_coraje.rutas.validacion_motor import problema_aleatorio


def fuerza_bruta(p: Problema):
    """Mejor solución probando todos los órdenes y todos los cortes en viajes.

    Devuelve (obligatorios no visitados del más al menos urgente, coste).
    """
    por_id, restringidos = p.por_id, {c.id for c in p.contenedores if c.restringido}
    kg = {c.id: c.kg for c in p.contenedores}
    urgentes = [c.id for c in p.obligatorios]
    mejor = (tuple([True] * len(urgentes)), p.riesgo_eur([]))
    ids = list(por_id)
    for tam in range(1, len(ids) + 1):
        for orden in itertools.permutations(ids, tam):
            falta = tuple(i not in orden for i in urgentes)
            for cortes in itertools.product((False, True), repeat=tam - 1):
                viajes = [[orden[0]]]
                for corta, nodo in zip(cortes, orden[1:]):
                    if corta:
                        viajes.append([nodo])
                    else:
                        viajes[-1].append(nodo)
                plan = construir_plan(viajes, kg, p.dist, p.residuo, p.jornada)
                valor = (falta, plan.coste + p.riesgo_eur(orden))
                if valor < mejor and not validar_plan(plan, kg, p.dist, restringidos, p.residuo, p.jornada):
                    mejor = valor
    return mejor


@pytest.mark.parametrize("tipo", ["TEX", "ACE"])
@pytest.mark.parametrize("semilla", range(3))
@pytest.mark.parametrize("centro_fin, fin, riesgo_max", [
    (660, 900, 0.5), (508, 900, 0.07), (514, 900, 1.0), (660, 535, 0.07), (660, 550, 0.5),
    (512, 545, 0.07),
])
def test_exacto_contra_fuerza_bruta(datos, cfg, tipo, semilla, centro_fin, fin, riesgo_max):
    """Con ventana y jornada normales y también tan cortas que obligan a renunciar."""
    p = problema_aleatorio(datos, cfg, tipo, 4, 100 + semilla)
    # Dos contenedores del Centro para que la ventana importe.
    marcados = tuple(
        replace(c, restringido=k < 2, prob=max(c.prob, 0.1 * (k + 1)))
        for k, c in enumerate(p.contenedores)
    )
    p = replace(p, contenedores=marcados, riesgo_max=riesgo_max,
                jornada=replace(p.jornada, centro_fin=centro_fin, fin=fin))
    falta, coste = fuerza_bruta(p)
    s = resolver_exacto(p)
    assert not s.fallos
    assert tuple(c.id in s.aplazados for c in p.obligatorios) == falta
    assert s.objetivo == pytest.approx(coste, abs=1e-3)
    assert s.optimo
    h = resolver_heuristica(p)
    assert not h.fallos
    assert h.objetivo >= s.objetivo - 1e-3 or h.aplazados != s.aplazados


@pytest.mark.parametrize("tipo", ["TEX", "ACE"])
@pytest.mark.parametrize("semilla", range(6))
def test_exacto_contra_programacion_dinamica(datos, cfg, tipo, semilla):
    """Sobre TODOS los contenedores: comprueba también el filtro del 7 % y el tope de viajes."""
    p = problema_aleatorio(datos, cfg, tipo, 9, 200 + semilla)
    ids = [c.id for c in p.contenedores]
    kg = {c.id: c.kg for c in p.contenedores}
    reparto = RepartoEnViajes(CiclosOptimos(ids, p.dist, BASE), kg, p.residuo.carga_util_kg,
                              p.eur_km, p.eur_viaje)
    obligados = {c.id for c in p.obligatorios}
    mejor = float("inf")
    for S in range(1 << len(ids)):
        dentro = {i for k, i in enumerate(ids) if S >> k & 1}
        if obligados <= dentro:
            mejor = min(mejor, reparto.coste[S] + p.eur_visita * len(dentro) + p.riesgo_eur(dentro))
    s = resolver_exacto(p)
    assert s.optimo and not s.fallos
    assert s.objetivo == pytest.approx(mejor, abs=1e-3)


def test_umbral_de_coste(datos, cfg):
    for tipo in ("TEX", "ACE"):
        p = problema_aleatorio(datos, cfg, tipo, 6, 0)
        assert p.umbral_coste == pytest.approx(0.07)


def test_la_matriz_cumple_la_desigualdad_triangular(datos):
    """El filtro del 7 % se apoya en esto (salvo el redondeo a metros de la matriz)."""
    d = datos.distancias.to_numpy()
    for k in range(len(d)):
        assert (d <= d[:, [k]] + d[[k], :] + 0.002).all()


def test_si_no_cabe_todo_se_aplaza_lo_menos_urgente(datos, cfg):
    cont = datos.contenedores[datos.contenedores["tipo"] == "TEX"]
    todos = tuple(
        Candidato(i, 220.0, 0.5 + 0.5 * k / 60, restringido=bool(cont.at[i, "restringida"]))
        for k, i in enumerate(cont.index)
    )
    p = Problema(cfg.residuos["TEX"], cfg.jornada, todos, datos.distancias, 0.07)
    s = resolver_heuristica(p, iteraciones=2)
    assert not s.fallos
    assert s.aplazados and s.visitados
    por_id = p.por_id
    assert s.aplazados == sorted(s.aplazados, key=lambda i: por_id[i].urgencia)
    # El más urgente entra, y en conjunto lo visitado es más urgente que lo aplazado.
    assert p.obligatorios[0].id in s.visitados
    media = lambda ids: sum(por_id[i].prob for i in ids) / len(ids)
    assert media(s.visitados) > media(s.aplazados)


def test_solo_opcionales_abre_un_viaje_si_compensa_en_conjunto(datos, cfg):
    """Fallo detectado en la batería: uno a uno no compensaban y no se salía de la base."""
    p = problema_aleatorio(datos, cfg, "ACE", 6, 4)
    assert not p.obligatorios
    assert resolver_heuristica(p).objetivo == pytest.approx(resolver_exacto(p).objetivo, abs=1e-3)


def test_sin_candidatos(datos, cfg):
    p = Problema(cfg.residuos["TEX"], cfg.jornada, (Candidato("TEX-001", 50.0, 0.01),),
                 datos.distancias, 0.07)
    for s in (resolver_exacto(p), resolver_heuristica(p)):
        assert s.viajes == [] and s.plan.km == 0 and not s.fallos
        assert s.objetivo == pytest.approx(0.30)


def test_tope_de_viajes(datos, cfg):
    ids = [i for i in datos.contenedores.index if i.startswith("TEX")][:7]

    def tope(kg):
        p = Problema(cfg.residuos["TEX"], cfg.jornada,
                     tuple(Candidato(i, kg, 1.0) for i in ids), datos.distancias, 0.07)
        return max_viajes(p, ids)

    assert tope(100.0) == 1  # 700 kg: todo cabe junto
    assert tope(210.0) == 3  # 1.470 kg


@pytest.mark.parametrize("semilla", range(4))
def test_la_heuristica_se_acerca_al_optimo(datos, cfg, semilla):
    p = problema_aleatorio(datos, cfg, "TEX", 11, 300 + semilla)
    exacta, h = resolver_exacto(p), resolver_heuristica(p)
    assert not h.fallos
    assert exacta.objetivo - 1e-3 <= h.objetivo <= 1.03 * exacta.objetivo


# --- Correcciones de la revisión técnica (puntos 2.1 a 2.4) ---------------------------------

def _textil_fuera_del_centro(datos):
    c = datos.contenedores
    return [i for i in c.index if i.startswith("TEX") and not c.at[i, "restringida"]]


@pytest.mark.parametrize("n", [3, 4, 5, 6])
def test_centro_a_tiempo_con_cinco_o_mas_viajes(datos, cfg, n):
    """2.1: con 5 o más viajes, el viaje del Centro tiene que acabar antes de las 11:00."""
    fuera = _textil_fuera_del_centro(datos)
    cands = tuple(Candidato(i, 200.0, 1.0) for i in fuera[:n]) + (
        Candidato("TEX-001", 200.0, 0.9, restringido=True),
    )
    tex = replace(cfg.residuos["TEX"], carga_util_kg=250.0)  # un contenedor por viaje
    p = Problema(tex, cfg.jornada, cands, datos.distancias, 0.07)
    s = resolver_heuristica(p, iteraciones=0)
    assert not s.fallos
    if n == 6:  # siete viajes no caben en la jornada: se aplaza el menos urgente
        assert s.aplazados == ["TEX-001"]
        return
    assert len(s.viajes) == n + 1
    parada = next(x for x in s.plan.paradas if x.id == "TEX-001")
    assert parada.salida <= cfg.jornada.centro_fin


def test_contenedor_mas_pesado_que_la_carga_util(datos, cfg):
    """2.2: si no cabe ni en un viaje vacío, se aplaza; nunca se abre un viaje imposible."""
    fuera = _textil_fuera_del_centro(datos)
    tex = replace(cfg.residuos["TEX"], carga_util_kg=150.0)
    p = Problema(tex, cfg.jornada, (Candidato(fuera[0], 200.0, 1.0), Candidato(fuera[1], 120.0, 1.0)),
                 datos.distancias, 0.07)
    for s in (resolver_heuristica(p), resolver_exacto(p)):
        assert not s.fallos
        assert s.aplazados == [fuera[0]]
        assert s.visitados == [fuera[1]]


def test_cabe_no_acepta_una_ruta_con_fallos(datos, cfg, monkeypatch):
    """2.3: una ruta que visita a todos pero incumple algo no demuestra que quepan."""
    from madre_coraje.rutas import cpsat

    p = problema_aleatorio(datos, cfg, "TEX", 4, 0)
    ids = [c.id for c in p.contenedores]
    invalida = resolver_heuristica(replace(p, riesgo_max=-1.0))
    invalida.fallos = ["inventado para la prueba"]
    monkeypatch.setattr(cpsat, "resolver_heuristica", lambda *a, **k: invalida)
    monkeypatch.setattr(cpsat, "_resolver_modelo", lambda *a, **k: (cpsat.IMPOSIBLE, None, None))
    assert cpsat._cabe(p, ids, 1.0) is False


def test_sin_respuesta_no_es_imposible(datos, cfg, monkeypatch):
    """2.4: si el solver no responde a tiempo, el urgente no se aplaza y se avisa."""
    from madre_coraje.rutas import cpsat

    p = problema_aleatorio(datos, cfg, "TEX", 6, 1)
    urgentes = [c.id for c in p.obligatorios]
    assert len(urgentes) >= 2
    dudoso = urgentes[1]
    respuestas = {tuple(urgentes): False}
    monkeypatch.setattr(
        cpsat, "_cabe", lambda p_, ids, limite: None if ids[-1] == dudoso else respuestas.get(tuple(ids), True)
    )
    obligados, dudosos = cpsat.elegir_obligados(p)
    assert dudoso in obligados and dudosos == [dudoso]


def test_si_cpsat_no_responde_se_devuelve_la_heuristica(datos, cfg, monkeypatch):
    """2.4: nunca se pierde una ruta válida por agotar el tiempo, ni se presenta como óptima."""
    from madre_coraje.rutas import cpsat

    p = problema_aleatorio(datos, cfg, "TEX", 9, 2)
    monkeypatch.setattr(cpsat, "_resolver_modelo", lambda *a, **k: (cpsat.SIN_RESPUESTA, None, None))
    s = cpsat.resolver_exacto(p, limite_s=1.0)
    assert s.metodo == "heurística" and s.estado == "heurística"
    assert not s.fallos and not s.optimo
    assert any("sin respuesta" in a for a in s.avisos)


def test_optimo_exige_ruta_valida(datos, cfg):
    p = problema_aleatorio(datos, cfg, "TEX", 6, 0)
    s = resolver_exacto(p)
    assert s.optimo and s.estado == "óptimo"
    s.fallos = ["inventado para la prueba"]
    assert not s.optimo


def test_cabe_distingue_sin_respuesta_de_imposible(datos, cfg, monkeypatch):
    """2.4: sin respuesta del solver, _cabe no sabe (None); solo IMPOSIBLE es un no."""
    from madre_coraje.rutas import cpsat

    p = problema_aleatorio(datos, cfg, "TEX", 4, 0)
    ids = [c.id for c in p.contenedores]
    sin_ruta = resolver_heuristica(replace(p, riesgo_max=-1.0))
    sin_ruta.aplazados = ids[:1]  # la heurística no logra meterlos a todos
    monkeypatch.setattr(cpsat, "resolver_heuristica", lambda *a, **k: sin_ruta)
    for estado, esperado in ((cpsat.SIN_RESPUESTA, None), (cpsat.IMPOSIBLE, False)):
        monkeypatch.setattr(cpsat, "_resolver_modelo", lambda *a, e=estado, **k: (e, None, None))
        assert cpsat._cabe(p, ids, 1.0) is esperado


def test_benchmark_solo_compara_lo_comparable():
    """Revisión: sin óptimo demostrado, con otras prioridades o con referencia cero no hay exceso."""
    import pandas as pd
    from madre_coraje.rutas import validacion_motor as vm
    t = pd.DataFrame({
        "optimo_demostrado": [True, False, True, True, True],
        "misma_prioridad_5": [True, True, False, True, True],
        "exacto": [100.0, 100.0, 100.0, 0.0, 100.0],
        "heuristica_5": [101.0, 90.0, 80.0, 5.0, 99.0],
        "s_heuristica_5": [0.1] * 5, "s_exacto": [0.1] * 5, "valida": [True] * 5,
    })
    r = vm.marcar_comparables(t, iteraciones=(5,))
    assert r["comparable_5"].tolist() == [True, False, False, False, True]
    assert r["exceso_pct_5"].iloc[0] == pytest.approx(1.0) and r["exceso_pct_5"].iloc[1:4].isna().all()
    # Por debajo de un óptimo demostrado: no cuenta como acierto, se señala.
    vm.ITERACIONES, antes = (5,), vm.ITERACIONES
    try:
        texto = vm.resumen_texto(r)
    finally:
        vm.ITERACIONES = antes
    assert "2 de 5 comparables" in texto and "coincide en 0" in texto and "por debajo del óptimo" in texto
