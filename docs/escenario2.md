# Escenario 2: contenedores sin sensores

Sin sensores, el nivel de cada contenedor el lunes 23/11/2026 se estima solo con el **histórico de
recogidas y el inventario**. El estimador está en [historico.py](../src/madre_coraje/historico.py):
sus funciones no reciben las lecturas, y un test lo comprueba. Las lecturas solo se usan después, en
[escenario2.py](../src/madre_coraje/escenario2.py), para medir la calidad de las estimaciones. Los
resultados se guardan en `results/escenario2/`.

## 1. Lo que dice el histórico

- **3.689 recogidas** entre noviembre de 2024 y el 20/11/2026. Las rutas fijas pasaban cada **14 días**
  por cada contenedor de textil y cada **28** por cada uno de aceite, en semanas completas. Solo la
  primera recogida de cada contenedor cuenta desde el alta: 71 intervalos de 1 a 26 días.
- Cada recogida trae los kg y un **estado**, que en la práctica es un tramo de nivel. Las fronteras se
  estiman con las recogidas que tienen las dos cosas: **25 % y 75 %**, y la transición es nítida (unos
  0,5 puntos). Por encima del 75 % el estado es «lleno» y, si no cabía más, «desbordado».
- **«Desbordado» es un dato censurado.** Se pesan unos 220 kg porque no cabe más, pero lo depositado
  fue más. Si se tomara como 220 kg, el ritmo de los contenedores que más desbordan saldría por debajo
  de la realidad.
- **Faltan 152 pesos.** El estado sigue estando, así que esas recogidas no se pierden: dicen en qué tramo
  estaba el contenedor.
- **Contenedores nuevos.** TEX-060 tiene 3 recogidas, TEX-021 seis y TEX-032 once.

## 2. Modelo

Lo depositado desde el último vaciado hasta un instante es una gamma:

$$K \sim \text{Gamma}\Big(\text{media} = r_i \cdot E,\quad CV^2 = a + \frac{b}{n}\Big)$$

- **$r_i$, ritmo del contenedor**, en % de la capacidad en un día medio del año.
- **$E$, exposición:** la suma de los factores de los días transcurridos, que recogen la
  **estacionalidad** y la **tendencia**.
- **Variabilidad:** $n$ son los días transcurridos. $a$ es la variabilidad que dura todo el intervalo
  (semanas flojas o fuertes) y $b/n$, la que se compensa de un día a otro. Las dos se estiman con el
  propio histórico, sobre intervalos de 14 y 28 días, en lugar de sumar días independientes; así el
  modelo no se cree más seguro de lo que es. Como casi todos los intervalos son de 14, 28 o 56 días,
  la variabilidad a 2 o 3 días es una extrapolación; la comprobación con sensores (apartado 3) la mide
  a esos plazos.

**Cada recogida entra en la verosimilitud según lo que se sabe de ella:**

| Dato | Aporta |
|---|---|
| Peso | densidad de la gamma en esos kg (con un 0,5 % de pesos anómalos) |
| «Desbordado» | $P(K \ge 100)$ |
| Sin peso, con estado | $P(\text{frontera inferior} < K < \text{frontera superior})$ |

**Poco histórico.** Los ritmos de los contenedores siguen una lognormal por tipo de ubicación (calle,
supermercado, parroquia, punto limpio y «otros», donde van las ubicaciones con menos de 3
contenedores). Se ajusta por máxima verosimilitud marginal, integrando el ritmo de cada contenedor en
una rejilla de 64 valores, y se obtiene su distribución a posteriori. TEX-060, con 3 recogidas, queda
cerca de la media de las parroquias y con más incertidumbre. Los grupos se forman con el inventario
actual, también en la validación. No adelanta información: un contenedor sin recogidas antes del corte
no aporta nada a la verosimilitud, y su tipo de ubicación es un dato fijo que se conoce desde el alta.

**Fin de semana.** El histórico casi no lo puede distinguir: salvo la primera recogida de cada
contenedor, todos los intervalos son semanas completas, con el mismo número de sábados y domingos. Las
71 primeras recogidas dan poca información y se confunden con el alta (no se sabe si el contenedor
empezó vacío ni a qué hora se instaló). Se toma un factor 1. Con sensores salía 1,23; aquí no se usa,
porque las lecturas no pueden entrar en este modelo. Para el 23/11 el efecto es pequeño y prudente: lo
acumulado desde el último vaciado son semanas completas, a las que el factor no afecta, y el plazo hasta
el miércoles no tiene fin de semana. Con el 1,23, ese plazo tendría un 6 % menos de depósito. Del viernes
al lunes pasaría lo contrario, así que el factor entra en la sensibilidad (paso 6).

