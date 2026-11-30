"""Los algoritmos exactos coinciden con la fuerza bruta y el validador detecta fallos."""

import itertools

import numpy as np
import pandas as pd
import pytest

from madre_coraje.datos import BASE
from madre_coraje.rutas.exacto import CiclosOptimos, repartir_en_viajes, viajes_orden_fijo
from madre_coraje.rutas.plan import construir_plan, validar_plan


def red_aleatoria(n, semilla):
    rng = np.random.default_rng(semilla)
    ids = [BASE] + [f"N{i}" for i in range(n)]
    xy = rng.uniform(0, 10, size=(n + 1, 2))
    d = np.sqrt(((xy[:, None] - xy[None]) ** 2).sum(-1))
    kg = {i: float(k) for i, k in zip(ids[1:], rng.uniform(20, 220, size=n))}
    return pd.DataFrame(d, index=ids, columns=ids), ids[1:], kg


def largo(orden, dist):
    puntos = [BASE, *orden, BASE]
    return sum(dist.at[a, b] for a, b in zip(puntos, puntos[1:]))


def particiones(elementos):
    if not elementos:
        yield []
        return
    primero, resto = elementos[0], elementos[1:]
    for parte in particiones(resto):
        yield [[primero], *parte]
        for i in range(len(parte)):
            yield [*parte[:i], [primero, *parte[i]], *parte[i + 1:]]


@pytest.mark.parametrize("semilla", range(5))
def test_held_karp_es_optimo(semilla):
    dist, ids, _ = red_aleatoria(6, semilla)
    ciclos = CiclosOptimos(ids, dist, BASE)
    for S in range(1, 1 << len(ids)):
        sub = [ids[j] for j in range(len(ids)) if S >> j & 1]
        bruto = min(largo(p, dist) for p in itertools.permutations(sub))
        assert ciclos.largo[S] == pytest.approx(bruto)
        assert sorted(ciclos.orden(S)) == sorted(sub)
        assert largo(ciclos.orden(S), dist) == pytest.approx(bruto)


@pytest.mark.parametrize("semilla", range(5))
def test_reparto_en_viajes_es_optimo(semilla):
    dist, ids, kg = red_aleatoria(6, semilla)
    carga, eur_km, eur_viaje = 400.0, 1.26, 7.0
    ciclos = CiclosOptimos(ids, dist, BASE)

    def coste(viajes):
        return sum(largo(v, dist) * eur_km + eur_viaje for v in viajes)

    viajes = repartir_en_viajes(ciclos, kg, carga, eur_km, eur_viaje)
    assert sorted(n for v in viajes for n in v) == sorted(ids)
    assert all(sum(kg[n] for n in v) <= carga for v in viajes)
    bruto = min(
        sum(min(largo(p, dist) for p in itertools.permutations(v)) * eur_km + eur_viaje for v in parte)
        for parte in particiones(ids)
        if all(sum(kg[n] for n in v) <= carga for v in parte)
    )
    assert coste(viajes) == pytest.approx(bruto)


def test_orden_fijo_descarga_cuando_no_cabe():
    kg = {"a": 600.0, "b": 600.0, "c": 300.0, "d": 100.0}
    assert viajes_orden_fijo("abcd", kg, 1400.0) == [["a", "b"], ["c", "d"]]


def test_plan_calculado_a_mano(datos, cfg):
    r = cfg.residuos["TEX"]
    kg = {"TEX-001": 200.0}
    plan = construir_plan([["TEX-001"]], kg, datos.distancias, r, cfg.jornada)
    km = 2 * 7.899
    minutos = km / 25 * 60 + 6 + 20
    assert plan.km == pytest.approx(km)
    assert plan.fin == pytest.approx(8 * 60 + minutos)
    assert plan.coste == pytest.approx(km * 0.42 + minutos / 60 * 21)


def test_validador_detecta_incumplimientos(datos, cfg):
    r = cfg.residuos["TEX"]

    def fallos(viajes, kg):
        plan = construir_plan(viajes, kg, datos.distancias, r, cfg.jornada)
        return " ".join(validar_plan(plan, kg, datos.distancias, datos.restringidos, r, cfg.jornada))

    textil = [i for i in datos.contenedores.index if i.startswith("TEX")]
    fuera = [i for i in textil if i not in datos.restringidos]
    ligero = {i: 10.0 for i in textil}

    assert fallos([["TEX-001", "TEX-002"]], ligero) == ""
    assert "carga útil" in fallos([fuera[:7]], {i: 210.0 for i in textil})
    assert "Centro" in fallos([fuera[:30], ["TEX-001"]], ligero)
    assert "jornada" in fallos([[i] for i in fuera[:15]], ligero)
    assert "más de una vez" in fallos([["TEX-001", "TEX-001"]], ligero)
