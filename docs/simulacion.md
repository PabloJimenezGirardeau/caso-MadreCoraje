# Paso 5: un año simulado

El coste de un día no se puede multiplicar por 365: cada día cambian los contenedores que hay que
recoger, la estación y los riesgos. Tampoco sirven las lecturas reales para todo un año: en cuanto una
política vacía un contenedor en otra fecha, su nivel real ya no se conoce. Por eso se construye un
**mundo simulado**, un año de llenados de los 90 contenedores, y en él se prueban todas las políticas
**con la misma demanda**. El código está en [mundo.py](../src/madre_coraje/mundo.py) y
[simulacion.py](../src/madre_coraje/simulacion.py); los resultados, en `results/simulacion/`.

## 1. El mundo simulado

Lo que se deposita en el contenedor $i$ el día $t$, en % de su capacidad:

$$
D_{it} = r_i \cdot F_t \cdot w_{d(t)} \cdot e^{x_{it} - v/2} \cdot \varepsilon_{it}
$$

| Pieza | Qué es | De dónde sale |
|---|---|---|
| $r_i$ | Ritmo del contenedor | Se sortea de su distribución a posteriori del paso 4. Cada réplica es un mundo posible compatible con el histórico |
| $F_t$ | Estacionalidad mensual y tendencia | Paso 4 |
| $w_{d}$ | Día de la semana: fin de semana ×1,23 en textil y ×1,17 en aceite | Sensores (paso 3). El histórico no lo ve |
| $x_{it}$ | Rachas del contenedor: semanas fuertes o flojas | AR(1) que dura unos 60 días; su varianza da la $a$ del paso 4 en 14 días |
| $\varepsilon_{it}$ | Ruido de cada día | Gamma de media 1 y $CV^2 = b$, la $b$ del paso 4 |

Así, lo depositado en $n$ días tiene la media y la variabilidad ($a + b/n$) del modelo del paso 4, y
el reparto entre días de la semana que midieron los sensores. Un test lo comprueba en 14 días. Los
niveles se acumulan día a día y solo bajan cuando el camión vacía el contenedor. Un desborde se cuenta
cuando el nivel pasa de 100, una vez por llenado.

La duración de las rachas no se puede fijar con el histórico, cuyos intervalos son de 14 y 28 días.
Se toman 60 días y se estudia en la sensibilidad (paso 6). Es la pieza que hace que un contenedor vaya
más rápido de lo normal durante unas semanas, como TEX-023 el 23/11: lo que los sensores ven y el
histórico tarda en ver.

## 2. Comprobación con 2025

En el mundo simulado se vacía cada contenedor **en las fechas reales** de 2024 y 2025 y se mira qué
habría encontrado el camión en cada recogida de 2025. Se compara con el diagnóstico (paso 1). Son 10
réplicas: media y, entre paréntesis, la mínima y la máxima.

| Textil | Real 2025 | Simulado |
|---|---:|---:|
| Kg recogidos | 192.088 | 192.161 (189.445–195.921) |
| Kg por visita: media / desviación | 137,7 / 57,9 | 137,7 / 58,1 |
| % casi vacíos | 6,7 | 5,8 (4,5–6,8) |
| % llenos | 13,6 | 14,3 (13,0–16,3) |
| % desbordados | 19,6 | 20,0 (19,1–21,2) |
| Correlación de los desbordes por contenedor | | 0,98 |

| Aceite | Real 2025 | Simulado |
|---|---:|---:|
| Kg recogidos | 30.697 | 30.519 (30.226–30.778) |
| Kg por visita: media / desviación | 80,1 / 33,8 | 79,7 / 34,1 |
| % casi vacíos | 4,2 | 4,3 (2,6–5,7) |
| % llenos | 15,9 | 15,6 (14,4–17,5) |
| % desbordados | 17,8 | 17,9 (17,0–18,8) |
| Correlación de los desbordes por contenedor | | 0,98 |

El mundo simulado reproduce los kg, su dispersión, el reparto de estados y **qué contenedores
desbordan**. Hay que leerlo con cuidado: el modelo del paso 4 se ajustó con estas mismas recogidas, así
que esto comprueba que el simulador funciona, no que el modelo acierte fuera de muestra. Eso lo hizo
la validación del paso 4.

## 3. Comprobación con los sensores

Esta sí es independiente: el modelo del paso 4 nunca vio las lecturas. Se simula el periodo con
sensores (28/09–23/11/2026) con las recogidas reales, se añade el error del sensor (σ = 4,23) y se
quitan las mismas lecturas que faltan. Se comparan las subidas de un día a otro:

| | Media laborable | Media fin de semana | Desviación | P10 | P90 |
|---|---:|---:|---:|---:|---:|
| Textil, sensores | 4,75 | 5,25 | 7,01 | −3,30 | 13,60 |
| Textil, simulado | 4,75 | 5,01 | 7,68 | −4,46 | 14,38 |
| Aceite, sensores | 2,08 | 1,77 | 5,98 | −5,89 | 9,59 |
| Aceite, simulado | 1,87 | 1,91 | 6,11 | −5,93 | 9,63 |

En textil cuadra el ritmo y el efecto del fin de semana. La dispersión simulada es un 10 % mayor:
el mundo simulado es, si acaso, algo más variable que el real, lo que no favorece a ninguna política
en particular. En aceite la subida diaria (2 puntos) es mucho menor que el error del sensor, y el
reparto entre laborables y fin de semana no se distingue: las lecturas dan menos el fin de semana y
el factor estimado da más. Es un dato débil; entra en la sensibilidad.
