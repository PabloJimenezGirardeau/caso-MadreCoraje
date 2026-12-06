# Escenario 2 (sin sensores): ruta del 2026-11-23

Llenado estimado solo con el histórico de recogidas; las lecturas solo se usan para medir. Riesgo máximo: 7 %, el mismo que con sensores.

## Modelo

Elección por verosimilitud predictiva media en may-ago 2026 (ajuste hasta el 30/04):

| Residuo | Modelo | Parámetros | Log-verosimilitud media | Elegido |
|---|---|---:|---:|:---:|
| TEX | ninguna | 8 | -3,307 |  |
| TEX | armonica | 10 | -3,275 |  |
| TEX | mensual | 19 | -3,129 |  |
| TEX | mensual + tendencia | 20 | -3,081 | sí |
| ACE | ninguna | 6 | -3,158 |  |
| ACE | armonica | 8 | -3,159 |  |
| ACE | mensual | 17 | -2,413 |  |
| ACE | mensual + tendencia | 18 | -2,330 | sí |

| | TEX | ACE |
|---|---:|---:|
| CV de lo depositado en 14 días | 0,21 | 0,12 |
| CV en 28 días | 0,16 | 0,10 |
| Tendencia anual | 6,1 % | 4,9 % |
| Dispersión de ritmos entre contenedores (log) | 0,47 | 0,45 |

Factor de cada mes (media 1):

| | ene | feb | mar | abr | may | jun | jul | ago | sep | oct | nov | dic |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| TEX | 1,08 | 0,87 | 0,99 | 1,19 | 1,13 | 1,03 | 0,84 | 0,68 | 1,02 | 1,23 | 1,02 | 0,91 |
| ACE | 1,28 | 0,99 | 0,92 | 1,07 | 1,37 | 0,93 | 0,77 | 0,68 | 0,87 | 0,94 | 0,98 | 1,21 |

## Validación (ajuste hasta el 31/08, recogidas posteriores)

| | TEX | ACE |
|---|---:|---:|
| Recogidas | 337 | 90 |
| Error medio de los kg | 18,0 | 5,5 |
| Ídem, kg medios por día × días | 24,4 | 8,8 |
| Desbordes observados / previstos | 81 / 85,4 | 10 / 10,1 |
| Anticipados con el 7 % | 81 de 81 | 10 de 10 |
| Falsas alarmas con el 7 % | 72 de 256 | 8 de 80 |
| Anticipados / falsas alarmas, regla ingenua | 75 / 70 | 10 / 20 |
| Brier (ingenua) | 0,046 (0,076) | 0,033 (0,043) |
| Recogidas con kg conocidos (pesadas o desbordadas) | 325 | 88 |
| … dentro del intervalo del 80 % / 50 % | 86 % / 62 % | 80 % / 48 % |
| … del 80 %: desbordadas / resto | 100 % / 82 % | 100 % / 77 % |

Regla ingenua: kg medios por día del contenedor; avisa si se desbordó en más del 7 % de sus recogidas.

## Comprobación con las lecturas de los sensores (mismo modelo, sin reajustar)

| | TEX | ACE |
|---|---:|---:|
| Días de ruta | 24 | 8 |
| Días hasta la siguiente ruta | 2 o 3 | 7 |
| Casos (contenedor sin recoger hasta la siguiente ruta) | 969 | 175 |
| No evaluables (falta la última lectura) | 19 | 5 |
| Error medio del nivel (puntos) | 7,3 | 4,7 |
| Ídem, regla ingenua | 10,8 | 5,9 |
| Llegaron a 100 antes de la siguiente ruta | 93 | 8 |
| … ya estaban a 100 el día de ruta / se llenaron después | 49 / 44 | 2 / 6 |
| Anticipados con el 7 % | 93 de 93 | 8 de 8 |
| Falsas alarmas con el 7 % | 109 de 876 | 8 de 167 |
| Anticipados / falsas alarmas, regla ingenua | 85 / 334 | 8 / 51 |

## ¿Los contenedores nuevos restan carga a sus vecinos?

| Nuevo | Alta | Días observados después | Vecinos (≤ 1 km) | Cambio vecinos | Cambio resto | Efecto | IC 95 % |
|---|---|---:|---:|---:|---:|---:|---|
| TEX-021 | 2026-09-01 | 80 | 5 | 6,7 % | 8,5 % | -1,7 % | -9 a 7 % |
| TEX-032 | 2026-06-15 | 116 | 3 | -11,8 % | -11,9 % | 0,1 % | -16 a 19 % |
| TEX-060 | 2026-10-05 | 46 | 2 | 21,3 % | 20,5 % | 0,7 % | -9 a 12 % |

