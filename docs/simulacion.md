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

## 3. Comprobación de la calibración con los sensores

Se simula el periodo con sensores (28/09–23/11/2026) con las recogidas reales, se añade el error del
sensor (σ = 4,23) y se quitan las mismas lecturas que faltan. Se comparan las subidas de un día a
otro. No es una validación independiente del mundo simulado: su error del sensor y sus factores de
día de la semana salen de estas mismas lecturas. Lo que sí se pone a prueba son los ritmos, que
vienen del modelo del paso 4, que nunca vio las lecturas.

Conviene separar dos cosas. El **mundo simulado** se calibra con todo lo que hay (histórico y
sensores), y es el mismo para todas las políticas. Lo que **ve cada política** es distinto: «sin
sensores» solo usa el histórico y lo que encuentra el camión al vaciar; «con sensores» usa además las
lecturas simuladas de cada mañana.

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
el factor estimado da más. Es un dato débil; en la sensibilidad (paso 6) no cambia la decisión.

## 4. Las políticas

En cada réplica se simula un año (365 días desde el 23/11/2026) y se aplica cada política sobre
**el mismo mundo**: mismos ritmos, mismas rachas y mismo ruido diario. Así la diferencia entre dos
políticas en una réplica se debe a la política y no a la suerte. El código está en
[politicas.py](../src/madre_coraje/politicas.py).

| Política | Qué hace |
|---|---|
| Rutas fijas | Lo de 2025: cada contenedor cada 14 días (textil) o 28 (aceite), en las fechas que le tocaban |
| Sin sensores | Escenario 2 cada día de ruta: estimador del histórico, que se actualiza con lo que encuentra el camión en cada recogida |
| Con sensores | Escenario 1 cada día de ruta: filtro de los sensores con lecturas simuladas a las 06:00 (error σ = 4,23 y un 2 % de lecturas perdidas) |
| Sensores en el *x* % | Escenario 1 en los contenedores con sensor y escenario 2 en el resto, en la misma ruta |

Los días de ruta son los del calendario (textil lunes, miércoles y viernes; aceite los lunes). Cada
día de ruta se usa el mismo motor que en los pasos 3 y 4, con el umbral de riesgo de su escenario
(7 % en los dos) y la heurística en lugar de CP-SAT para que el año sea abordable.

**La carga, con una aproximación.** La carga de cada viaje se planifica con la aproximación normal de
la suma de kg (riesgo del 5 %), igual que en los pasos 3 y 4. Lo que no se hace en el año simulado
es la comprobación por convolución a la hora de llegada de cada contenedor, que en los pasos 3 y 4
garantiza ese 5 %: sería demasiado lenta para miles de días. Por eso en el año simulado no se puede
afirmar el 5 %; se mide. Los viajes que no cupieron son entre 0,4 y 0,9 de cada 100 en textil y
entre 0 y 0,2 en aceite, según la política, muy por debajo de los 5 que admite la planificación.

**El camión hace la ruta en el mundo simulado** ([`ejecutar_plan`](../src/madre_coraje/politicas.py)),
con el reloj y la carga reales, y en cada parada encuentra el nivel real a esa hora:

- Antes de ir a una parada se comprueba que da tiempo a vaciarla dentro de su horario: en el Centro,
  terminar antes de las 11:00 (esperando si aún no ha abierto); en todas, volver y descargar antes de
  las 15:00. Si no, la parada se pierde y el contenedor sigue llenándose.
- El vehículo nunca va sobrecargado: si un contenedor no cabe en lo que le queda, el conductor va a
  la base, descarga y, si aún llega a tiempo, vuelve a por él. Si no, la parada se pierde.
- Los km, los viajes y las horas del conductor se cuentan de **la ruta que hace el camión**, con los
  desvíos y sin las paradas perdidas, no de la planificada (que se guarda aparte, `km_planificados`).

Seis pruebas con casos calculados a mano lo comprueban: desvío, desvío que deja una parada fuera del
Centro, desvío en la última parada, espera a que abra el Centro y que ninguna visita quede fuera de
horario con cualquier orden. Los desbordes se cuentan igual en todas las políticas, una vez por
llenado (un episodio que dura varios días se cobra una vez).

El nivel de partida de cada contenedor se sortea de lo que daban los sensores el 23/11.

