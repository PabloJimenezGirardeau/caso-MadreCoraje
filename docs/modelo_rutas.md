# Modelo de rutas

Cada día y para cada residuo hay que decidir **qué contenedores se recogen, en qué viajes y en
qué orden**. Los dos escenarios usan el mismo modelo; solo cambia cómo se estiman los kg y las
probabilidades de desborde de cada contenedor ([escenario1.md](escenario1.md) y
[escenario2.md](escenario2.md)).

## Datos

| Símbolo | Significado | Textil | Aceite |
|---|---|---:|---:|
| $N$, $0$ | Contenedores y base | | |
| $d_{ij}$ | Distancia entre $i$ y $j$ (km) | matriz | matriz |
| $q_i$ | Kg para planificar la carga: percentil 90 de los kg de $i$ al llegar el camión | | |
| $P_i^{no}$ | Probabilidad de que $i$ esté desbordado antes de la siguiente ruta si hoy no se recoge | | |
| $P_i$ | Desbordes nuevos que evita recogerlo hoy: $P_i^{no} - P_i^{ya} - P_i^{si}$ | | |
| $Q$ | Carga útil (kg) | 1.400 | 600 |
| $c^{km}$ | Coste por km: vehículo + conductor ($21/25$) | 1,26 € | 1,10 € |
| $c^{v}$ | Coste por viaje: conductor durante la descarga | 7,00 € | 5,25 € |
| $c^{s}$ | Coste por visita: conductor durante el vaciado | 2,10 € | 1,40 € |
| $c^{d}$ | Coste de un desborde | 30 € | 20 € |
| $\tau$, $s$, $\delta$ | Minutos por km, por vaciado y por descarga | 2,4 · 6 · 20 | 2,4 · 4 · 15 |
| $\rho$ | Riesgo máximo aceptado | | |
| $R \subset N$ | Contenedores del Centro | | |

## Variables

- $x_{ijv} \in \{0,1\}$: en el viaje $v$ se va de $i$ a $j$.
- $y_{iv} \in \{0,1\}$: $i$ se recoge en el viaje $v$. Se escribe $y_i = \sum_v y_{iv}$.
- $u_v \in \{0,1\}$: se usa el viaje $v$.
- $t_i \ge 0$: hora de llegada a $i$; $S_v \ge 0$: hora de salida del viaje $v$ (minutos desde las 08:00).

## Función objetivo

$$
\min \; c^{km}\sum_{v}\sum_{i \ne j} d_{ij}\,x_{ijv} \;+\; c^{v}\sum_v u_v \;+\; c^{s}\sum_{i} y_i
\;+\; c^{d}\sum_{i} P_i\,(1-y_i)
$$

Los tres primeros términos son el coste de la ruta; el último, el coste esperado de los desbordes
que no se evitan. $P_i$ descuenta el desborde que ya ha ocurrido ($P_i^{ya}$), que no se deshace
recogiendo, y el que ocurrirá aunque se recoja ($P_i^{si}$: antes de que llegue el camión o al volver
a llenarse).

## Restricciones

| | |
|---|---|
| Una visita como mucho | $\sum_v y_{iv} \le 1$ |
| Cada viaje es un ciclo desde la base | $\sum_j x_{ijv} = \sum_j x_{jiv} = y_{iv}$, $\;\sum_j x_{0jv} = u_v$, sin subciclos |
| Viajes usados en orden | $u_{v} \le u_{v-1}$ |
| Carga | $\sum_i q_i\,y_{iv} \le Q$ |
| Jornada | $\sum_v D_v < 420$, con $D_v = \tau\sum_{ij} d_{ij}x_{ijv} + s\sum_i y_{iv} + \delta u_v$ |
| Horas | $S_{v} \ge S_{v-1} + D_{v-1}$; si $x_{0jv}=1$, $t_j \ge S_v + \tau d_{0j}$; si $x_{ijv}=1$, $t_j \ge t_i + s + \tau d_{ij}$ |
| Ventana del Centro | $t_i + s \le 180$ para $i \in R$ (vaciado terminado a las 11:00) |
| Nivel de servicio | $y_i = 1$ si $P_i^{no} > \rho$ (incluye los ya desbordados) |

