"""Lectura de config/parametros.toml."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
RUTA_CONFIG = RAIZ / "config" / "parametros.toml"


@dataclass(frozen=True)
class Residuo:
    """Parámetros de un tipo de residuo y de su vehículo."""

    tipo: str
    nombre: str
    capacidad_contenedor_kg: float
    carga_util_kg: float
    coste_eur_km: float
    min_vaciado: float
    min_descarga: float
    coste_desborde_eur: float
    frecuencia_dias: int


@dataclass(frozen=True)
class Jornada:
    """Horario (minutos desde medianoche), velocidad y coste del conductor."""

    inicio: int
    fin: int
    centro_inicio: int
    centro_fin: int
    velocidad_kmh: float
    conductor_eur_h: float

    def minutos(self, km: float) -> float:
        return km / self.velocidad_kmh * 60.0


@dataclass(frozen=True)
class Sensor:
    instalacion_eur: float
    cuota_eur_mes: float
    vida_util_anios: float
    error_puntos: float
    lecturas_perdidas: float

    @property
    def coste_anual_eur(self) -> float:
        return self.instalacion_eur / self.vida_util_anios + 12.0 * self.cuota_eur_mes


DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


@dataclass(frozen=True)
class Planificacion:
    hora_lectura: int                     # minutos desde medianoche
    horas_hasta_recogida: float
    riesgo_carga_viaje: float           # P(kg de un viaje > carga útil) máxima
    dias_ruta: dict[str, tuple[int, ...]]  # por tipo de residuo: días de la semana con ruta (0 = lunes)

    def es_dia_de_ruta(self, tipo: str, fecha) -> bool:
        return pd.Timestamp(fecha).day_of_week in self.dias_ruta[tipo]

    def siguiente_ruta(self, tipo: str, fecha) -> pd.Timestamp:
        """Siguiente día de ruta después de `fecha`: la oportunidad si ese día no se recoge."""
        d = pd.Timestamp(fecha).normalize()
        return next(d + pd.Timedelta(days=k) for k in range(1, 8)
                    if (d + pd.Timedelta(days=k)).day_of_week in self.dias_ruta[tipo])


@dataclass(frozen=True)
class Escenario1:
    riesgo_max: float
    fecha_corte_validacion: str


@dataclass(frozen=True)
class Escenario2:
    riesgo_max: float
    riesgos_curva: tuple[float, ...]
    fecha_corte_entrenamiento: str
    fecha_corte_seleccion: str
    min_contenedores_grupo: int
    radio_vecinos_km: float


@dataclass(frozen=True)
class Simulacion:
    replicas_comprobacion: int
    duracion_rachas_dias: float
    semilla: int
    dias: int
    replicas: int
    replicas_piloto: int
    fracciones_sensorizadas: tuple[float, ...]
    procesos: int


@dataclass(frozen=True)
class Sensibilidad:
    replicas: int
    coste_desborde_factor: tuple[float, ...]
    duracion_rachas_dias: tuple[float, ...]
    fin_de_semana: tuple[float, ...]
    sigma_sensor: tuple[float, ...]
    lecturas_perdidas: tuple[float, ...]
    riesgo_max: tuple[float, ...]
    correlacion: tuple[float, ...]
    factor_a_b: tuple[float, ...]
    precio_instalacion_eur: tuple[float, ...]


@dataclass(frozen=True)
class Config:
    anio_diagnostico: int
    fecha_plan: str
    jornada: Jornada
    residuos: dict[str, Residuo]
    sensor: Sensor
    planificacion: Planificacion
    escenario1: Escenario1
    escenario2: Escenario2
    simulacion: Simulacion
    sensibilidad: Sensibilidad


def a_minutos(hora: str) -> int:
    h, m = hora.split(":")
    return int(h) * 60 + int(m)


def a_hora(minutos: float) -> str:
    total = int(round(minutos))
    return f"{total // 60:02d}:{total % 60:02d}"


def cargar_config(ruta: Path = RUTA_CONFIG) -> Config:
    with open(ruta, "rb") as fichero:
        toml = tomllib.load(fichero)
    j = toml["jornada"]
    return Config(
        anio_diagnostico=toml["general"]["anio_diagnostico"],
        fecha_plan=toml["general"]["fecha_plan"],
        jornada=Jornada(
            inicio=a_minutos(j["inicio"]),
            fin=a_minutos(j["fin"]),
            centro_inicio=a_minutos(j["centro_inicio"]),
            centro_fin=a_minutos(j["centro_fin"]),
            velocidad_kmh=j["velocidad_kmh"],
            conductor_eur_h=j["conductor_eur_h"],
        ),
        residuos={t: Residuo(tipo=t, **v) for t, v in toml["residuos"].items()},
        sensor=Sensor(**toml["sensor"]),
        planificacion=Planificacion(
            hora_lectura=a_minutos(toml["planificacion"]["hora_lectura"]),
            horas_hasta_recogida=toml["planificacion"]["horas_hasta_recogida"],
            riesgo_carga_viaje=toml["planificacion"]["riesgo_carga_viaje"],
            dias_ruta={t: tuple(DIAS_SEMANA.index(d) for d in dias)
                       for t, dias in toml["planificacion"]["dias_ruta"].items()},
        ),
        escenario1=Escenario1(**toml["escenario1"]),
        escenario2=Escenario2(**{**toml["escenario2"],
                                 "riesgos_curva": tuple(toml["escenario2"]["riesgos_curva"])}),
        simulacion=Simulacion(**{**toml["simulacion"],
                                 "fracciones_sensorizadas": tuple(toml["simulacion"]["fracciones_sensorizadas"])}),
        sensibilidad=Sensibilidad(**{k: tuple(v) if isinstance(v, list) else v
                                     for k, v in toml["sensibilidad"].items()}),
    )