**Qué contenedores sensorizar primero.** Con 3 réplicas aparte (piloto, otras semillas) se compara
«sin sensores» con «con sensores» contenedor a contenedor: valor del sensor = desbordes que evita ×
coste del desborde + visitas que ahorra × coste medio de una visita. Las políticas parciales
sensorizan los contenedores de más valor. Ordenar con réplicas distintas de las de evaluación evita
elegir los contenedores que salieron bien por suerte.

**Costes al año.** Ruta = km recorridos × coste por km + horas del conductor (de la salida a la
vuelta real), con los desvíos a descargar ya dentro. Desbordes = 30 € en
textil y 20 € en aceite. Sensores = 165 € de instalación repartidos en 5 años + 12 × 1,80 € de cuota
= 54,60 € por sensor y año.

## 5. Resultados

10 réplicas. Costes en € al año. La última columna es la diferencia con «sin sensores» en la misma
réplica: media y, entre paréntesis, percentiles 5 y 95 de las réplicas. Ese rango dice cuánto varía
un año de otro, no lo precisa que es la media (no es un intervalo de confianza).

| Textil | Sensores | Visitas | Km | % casi vacíos | Desbordes | Ruta | Desbordes € | Sensores € | Total | Frente a sin sensores |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Rutas fijas | 0 | 1.570 | 4.212 | 4,6 | 342,4 | 10.853 | 10.272 | 0 | 21.125 | +6.744 (+6.204 a +7.428) |
| **Sin sensores** | 0 | 1.906 | 5.200 | 2,8 | 58,3 | 12.631 | 1.749 | 0 | **14.380** | — |
| Con sensores | 60 | 1.554 | 4.738 | 0,6 | 45,5 | 11.137 | 1.365 | 3.276 | 15.778 | +1.397 (+1.098 a +1.699) |
| Sensores en el 10 % | 6 | 1.796 | 5.053 | 1,2 | 60,0 | 12.161 | 1.800 | 328 | 14.289 | −92 (−322 a +87) |
| Sensores en el 25 % | 15 | 1.726 | 4.990 | 0,6 | 58,6 | 11.907 | 1.758 | 819 | 14.484 | +103 (−51 a +322) |
| Sensores en el 50 % | 30 | 1.654 | 4.917 | 0,6 | 52,7 | 11.629 | 1.581 | 1.638 | 14.848 | +468 (+100 a +769) |
| Sensores en el 75 % | 45 | 1.598 | 4.828 | 0,6 | 46,7 | 11.376 | 1.401 | 2.457 | 15.234 | +854 (+542 a +1.144) |

| Aceite | Sensores | Visitas | Km | % casi vacíos | Desbordes | Ruta | Desbordes € | Sensores € | Total | Frente a sin sensores |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Rutas fijas | 0 | 390 | 1.390 | 1,8 | 76,0 | 2.645 | 1.520 | 0 | 4.165 | +1.303 (+1.124 a +1.441) |
| **Sin sensores** | 0 | 385 | 1.594 | 0,0 | 4,3 | 2.776 | 86 | 0 | **2.862** | — |
| Con sensores | 30 | 366 | 1.569 | 0,1 | 5,1 | 2.715 | 102 | 1.638 | 4.455 | +1.594 (+1.511 a +1.701) |
| Sensores en el 10 % | 3 | 383 | 1.619 | 0,0 | 4,9 | 2.807 | 98 | 164 | 3.068 | +207 (+142 a +251) |
| Sensores en el 25 % | 8 | 378 | 1.620 | 0,0 | 4,5 | 2.807 | 90 | 437 | 3.333 | +472 (+378 a +537) |
| Sensores en el 50 % | 15 | 373 | 1.605 | 0,0 | 4,5 | 2.774 | 90 | 819 | 3.683 | +821 (+719 a +921) |
| Sensores en el 75 % | 23 | 367 | 1.609 | 0,0 | 4,3 | 2.776 | 86 | 1.256 | 4.118 | +1.257 (+1.197 a +1.324) |

**Lo que más ahorra es abandonar las rutas fijas** y planificar cada día según el llenado. Sin
sensores, con el estimador del histórico, cuesta unos 1.800 € más de ruta al año en textil (más
visitas y más km), pero evita unos 280 desbordes (8.500 €). En total, 6.700 € al año menos en textil
y 1.300 € en aceite.

