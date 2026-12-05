# Escenario 1 (con sensores): ruta del 2026-11-23

Riesgo máximo: 7 %. Se recoge todo contenedor con más probabilidad que esa de desbordarse antes de la siguiente ruta (ver docs/escenario1.md).

| Indicador | Textil | Aceite |
|---|---:|---:|
| Contenedores recogidos | 12 | 4 |
| Viajes | 2 | 1 |
| Km | 38,1 | 21,3 |
| Hora de fin (descargado) | 11:23 | 09:22 |
| Kg esperados | 2.307 | 390 |
| Coste de la ruta (€) | 87,15 | 34,30 |
| Desbordes ya ocurridos a las 06:00 | 4,77 | 1,00 |
| Desbordes nuevos esperados | 0,19 | 0,04 |
| Coste total esperado (€) | 92,96 | 35,14 |
| Óptimo demostrado | sí | sí |
| Aplazados | ninguno | ninguno |

## Textil: viajes

- Viaje 1: TEX-007 → TEX-008 → TEX-030 → TEX-023 → TEX-025 → TEX-028
- Viaje 2: TEX-060 → TEX-059 → TEX-040 → TEX-044 → TEX-005 → TEX-042

Recogiendo solo los ya desbordados y lo que compense en coste se recogerían 8 contenedores, con un coste total esperado de 79,32 € y 0,74 desbordes nuevos esperados. Con el riesgo máximo: 92,96 € y 0,19.

## Aceite: viajes

- Viaje 1: ACE-014 → ACE-016 → ACE-017 → ACE-019

Recogiendo solo los ya desbordados y lo que compense en coste se recogerían 4 contenedores, con un coste total esperado de 35,14 € y 0,04 desbordes nuevos esperados. Con el riesgo máximo: 35,14 € y 0,04.

## Validación (ajuste hasta el corte, predicción después)

| | Textil | Aceite |
|---|---:|---:|
| Horizonte (días) | 2 | 7 |
| Predicciones | 469 | 154 |
| Error medio del nivel (puntos) | 5,53 | 5,65 |
| Ídem, última lectura + subida media | 6,03 | 6,69 |
| Llenados observados | 11 | 4 |
| Anticipados con el 7 % | 11 | 3 |
| Falsas alarmas con el 7 % | 21 | 0 |
| Anticipados con la regla ingenua | 8 | 2 |
| Error medio de los kg al recoger | 7,4 | 2,5 |
