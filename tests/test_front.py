"""Paso 7: los datos de la página se generan bien a partir de results/."""

import json

import pytest

from madre_coraje import front
from madre_coraje.config import RAIZ

NECESARIOS = {
    "diagnostico": ["contenedores", "meses", "resumen"],
    "escenario1": ["contenedores", "hoja_de_ruta_TEX", "hoja_de_ruta_ACE", "resumen"],
    "escenario2": ["contenedores", "hoja_de_ruta_TEX", "hoja_de_ruta_ACE", "resumen"],
    "simulacion": ["resumen_politicas", "decision", "comprobacion_2025"],
    "sensibilidad": ["tornado", "diferencias", "precio_sensor", "precio_mejor_opcion", "umbral_desborde", "correlacion", "modelo_a_b", "conductor_jornada"],
    "motor": ["heuristica_vs_exacto"],
}


@pytest.fixture(scope="module")
def datos():
    if not (front.RESULTADOS / "sensibilidad" / "tornado.csv").exists():
        pytest.skip("faltan los resultados: ejecuta python run.py")
    return front.reunir()


def test_estan_los_archivos_que_usa_la_pagina(datos):
    for carpeta, archivos in NECESARIOS.items():
        for archivo in archivos:
            assert archivo in datos[carpeta], f"{carpeta}/{archivo}"
    assert len(datos["contenedores"]) == 91
    assert datos["parametros"]["sensor"]["instalacion_eur"] > 0
    assert datos["recuento"]["recogidas"] > 0


def test_json_valido_sin_nan(datos):
    texto = json.dumps(datos, allow_nan=False)
    assert "NaN" not in texto


def test_rutas_dibujables(datos):
    """Cada parada de las hojas de ruta tiene coordenadas y las horas avanzan."""
    ids = {c["id"] for c in datos["contenedores"]}
    for escenario in ("escenario1", "escenario2"):
        for tipo in ("TEX", "ACE"):
            hoja = datos[escenario][f"hoja_de_ruta_{tipo}"]
            assert hoja[-1]["contenedor"] == "BASE"
            horas = [f["hora_llegada"] for f in hoja]
            assert horas == sorted(horas)
            assert all(f["contenedor"] in ids for f in hoja)


def test_guardar(tmp_path, datos):
    destino = front.guardar(datos, tmp_path)
    texto = destino.read_text(encoding="utf-8")
    assert texto.startswith("//")
    cuerpo = texto.split("window.DATOS = ", 1)[1].rstrip().rstrip(";")
    assert json.loads(cuerpo)["simulacion"]["decision"] == datos["simulacion"]["decision"]


def test_la_pagina_carga_sus_scripts():
    html = (RAIZ / "front" / "index.html").read_text(encoding="utf-8")
    for js in ("datos.js", "js/comun.js", "js/graficos.js", "js/herramienta.js", "js/preguntas.js", "js/app.js"):
        assert f'src="{js}"' in html
        if js != "datos.js":
            assert (RAIZ / "front" / js).exists()
