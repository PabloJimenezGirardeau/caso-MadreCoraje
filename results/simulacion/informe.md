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

## Mundo simulado: comprobación con los sensores

Subidas diarias de las lecturas (28/09–23/11/2026) frente a las del mundo simulado con las mismas recogidas, el error del sensor y las mismas lecturas perdidas. El modelo del paso 4 no vio las lecturas.

| Residuo | Fuente | Subidas | Media laborable | Media fin de semana | Desviación | P10 | P90 |
|---|---|---:|---:|---:|---:|---:|---:|
| Textil | sensores | 2.152 | 4,75 | 5,25 | 7,01 | -3,30 | 13,60 |
| Textil | simulado | 2.121 | 4,75 | 5,01 | 7,68 | -4,46 | 14,38 |
| Aceite | sensores | 1.192 | 2,08 | 1,77 | 5,98 | -5,89 | 9,59 |
| Aceite | simulado | 1.217 | 1,87 | 1,91 | 6,11 | -5,93 | 9,63 |

## Un año con cada política

10 réplicas del año desde el 23/11/2026, la misma demanda para todas las políticas. Costes en € al año: ruta = km + conductor + descargas extra; desbordes a su coste unitario; sensores = instalación repartida en su vida útil + cuotas. Diferencia con «sin sensores» en la misma réplica: media y, entre paréntesis, percentiles 5 y 95.

### Textil

| Política | Sensores | Visitas | Km | % casi vacíos | Desbordes | Ruta | Desbordes € | Sensores € | Total | Frente a sin sensores |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| rutas fijas | 0 | 1.570 | 4.129 | 4,6 | 342,4 | 10.853 | 10.272 | 0 | 21.125 | +6.724 (+6.157 a +7.428) |
| sin sensores | 0 | 1.907 | 5.168 | 2,8 | 58,9 | 12.634 | 1.767 | 0 | 14.401 | — |
| con sensores | 60 | 1.554 | 4.720 | 0,6 | 45,2 | 11.142 | 1.356 | 3.276 | 15.774 | +1.373 (+1.045 a +1.673) |
| sensores en el 10 % | 6 | 1.797 | 5.035 | 1,2 | 59,9 | 12.167 | 1.797 | 328 | 14.291 | −110 (−362 a +81) |
| sensores en el 25 % | 15 | 1.726 | 4.974 | 0,6 | 58,4 | 11.910 | 1.752 | 819 | 14.481 | +81 (−113 a +297) |
| sensores en el 50 % | 30 | 1.654 | 4.904 | 0,6 | 52,5 | 11.631 | 1.575 | 1.638 | 14.844 | +444 (+42 a +749) |
| sensores en el 75 % | 45 | 1.598 | 4.818 | 0,6 | 46,6 | 11.378 | 1.398 | 2.457 | 15.233 | +833 (+482 a +1.144) |

Política más barata entre las dinámicas: **sensores en el 10 %** (6 sensores).
Inversión 990 €; ahorro de ruta y desbordes 437 €/año menos 130 € de cuotas; se recupera en 3,2 años.
Primeros contenedores a sensorizar (réplicas piloto): TEX-004, TEX-005, TEX-001, TEX-028, TEX-046, TEX-011.

### Aceite

| Política | Sensores | Visitas | Km | % casi vacíos | Desbordes | Ruta | Desbordes € | Sensores € | Total | Frente a sin sensores |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| rutas fijas | 0 | 390 | 1.320 | 1,8 | 76,0 | 2.645 | 1.520 | 0 | 4.165 | +1.303 (+1.124 a +1.441) |
| sin sensores | 0 | 385 | 1.592 | 0,0 | 4,3 | 2.776 | 86 | 0 | 2.862 | — |
| con sensores | 30 | 366 | 1.566 | 0,1 | 5,1 | 2.715 | 102 | 1.638 | 4.455 | +1.594 (+1.511 a +1.701) |
| sensores en el 10 % | 3 | 383 | 1.617 | 0,0 | 4,9 | 2.807 | 98 | 164 | 3.068 | +207 (+142 a +251) |
| sensores en el 25 % | 8 | 378 | 1.618 | 0,0 | 4,5 | 2.807 | 90 | 437 | 3.333 | +472 (+378 a +537) |
| sensores en el 50 % | 15 | 373 | 1.605 | 0,0 | 4,5 | 2.774 | 90 | 819 | 3.683 | +821 (+719 a +921) |
| sensores en el 75 % | 23 | 367 | 1.608 | 0,0 | 4,3 | 2.776 | 86 | 1.256 | 4.118 | +1.257 (+1.197 a +1.324) |

Política más barata entre las dinámicas: **sin sensores** (0 sensores).
Primeros contenedores a sensorizar (réplicas piloto): ACE-004, ACE-010, ACE-029, ACE-024, ACE-006, ACE-008.

