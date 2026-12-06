# Escenario 1: contenedores con sensores

Cada mañana a las 06:00 se conoce el nivel de los 90 contenedores. Con las lecturas del lunes
23/11/2026 se decide qué se recoge ese día y en qué orden. El código está en
[sensores.py](../src/madre_coraje/sensores.py) y [escenario1.py](../src/madre_coraje/escenario1.py),
y los resultados se generan en `results/escenario1/`.

## 1. Lo que dicen las lecturas

- **Error del sensor.** El mismo día de una recogida, la lectura de las 06:00 ya sale vaciada. En esas
  282 lecturas el nivel real es prácticamente cero: la mitad marca 0 y el resto llega hasta 12,5. Si
  la lectura es `max(0, error)` con error normal, su desviación es $\sigma = \sqrt{2\,\overline{y^2}} =
  4{,}2$ puntos. El «±4» del enunciado es, por tanto, una desviación típica y no un máximo.
- **Tope en 100.** Una lectura de 100 solo dice «100 o más». TEX-059 pasó de 88,7 a 100 en un día; la
  probabilidad de que ya se hubiera desbordado es del 83 %, no del 100 %.
- **Lecturas que faltan.** El día 23 no llegaron TEX-022, ACE-012 ni ACE-013. Se estiman con sus días
  anteriores y su ritmo; una ausencia no se toma como vacío.
- **Fin de semana.** En las subidas diarias, el sábado y el domingo se deposita más: un 23 % más que
  un día laborable en textil y un 17 % más en aceite. Con ocho semanas de datos, un factor para cada día
  sale demasiado ruidoso (en aceite iría de 0,57 a 1,38), así que solo se distingue laborable y fin de
  semana.

## 2. Modelo de llenado

Para cada contenedor se guarda la probabilidad de cada nivel posible, de 0 a 180 % en pasos de un punto
(filtro bayesiano en rejilla). Cada día:

1. **Avanza:** se suma lo depositado, $D \sim \text{Gamma}$ con media $r_i \cdot f_{\text{día}}$ y
   coeficiente de variación $c$ común a cada residuo.
2. **Corrige** con la lectura $y$: verosimilitud normal $N(y;\,\text{nivel},\sigma)$, con los extremos
   truncados ($y=0$ significa nivel + error ≤ 0; $y=100$, nivel + error ≥ 100).
3. **Vacía:** el día de una recogida el nivel vuelve a cero.

**Ritmo de cada contenedor.** Se estima por máxima verosimilitud sobre 32 valores entre 0,3 y 20 puntos
al día. Los ritmos de todos los contenedores forman una distribución lognormal común, que se usa como
información previa (bayes empírico). Así, un contenedor con pocas lecturas, como TEX-060 (instalado el
5 de octubre), no recibe un ritmo extremo. El coeficiente $c$ se elige por máxima verosimilitud: 0,70
en textil y 0,55 en aceite.

**Proyección.** La distribución de las 06:00 del día 23 se proyecta hasta las 08:00 de la siguiente ruta:
50 horas en textil (miércoles 25) y 170 en aceite (lunes 30, con un fin de semana de por medio). De ahí
salen tres probabilidades:

| | Significado |
|---|---|
| $P^{ya}$ | ya desbordado a las 06:00 |
| $P^{no}$ | desbordado antes de la siguiente ruta si hoy no se recoge |
| $P^{si}$ | desborde nuevo aunque se recoja hoy: antes de que llegue el camión (3 h después de la lectura) o al volver a llenarse tras vaciarlo |

