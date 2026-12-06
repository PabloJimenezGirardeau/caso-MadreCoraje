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
  esas 6 réplicas la base es **+1.265 €/año en textil y +1.572 € en aceite** (con las 10 del paso 5,
  +1.396 y +1.594).
- **Ruta del 23/11.** Correlación entre contenedores en la carga, y los parámetros `a` y `b` del
  modelo sin sensores.

`python run.py` lo hace todo (unos 16 minutos en total, 10 de ellos del paso 6). `python run.py --rapido` reutiliza las
simulaciones guardadas si se hicieron con la misma configuración.

## 1. Qué mueve la decisión

Diferencia con − sin sensores (€/año), con el valor del parámetro que la deja más baja y más alta:

| | Parámetro | Base | Mínimo | Máximo | ¿Cambia la decisión? |
|---|---|---:|---:|---:|---|
| Textil | **Coste del desborde** | +1.265 | −58 (150 €) | +1.518 (15 €) | **sí, hacia 145 €** |
| Textil | Umbral de riesgo | +1.265 | +513 (15 %) | +1.395 (3 %) | no |
| Textil | Error del sensor | +1.265 | +1.131 (σ = 2) | +1.592 (σ = 8) | no |
| Textil | Duración de las rachas | +1.265 | +1.137 (15 días) | +1.384 (30 días) | no |
| Textil | Fin de semana | +1.265 | +1.236 (×1,5) | +1.314 (sin efecto) | no |
| Textil | Lecturas perdidas | +1.265 | | +1.334 (10 %) | no |
| Aceite | Todos | +1.572 | +1.504 | +1.630 | no |

A esto se suma el **precio del sensor**, que no hace falta simular (apartado 3).

## 2. Coste del desborde

| Textil | 15 € | **30 €** | 60 € | 100 € | 150 € |
|---|---:|---:|---:|---:|---:|
| Con − sin sensores (€/año) | +1.518 | **+1.265** | +661 | +512 | −58 |
| Entre réplicas | +1.435 a +1.606 | +1.045 a +1.561 | +182 a +1.301 | −1.031 a +1.633 | −958 a +1.090 |
| Desbordes al año, sin / con sensores | 59,7 / 42,8 | 59,7 / 42,8 | 54,2 / 36,2 | 41,8 / 28,3 | 37,7 / 24,2 |

Cuanto más cuesta un desborde, más vale evitarlo, y los sensores evitan unos 13–18 al año en textil.
Las dos políticas se adaptan: con un desborde más caro, el motor recoge antes y los dos desbordan
menos. **Los sensores de textil compensan a partir de unos 145 € por desborde**, casi cinco veces
los 30 € de hoy. El umbral es impreciso, porque con desbordes caros las réplicas se separan mucho
(de −958 a +1.090 € con 150 €). Lo honrado es decir «por encima de 100 €, y probablemente hacia
150 €».

¿Es razonable un desborde de 145 €? Los 30 € cuentan limpieza, quejas y material. Lo que más
preocupa a la entidad es perder la concesión del espacio público, y eso no tiene precio en el
enunciado. Al elegir el umbral del 7 % (escenario 1) ya se valoraba cada desborde en unos 44 €: lejos
de 145. Si la delegada considerara que un desborde vale eso, los sensores de textil se justificarían.

En aceite no cambia ni con 100 € por desborde (+1.617 €): sin sensores ya desborda solo 4 o 5 veces al
año, y el sensor no las evita, porque la subida diaria es menor que su error.

## 3. Precio del sensor

Ahorro de ruta y desbordes por sensor y año (10 réplicas del paso 5) frente a lo que cuesta hoy cada
sensor: 165 € de instalación en 5 años más 1,80 € al mes, 54,60 € al año.

| Textil | Sensores | Ahorro por sensor y año | Instalación con la que compensa |
|---|---:|---:|---:|
| 10 % de los contenedores | 6 | 70,0 € | hasta 242 € |
| 25 % | 15 | 48,0 € | hasta 132 € |
| 50 % | 30 | 39,0 € | hasta 87 € |
| Todos | 60 | 31,3 € | hasta 49 € |

Los primeros sensores son los que más valen (se ponen en los contenedores de más valor) y cada uno
más vale menos. Por eso **el precio decide cuántos sensores compensan**: con la instalación a 165 €,
solo los 6 primeros; por debajo de 130 €, los 15 primeros; de 87 €, la mitad; de 49 €, todos (a 50 €
la sensorización completa de textil sale a la par, +16 €/año). En
aceite ningún precio la hace rentable: el ahorro (entre −14 y +1,5 € por sensor) no cubre ni la
cuota.

Con 6 sensores la ventaja es pequeña (−93 €/año) y está dentro del ruido de la simulación (de −323 a
+87 € entre réplicas). Es una opción razonable si se quiere probar la tecnología con poco riesgo, no
una inversión que se pague sola con seguridad.

## 4. Lo que no cambia la decisión

- **Duración de las rachas** (15 a 120 días): la diferencia va de +1.137 a +1.384 €, sin un patrón
  claro, dentro del ruido de 6 réplicas. Era la pieza del mundo simulado que más miedo daba, porque
  no se puede medir con el histórico. Pesa poco porque los sensores ahorran sobre todo en **ruta**
  (unos 1.500 € al año, con menos visitas), y eso depende poco de lo persistentes que sean las rachas.
- **Error del sensor** (σ de 2 a 8 puntos): un sensor muy bueno no cambia la decisión (+1.131 €), y
  uno malo la empeora (+1.592 €).
- **Fin de semana** (de no tener efecto a ×1,5) y **lecturas perdidas** (10 %): menos de 100 €.
- **Umbral de riesgo.** Con el 15 % la diferencia baja a +513 €, porque sin sensores los desbordes se
  disparan (117 al año frente a 66 con sensores). No es un argumento a favor de los sensores, sino en
  contra de ese umbral: los dos cuestan más que con el 7 %.
- **Pagar al conductor la jornada entera** en lugar de las horas de ruta: los sensores pierden parte de
  su ahorro (acortar rutas ya no ahorra conductor) y la diferencia sube a +2.638 € en textil. Las rutas
  dinámicas siguen siendo mucho mejores que las fijas (8.185 € al año menos en textil).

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

La decisión del paso 5 es robusta: **no sensorizar el aceite en ningún caso, y en textil no, salvo
que se den una de estas condiciones**:

| Condición | Umbral | Hoy |
|---|---:|---:|
| Coste de un desborde en textil | unos 145 € | 30 € |
| Instalación del sensor, para sensorizar todo el textil | unos 50 € | 165 € |
| Instalación, para sensorizar 15 contenedores de textil | unos 130 € | 165 € |

Lo que más ahorra sigue siendo dejar las rutas fijas: unos 8.000 € al año, con cualquiera de los
valores probados.

## 7. Limitaciones

- Se cambia un parámetro cada vez; no se estudian combinaciones (por ejemplo, desbordes más caros y
  sensores más baratos a la vez, que bajarían los dos umbrales).
- 6 réplicas por variante. Bastan para ver qué parámetros pesan, pero los umbrales tienen un margen
  amplio, sobre todo el del coste del desborde.
- `a` y `b` se estudian en la ruta del 23/11, no en el año simulado (el mundo se genera con los
  valores estimados). No se estudian la rejilla de ritmos ni la convergencia del ajuste.
- La correlación entre contenedores se estudia en la carga del 23/11, no en el mundo simulado.