**Sin scipy.** La función gamma incompleta y el optimizador (BFGS) están escritos en el módulo y se
comprueban en los tests.

### Elección de la estacionalidad y la tendencia

Se ajusta con las recogidas hasta el 30/04/2026 y se compara la verosimilitud predictiva de mayo a
agosto. Ningún dato posterior al 31/08 interviene.

| Modelo | Textil | Aceite |
|---|---:|---:|
| Sin estacionalidad | −3,307 | −3,158 |
| Una onda anual (2 parámetros) | −3,275 | −3,159 |
| Un factor por mes | −3,129 | −2,413 |
| **Un factor por mes + tendencia** | **−3,081** | **−2,330** |

Gana el factor mensual. Esperábamos que una onda anual bastara, pero el textil tiene **dos bajadas**:
febrero (0,87) y julio-agosto (0,84 y 0,68). El aceite tiene dos picos: diciembre-enero y mayo. Una sola
onda no puede dibujar ninguna de las dos formas.

| Factor | ene | feb | mar | abr | may | jun | jul | ago | sep | oct | nov | dic |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Textil | 1,08 | 0,87 | 0,99 | 1,19 | 1,13 | 1,03 | 0,84 | 0,68 | 1,02 | 1,23 | 1,02 | 0,91 |
| Aceite | 1,28 | 0,99 | 0,92 | 1,07 | 1,37 | 0,93 | 0,77 | 0,68 | 0,87 | 0,94 | 0,98 | 1,21 |

La tendencia es de **+6 % al año en textil y +5 % en aceite**. La variabilidad de lo depositado en 14
días es un CV de 0,21 en textil y de 0,12 en aceite. La parte que dura todo el intervalo es pequeña
($a$ = 0,011 y 0,005): la mayor parte de la variación se compensa de un día a otro.

### ¿Los contenedores nuevos restan carga a sus vecinos?

Se comparó, entre los 120 días anteriores y los posteriores al alta, el cambio del ritmo de los
contenedores a menos de 1 km por carretera con el del resto (diferencias en diferencias):

| Nuevo | Días observados después | Vecinos | Efecto | IC 95 % |
|---|---:|---:|---:|---|
| TEX-021 | 80 | 5 | −1,7 % | −9 % a 7 % |
| TEX-032 | 116 | 3 | +0,1 % | −16 % a 19 % |
| TEX-060 | 46 | 2 | +0,7 % | −9 % a 12 % |

**No se observa una disminución clara** en los vecinos. Eso no demuestra que no la haya: hay pocos
vecinos (2 a 5), para TEX-021 y TEX-060 no han pasado los 120 días, y los intervalos son anchos. Es un
análisis exploratorio. No se usa para ajustar ni para elegir el modelo, y el modelo no incluye ningún
efecto de los contenedores nuevos.

## 3. Validación

### Recogidas posteriores al 31/08 (separación del enunciado)

Se ajusta con las recogidas hasta el 31/08. Para cada recogida posterior se predice lo que se iba a
encontrar sabiendo solo la fecha del vaciado anterior. La regla ingenua usa los kg medios por día de cada
contenedor y avisa de desborde si el contenedor se desbordó en más del 7 % de sus recogidas.

| | Textil | Aceite |
|---|---:|---:|
| Recogidas | 337 | 90 |
| Error medio de los kg | **18,0** | **5,5** |
| Ídem, regla ingenua | 24,4 | 8,8 |
| Desbordes observados / previstos | 81 / 85,4 | 10 / 10,1 |
| Anticipados con el 7 % | **81 de 81** | **10 de 10** |
| Falsas alarmas con el 7 % | 72 de 256 | 8 de 80 |
| Anticipados / falsas alarmas, regla ingenua | 75 / 70 | 10 / 20 |
| Brier (regla ingenua) | 0,046 (0,076) | 0,033 (0,043) |
| Recogidas con kg conocidos (pesadas o desbordadas) | 325 | 88 |
| … dentro del intervalo del 80 % | 86 % | 80 % |
| … ídem, sin contar las desbordadas | **82 %** | 77 % |