**Kg.** De la misma distribución salen la media y la desviación típica de los kg a la llegada del
camión. Con ellas se exige que cada viaje quepa en el vehículo con un 95 % de probabilidad, comprobado
a la hora real de llegada a cada contenedor ([modelo de rutas](modelo_rutas.md#carga-con-kg-inciertos)).

## 3. Regla de decisión y coste

Un desborde que ya ha ocurrido no se deshace recogiendo el contenedor. Lo que se evita recogiendo hoy
es $P^{no} - P^{ya} - P^{si}$, y eso es lo que entra en la función objetivo del
[modelo de rutas](modelo_rutas.md). Los desbordes ya ocurridos se informan aparte.

**Obligatorio** es todo contenedor con $P^{no}$ mayor que el riesgo máximo, que es **7 %**. Los ya
desbordados lo son siempre.

### Por qué un riesgo máximo del 7 % y no minimizar solo el coste

Era la decisión abierta del escenario. Se compararon dos políticas el mismo día:

| Textil, 23/11 | Contenedores | Km | Fin | Ruta | Desbordes nuevos esperados | Coste total esperado |
|---|---:|---:|---:|---:|---:|---:|
| Solo coste (se recogen los ya desbordados y lo que compense) | 8 | 21,0 | 10:18 | 57,23 € | 0,74 | 79,42 € |
| **Riesgo máximo 7 %** | 12 | 33,4 | 11:12 | 81,29 € | 0,19 | 86,97 € |

En aceite las dos coinciden: 4 contenedores, 21,3 km, fin a las 09:22, 34,30 €.

Se elige el 7 % por cuatro motivos:

1. **La regla 4 del enunciado.** Dice que *ningún contenedor debería desbordarse antes de la siguiente
   ruta* y solo permite fijar un riesgo aceptado en el escenario 2. Con sensores hay que intentar
   cumplirla. Minimizar solo el coste deja a sabiendas TEX-030 con un 24 % de probabilidad de
   desbordarse, y TEX-005 y TEX-025 con un 12 % y un 11 %.
2. **El 7 % no es un número elegido a ojo.** Es donde recoger un contenedor que pilla de paso se paga
   solo: 6 min de vaciado a 21 €/h = 2,10 €, frente a 30 € × 7 %. En aceite sale lo mismo
   (1,40 € / 20 €). Por debajo, ni siquiera compensa parar al pasar por delante.
3. **Los 30 € por desborde se quedan cortos.** Cuentan limpieza, quejas y material, pero no el riesgo
   para la concesión del espacio público por parte del ayuntamiento, que es lo que más preocupa a la
   entidad. Con el 7 % la ruta cuesta 24,07 € más y se evitan 0,55 desbordes esperados. Elegirla
   equivale a valorar cada desborde en unos 44 € en lugar de 30.
4. **Que la ruta valga para todo.** Con el 7 % se planifica siempre igual, tanto si el camión va lleno
   como si va vacío, y el resultado es fácil de explicar al conductor y a la delegada.

El precio de la decisión se presenta tal cual: **cumplir la regla 4 cuesta 7,55 € más ese día en
textil.** El análisis de sensibilidad (paso 6) dirá a partir de qué valor del desborde se justifica.

## 4. Resultado del 23/11/2026

| | Textil | Aceite |
|---|---:|---:|
| Contenedores | 12 | 4 |
| Viajes | 2 | 1 |
| Km | 33,4 | 21,3 |
| Hora de fin, descargado | 11:12 | 09:22 |
| Kg esperados | 2.309 | 390 |
| Kg por viaje: esperados / percentil 95 | 947 / 972 y 1.362 / 1.390 | 390 / 402 |
| Probabilidad de que un viaje no quepa | 1,2 % como mucho | 0 % |
| Coste de la ruta | 81,29 € | 34,30 € |
| Desbordes ya ocurridos a las 06:00 | 4,77 | 1,00 |
| Desbordes nuevos esperados, a la hora real de llegada | 0,19 | 0,04 |
| Óptimo del modelo linealizado (pesos equivalentes) | sí | sí |
| Riesgo de carga verificado con la convolución | sí | sí |
| Plan de carga | probabilístico | probabilístico |

Los contenedores se eligen con la hora nominal de llegada (antes de tener la ruta no hay otra) y los
desbordes se evalúan después a la hora real de cada parada: 0,19 frente a 0,19 con la nominal en
textil. El riesgo de los recogidos se separa en desbordarse antes de que llegue el camión (0,08) y
volver a llenarse antes de la siguiente ruta (casi 0); el resto, 0,11, es de los que no se recogen.
El solver demuestra el óptimo del problema con los pesos equivalentes, no del problema con la
restricción probabilística original (ver [modelo_rutas.md](modelo_rutas.md)).

La hoja de ruta de cada vehículo está en `results/escenario1/hoja_de_ruta_TEX.csv` y `..._ACE.csv`.

## 5. Validación

Se estimó todo con las lecturas hasta el 31/10/2026, también el error del sensor (σ = 3,98 con los
datos hasta el corte, frente a 4,23 con todos). Desde cada día de ruta posterior se predijo la lectura
del siguiente día de ruta, siempre que no hubiera recogida entre medias: en textil 2 días, o 3 del
viernes al lunes; en aceite, de lunes a lunes. Se compara con una regla ingenua: última lectura +
subida media diaria.

| | Textil | Aceite |
|---|---:|---:|
| Días de ruta evaluados | 9 | 3 |
| Predicciones | 449 | 65 |
| Error medio del nivel (puntos) | 6,3 | 5,3 |
| Ídem con la regla ingenua | 6,8 | 6,9 |
| Contenedores que llegaron a 100 | 14 | 2 |
| Anticipados con el 7 % | **14** | **2** |
| Falsas alarmas con el 7 % | 18 de 415 | 0 de 60 |
| Anticipados con la regla ingenua | 6 | 2 |
| Error medio de los kg al recoger | 7,4 kg | 2,4 kg |

El error del nivel no puede bajar mucho de 3,4 puntos: es lo que añade el propio ruido del sensor
(σ · 0,8). Con el 7 % se anticipan todos los llenados, pagando unas pocas visitas de más. En aceite
solo hay tres lunes después del corte, así que esas cifras son orientativas. La etiqueta «llegó a
100» es una lectura saturada, no un desborde confirmado: el sensor tiene error.

## 6. Limitaciones

- Ocho semanas de lecturas no muestran estacionalidad: el ritmo se supone constante en el horizonte. En
  textil son dos días; en aceite, siete.
- Para decidir qué se recoge, se supone que el camión llega unas 3 horas después de la lectura; el
  error que introduce es pequeño (menos de 1 punto en textil). La carga de cada viaje sí se calcula a
  la hora real de llegada.
- La probabilidad de volver a llenarse tras vaciarlo se calcula desde la hora de la lectura, lo que la
  sobreestima un poco; es prudente. Sumada a la de desbordarse antes de que llegue el camión, puede
  contar dos veces un contenedor en el que pasen las dos cosas; ninguno pasa del 5 %, así que la
  diferencia es despreciable.
- «Llegó a 100» en la validación es una lectura saturada, no un desborde confirmado: el sensor tiene
  ±4 puntos de error.
