# Escenario 1 (con sensores): ruta del 2026-11-23

Riesgo máximo: 7 %. Se recoge todo contenedor con más probabilidad que esa de desbordarse antes de la siguiente ruta (ver docs/escenario1.md).

| Indicador | Textil | Aceite |
|---|---:|---:|
| Contenedores recogidos | 12 | 4 |
| Viajes | 2 | 1 |
| Km | 33,4 | 21,3 |
| Hora de fin (descargado) | 11:12 | 09:22 |
| Kg esperados | 2.309 | 390 |
| Kg por viaje: esperados / percentil 95 | 947 / 972 · 1.362 / 1.390 | 390 / 402 |
| Probabilidad de que un viaje no quepa (máx.) | 1,2 % | 0,0 % |
| Coste de la ruta (€) | 81,29 | 34,30 |
| Desbordes ya ocurridos a las 06:00 | 4,77 | 1,00 |
| Desbordes nuevos esperados | 0,19 | 0,04 |
| Coste total esperado (€) | 86,97 | 35,13 |
| Óptimo del modelo linealizado | sí | sí |
| Riesgo de carga verificado (convolución) | sí | sí |
| Plan de carga | probabilístico | probabilístico |
| Aplazados | ninguno | ninguno |

## Textil: viajes

- Viaje 1: TEX-060 → TEX-059 → TEX-040 → TEX-044 → TEX-042
- Viaje 2: TEX-028 → TEX-025 → TEX-023 → TEX-030 → TEX-008 → TEX-007 → TEX-005

Recogiendo solo los ya desbordados y lo que compense en coste se recogerían 8 contenedores, con un coste total esperado de 79,42 € y 0,74 desbordes nuevos esperados. Con el riesgo máximo: 86,97 € y 0,19.

## Aceite: viajes

- Viaje 1: ACE-014 → ACE-016 → ACE-017 → ACE-019

Recogiendo solo los ya desbordados y lo que compense en coste se recogerían 4 contenedores, con un coste total esperado de 35,13 € y 0,04 desbordes nuevos esperados. Con el riesgo máximo: 35,13 € y 0,04.

## Validación (ajuste hasta el corte, predicción después)

| | Textil | Aceite |
|---|---:|---:|
| Horizonte (días hasta la siguiente ruta) | 2 o 3 | 7 |
| Días de ruta evaluados | 9 | 3 |
| Predicciones | 449 | 65 |
| Error medio del nivel (puntos) | 6,26 | 5,32 |
| Ídem, última lectura + subida media | 6,80 | 6,86 |
| Llenados observados | 14 | 2 |
| Anticipados con el 7 % | 14 | 2 |
| Falsas alarmas con el 7 % | 18 | 0 |
| Anticipados con la regla ingenua | 6 | 2 |
| Error medio de los kg al recoger | 7,4 | 2,4 |
