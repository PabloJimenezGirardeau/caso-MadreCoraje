# Paso 5. Simulación de un año

## Mundo simulado: comprobación con 2025

Recogidas en las fechas reales de 2025; lo que habría encontrado el camión en el mundo simulado frente al diagnóstico. Media de las réplicas y, entre paréntesis, la mínima y la máxima.

### Textil

| | Real 2025 | Simulado |
|---|---:|---:|
| Kg recogidos | 192.088 | 192.161 (189.445–195.921) |
| Kg por visita, media | 137,7 | 137,7 (135,8–140,4) |
| Kg por visita, desviación | 57,9 | 58,1 (57,3–59,4) |
| % casi vacíos | 6,7 | 5,8 (4,5–6,8) |
| % medios | 60,1 | 59,8 (55,7–61,9) |
| % llenos | 13,6 | 14,3 (13,0–16,3) |
| % desbordados | 19,6 | 20,0 (19,1–21,2) |
| Correlación de los desbordes por contenedor | — | 0,98 (0,97–0,99) |

### Aceite

| | Real 2025 | Simulado |
|---|---:|---:|
| Kg recogidos | 30.697 | 30.519 (30.226–30.778) |
| Kg por visita, media | 80,1 | 79,7 (78,9–80,4) |
| Kg por visita, desviación | 33,8 | 34,1 (33,5–34,4) |
| % casi vacíos | 4,2 | 4,3 (2,6–5,7) |
| % medios | 62,1 | 62,2 (59,0–64,5) |
| % llenos | 15,9 | 15,6 (14,4–17,5) |
| % desbordados | 17,8 | 17,9 (17,0–18,8) |
| Correlación de los desbordes por contenedor | — | 0,98 (0,95–0,99) |

## Mundo simulado: comprobación de la calibración con los sensores

Subidas diarias de las lecturas (28/09–23/11/2026) frente a las del mundo simulado con las mismas recogidas, el error del sensor y las mismas lecturas perdidas. No es una validación independiente del mundo: su error del sensor y sus factores de día de la semana salen de estas lecturas. Sí lo es para los ritmos, que vienen del modelo del paso 4, que no vio las lecturas.

| Residuo | Fuente | Subidas | Media laborable | Media fin de semana | Desviación | P10 | P90 |
|---|---|---:|---:|---:|---:|---:|---:|
| Textil | sensores | 2.152 | 4,75 | 5,25 | 7,01 | -3,30 | 13,60 |
| Textil | simulado | 2.121 | 4,75 | 5,01 | 7,68 | -4,46 | 14,38 |
| Aceite | sensores | 1.192 | 2,08 | 1,77 | 5,98 | -5,89 | 9,59 |
| Aceite | simulado | 1.217 | 1,87 | 1,91 | 6,11 | -5,93 | 9,63 |

## Un año con cada política

10 réplicas del año desde el 23/11/2026, la misma demanda para todas las políticas. Costes en € al año: ruta = km + conductor de la ruta que hace el camión, con las descargas imprevistas; desbordes a su coste unitario; sensores = instalación repartida en su vida útil + cuotas. Diferencia con «sin sensores» en la misma réplica: media y, entre paréntesis, percentiles 5 y 95.

### Textil

| Política | Sensores | Visitas | Km | % casi vacíos | Desbordes | Ruta | Desbordes € | Sensores € | Total | Frente a sin sensores |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| rutas fijas | 0 | 1.570 | 4.212 | 4,6 | 342,4 | 10.853 | 10.272 | 0 | 21.125 | +6.744 (+6.204 a +7.428) |
| sin sensores | 0 | 1.906 | 5.200 | 2,8 | 58,3 | 12.631 | 1.749 | 0 | 14.380 | — |
| con sensores | 60 | 1.554 | 4.738 | 0,6 | 45,5 | 11.137 | 1.365 | 3.276 | 15.778 | +1.397 (+1.098 a +1.699) |
| sensores en el 10 % | 6 | 1.796 | 5.053 | 1,2 | 60,0 | 12.161 | 1.800 | 328 | 14.289 | −92 (−322 a +87) |
| sensores en el 25 % | 15 | 1.726 | 4.990 | 0,6 | 58,6 | 11.907 | 1.758 | 819 | 14.484 | +103 (−51 a +322) |
| sensores en el 50 % | 30 | 1.654 | 4.917 | 0,6 | 52,7 | 11.629 | 1.581 | 1.638 | 14.848 | +468 (+100 a +769) |
| sensores en el 75 % | 45 | 1.598 | 4.828 | 0,6 | 46,7 | 11.376 | 1.401 | 2.457 | 15.234 | +854 (+542 a +1.144) |

Viajes que no cupieron en el camión (descarga imprevista en la base): entre 0,4 y 0,9 de cada 100 en las políticas dinámicas. La planificación admite hasta 5 con la aproximación normal.

Política más barata entre las dinámicas: **sensores en el 10 %** (6 sensores).
Inversión 990 €; ahorro de ruta y desbordes 419 €/año menos 130 € de cuotas; se recupera en 3,4 años.
Primeros contenedores a sensorizar (réplicas piloto): TEX-004, TEX-005, TEX-001, TEX-028, TEX-046, TEX-011.

### Aceite

| Política | Sensores | Visitas | Km | % casi vacíos | Desbordes | Ruta | Desbordes € | Sensores € | Total | Frente a sin sensores |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| rutas fijas | 0 | 390 | 1.390 | 1,8 | 76,0 | 2.645 | 1.520 | 0 | 4.165 | +1.303 (+1.124 a +1.441) |
| sin sensores | 0 | 385 | 1.594 | 0,0 | 4,3 | 2.776 | 86 | 0 | 2.862 | — |
| con sensores | 30 | 366 | 1.569 | 0,1 | 5,1 | 2.715 | 102 | 1.638 | 4.455 | +1.594 (+1.511 a +1.701) |
| sensores en el 10 % | 3 | 383 | 1.619 | 0,0 | 4,9 | 2.807 | 98 | 164 | 3.068 | +207 (+142 a +251) |
| sensores en el 25 % | 8 | 378 | 1.620 | 0,0 | 4,5 | 2.807 | 90 | 437 | 3.333 | +472 (+378 a +537) |
| sensores en el 50 % | 15 | 373 | 1.605 | 0,0 | 4,5 | 2.774 | 90 | 819 | 3.683 | +821 (+719 a +921) |
| sensores en el 75 % | 23 | 367 | 1.609 | 0,0 | 4,3 | 2.776 | 86 | 1.256 | 4.118 | +1.257 (+1.197 a +1.324) |

Viajes que no cupieron en el camión (descarga imprevista en la base): entre 0,0 y 0,2 de cada 100 en las políticas dinámicas. La planificación admite hasta 5 con la aproximación normal.

Política más barata entre las dinámicas: **sin sensores** (0 sensores).
Primeros contenedores a sensorizar (réplicas piloto): ACE-004, ACE-010, ACE-029, ACE-024, ACE-006, ACE-008.

