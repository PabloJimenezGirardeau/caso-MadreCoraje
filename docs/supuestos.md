# Supuestos del proyecto

El enunciado deja algunos puntos abiertos. Estas son las decisiones tomadas y su motivo.

## Generales

| Punto | Supuesto | Motivo |
|---|---|---|
| Coste del conductor | Se pagan las horas de ruta: desde las 08:00 hasta volver ya descargado | Es el coste que cambia con la ruta. Pagar la jornada completa se estudia como sensibilidad |
| Contenedor ya desbordado | Se recoge obligatoriamente y cuesta una sola vez por episodio | Aplazarlo alarga la pérdida de material y la queja |
| Ventana del Centro | El vaciado debe haber terminado a las 11:00 | Es la lectura más prudente |
| Horizonte del desborde | Hasta las 08:00 del siguiente día de ruta | Es cuando sale el vehículo. Se comprueba la hora de llegada como sensibilidad |
| Tiempos y distancias | Velocidad constante de 25 km/h y matriz de distancias tal cual | El factor 1,35 ya está incluido en la matriz |

## Diagnóstico (paso 1)

- **Km no registrados.** Se reconstruye cada día de ruta con los contenedores visitados y sus pesos:
  - *Ruta realista:* el sector se recorre siempre en el mismo orden (el ciclo más corto por todos
    sus contenedores) y se vuelve a descargar cuando no cabe el siguiente. De los dos sentidos
    posibles se toma el que respeta la ventana del Centro y, en igualdad, el que hace menos km.
    Se supone que el conductor ve a simple vista si el contenedor cabe.
  - *Ruta mínima:* la más barata posible sabiendo los pesos de antemano. Es una cota inferior,
    calculada de forma exacta con programación dinámica.
- **Pesos que faltan.** Se estiman con la media de ese contenedor en el mismo estado observado
  durante el año. Los kg pesados y los completados se dan por separado.
- **Pesos de los desbordados.** Se usan los kg anotados. Lo que cayó fuera no se conoce, así que
  los kg depositados reales y el coste de los desbordes son mayores que los calculados.
- **Casi vacío.** Se usa el estado que anotó el conductor. En los datos equivale a menos del 25 %.

## Motor de rutas (paso 2)

- **Regla de recogida.** Es obligatorio recoger lo que supere el riesgo máximo; el resto solo se
  recoge si el riesgo que evita vale más que el desvío. La formulación está en
  [modelo_rutas.md](modelo_rutas.md).
- **Urgencia.** Se ordena por probabilidad de desborde y, en igualdad, por los días que faltan
  hasta llenarse.
- **Orden y sentido de los viajes.** Cuando no cambian el coste, se elige el que llega antes a los
  contenedores más urgentes.

## Escenario 1 (paso 3)

- **Riesgo máximo del 7 %.** Se prefiere a minimizar solo el coste para cumplir la regla 4. Los
  motivos y lo que cuesta están en [escenario1.md](escenario1.md#por-qué-un-riesgo-máximo-del-7--y-no-minimizar-solo-el-coste).
- **Desbordes ya ocurridos.** No se pueden evitar: no cuentan como ahorro al recoger y se informan
  aparte. Los contenedores ya desbordados se recogen siempre.
- **Carga.** Cada viaje debe caber en el vehículo con un 95 % de probabilidad, con los kg de cada
  contenedor a la hora real de llegada y contenedores independientes (correlación medida ≈ 0). El 5 %
  es por viaje, no por día. Nunca se circula con sobrecarga: si un contenedor no cabe, el conductor ve
  el nivel al abrirlo (también en aceite), vuelve a descargar y regresa si aún llega a tiempo; si no,
  pierde la parada. En el paso 5 se cuentan los km y las horas de la ruta que hace el camión, desvíos
  incluidos. En el año simulado la carga se planifica con la aproximación normal, sin la comprobación
  por convolución (ver [simulacion.md](simulacion.md#4-las-políticas)). Si el plan probabilístico no cumple tras 6 intentos, se usa el
  respaldo físico (cada contenedor lleno). Justificación en
  [modelo_rutas.md](modelo_rutas.md#carga-con-kg-inciertos).
- **Desbordes a la hora real.** Los contenedores se eligen con la llegada nominal de las 09:00 y los
  desbordes se evalúan después a la hora real de cada parada, igual en los dos escenarios.
- **Recogidas.** Las fechas de vaciado salen del histórico; la lectura de un día de recogida ya sale
  vaciada.
- **Llegada del camión.** Se supone 3 horas después de la lectura para estimar los kg.

## Escenario 2 (paso 4)

- **Sin lecturas.** El estimador solo recibe el histórico y el inventario. Las lecturas se usan
  solo para medir.
- **Separación temporal.** La validación ajusta hasta el 31/08/2026. El plan del 23/11 se ajusta
  con todo el histórico anterior a esa fecha, como se haría en la realidad; la fecha del último
  vaciado de cada contenedor es imprescindible.
- **Un factor de fin de semana de 1.** Salvo la primera recogida de cada contenedor, los intervalos
  del histórico son semanas completas y no permiten estimarlo.
- **Hora de la recogida.** Una recogida histórica se toma a la hora media de llegada del camión
  (09:00).
- **Estados.** «Desbordado» significa que lo depositado llegó al 100 % (dato censurado). Los demás
  estados son tramos con fronteras estimadas (25 % y 75 %).
- **Mismo riesgo máximo que con sensores (7 %).** Así el paso 5 compara los dos escenarios con la
  misma regla. No es el mismo nivel de servicio real: sin sensores, el 7 % se calcula con menos
  información y deja más riesgo sin ver. La curva con otros niveles está en `results/escenario2/curva_riesgo.csv`.