Las descargas imprevistas son raras: 2,7 al año en textil sin sensores (menos de 1 de cada 100
viajes) y 1,8 con sensores; por su retraso se pierde menos de una parada al año. Con las rutas fijas,
que no planifican la carga, son 7 en textil y 5 en aceite, y los km que recorre el camión superan en
un 2 % (textil) y un 5 % (aceite) a los planificados. Las rutas fijas desbordan más que en 2025 (342
frente a unos 270) porque el mundo simulado sigue la tendencia creciente del paso 4.

**Los sensores ahorran, pero menos de lo que cuestan.** En textil los 60 sensores quitan un 18 % de
las visitas y un 9 % de los km, bajan los casi vacíos del 2,8 % al 0,6 % y evitan 13 desbordes. En
total ahorran unos 1.880 € al año (1.490 de ruta y 380 de desbordes), y cuestan 3.276 €. En aceite
casi no ahorran (unos 45 € al año): la ruta es semanal, desborda poco sin sensores y la subida diaria
(2 puntos) es más pequeña que el error del sensor. Por eso con sensores desborda incluso algo más,
dentro del ruido de las réplicas.

**Sensorizar solo una parte no cambia la conclusión.** De las cantidades probadas, la más barata en
textil es sensorizar el 10 % (6 contenedores, los de más valor en las réplicas piloto): ahorra 92 € al
año de media, pero según la réplica va de −322 a +87 €. Es prácticamente un empate con no
sensorizar. Cuantos más sensores, más caro, porque los primeros son los que más valen y los
siguientes valen menos que lo que cuestan. Solo se han probado estas cantidades (y en ese orden de
contenedores): 6 sensores es la mejor de ellas, no un óptimo demostrado.

## 6. Decisión

| | Textil | Aceite | Total |
|---|---:|---:|---:|
| Sensorización completa frente a ninguna (€/año) | +1.397 | +1.594 | +2.991 |
| Ahorro de ruta y desbordes con sensores (€/año) | 1.879 | 44 | 1.923 |
| Cuotas de los sensores (€/año) | 1.296 | 648 | 1.944 |
| Inversión inicial (€) | 9.900 | 4.950 | 14.850 |

Con 90 sensores, lo que ahorran en ruta y desbordes ni siquiera paga las cuotas. La inversión de 14.850 €
no se recupera nunca.

- **Lo importante es abandonar las rutas fijas** y planificar cada día con el estimador del
  histórico. Eso ahorra unos 8.000 € al año sin comprar nada.
- **Aceite: sin sensores.** Todas las políticas con sensores cuestan más, en todas las réplicas.
- **Textil: sin sensores, o como mucho un piloto de 6 en los contenedores de más valor.** Esos 6 se
  pagarían en unos 3,4 años (990 € de inversión; ahorran 419 € al año menos 130 € de cuotas). Pero la
  diferencia con no sensorizar está dentro del ruido de la simulación, así que no es una razón para
  invertir.

¿Cuánto tendría que costar un sensor para que compensara? En textil la sensorización completa ahorra
1.879 € al año: unos 31 € por sensor y año, frente a los 54,60 € actuales. Con la cuota de 1,80 € al
mes, la instalación tendría que bajar de 165 a unos 49 € para que los 60 sensores igualaran a no
poner ninguno. Pero a ese precio ya sale más barato poner menos: cuántos conviene poner según el
precio se ve en el paso 6 ([sensibilidad.md](sensibilidad.md)).

## 7. Limitaciones

- El mundo simulado sale del mismo modelo que usa la política sin sensores, lo que podría
  favorecerla. Lo compensan dos cosas: la política parte del modelo ajustado y no de la verdad (los
  ritmos del mundo se sortean de la distribución a posteriori, y la política tiene que aprenderlos),
  y el mundo incluye rachas y días de la semana que el modelo del paso 4 no tiene. La duración de las
  rachas no se puede medir con el histórico; en la sensibilidad (paso 6), de 15 a 120 días, no cambia
  la decisión ([sensibilidad.md](sensibilidad.md)).
- La heurística sustituye a CP-SAT en el año simulado. El paso 2 midió su distancia al óptimo.
- La carga de cada viaje se planifica con la aproximación normal, sin la comprobación por
  convolución de los pasos 3 y 4 (apartado 4). Las descargas imprevistas medidas (menos de 1 de cada
  100 viajes) están muy por debajo del 5 % admitido.
- 10 réplicas bastan para separar las políticas salvo «sin sensores» frente a «10 % en textil», que
  es un empate dentro del ruido. Los percentiles 5 y 95 describen la variación entre réplicas; no son
  un intervalo de confianza de la media.
