"""Coherencia del diagnóstico de 2025."""

import pytest

from madre_coraje.diagnostico import completar_pesos


def test_recuentos(diag):
    tex, ace = diag.indicadores["TEX"], diag.indicadores["ACE"]
    assert (tex["visitas"], ace["visitas"]) == (1395, 383)
    assert (tex["desbordes"], ace["desbordes"]) == (274, 68)
    assert (tex["visitas_sin_peso"], ace["visitas_sin_peso"]) == (51, 15)


def test_los_dias_suman_lo_mismo_que_las_visitas(diag):
    for tipo, i in diag.indicadores.items():
        dias = diag.dias[diag.dias["tipo"] == tipo]
        assert dias["contenedores"].sum() == i["visitas"]
        assert dias["kg"].sum() == pytest.approx(i["kg"])
        cont = diag.contenedores[diag.contenedores["tipo"] == tipo]
        assert cont["desbordes"].sum() == i["desbordes"]
        assert cont["kg"].sum() == pytest.approx(i["kg"])
        meses = diag.meses[diag.meses["tipo"] == tipo]
        assert meses["visitas"].sum() == i["visitas"]


def test_completar_pesos_no_toca_los_pesados(datos):
    h = datos.historico[datos.historico["fecha"].dt.year == 2025]
    v = completar_pesos(h)
    assert v["kg"].notna().all()
    pesadas = v["kg_recogidos"].notna()
    assert (v.loc[pesadas, "kg"] == v.loc[pesadas, "kg_recogidos"]).all()


def test_la_ruta_minima_es_cota_inferior(diag):
    assert (diag.dias["coste_min"] <= diag.dias["coste"] + 1e-6).all()
    assert (diag.dias["viajes_min"] <= diag.dias["viajes"]).all()
    for i in diag.indicadores.values():
        assert i["km_min"] <= i["km"]


def test_las_rutas_realistas_cumplen_todas_las_restricciones(diag):
    assert (diag.dias["fallos"] == "").all(), diag.dias.loc[diag.dias["fallos"] != "", "fallos"].unique()