Las probabilidades están bien calibradas: se esperaban 85 desbordes y hubo 81. El intervalo es el del
nivel recuperable, $\min(K, 100)$, que tiene una masa en 100: una recogida desbordada cae dentro si el
límite superior llega a 100, y eso pasa en todas. Por eso la cobertura con las desbordadas (86 %) es
algo mayor que el 80 % nominal; sin ellas, 82 %. Con el 7 % se anticipan todos los desbordes, a cambio
de más falsas alarmas. Es el precio de no ver el nivel. En aceite hay solo 10 desbordes: el «10 de
10» no garantiza que fuera de muestra se anticipen todos.

### Decisiones frente a lo que marcaron los sensores

El mismo modelo (ajustado hasta el 31/08, sin reajustar) se aplicó en cada día de ruta con sensores: 24
en textil (lunes, miércoles y viernes; la siguiente ruta está a 2 días, o a 3 del viernes al lunes) y 8
en aceite (lunes, a 7 días). Se toma cada contenedor que no se recogió hasta la siguiente ruta y se mira
si alguna lectura llegó a 100. Los que sí se recogieron no se pueden comprobar, porque no se sabe qué
habría pasado. Si no llegó ninguna lectura de 100 y falta la última, el caso no se puede evaluar y se
deja fuera: que falte una lectura no significa que no se llenara. «Llegó a 100» es una lectura
saturada, no un desborde confirmado.

| | Textil | Aceite |
|---|---:|---:|
| Casos | 969 | 175 |
| No evaluables (falta la última lectura) | 19 | 5 |
| Error medio del nivel (puntos) | **7,3** | **4,7** |
| Ídem, regla ingenua | 10,8 | 5,9 |
| Llegaron a 100 | 93 | 8 |
| … ya estaban a 100 el día de ruta / se llenaron después | 49 / 44 | 2 / 6 |
| Anticipados con el 7 % | **93 de 93** | **8 de 8** |
| Falsas alarmas con el 7 % | 109 de 876 | 8 de 167 |
| Ídem, regla ingenua | 85 anticipados / 334 falsas | 8 / 51 |

Estas cifras no se comparan directamente con la validación del escenario 1: allí el ajuste llega al
31/10, se predice la lectura del final y no la del día de ruta, y los casos son otros. La comparación
justa entre los dos escenarios, con la misma demanda para ambos, es la del paso 5.

## 4. Resultado del 23/11/2026

| | Textil | Aceite |
|---|---:|---:|
| Contenedores | 14 | 5 |
| Viajes | 2 | 1 |
| Km | 39,3 | 21,4 |
| Hora de fin, descargado | 11:38 | 09:26 |
| Kg esperados, a la hora real de llegada | 2.339 | 469 |
| Kg por viaje: esperados / percentil 95 | 1.181 / 1.316 y 1.158 / 1.302 | 469 / 506 |
| Probabilidad de que un viaje no quepa | 0,4 % como mucho | 0 % |
| Coste de la ruta | 92,97 € | 35,76 € |
| Desbordes nuevos esperados, según el modelo | 0,38 | 0,10 |
| **Desbordes nuevos esperados, según los sensores** | **1,10** | 0,03 |
| Óptimo del modelo linealizado (pesos equivalentes) | sí | sí |
| Riesgo de carga verificado con la convolución | sí | sí |

**Frente a lo que marcaron los sensores ese día.** El nivel estimado sin sensores se desvía de la
lectura real de las 06:00 **7,7 puntos** de media en textil (59 de 60 lecturas; tiende a quedarse 2,1
puntos corto) y **4,3** en aceite (28 de 30; 1,2 puntos corto). Frente al nivel filtrado del escenario 1,
6,1 y 3,2. Ninguna de las dos referencias es la verdad exacta: la lectura tiene ±4 puntos de error y
se satura en 100, y el filtro es una estimación.

- **Se le escapan** TEX-023, TEX-030 y TEX-025. El histórico los ve a ~60 % y les da un 3 %, un 3 % y
  un 6 % de riesgo, por debajo del 7 %. Los sensores marcaron 91, 87 y 75, y el escenario 1 les da un
  65 %, un 24 % y un 11 %: han ido más rápido de lo normal estas semanas. El modelo cumple su regla;
  lo que le falta es información. Es justo lo que aporta el sensor.