Análisis exploratorio: no se usa para ajustar el modelo. Un intervalo que cruza el 0 dice que no se detecta un efecto con estos datos, no que no lo haya.

## Plan del día

| Indicador | TEX | ACE |
|---|---:|---:|
| Contenedores recogidos | 14 | 5 |
| Viajes | 2 | 1 |
| Km | 39,3 | 21,4 |
| Hora de fin (descargado) | 11:38 | 09:26 |
| Kg esperados | 2.339 | 469 |
| Kg por viaje: esperados / percentil 95 | 1.181 / 1.316 · 1.158 / 1.302 | 469 / 506 |
| Probabilidad de que un viaje no quepa (máx.) | 0,4 % | 0,0 % |
| Coste de la ruta (€) | 92,97 | 35,76 |
| Desbordes nuevos esperados (modelo) | 0,38 | 0,10 |
| Coste total esperado (€) | 104,50 | 37,81 |
| Óptimo del modelo linealizado | sí | sí |
| Riesgo de carga verificado (convolución) | sí | sí |
| Plan de carga | probabilístico | probabilístico |
| Desbordes nuevos esperados según los sensores | 1,10 | 0,03 |

### TEX: viajes

- Viaje 1: TEX-042 → TEX-001 → TEX-007 → TEX-008 → TEX-031 → TEX-020 → TEX-028
- Viaje 2: TEX-060 → TEX-059 → TEX-040 → TEX-044 → TEX-005 → TEX-011 → TEX-046

### ACE: viajes

- Viaje 1: ACE-029 → ACE-014 → ACE-016 → ACE-017 → ACE-019

## Frente al escenario 1 (con sensores)

- **TEX**: error medio del nivel frente a la lectura de las 06:00 7,7 puntos (59 de 60 lecturas; sesgo -2,1) y frente al nivel filtrado con sensores 6,1. Deja sin recoger (riesgo según sensores): TEX-023 (65 %), TEX-025 (11 %), TEX-030 (24 %). Recoge de más: TEX-001, TEX-011, TEX-020, TEX-031, TEX-046.
- **ACE**: error medio del nivel frente a la lectura de las 06:00 4,3 puntos (28 de 30 lecturas; sesgo -1,2) y frente al nivel filtrado con sensores 3,2. Deja sin recoger (riesgo según sensores): ninguno. Recoge de más: ACE-029.

## Curva de riesgo

| Residuo | Riesgo máx. | Contenedores | Km | Ruta (€) | Desbordes (modelo) | Desbordes (sensores) | Total según sensores (€) |
|---|---:|---:|---:|---:|---:|---:|---:|
| TEX | 3 % | 17 | 41,4 | 108,84 | 0,25 | 0,97 | 138,01 |
| TEX | 5 % | 15 | 40,2 | 96,14 | 0,32 | 0,96 | 124,88 |
| TEX | 7 % | 14 | 39,3 | 92,97 | 0,38 | 1,10 | 126,11 |
| TEX | 10 % | 12 | 31,3 | 78,63 | 0,49 | 1,08 | 111,14 |
| TEX | 15 % | 12 | 31,3 | 78,63 | 0,49 | 1,08 | 111,14 |
| TEX | 20 % | 12 | 31,3 | 78,63 | 0,49 | 1,08 | 111,14 |
| TEX | 30 % | 9 | 21,5 | 59,96 | 0,98 | 1,27 | 98,11 |
| ACE | 3 % | 6 | 21,4 | 37,16 | 0,04 | 0,03 | 37,74 |
| ACE | 5 % | 6 | 21,4 | 37,16 | 0,04 | 0,03 | 37,74 |
| ACE | 7 % | 5 | 21,4 | 35,76 | 0,10 | 0,03 | 36,34 |
| ACE | 10 % | 5 | 21,4 | 35,76 | 0,10 | 0,03 | 36,34 |
| ACE | 15 % | 5 | 21,4 | 35,76 | 0,10 | 0,03 | 36,34 |
| ACE | 20 % | 5 | 21,4 | 35,76 | 0,10 | 0,03 | 36,34 |
| ACE | 30 % | 5 | 21,4 | 35,76 | 0,10 | 0,03 | 36,34 |
