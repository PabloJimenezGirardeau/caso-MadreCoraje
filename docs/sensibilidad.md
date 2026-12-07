# Paso 6: análisis de sensibilidad

La decisión del paso 5 depende de una diferencia: **coste anual con sensores − coste sin sensores**,
en cada residuo. Hoy es positiva (los sensores no compensan). Aquí se mira cuánto la mueve cada
parámetro y, sobre todo, **a partir de qué valor cambia de signo**. El código está en
[sensibilidad.py](../src/madre_coraje/sensibilidad.py); los resultados, en `results/sensibilidad/`.

Hay tres tipos de análisis:

- **Sin volver a simular.** Precio del sensor y pago del conductor: se recalculan los costes de las
  10 réplicas del paso 5.
- **Volviendo a simular el año.** Coste del desborde, duración de las rachas, efecto del fin de
  semana, error del sensor, lecturas perdidas y umbral de riesgo. Se simulan «sin sensores» y «con
  sensores» en 6 réplicas, con la misma demanda para las dos, cambiando un parámetro cada vez. Con
  esas 6 réplicas la base es **+1.268 €/año en textil y +1.572 € en aceite** (con las 10 del paso 5,
  +1.397 y +1.594).
- **Ruta del 23/11.** Correlación entre contenedores en la carga, y los parámetros `a` y `b` del
  modelo sin sensores.

`python run.py` lo hace todo (unos 16 minutos en total, 10 de ellos del paso 6). `python run.py --rapido` reutiliza las
simulaciones guardadas si se hicieron con la misma configuración.

## 1. Qué mueve la decisión

Diferencia con − sin sensores (€/año), con el valor del parámetro que la deja más baja y más alta:

| | Parámetro | Base | Mínimo | Máximo | ¿Cambia la decisión? |
|---|---|---:|---:|---:|---|
| Textil | Coste del desborde | +1.268 | +63 (150 €) | +1.518 (15 €) | no, ni con 250 € |
| Textil | Umbral de riesgo | +1.268 | +518 (15 %) | +1.392 (3 %) | no |
| Textil | Error del sensor | +1.268 | +1.133 (σ = 2) | +1.592 (σ = 8) | no |
| Textil | Duración de las rachas | +1.268 | +1.137 (15 días) | +1.386 (30 días) | no |
| Textil | Fin de semana | +1.268 | +1.241 (×1,5) | +1.313 (sin efecto) | no |
| Textil | Lecturas perdidas | +1.268 | | +1.337 (10 %) | no |
| Aceite | Todos | +1.572 | +1.504 | +1.762 | no |

**Ningún parámetro simulado da la vuelta a la decisión.** Lo único que la cambia es el **precio del
sensor**, que no hace falta simular (apartado 3).

## 2. Coste del desborde

| Textil | 15 € | **30 €** | 60 € | 100 € | 150 € | 200 € | 250 € |
|---|---:|---:|---:|---:|---:|---:|---:|
| Con − sin sensores (€/año) | +1.518 | **+1.268** | +661 | +515 | +63 | +299 | +701 |
| Entre réplicas | +1.435 a +1.613 | +1.045 a +1.568 | +178 a +1.301 | −1.025 a +1.631 | −903 a +1.090 | −599 a +1.454 | −1.938 a +3.805 |
| Desbordes al año, sin / con sensores | 59,7 / 43,0 | 59,7 / 43,0 | 54,2 / 36,2 | 41,8 / 28,3 | 37,7 / 25,2 | 28,3 / 21,0 | 22,7 / 18,3 |

Cuanto más cuesta un desborde, más vale evitarlo, y hasta 150 € la diferencia baja. Pero las dos
políticas se adaptan: con un desborde más caro, el motor recoge antes. La ruta sin sensores pasa de
60 desbordes al año a 23 con 250 €, y a los sensores les quedan cada vez menos que evitar (de 17 a
4). Por eso, a partir de 150 €, la diferencia vuelve a subir. **Sensorizar todo el textil no
compensa con ningún coste probado, ni con 250 € por desborde**, ocho veces lo de hoy. Lo más cerca
que se queda es +63 € al año, con 150 €.

Las réplicas se separan mucho con desbordes caros (de −1.938 a +3.805 € con 250 €), así que la forma
exacta de la curva es incierta; lo que sí se ve es que no cruza el cero de forma clara en ningún
punto. Una versión anterior de este análisis, con 5 costes y la contabilidad de la ruta planificada,
daba un cruce hacia 145 €. Era el último punto probado y estaba dentro del ruido: al contar la ruta
que hace de verdad el camión y probar 200 y 250 €, desapareció.

