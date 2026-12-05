import pytest

from madre_coraje import diagnostico, escenario1, escenario2
from madre_coraje.config import cargar_config
from madre_coraje.datos import cargar_datos


@pytest.fixture(scope="session")
def cfg():
    return cargar_config()


@pytest.fixture(scope="session")
def datos(cfg):
    return cargar_datos(cfg)


@pytest.fixture(scope="session")
def diag(datos, cfg):
    return diagnostico.ejecutar(datos, cfg)


@pytest.fixture(scope="session")
def e1(datos, cfg):
    return escenario1.ejecutar(datos, cfg)


@pytest.fixture(scope="session")
def e2(datos, cfg, e1):
    return escenario2.ejecutar(datos, cfg, e1)