- **Recoge de más** TEX-001, TEX-011, TEX-020, TEX-031, TEX-046 y ACE-029, para cubrirse de una
  incertidumbre mayor.
- **Dos viajes de siete contenedores.** Al planificar la carga sumando el percentil 90 de cada
  contenedor salían 2.852 kg frente a 2.321 esperados, y hacía falta un tercer viaje solo para
  TEX-060. Con la carga de cada viaje calculada como una suma de kg inciertos, los dos viajes caben con
  más de un 99 % de probabilidad, y la ruta cuesta 7,96 € menos.

Según los sensores, el plan sin sensores cuesta en textil **126,11 €** (ruta más desbordes), frente a
86,97 € del escenario 1. En aceite, 36,34 € frente a 35,13 €. Los desbordes de los recogidos se
evalúan a la hora real de cada parada, con el mismo criterio en los dos escenarios.

### Curva de riesgo

El enunciado permite aceptar riesgo en este escenario. Esto es lo que cuesta, con los desbordes medidos
según el modelo y según los sensores:

| Textil | Contenedores | Km | Ruta | Desbordes (modelo) | Desbordes (sensores) | Total según sensores |
|---|---:|---:|---:|---:|---:|---:|
| 3 % | 17 | 41,4 | 108,84 € | 0,25 | 0,97 | 138,01 € |
| 5 % | 15 | 40,2 | 96,14 € | 0,32 | 0,96 | 124,88 € |
| **7 %** | 14 | 39,3 | 92,97 € | 0,38 | 1,10 | 126,11 € |
| 10 % a 20 % | 12 | 31,3 | 78,63 € | 0,49 | 1,08 | 111,14 € |
| 30 % | 9 | 21,5 | 59,96 € | 0,98 | 1,27 | 98,11 € |

Se mantiene el 7 % para que los dos escenarios sigan la misma regla. No es el mismo nivel de servicio
real: con menos información, el mismo 7 % deja más riesgo sin ver, como muestra este mismo día. Sin
sensores, **bajar el riesgo aceptado sale caro y apenas reduce los desbordes reales**, porque el modelo
no sabe cuáles son los contenedores que de verdad van rápidos esa semana.

La curva es un análisis a posteriori de un solo día: no sirve para elegir el umbral, porque los
sensores de ese día no se conocerían al planificar. El umbral se estudia en la simulación anual
(paso 5) y en la sensibilidad (paso 6). Fuera del 7 % las rutas salen de la heurística.

## 5. Limitaciones

- El ritmo de cada contenedor se supone estable dentro de cada mes, con la tendencia común. Un cambio
  puntual (un comercio que abre o cierra) no se ve hasta las recogidas siguientes.
- La estacionalidad es común a todos los contenedores de un residuo. Recoge las bajadas de verano y
  las subidas de primavera, otoño y Navidad, pero no distingue por ubicación: ni las vacaciones de los
  colegios, ni la Semana Santa, ni la Feria en los bares, que en el aceite pueden ser fuertes. Haría
  falta un factor por tipo de ubicación y periodo, con pocos datos para estimarlo.
- Los desbordes nuevos esperados con el contenedor recogido ($P^{si}$) suman dos casos: que se desborde
  antes de que llegue el camión y que vuelva a llenarse después. Puede contar dos veces un contenedor
  en el que pasen las dos cosas, pero ninguno pasa del 2 %, así que la diferencia es despreciable. En
  los dos escenarios el relleno se cuenta desde la llegada del camión. La selección usa la llegada
  nominal (09:00) y los indicadores se evalúan después a la hora real de cada parada; la ruta no se
  vuelve a optimizar con ese riesgo actualizado.
- La carga de cada viaje supone que los contenedores se llenan de forma independiente. Se ha medido
  (correlación −0,03 en textil y −0,05 en aceite entre recogidas del mismo día), pero un día con mucha
  más entrega en toda la ciudad haría que los viajes fueran más cargados de lo previsto.
- Las fechas de alta y del último vaciado se toman del histórico. Si una recogida no se registrara, el
  modelo creería que el contenedor está más lleno de lo que está.
