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
| $\mu_i$, $\sigma_i$ | Media y desviación típica de los kg de $i$ al llegar el camión | | |
| $\alpha$ | Riesgo máximo de que un viaje no quepa en el vehículo | 5 % | 5 % |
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
| Carga | $P\big(\sum_i K_i\,y_{iv} > Q\big) \le \alpha$; en el modelo, $\sum_i w_i\,y_{iv} \le Q - z_\alpha c/2$ (ver abajo) |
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
la carga útil, y con $K$ viajes se cumple $\lfloor K/2 \rfloor (Q - z_\alpha c/2) < \sum_i w_i$.

**3. Relajación de la ventana.** Sin la ventana del Centro, el orden y el sentido de los viajes no
cambian el coste, lo que permite eliminar soluciones equivalentes. Se resuelve primero así; si algún
orden y sentido cumple la ventana, la solución es óptima también para el problema completo. Si no, se
resuelve el modelo con horas.

## Carga con kg inciertos

Los kg $K_i$ de cada contenedor no se conocen hasta que se vacía; solo su distribución. El enunciado
pide que ningún viaje supere la carga útil. Garantizarlo siempre obligaría a contar cada contenedor como
lleno (220 o 130 kg), así que se exige con una probabilidad: $P(\sum_{i \in v} K_i > Q) \le \alpha$.

**Independencia.** La suma se calcula con los contenedores independientes. Se ha comprobado con los
datos: la correlación entre contenedores del mismo día es −0,03 y −0,05 en los residuos de las
recogidas del histórico (textil y aceite) y 0,007 y 0,024 en las subidas diarias de los sensores.
Que la correlación medida sea ≈ 0 no demuestra independencia (podría haber un factor común en los
extremos). En la sensibilidad (paso 6) se prueba una correlación de 0,1 y 0,2 con trayectorias
conjuntas: los planes del 23/11 siguen cumpliendo el 5 % (como mucho, 3,5 %).

**Restricción lineal.** Con la aproximación normal de la suma, un viaje cabe si
$\sum \mu_i + z_\alpha\sqrt{\sum \sigma_i^2} \le Q$, con $z_{5\%} = 1{,}645$. La raíz no es lineal,
pero queda por debajo de su tangente: $\sqrt{S} \le (S + c^2)/(2c)$ para cualquier $c > 0$. Por tanto
basta con

$$
\sum_{i \in v} w_i \le Q - z_\alpha\,\frac{c}{2}, \qquad w_i = \mu_i + z_\alpha\,\frac{\sigma_i^2}{2c}.
$$

Es una condición suficiente, y casi exacta si $c$ es la desviación típica de un viaje lleno (se toma la
de los contenedores más cargados hasta llenar uno). El motor recibe $w_i$ como kg y
$Q - z_\alpha c/2$ como carga útil, sin más cambios.

**Comprobación.** Con la ruta hecha, se calcula la distribución de la carga de cada viaje
(convolución de las de cada contenedor) **a la hora real a la que llega el camión** a cada uno. La
convolución es exacta para las distribuciones discretizadas (niveles de 1 punto) y suponiendo
independencia; no es la distribución real. Si algún viaje pasa de $\alpha$, se reduce la carga útil
equivalente y se resuelve otra vez. La hoja de ruta da al conductor la carga acumulada, el percentil 95
de cada viaje y el margen que queda.

**Si no se consigue: respaldo físico.** Tras 6 intentos (o si la carga útil equivalente llegara a
cero) se planifica con cada contenedor lleno y la carga útil real: 6 contenedores de textil
(6 × 220 = 1.320 kg) o 4 de aceite (4 × 130 = 520 kg) por viaje como mucho. Así ningún viaje puede
pasarse. Si los obligatorios no caben en la jornada, se aplazan los menos urgentes y se avisa. Si ni
eso cumple los horarios, el programa se para con un error explícito. Nunca se publica una ruta que
incumpla el riesgo de carga. Los avisos salen en los indicadores, el JSON y el informe. El 23/11 no
hace falta: los dos escenarios cumplen el 5 % al primer intento.