Los 30 € de hoy cuentan limpieza, quejas y material. Lo que más preocupa a la entidad es perder la
concesión del espacio público, y eso no tiene precio en el enunciado. Al elegir el umbral del 7 %
(escenario 1) ya se valoraba cada desborde en unos 44 €. Aun con un desborde mucho más caro, la
respuesta no es poner sensores, sino planificar con más prudencia, que es lo que hacen las dos
políticas solas.

En aceite no cambia ni con 167 € por desborde (+1.762 €): sin sensores ya desborda solo 4 o 5 veces
al año, y el sensor no las evita, porque la subida diaria es menor que su error.

## 3. Precio del sensor

Ahorro de ruta y desbordes por sensor y año (10 réplicas del paso 5) frente a lo que cuesta hoy cada
sensor: 165 € de instalación en 5 años más 1,80 € al mes, 54,60 € al año.

**Cada cantidad frente a no poner ninguno.** El ahorro que da cada sensor y la instalación con la
que esa cantidad sale a la par con no poner ninguno:

| Textil | Sensores | Ahorro por sensor y año | Instalación que iguala a ninguno |
|---|---:|---:|---:|
| 10 % de los contenedores | 6 | 69,9 € | 241 € |
| 25 % | 15 | 47,7 € | 131 € |
| 50 % | 30 | 39,0 € | 87 € |
| Todos | 60 | 31,3 € | 49 € |

Ese precio de equilibrio **no dice cuántos sensores poner**: a 130 €, 15 sensores ya compensan frente
a ninguno, pero 6 siguen siendo más baratos que 15. Para elegir hay que comparar todas las
cantidades a la vez. Frente a no poner ninguno, *n* sensores cuestan al año

$$
\Delta C_n(P) = n\,(P/5 + 21{,}60) - A_n ,
$$

con *P* la instalación por sensor y $A_n$ el ahorro medio de ruta y desbordes de las réplicas. Son
rectas en *P*; en cada precio conviene la más baja, contando también no poner ninguno
($\Delta C_0 = 0$). El resultado está en `results/sensibilidad/precio_mejor_opcion.csv`:

| Instalación por sensor | Lo más barato en textil |
|---|---|
| más de 241 € | ningún sensor |
| **de 57 a 241 € (hoy, 165 €)** | **6 sensores** |
| de 43 a 57 € | 15 sensores |
| de 36 a 43 € | 30 sensores |
| menos de 36 € | 45 sensores |

Sensorizar los 60 no es lo más barato a ningún precio: solo cruza a los 45 con un precio negativo.
Los cortes son exactos para las medias de las réplicas, pero heredan su incertidumbre, y solo
comparan las cantidades simuladas (6, 15, 30, 45 y 60, en el orden de valor de las réplicas piloto).
La página de resultados tiene un deslizador que hace esta misma cuenta con cualquier precio.

En aceite ningún precio la hace rentable: el ahorro (entre −14 y +1,5 € por sensor) no cubre ni la
cuota.

Con 6 sensores la ventaja es pequeña (−92 €/año) y está dentro del ruido de la simulación (de −322 a
+87 € entre réplicas). Es una opción razonable si se quiere probar la tecnología con poco riesgo, no
una inversión que se pague sola con seguridad.

## 4. Lo que no cambia la decisión

- **Duración de las rachas** (15 a 120 días): la diferencia va de +1.137 a +1.386 €, sin un patrón
  claro, dentro del ruido de 6 réplicas. Era la pieza del mundo simulado que más miedo daba, porque
  no se puede medir con el histórico. Pesa poco porque los sensores ahorran sobre todo en **ruta**
  (unos 1.500 € al año, con menos visitas), y eso depende poco de lo persistentes que sean las rachas.
- **Error del sensor** (σ de 2 a 8 puntos): un sensor muy bueno no cambia la decisión (+1.133 €), y
  uno malo la empeora (+1.592 €).
- **Fin de semana** (de no tener efecto a ×1,5) y **lecturas perdidas** (10 %): menos de 100 €.
- **Umbral de riesgo.** Con el 15 % la diferencia baja a +518 €, porque sin sensores los desbordes se
  disparan (117 al año frente a 66 con sensores). No es un argumento a favor de los sensores, sino en
  contra de ese umbral: los dos cuestan más que con el 7 %.
