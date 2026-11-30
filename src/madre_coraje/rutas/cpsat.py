"""Modelo exacto de rutas con OR-Tools CP-SAT (formulación en docs/modelo_rutas.md).

Todas las magnitudes se pasan a enteros sin perder precisión: las distancias están en
metros, los tiempos en milisegundos (a 25 km/h, 1 m son 144 ms) y el dinero en
millonésimas de euro.
"""

from __future__ import annotations

from math import ceil

from ortools.sat.python import cp_model

from ..datos import BASE
from .heuristica import resolver_heuristica
from .problema import Problema, Solucion, cerrar_solucion, max_viajes

EURO = 1_000_000
MINUTO = 60_000
WORKERS = 8


def _resolver_modelo(p: Problema, ids: list[str], obligados: set[str], k_max: int,
                     limite_s: float, pista: list[list[str]] | None = None,
                     con_ventana: bool = True, solo_factible: bool = False):
    """Devuelve (viajes, cota en euros sin contar los no candidatos); viajes es None si no hay."""
    por_id = p.por_id
    r, j = p.residuo, p.jornada
    n = len(ids)
    nodos = [BASE, *ids]
    metros = [[round(float(p.dist.at[a, b]) * 1000) for b in nodos] for a in nodos]
    ms_metro = 3600.0 / j.velocidad_kmh
    viaje_ms = [[round(m * ms_metro) for m in fila] for fila in metros]
    vaciado = round(r.min_vaciado * MINUTO)
    descarga = round(r.min_descarga * MINUTO)
    jornada = (j.fin - j.inicio) * MINUTO
    eur_metro = p.eur_km * EURO / 1000.0

    m = cp_model.CpModel()
    x: dict[tuple[int, int, int], cp_model.IntVar] = {}  # viaje v, de a a b
    va: dict[tuple[int, int], cp_model.IntVar] = {}      # i se visita en el viaje v
    usado, duracion = [], []
    coste = []
    for v in range(k_max):
        u = m.NewBoolVar(f"u{v}")
        usado.append(u)
        arcos = [(0, 0, u.Not())]
        for i in range(1, n + 1):
            va[v, i] = m.NewBoolVar(f"y{v}_{i}")
            arcos.append((i, i, va[v, i].Not()))
            m.AddImplication(va[v, i], u)
        tiempo = [descarga * u] + [vaciado * va[v, i] for i in range(1, n + 1)]
        for a in range(n + 1):
            for b in range(n + 1):
                if a != b:
                    lit = m.NewBoolVar(f"x{v}_{a}_{b}")
                    x[v, a, b] = lit
                    arcos.append((a, b, lit))
                    coste.append(round(metros[a][b] * eur_metro) * lit)
                    tiempo.append(viaje_ms[a][b] * lit)
        m.AddCircuit(arcos)
        m.Add(sum(ceil(por_id[ids[i - 1]].kg * 1000 - 1e-6) * va[v, i] for i in range(1, n + 1))
              <= round(r.carga_util_kg * 1000))
        coste.append(round(p.eur_viaje * EURO) * u)
        duracion.append(sum(tiempo))
        if v:
            m.AddImplication(u, usado[v - 1])

    for i in range(1, n + 1):
        c = por_id[ids[i - 1]]
        visitas = sum(va[v, i] for v in range(k_max))
        m.Add(visitas == 1 if c.id in obligados else visitas <= 1)
        riesgo = round(c.prob * r.coste_desborde_eur * EURO)
        coste.append(riesgo + (round(p.eur_visita * EURO) - riesgo) * visitas)

    m.Add(sum(duracion) <= jornada - 1)  # de vuelta ANTES del fin de la jornada

    centro = [i for i in range(1, n + 1) if por_id[ids[i - 1]].restringido]
    if centro and con_ventana:
        # Horas de llegada, necesarias solo para la ventana del Centro.
        limite = (j.centro_fin - j.inicio) * MINUTO
        llegada = [m.NewIntVar(0, jornada, f"t{i}") for i in range(n + 1)]
        salida = [m.NewIntVar(0, jornada, f"s{v}") for v in range(k_max)]
        m.Add(salida[0] == 0)
        for v in range(1, k_max):
            m.Add(salida[v] >= salida[v - 1] + duracion[v - 1])
        for (v, a, b), lit in x.items():
            if b == 0:
                continue
            origen = salida[v] if a == 0 else llegada[a] + vaciado
            m.Add(llegada[b] >= origen + viaje_ms[a][b]).OnlyEnforceIf(lit)
        for i in centro:
            m.Add(llegada[i] + vaciado <= limite)
    else:
        # Sin ventana da igual el orden de los viajes (se numeran por su contenedor de menor
        # índice) y el sentido de cada uno (el primero no tiene mayor índice que el último).
        for v in range(1, k_max):
            for i in range(1, n + 1):
                m.Add(va[v, i] <= sum(va[v - 1, h] for h in range(1, i)))
        for v in range(k_max):
            m.Add(sum(i * x[v, 0, i] for i in range(1, n + 1))
                  <= sum(i * x[v, i, 0] for i in range(1, n + 1)))

    if not solo_factible:
        m.Minimize(sum(coste))

    if pista:
        indice = {c: k for k, c in enumerate(nodos)}
        viajes = [[indice[c] for c in viaje] for viaje in pista]
        if not (centro and con_ventana):
            viajes = sorted((w if w[0] <= w[-1] else w[::-1] for w in viajes), key=min)
        for v in range(min(k_max, len(viajes))):
            puntos = [0, *viajes[v], 0]
            arcos_pista = set(zip(puntos, puntos[1:]))
            for a in range(n + 1):
                for b in range(n + 1):
                    if a != b:
                        m.AddHint(x[v, a, b], (a, b) in arcos_pista)

    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = limite_s
    s.parameters.num_workers = WORKERS
    s.parameters.random_seed = 1
    estado = s.Solve(m)
    if estado not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, None
    viajes = []
    for v in range(k_max):
        if not s.Value(usado[v]):
            continue
        viaje, pos = [], 0
        while True:
            pos = next(b for b in range(n + 1) if b != pos and s.Value(x[v, pos, b]))
            if pos == 0:
                break
            viaje.append(ids[pos - 1])
        viajes.append(viaje)
    return viajes, (float("-inf") if solo_factible else s.BestObjectiveBound() / EURO)