Si los obligatorios no caben en la jornada (regla 5), se reserva sitio del más al menos urgente:
se recorre la lista por orden de urgencia y cada uno se mantiene obligatorio si cabe junto con los
anteriores. Los demás pasan a ser opcionales y, si no entran, figuran como **aplazados**.
Un obligatorio solo se aplaza si está demostrado que no cabe: si el solver no responde a tiempo,
sigue siendo obligatorio y la solución indica que la prioridad no está certificada.

## Tres propiedades que reducen el problema

**1. Filtro de coste.** La matriz cumple la desigualdad triangular (hay una prueba que lo comprueba),
así que quitar una parada nunca alarga la ruta y visitar $i$ cuesta al menos $c^s$. Si
$c^d P_i \le c^s$ y no es obligatorio ($P_i^{no} \le \rho$), existe un óptimo que no lo visita. El umbral es
$2{,}10/30 = 7\,\%$ en textil y $1{,}40/20 = 7\,\%$ en aceite.

**2. Tope de viajes.** Si dos viajes consecutivos caben juntos en el vehículo, unirlos ahorra km y una
descarga y adelanta todo lo posterior. Por tanto, en un óptimo dos viajes consecutivos suman más de
$Q$, y con $K$ viajes se cumple $\lfloor K/2 \rfloor Q < \sum_i q_i$.

**3. Relajación de la ventana.** Sin la ventana del Centro, el orden y el sentido de los viajes no
cambian el coste, lo que permite eliminar soluciones equivalentes. Se resuelve primero así; si algún
orden y sentido cumple la ventana, la solución es óptima también para el problema completo. Si no, se
resuelve el modelo con horas.

## Métodos

| | Exacto | Heurística |
|---|---|---|
| Código | [cpsat.py](../src/madre_coraje/rutas/cpsat.py) | [heuristica.py](../src/madre_coraje/rutas/heuristica.py) |
| Técnica | OR-Tools CP-SAT con restricción de circuito | Inserción más barata, búsqueda local (2-opt, mover, intercambiar, quitar, añadir) y destrucción-reparación |
| Uso | Ruta del 23 de noviembre | Simulación de un año |
| Garantía | Óptimo demostrado, o cota de lo que falta | Solución válida, sin garantía de óptimo |

Hay óptimo demostrado en todas las instancias evaluadas (hasta 15 candidatos, en segundos). Con
más de 20 candidatos puede no demostrarse en un tiempo razonable; entonces se da la mejor solución
válida encontrada y su cota. Si CP-SAT no encuentra ninguna a tiempo, se devuelve la de la
heurística con un aviso y sin certificado de óptimo. Nunca se devuelve una ruta que incumpla
alguna restricción. Una red mucho mayor se resolvería con la heurística.

La comparación se regenera con `python run.py` en
[heuristica_vs_exacto.csv](../results/motor/heuristica_vs_exacto.csv): 40 problemas aleatorios sobre
la red real, de 6 a 15 contenedores.

## Cómo se ha comprobado

- El modelo exacto coincide con la **fuerza bruta** (todos los órdenes y cortes en viajes) en 36
  problemas pequeños, la mayoría con una ventana o una jornada recortadas hasta que limitan.
- Coincide con la **programación dinámica** sobre todos los subconjuntos en 12 problemas de 9
  contenedores, sin aplicar el filtro ni el tope de viajes.
- Toda solución pasa por un **validador independiente** que recalcula carga, horas y ventana.

## Limitación

El modelo mira hasta la siguiente ruta. No valora adelantar hoy una recogida que de todos modos
haría falta en la próxima; ese efecto se mide en la simulación anual.