- **Pagar al conductor la jornada entera** en lugar de las horas de ruta: los sensores pierden parte de
  su ahorro (acortar rutas ya no ahorra conductor) y la diferencia sube a +2.654 € en textil. Las rutas
  dinámicas siguen siendo mucho mejores que las fijas (8.108 € al año menos en textil). Como el
  conductor se cuenta con la hora real de vuelta, el tiempo de los desvíos a descargar no se cobra dos
  veces.

## 5. La ruta del 23/11

### Contenedores correlacionados

La carga de cada viaje se calculó con los contenedores independientes, con correlación medida ≈ 0.
Pero puede haber un factor común (un día de mucha entrega en toda la ciudad). Se prueba con
correlación ρ entre contenedores, con una cópula gaussiana: la distribución de cada contenedor se
mantiene y se mueven juntos.

| Textil | ρ = 0 | ρ = 0,1 | ρ = 0,2 |
|---|---:|---:|---:|
| Con sensores: P(un viaje no cabe) del plan | 1,2 % | 2,3 % | 3,5 % |
| Sin sensores: ídem | 0,4 % | 1,1 % | 2,1 % |

**Los planes del 23/11 siguen cumpliendo el 5 % hasta ρ = 0,2.** En aceite el riesgo sigue en 0.
Planificar con una cota lineal prudente para ρ (que suma √ρ·σᵢ a cada peso) sería demasiado
conservador: cambiaría la ruta con sensores (+5,85 €) y daría un tercer viaje sin sensores (+7,96 €)
sin necesidad. Se mantiene la planificación con independencia y la comprobación posterior.

### `a` y `b` del modelo sin sensores

`a` es la variabilidad que persiste (rachas) y `b` el ruido de cada recogida. Determinan cuánta
incertidumbre ve el escenario 2 y, por tanto, qué recoge. Se multiplica cada uno por 0,5 y por 2, se
recalcula la posterior de cada contenedor y se rehace la ruta del 23/11.

| Textil | Contenedores | Ruta | Desbordes según el modelo | Desbordes según los sensores | Total según los sensores |
|---|---:|---:|---:|---:|---:|
| Base | 14 | 92,97 € | 0,38 | 1,10 | 126,11 € |
| a × 0,5 | 12 | 78,63 € | 0,41 | 1,08 | 111,14 € |
| a × 2 | 15 | 103,24 € | 0,44 | 0,99 | 132,91 € |
| b × 0,5 | 10 | 73,16 € | 0,38 | 1,27 | 111,14 € |
| b × 2 | 20 | 126,40 € | 0,36 | 0,09 | 129,03 € |

`b` es el parámetro que más mueve la ruta sin sensores: de 10 a 20 contenedores y de 73 a 126 €.
Con `b` × 2 el modelo se ve tan inseguro que recoge también TEX-023, TEX-025 y TEX-030, los tres que
solo veía el sensor, y casi no deja desbordes. El total según los sensores apenas cambia (129 frente
a 126 €): lo que se gasta en ruta se ahorra en desbordes. La regla del 7 % convierte la incertidumbre
en ruta. En aceite la ruta va de 4 a 6 contenedores.

## 6. Conclusión

La decisión del paso 5 es robusta: **ningún parámetro simulado le da la vuelta**, tampoco un
desborde ocho veces más caro. No sensorizar el aceite en ningún caso. En textil, como mucho un piloto
de 6 sensores, que es lo más barato de lo probado mientras la instalación cueste entre 57 y 241 €.
Más sensores solo convendrían con una instalación por debajo de unos 57 € (15 sensores) o de 43 €
(30 sensores), y sensorizarlo todo no sale nunca lo más barato.

Lo que más ahorra sigue siendo abandonar las rutas fijas: unos 8.000 € al año, con cualquiera de los
valores probados.

## 7. Limitaciones

- Se cambia un parámetro cada vez; no se estudian combinaciones (por ejemplo, desbordes más caros y
  sensores más baratos a la vez).
- 6 réplicas por variante. Bastan para ver qué parámetros pesan, pero con desbordes caros las réplicas
  se separan tanto que la forma de esa curva es incierta.
- Los tramos de precio salen de las medias de las réplicas y solo comparan las cantidades simuladas;
  no son un óptimo sobre todas las cantidades y ubicaciones posibles.
- `a` y `b` se estudian en la ruta del 23/11, no en el año simulado (el mundo se genera con los
  valores estimados). No se estudian la rejilla de ritmos ni la convergencia del ajuste.
- La correlación entre contenedores se estudia en la carga del 23/11, no en el mundo simulado.