def _cabe(p: Problema, ids: list[str], limite_s: float) -> bool:
    """¿Se pueden visitar hoy todos los `ids`?"""
    por_id = p.por_id
    kg = sum(por_id[i].kg for i in ids)
    viajes = max(1, ceil(kg / p.residuo.carga_util_kg - 1e-9))
    cerca = min(float(p.dist.at[BASE, i]) for i in ids)
    minimo = (len(ids) * p.residuo.min_vaciado
              + viajes * (p.residuo.min_descarga + p.jornada.minutos(2 * cerca)))
    if minimo >= p.jornada.fin - p.jornada.inicio:
        return False  # ni siquiera contando por lo bajo
    sub = Problema(p.residuo, p.jornada, tuple(por_id[i] for i in ids), p.dist, riesgo_max=-1.0)
    if not resolver_heuristica(sub, iteraciones=10).aplazados:
        return True
    encontrados, _ = _resolver_modelo(
        sub, ids, set(ids), max_viajes(sub, ids), limite_s, solo_factible=True
    )
    return encontrados is not None


def elegir_obligados(p: Problema, limite_s: float = 10.0) -> list[str]:
    """Regla 5: obligatorios que caben, reservando sitio del más al menos urgente."""
    ids = [c.id for c in p.obligatorios]
    if not ids or _cabe(p, ids, limite_s):
        return ids
    caben: list[str] = []
    for i in ids:
        if _cabe(p, caben + [i], limite_s):
            caben.append(i)
    return caben


def resolver_exacto(p: Problema, limite_s: float = 120.0) -> Solucion:
    """Solución óptima (o la mejor encontrada en `limite_s`, con su cota)."""
    ids = [c.id for c in p.candidatos]
    if not ids:
        return cerrar_solucion(p, "exacto", [], cota=p.riesgo_eur([]))
    obligados = set(elegir_obligados(p))
    inicial = resolver_heuristica(p, iteraciones=200)
    pista = inicial.viajes if obligados <= set(inicial.visitados) else None
    k_max = max_viajes(p, ids)
    # El modelo no incluye el riesgo de los contenedores descartados: es una constante.
    fuera = p.riesgo_eur(ids)

    # La ventana del Centro casi nunca obliga. Se resuelve primero sin ella: si el resultado
    # la cumple, es también el óptimo del problema completo.
    viajes, cota = _resolver_modelo(p, ids, obligados, k_max, limite_s, pista, con_ventana=False)
    if viajes is not None:
        solucion = cerrar_solucion(p, "exacto", viajes, cota + fuera)
        if not solucion.fallos:
            return solucion
    viajes, cota = _resolver_modelo(p, ids, obligados, k_max, limite_s, pista)
    if viajes is None:
        raise RuntimeError("CP-SAT no ha encontrado ninguna solución en el tiempo dado")
    return cerrar_solucion(p, "exacto", viajes, cota + fuera)
