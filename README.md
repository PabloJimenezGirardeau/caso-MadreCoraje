# Madre Coraje | Optimización de rutas de recogida

![Course](https://img.shields.io/badge/course-SIM-blue)
![Year](https://img.shields.io/badge/year-2026-lightgrey)
![Data](https://img.shields.io/badge/data-synthetic-orange)

Madre Coraje recoge ropa (textil, 60 contenedores) y aceite usado (30 contenedores) en Jerez de la
Frontera con rutas fijas por sectores. Este proyecto decide **qué contenedores vaciar, en qué viajes y
en qué orden** el lunes 23 de noviembre de 2026, con sensores de llenado y sin ellos, y simula un año
para saber **si los sensores compensan**.

**Página de resultados:** <https://pablojimenezgirardeau.github.io/caso-MadreCoraje/>

El enunciado está en [docs/enunciado.md](docs/enunciado.md) y [ENUNCIADO.pdf](docs/assignment/ENUNCIADO.pdf).

![La Herramienta: plan del lunes 23 con sensores, con el mapa, los viajes y la hoja de ruta](docs/img/portada.png)

## Cómo verlo

Hay que tener Python 3.12 o superior. Desde la carpeta del repositorio:

```bash
python run.py            # instala lo necesario en .venv, calcula todo y genera la página (~16 min)
python run.py --rapido   # igual, reutilizando las simulaciones del paso 6 si la configuración no cambió (~6 min)
python run.py --front    # solo regenera la página con lo que ya hay en results/ (segundos)
python run.py --tests    # pasa las pruebas automáticas
```

**No hace falta ejecutar nada para ver los resultados**: ya están en `results/`. La página está
publicada en [GitHub Pages](https://pablojimenezgirardeau.github.io/caso-MadreCoraje/), y en local
basta abrir [front/index.html](front/index.html) con doble clic en el navegador. En los dos casos
necesita internet para el mapa, las fuentes y las librerías. Cada cambio en `front/` que se sube a
`main` se publica solo ([.github/workflows/pages.yml](.github/workflows/pages.yml)). La página tiene
dos pestañas:

- **Herramienta**, lo que usaría Madre Coraje cada mañana. Se elige residuo (textil o aceite) y
  escenario (con o sin sensores), y todo cambia a la vez:
  - el mapa, con el nivel de cada contenedor y la ruta por viajes;
  - los indicadores del día: contenedores, kg, km, hora de vuelta, coste y desbordes esperados;
  - la carga de cada viaje frente a la capacidad del vehículo;
  - la hoja de ruta del conductor, que se puede descargar en CSV;
  - la comparación de las dos rutas juzgadas con los niveles de los sensores.

  Un reproductor recorre la jornada parada a parada. Dos interruptores superponen la otra ruta y,
  en el escenario sin sensores, muestran los niveles que marcaban los sensores.
- **Preguntas**, las seis preguntas del enunciado. Cada una muestra el texto literal, nuestra
  respuesta en una o dos frases y su justificación con tablas, fórmulas y gráficos. Al final
  están la recomendación y la validación. En esta pestaña, las flechas ↓ y ↑ avanzan sección a
  sección, como en una presentación.

![La pestaña Preguntas](docs/img/preguntas.png)

## Conclusiones

| | Textil | Aceite |
|---|---:|---:|
| Visitas desbordadas en 2025, con rutas fijas | 19,6 % | 17,8 % |
| Ahorro al año de recoger según el llenado en vez de por calendario | **6.744 €** | **1.303 €** |
| Sensores en todos los contenedores, frente a no poner ninguno | +1.397 €/año | +1.594 €/año |
| Lo más barato con sensores, de las cantidades probadas | 6 sensores: −92 €/año (empate dentro del ruido) | ninguna |
| Decisión | sin sensores, o un piloto de 6 | sin sensores |

1. **Abandonar las rutas fijas** y recoger según el llenado. Es lo que más ahorra (unos 8.000 € al
   año) y no necesita sensores: basta un modelo de llenado con el histórico. Los desbordes del textil
   bajan de 342 a 58 al año.
2. **Aceite: sin sensores.** Ya desborda solo 4 veces al año y su llenado diario es menor que el
   error del sensor. Ninguna cantidad de sensores ni ningún valor probado lo cambia.
3. **Textil: sin sensores, o un piloto en los 6 contenedores de más valor.** Ahorra 92 € al año y la
   instalación se recupera en 3,4 años, pero según la réplica va de −322 € a +87 €: es un empate, no
   una inversión segura.

**Ningún parámetro simulado da la vuelta a la decisión**, tampoco un desborde a 250 € (hoy 30 €):
cuanto más caro es el desborde, más prudente es también la ruta sin sensores. Lo único que la cambia
es el **precio de instalación** (hoy 165 €). Comparando todas las cantidades a la vez, lo más barato
en textil es:

| Instalación por sensor | más de 241 € | 57–241 € (hoy) | 43–57 € | 36–43 € | menos de 36 € |
|---|---|---|---|---|---|
| Lo más barato | ningún sensor | 6 sensores | 15 | 30 | 45 |

Sensorizar los 60 no es lo más barato a ningún precio.

## Qué hace cada paso

`python run.py` ejecuta los siete pasos en orden ([src/main.py](src/main.py)). Cada uno guarda sus
resultados en `results/` y tiene su documento en `docs/`.

| Paso | Qué hace | Documento | Resultados |
|---|---|---|---|
| 1. Diagnóstico | Indicadores de las rutas fijas en 2025: visitas, kg, casi vacíos, desbordes, km y coste por kg. | [informe](results/diagnostico/informe.md) | [results/diagnostico](results/diagnostico) |
| 2. Motor de rutas | Modelo de programación entera resuelto con CP-SAT (certifica el óptimo) y una heurística para la simulación. La heurística iguala al óptimo en 39 de 40 problemas de prueba. | [modelo_rutas.md](docs/modelo_rutas.md) | [results/motor](results/motor) |
| 3. Escenario 1, con sensores | Nivel de cada contenedor a partir de las lecturas, riesgo de desborde antes de la siguiente ruta y ruta óptima. Textil: 12 contenedores, 2 viajes, 33,4 km, 86,97 € de coste esperado. | [escenario1.md](docs/escenario1.md) | [results/escenario1](results/escenario1) |
| 4. Escenario 2, sin sensores | Modelo bayesiano del llenado con el histórico (ritmo, estación, tendencia, rachas, datos censurados), validado con las recogidas posteriores al 31/08/2026. Textil: 14 contenedores y 39,3 km; juzgada con los sensores, 126,11 €. | [escenario2.md](docs/escenario2.md) | [results/escenario2](results/escenario2) |
| 5. Año simulado | Mundo simulado calibrado con 2025 y con los sensores; 10 réplicas de 365 días con rutas fijas, sin sensores, con sensores y sensorización parcial. El camión hace cada ruta con el reloj y la carga reales: desvíos a descargar, horarios del Centro y de la jornada, y km y horas de lo que recorre de verdad. | [simulacion.md](docs/simulacion.md) | [results/simulacion](results/simulacion) |
| 6. Sensibilidad | Un parámetro cada vez: coste del desborde, precio del sensor (cuántos sensores conviene poner según el precio), rachas, error del sensor, umbral de riesgo, correlación entre contenedores y parámetros del modelo sin sensores. | [sensibilidad.md](docs/sensibilidad.md) | [results/sensibilidad](results/sensibilidad) |
| 7. Página de resultados | Dos pestañas. Herramienta: mapa con el nivel medido o estimado, ruta por viajes y reproductor de la jornada, indicadores, carga de cada viaje, hoja de ruta descargable y comparación de escenarios. Preguntas: las seis preguntas del enunciado con su respuesta, el modelo y los gráficos. | [front/index.html](front/index.html) | — |

Los supuestos de todo el trabajo están reunidos en [supuestos.md](docs/supuestos.md).

![La ruta sin sensores del 23 de noviembre sobre los niveles que marcaban los sensores, con la ruta con sensores superpuesta](docs/img/rutas.png)

## Estructura del repositorio

```text
config/parametros.toml   todos los parámetros del enunciado y del modelo (el código no repite ninguno)
data/raw/                datos originales, sin modificar
src/main.py              ejecuta los pasos en orden
src/madre_coraje/
  datos.py, config.py    lectura y validación de datos y parámetros
  diagnostico.py         paso 1
  rutas/                 paso 2: modelo (problema.py), CP-SAT (cpsat.py, exacto.py), heurística y validador
  carga.py               carga de cada viaje con kg inciertos (riesgo máximo del 5 % de que no quepa)
  sensores.py            paso 3: nivel y riesgo a partir de las lecturas
  escenario1.py          paso 3: selección y ruta con sensores
  historico.py           paso 4: modelo de llenado con el histórico
  escenario2.py          paso 4: selección y ruta sin sensores, validación
  mundo.py, politicas.py, simulacion.py   paso 5
  sensibilidad.py        paso 6
  front.py               paso 7: junta results/ en front/datos.js
front/                   página de resultados (HTML, CSS y JavaScript, sin servidor)
  index.html, estilo.css   las dos pestañas y su estilo
  datos.js                 resultados empaquetados (lo genera el paso 7; no se edita a mano)
  js/herramienta.js        pestaña Herramienta: mapa, reproductor, indicadores y hoja de ruta
  js/preguntas.js          pestaña Preguntas: respuestas, tablas y fórmulas
  js/graficos.js, comun.js, app.js   gráficos, utilidades y arranque
results/                 resultados de cada paso (CSV, JSON e informes)
docs/                    documentación de cada paso y enunciado
tests/                   pruebas automáticas (pytest)
run.py                   punto de entrada único
```

## Adaptar la solución a una red más grande

El diseño ya separa lo que crece con la red de lo que no:

- **Datos y parámetros.** Una red nueva son los mismos cuatro CSV con más filas y otro
  `config/parametros.toml`: barrios, horarios, vehículos y costes no están escritos en el código.
- **Selección de contenedores.** La regla del 7 % se evalúa contenedor a contenedor, así que su coste
  crece en proporción al número de contenedores.
- **Estimación sin sensores.** Hay un modelo por contenedor que comparte información con los de su
  mismo tipo de ubicación; los contenedores nuevos o con poco histórico se apoyan en su grupo. Escala
  igual que la selección.
- **Rutas.** Es lo único que crece mucho más deprisa. CP-SAT demuestra el óptimo con hasta unos 15
  candidatos en segundos; con más de 20 puede no demostrarlo a tiempo y devuelve la mejor ruta válida
  con su cota, o la de la heurística con un aviso. Para una red mucho mayor:
  1. usar la heurística como motor principal (ya resuelve los 365 días de la simulación);
  2. dividir la ciudad en zonas, una por vehículo, y resolver cada zona por separado;
  3. con varios vehículos a la vez, añadir al modelo el índice de vehículo, porque ya admite varios
     viajes por jornada;
  4. sustituir la matriz de distancias (línea recta × 1,35) por distancias reales por carretera.
- **Simulación.** Las réplicas ya corren en paralelo en todos los núcleos del ordenador. El tiempo
  crece en proporción a contenedores × días.
- **Sensores.** La simulación ordena los contenedores por el valor de su sensor; con más contenedores
  se sensorizan primero los de más valor.

![Simulador del precio del sensor](docs/img/sensibilidad.png)

## Pruebas

`python run.py --tests` pasa 202 pruebas. Entre otras cosas comprueban:

- el motor de rutas, contra fuerza bruta y programación dinámica, y un validador independiente de
  carga, horarios y ventana del centro;
- la carga de cada viaje, comprobada por convolución;
- la estimación de los dos escenarios;
- las identidades de costes de la simulación;
- la ruta que hace el camión en el año simulado, con casos calculados a mano: desvíos a descargar,
  horarios del Centro y de la jornada, y km y horas realmente recorridos;
- los tramos de precio del sensor y que la caché de `--rapido` se invalida si cambian la
  configuración, los datos o el código;
- que las políticas reciben la misma demanda en cada réplica;
- los datos de la página.

Los datos son sintéticos y con fines docentes: no representan la operación real de Madre Coraje.