**Qué garantiza cada cosa.** El solver demuestra el óptimo **del problema linealizado** (con los
pesos $w_i$), no del problema original con restricciones probabilísticas. En el original, la carga
depende del orden de las visitas, y la linealización puede descartar rutas que sí cumplirían. Por
eso los informes separan cuatro cosas: el estado del solver («óptimo del modelo linealizado»), el gap
de esa formulación, si los horarios son válidos y si el riesgo de carga se ha verificado con la
convolución.

**Riesgo por viaje y riesgo del día.** $\alpha$ es por viaje. Con dos viajes, la probabilidad de que
alguno no quepa es como mucho $2\alpha$ = 10 %, o $1-(1-\alpha)^2$ = 9,75 % si son independientes y
los dos están justo en el 5 %. El 23/11 los viajes quedan muy por debajo (1,2 % y 0,4 %).

**Nunca se circula con sobrecarga.** El 5 % es el riesgo de tener que hacer una descarga más, no de
ir sobrecargado. Si al llegar a un contenedor el conductor ve que no cabe en lo que le queda (el nivel
se ve al abrirlo, también en aceite), va a la base, descarga y vuelve a por él. El desvío retrasa el
resto del día; una parada que ya no llega a tiempo a la jornada o a la ventana del Centro se pierde,
y el contenedor sigue llenándose. Así se simula en el paso 5, donde se cobran los km, el tiempo del
conductor y la descarga, y cuentan los desbordes que causa el retraso.

### Por qué un 5 %

Si un viaje no cabe, el conductor vuelve a la base a descargar y sigue. De media cuesta **23,61 €**
en textil (como mucho 32,33 €) y 52 minutos; en aceite, 19,70 € y 47 minutos. No es un desborde en la
calle, pero el retraso puede hacer que se pase la ventana del Centro o el final de la jornada.

| Ruta de textil del 23/11 | Con sensores | Sin sensores |
|---|---:|---:|
| Cada contenedor lleno (garantía total) | 87,15 €, 2 viajes | 101,30 €, 3 viajes |
| Suma de percentiles 90 (lo que se hacía antes) | 87,15 €, 2 viajes | 100,93 €, 3 viajes |
| $\alpha$ = 1 % | 87,15 € | 92,97 € |
| **$\alpha$ = 5 %** | **81,29 €** (riesgo real 1,2 %) | **92,97 €** (0,4 %) |
| $\alpha$ = 10 % | 81,29 € | 88,33 € (8 %) |

En aceite, contar los contenedores llenos obligaría a dos viajes sin sensores: 51,49 € frente a 35,76 €.

- **Bajar al 1 %** cuesta 5,86 € más con sensores para quitar un riesgo del 1,2 %, que como mucho
  ahorra 0,39 € de descarga extra (1,2 % de 32,33 €). No compensa.
- **Subir al 10 %** ahorra 4,64 € sin sensores, pero con un 8 % de probabilidad de una descarga extra
  y casi una hora de retraso. La ganancia esperada es de unos 2 €, y la carga deja de ser una
  restricción que se cumple casi siempre.
- **Con el 5 %**, el coste esperado de una descarga extra es como mucho 1,62 € por viaje (5 % de
  32,33 €), y en la práctica mucho menos: los viajes del 23/11 quedan en el 1,2 % y el 0,4 %. Es además
  un nivel habitual en los problemas de rutas con demanda incierta.

## Métodos

| | Exacto | Heurística |
|---|---|---|
| Código | [cpsat.py](../src/madre_coraje/rutas/cpsat.py) | [heuristica.py](../src/madre_coraje/rutas/heuristica.py) |
| Técnica | OR-Tools CP-SAT con restricción de circuito | Inserción más barata, búsqueda local (2-opt, mover, intercambiar, quitar, añadir) y destrucción-reparación |
| Uso | Ruta del 23 de noviembre | Simulación de un año |
| Garantía | Óptimo demostrado del problema que recibe (en los escenarios, el linealizado), o cota de lo que falta | Solución válida, sin garantía de óptimo |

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
