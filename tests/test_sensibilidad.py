"""Paso 6: análisis de sensibilidad (con un horizonte corto para que el test sea rápido)."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from madre_coraje import historico, sensibilidad, simulacion


@pytest.fixture(scope="module")
def corto(datos, cfg, e1, e2, tmp_path_factory):
    from madre_coraje import diagnostico
    c = replace(cfg, simulacion=replace(cfg.simulacion, dias=14, replicas=2, replicas_piloto=1,
                                        fracciones_sensorizadas=(0.1,)),
                sensibilidad=replace(cfg.sensibilidad, replicas=2, coste_desborde_factor=(2.0,),
                                     duracion_rachas_dias=(15.0,), fin_de_semana=(1.0,), sigma_sensor=(8.0,),
                                     lecturas_perdidas=(0.1,), riesgo_max=(0.15,), correlacion=(0.2,),
                                     factor_a_b=(2.0,)))
    sim = simulacion.ejecutar(datos, c, e2.estimacion.modelos, diagnostico.ejecutar(datos, c).indicadores,
                              e1.estimacion, e2.estimacion.estimaciones)
    carpeta = tmp_path_factory.mktemp("sensibilidad")
    r = sensibilidad.ejecutar(datos, c, sim, e1, e2)
    sensibilidad.guardar(r, c, carpeta)
    return r, c, sim, carpeta


def test_variantes_y_base(corto):
    r, c, sim, _ = corto
    assert set(r.anual["parametro"]) == set(sensibilidad.PARAMETROS)
    assert r.anual.groupby(["parametro", "valor", "politica", "tipo"]).size().eq(2).all()
    # La base usa las mismas réplicas que el paso 5 y da la misma diferencia con − sin.
    a = sim.anual.set_index(["replica", "politica", "tipo"])["coste_total"]
    for tipo in ("TEX", "ACE"):
        esperada = np.mean([a[(s, "con sensores", tipo)] - a[(s, "sin sensores", tipo)] for s in (2027, 2028)])
        b = r.diferencias.query("parametro == 'base' and tipo == @tipo")["dif_media"].iloc[0]
        assert b == pytest.approx(esperada)


def test_cada_variante_usa_su_coste_del_desborde(corto):
    r, c, _, _ = corto
    g = r.anual[r.anual["parametro"] == "coste_desborde_factor"]
    cd = g["tipo"].map({t: x.coste_desborde_eur * 2 for t, x in c.residuos.items()})
    assert (g["coste_desbordes"] - g["desbordes"] * cd).abs().max() < 1e-6


def test_aplicar():
    f = simulacion.factores_fin_de_semana(1.5)
    assert f.mean() == pytest.approx(1.0) and f[5] / f[0] == pytest.approx(1.5)
    assert np.allclose(simulacion.factores_fin_de_semana(1.0), 1.0)


def test_precio_que_iguala(corto):
    """Con la instalación que iguala, con y sin sensores cuestan lo mismo."""
    r, c, sim, _ = corto
    s = c.sensor
    for _, f in r.precio.iterrows():
        g = sensibilidad._emparejar(sim.anual, f["politica"])
        h = g[g["tipo"] == f["tipo"]]
        coste = f["sensores"] * (f["instalacion_que_iguala"] / s.vida_util_anios + 12 * s.cuota_eur_mes)
        operativo = h["coste_total_sin"] - (h["coste_total"] - h["coste_sensores"])
        assert coste - operativo.mean() == pytest.approx(0.0, abs=1e-6)


def test_reutilizar_lo_guardado(corto, datos, e1, e2):
    r, c, sim, carpeta = corto
    r2 = sensibilidad.ejecutar(datos, c, sim, e1, e2, carpeta, reutilizar=True)
    assert r2.reutilizada
    num = r.diferencias.select_dtypes("number").columns
    assert np.allclose(r2.diferencias[num].to_numpy(float), r.diferencias[num].to_numpy(float), equal_nan=True)
    # Con otra configuración no se reutiliza: en cualquier apartado, también el del escenario 2.
    huella = sensibilidad._huella(c)
    for otra in (replace(c, sensibilidad=replace(c.sensibilidad, replicas=3)),
                 replace(c, escenario2=replace(c.escenario2, riesgo_max=0.10)),
                 replace(c, planificacion=replace(c.planificacion, riesgo_carga_viaje=0.10))):
        assert sensibilidad._huella(otra) != huella


def test_huella_de_datos_y_codigo(cfg, tmp_path):
    """Si cambian los datos de entrada o el código, la huella cambia."""
    for carpeta, archivo in (("data/raw", "contenedores.csv"), ("src/madre_coraje", "mundo.py")):
        (tmp_path / carpeta).mkdir(parents=True)
        (tmp_path / carpeta / archivo).write_text("uno\n", encoding="utf-8")
    antes = sensibilidad._huella(cfg, tmp_path)
    assert sensibilidad._huella(cfg, tmp_path) == antes
    (tmp_path / "data/raw/contenedores.csv").write_text("dos\n", encoding="utf-8")
    despues_datos = sensibilidad._huella(cfg, tmp_path)
    (tmp_path / "src/madre_coraje/mundo.py").write_text("dos\n", encoding="utf-8")
    assert len({antes, despues_datos, sensibilidad._huella(cfg, tmp_path)}) == 3


def test_correlacion_del_23_11(corto):
    r, *_ = corto
    t = r.correlacion
    for (esc, tipo), g in t.groupby(["escenario", "tipo"]):
        g = g.sort_values("rho")
        assert g["misma_ruta"].iloc[0] and g["coste_extra"].iloc[0] == 0
        # Más correlación, más riesgo de que el plan no quepa; la cota prudente nunca sale más barata.
        assert g["prob_exceso_plan_actual"].is_monotonic_increasing
        assert (g["coste_extra"] >= -1e-6).all()
        assert (g["prob_exceso_nuevo_plan"] <= 0.05 + 1e-9).all()


def test_modelo_a_b(corto, e2):
    r, *_ = corto
    t = r.modelo_ab
    base = t[(t["factor_a"] == 1) & (t["factor_b"] == 1)].set_index("tipo")
    for tipo in ("TEX", "ACE"):
        assert base.at[tipo, "coste_ruta"] == pytest.approx(e2.indicadores[tipo]["coste_ruta"])
    doble_b = t[(t["tipo"] == "TEX") & (t["factor_b"] == 2)].iloc[0]
    assert doble_b["b"] == pytest.approx(2 * base.at["TEX", "b"])


def test_con_parametros_sin_cambios_da_el_mismo_modelo(datos, cfg, e2):
    m = e2.estimacion.modelos["TEX"]
    hist = datos.historico[datos.historico["fecha"] < pd.Timestamp(cfg.fecha_plan)]
    obs = historico.observaciones(hist, datos.contenedores, "TEX")
    m1 = historico.con_parametros(m, obs)
    assert all(np.allclose(m1.pesos[i], m.pesos[i]) for i in m.ids)
    assert historico.con_parametros(m, obs, factor_a=2).a == pytest.approx(2 * m.a)


def test_informe(corto):
    r, c, _, carpeta = corto
    texto = (carpeta / "informe.md").read_text(encoding="utf-8")
    for titulo in ("Qué parámetros mueven la decisión", "Precio del sensor", "contenedores correlacionados",
                   "otros a y b"):
        assert titulo in texto


def test_mejor_opcion_segun_el_precio(cfg):
    """Cuota 1,80 €/mes y 5 años: n sensores cuestan n·(P/5 + 21,6) − A_n frente a ninguno.
    Con A_2 = 100 y A_4 = 150: 2 iguala a ninguno en P = 142; 4 iguala a 2 en P = 17."""
    from dataclasses import replace as cambiar
    c = cambiar(cfg, sensor=cambiar(cfg.sensor, cuota_eur_mes=1.8, vida_util_anios=5, instalacion_eur=100.0))
    precio = pd.DataFrame({"politica": ["dos", "cuatro"], "tipo": "TEX", "sensores": [2, 4],
                           "ahorro_por_sensor_anio": [50.0, 37.5]})
    t = sensibilidad.mejor_por_precio(precio, c)
    assert list(t["sensores"]) == [4, 2, 0]
    assert t["desde_eur"].tolist()[1:] == pytest.approx([17.0, 142.0])
    assert pd.isna(t["hasta_eur"].iloc[-1])
    assert t["incluye_precio_actual"].tolist() == [False, True, False]
