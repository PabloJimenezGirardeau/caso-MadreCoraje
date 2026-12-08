/* Pestaña «Preguntas»: respuestas, tablas, fórmulas y gráficos de las seis preguntas del enunciado.
   Todo sale de results/ (window.DATOS); aquí no se calcula ningún resultado nuevo, solo se presenta. */
(function () {
  "use strict";
  const { D, fmt } = MC;
  const P = D.parametros;
  const TIPOS = ["TEX", "ACE"];
  const lista = (xs) => (xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} y ${xs[xs.length - 1]}`);
  const kg = (x) => `${fmt.n(x)} kg`;
  const cent = (x) => `${fmt.n(100 * x, 2)} cént./kg`;
  const dias = (x) => `${fmt.n(x)} días`;
  const plural = (n, uno, varios) => `${fmt.n(n)} ${n === 1 ? uno : varios}`;

  const diag = (t) => D.diagnostico.resumen.indicadores[t];
  const deseq = (t) => D.diagnostico.resumen.desequilibrio[t];
  const ind1 = (t) => D.escenario1.resumen.indicadores[t];
  const ind2 = (t) => D.escenario2.resumen.indicadores[t];
  const ind2s = (t) => D.escenario2.resumen.indicadores_segun_sensores[t];
  const comp = (t) => D.escenario2.resumen.comparacion_escenario1[t];
  const val = (t) => D.escenario2.resumen.validacion[t];
  const modelo = (t) => D.escenario2.resumen.modelo[t];
  const pol = (t, nombre) => MC.politica(t, nombre);

  // tabla con una columna por residuo
  function tablaResiduos(filas) {
    return `<table class="tabla tabla-residuos"><thead><tr><th></th><th class="n">Textil</th><th class="n">Aceite</th></tr></thead><tbody>${
      filas.map(([nombre, f, clase = ""]) => `<tr class="${clase}"><td>${nombre}</td>${TIPOS.map((t) => `<td class="n">${f(t)}</td>`).join("")}</tr>`).join("")
    }</tbody></table>`;
  }

  // tramos de precio del sensor (textil), de más caro a más barato
  function tramos() {
    return D.sensibilidad.precio_mejor_opcion.filter((d) => d.tipo === "TEX").sort((a, b) => b.desde_eur - a.desde_eur);
  }

  // ---------------------------------------------------------------- textos fijos (los dos residuos)
  function valoresFijos() {
    const dT = diag("TEX"), dA = diag("ACE"), qT = deseq("TEX");
    const i1T = ind1("TEX"), i1A = ind1("ACE"), i2T = ind2("TEX"), i2A = ind2("ACE");
    const vT = val("TEX"), vA = val("ACE");
    const motor = D.motor.heuristica_vs_exacto;
    const iguales = motor.filter((d) => d.comparable_30 && Math.abs(d.exceso_pct_30) < 0.001).length;
    const fT = pol("TEX", "rutas fijas"), fA = pol("ACE", "rutas fijas");
    const conT = pol("TEX", "con sensores"), conA = pol("ACE", "con sensores");
    const dec = D.simulacion.decision.TEX;
    const tr = tramos();
    const hoy = tr.find((d) => d.incluye_precio_actual);
    const ninguno = tr.find((d) => d.sensores === 0);
    const masBarato = tr.filter((d) => d.desde_eur < hoy.desde_eur);
    const umbral = D.sensibilidad.umbral_desborde.TEX;

    // la regla del 7 % frente a minimizar solo el coste
    const soloCoste = D.escenario1.resumen.indicadores_solo_coste.TEX;
    const visitaSolo = new Set([...soloCoste.obligatorios, ...soloCoste.opcionales]);
    const dejados = D.escenario1.contenedores.filter((d) => d.tipo === "TEX" && d.decision !== "no se recoge" && !visitaSolo.has(d.id))
      .sort((a, b) => b.p_no - a.p_no);
    const notaRegla = `En aceite sale lo mismo: ${fmt.eur(P.residuos.ACE.min_vaciado / 60 * P.jornada.conductor_eur_h, 2)} / ${fmt.eur(P.residuos.ACE.coste_desborde_eur)} = 7 %. Además cumple la regla 4 del enunciado (nivel de servicio)` +
      (dejados.length
        ? `: minimizando solo el coste, el 23/11 se quedaría fuera ${dejados[0].id}, con un ${fmt.p(dejados[0].p_no)} de riesgo, para ahorrar ${fmt.eur(ind1("TEX").coste_total_esperado - soloCoste.coste_total_esperado, 2)}.`
        : ".");

    const errorTex = comp("TEX"), errorAce = comp("ACE");
    const nivelSensor = (id) => fmt.n(D.escenario1.contenedores.find((d) => d.id === id).nivel);
    const deja = errorTex.solo_con_sensores;
    const textoError = `<strong>Cuánto se equivocó el algoritmo el 23/11.</strong> Su nivel estimado se aleja del que daban los sensores ${fmt.n(errorTex.error_medio_nivel_vs_sensores, 1)} puntos de media en textil y ${fmt.n(errorAce.error_medio_nivel_vs_sensores, 1)} en aceite. ` +
      (deja.length
        ? `En textil se deja ${lista(deja.map((id) => `<strong>${id}</strong>`))}: el histórico ${deja.length === 1 ? "lo veía" : "los veía"} por debajo del 7 % de riesgo, pero los sensores ${deja.length === 1 ? "lo marcaban" : "los marcaban"} al ${lista(deja.map(nivelSensor))} %. Por eso sus desbordes esperados pasan de ${fmt.n(i2T.desbordes_nuevos_esperados, 2)} a <strong>${fmt.n(ind2s("TEX").desbordes_nuevos_esperados, 2)}</strong>. No falló su regla: le faltaba información, que es justo lo que aporta un sensor.`
        : "En textil no se deja ninguno que el sensor viera en riesgo.") +
      (errorAce.solo_con_sensores.length ? ` En aceite se deja ${lista(errorAce.solo_con_sensores)}.` : " En aceite no se deja ninguno.");

    const ahorroFijas = Math.round((fT.dif_vs_sin + fA.dif_vs_sin) / 100) * 100;
    const ahorroSens = conT.coste_sensores - conT.dif_vs_sin;

    return {
      resp_p1: `En 2025, el <strong>${fmt.pct(dT.pct_desbordes)}</strong> de las visitas de textil y el ${fmt.pct(dA.pct_desbordes)} de las de aceite encontraron el contenedor desbordado, y en textil los desbordes costaron lo mismo que las rutas (${fmt.eur(dT.coste_desbordes)} frente a ${fmt.eur(dT.coste_rutas)}). La causa es tratar igual a contenedores que tardan entre ${fmt.n(qT.dias_hasta_llenarse_min)} y ${fmt.n(qT.dias_hasta_llenarse_max)} días en llenarse.`,
      nota_diagnostico: `Los km no se registraban: se reconstruye cada día recorriendo el sector en su orden fijo y volviendo a descargar cuando no cabe el siguiente contenedor (la ruta mínima posible daría ${fmt.n(dT.km_min)} y ${fmt.n(dA.km_min)} km, casi lo mismo). Las ${fmt.n(dT.visitas_sin_peso + dA.visitas_sin_peso)} visitas sin peso se completan con la media de ese contenedor en el mismo estado. En los desbordados se pesa lo que cabe: el material perdido no se conoce, así que el coste real de los desbordes es mayor.`,

      resp_p2: `Se recoge todo contenedor con más de un <strong>7 %</strong> de riesgo de desbordar antes de la siguiente ruta, y la ruta se resuelve de forma <strong>exacta con CP-SAT</strong>. Textil: ${i1T.contenedores} contenedores en ${plural(i1T.viajes, "viaje", "viajes")}, ${fmt.km(i1T.km)}, vuelta a las ${i1T.hora_fin}, ${kg(i1T.kg_esperados)} y ${fmt.eur(i1T.coste_ruta, 2)}. Aceite: ${i1A.contenedores} contenedores, ${fmt.km(i1A.km)} y ${fmt.eur(i1A.coste_ruta, 2)}.`,
      nota_regla: notaRegla,
      texto_metodo_rutas: `El lunes 23 se resuelve con <strong>CP-SAT</strong> (OR-Tools), un solver exacto que encuentra la mejor ruta y lo demuestra; con hasta unos 15 candidatos tarda segundos. Para simular un año hacen falta miles de rutas, así que ahí usamos una <strong>heurística</strong> (inserción más barata y búsqueda local), comprobada contra CP-SAT: iguala el óptimo en <strong>${iguales} de ${motor.length}</strong> problemas de prueba. CP-SAT se comprobó a su vez contra fuerza bruta y programación dinámica, y toda ruta pasa por un validador independiente de carga, horas y ventana del Centro.`,

      resp_p3: `Un modelo bayesiano: lo depositado es una <strong>gamma</strong> con el ritmo de cada contenedor, un factor por mes y tendencia; los desbordes entran como datos censurados y los contenedores se agrupan por tipo de ubicación. Validado con lo posterior al 31/08: <strong>${fmt.n(vT.error_medio_kg, 1)} kg</strong> de error medio en textil (${fmt.n(vT.error_medio_kg_ingenuo, 1)} la regla ingenua) y <strong>${vT.anticipados} de ${vT.desbordes_observados}</strong> desbordes anticipados con ${vT.falsas_alarmas} falsas alarmas de ${vT.sin_desborde}. El 23/11, en textil, ${i2T.contenedores} contenedores, ${fmt.km(i2T.km)} y ${fmt.eur(i2T.coste_ruta, 2)}.`,
      texto_tendencia: `El volumen crece año a año: un factor <span data-tex="e^{\\beta t}"></span> sobre el del mes. Sale un <strong>${fmt.pct(100 * modelo("TEX").tendencia_anual, 1)} al año</strong> en textil y un ${fmt.pct(100 * modelo("ACE").tendencia_anual, 1)} en aceite. Mes + tendencia ganó en verosimilitud predictiva (mayo–agosto) a las demás opciones.`,
      texto_poca_historia: `Los ritmos siguen una lognormal por tipo de ubicación (${lista(modelo("TEX").grupos)}). Un contenedor con pocas recogidas se parece a los de su grupo hasta que acumula datos: TEX-060, instalado en 2026 con 3 recogidas, queda cerca de la media de las parroquias y con más incertidumbre.`,
      texto_incertidumbre: `Cada contenedor tiene una distribución, no un número: de ella salen la probabilidad de desborde y los kg con su p95. En la validación, el intervalo del 80 % contiene el ${fmt.pct(100 * vT.cobertura_80_resto, 0)} de las recogidas (sin contar las desbordadas), y se esperaban ${fmt.n(vT.desbordes_previstos)} desbordes donde hubo ${vT.desbordes_observados}.`,

      resp_p4: `<strong>No compensa sensorizar los 90.</strong> En textil, los ${conT.sensores} sensores ahorran ${fmt.eur(ahorroSens)} al año en ruta y desbordes, pero cuestan ${fmt.eur(conT.coste_sensores)}; en aceite el sensor no aporta (${fmt.eurSigno(conA.dif_vs_sin)} al año). Lo que ahorra es <strong>abandonar las rutas fijas</strong>: unos ${fmt.eur(ahorroFijas)} al año, sin sensores. Si se pone alguno, ${dec.sensores} en los contenedores de textil de más valor (${fmt.eur(dec.ahorro_frente_a_sin_sensores)} al año, un empate).`,
      texto_error_23: textoError,

      resp_p6: `<strong>El precio de instalación del sensor.</strong> En textil, por encima de ${fmt.eur(ninguno.desde_eur)} no conviene ninguno; entre ${fmt.eur(hoy.desde_eur)} y ${fmt.eur(hoy.hasta_eur)} (hoy, ${fmt.eur(P.sensor.instalacion_eur)}) lo más barato son ${hoy.sensores}` +
        (masBarato.length ? `, y por debajo de ${fmt.eur(hoy.desde_eur)}, ${masBarato[0].sensores} o más` : "") +
        `. Ningún parámetro simulado da la vuelta a la decisión, ni un desborde a ${fmt.eur(umbral.probado_hasta)} (hoy ${fmt.eur(P.residuos.TEX.coste_desborde_eur)}).`,

      _tarjetas: [
        { n: 1, tema: "Diagnóstico", texto: `${fmt.pct(dT.pct_desbordes)} de visitas de textil desbordadas: el calendario trata igual contenedores que se llenan en ${fmt.n(qT.dias_hasta_llenarse_min)} o en ${fmt.n(qT.dias_hasta_llenarse_max)} días.` },
        { n: 2, tema: "Escenario 1 · con sensores", texto: `Regla del 7 % y CP-SAT exacto: ${i1T.contenedores} contenedores, ${i1T.viajes} viajes, ${fmt.km(i1T.km)} y ${fmt.eur(i1T.coste_ruta, 2)}.` },
        { n: 3, tema: "Escenario 2 · sin sensores", texto: `Gamma bayesiana con datos censurados: ${fmt.n(vT.error_medio_kg)} kg de error y ${vT.anticipados} de ${vT.desbordes_observados} desbordes anticipados.` },
        { n: 4, tema: "Sensores sí o no", texto: `No a los 90. Lo que ahorra es abandonar el calendario (unos ${fmt.eur(ahorroFijas)} al año); como mucho, un piloto de ${dec.sensores}.` },
        { n: 5, tema: "Producto", texto: "Hoja de ruta para el conductor; plan, riesgo y costes para la delegada." },
        { n: 6, tema: "Sensibilidad", texto: `Solo el precio del sensor cambia la decisión: ${fmt.eur(hoy.desde_eur)} y ${fmt.eur(ninguno.desde_eur)} son las fronteras.` },
      ],
    };
  }

  // ---------------------------------------------------------------- textos que dependen del residuo elegido
  function valoresTipo(t) {
    const q = deseq(t);
    const c25 = D.simulacion.comprobacion_2025.find((d) => d.tipo === t && d.indicador === "pct_desbordes");
    const con = pol(t, "con sensores");
    const ahorro = con.coste_sensores - con.dif_vs_sin;
    return {
      dias_min: dias(q.dias_hasta_llenarse_min), dias_max: dias(q.dias_hasta_llenarse_max),
      pct_verano: fmt.pct(q.pct_casi_vacios_jul_sep, 0),
      pct_largas: fmt.pct(q.pct_visitas_intervalo_largo), pct_desb_largas: fmt.pct(q.pct_desbordes_intervalo_largo, 0),
      c25_sim: fmt.pct(c25.simulado_media), c25_real: fmt.pct(c25.real_2025),
      texto_balance_sensores: ahorro > 0
        ? `sus ${con.sensores} sensores cuestan ${fmt.eur(con.coste_sensores)} al año y solo ahorran ${fmt.eur(ahorro)} en ruta y desbordes: salen <strong>${fmt.eur(con.dif_vs_sin)} al año más caros</strong>.`
        : `sus ${con.sensores} sensores cuestan ${fmt.eur(con.coste_sensores)} al año y no ahorran nada: salen <strong>${fmt.eur(con.dif_vs_sin)} al año más caros</strong>.`,
    };
  }

  // ---------------------------------------------------------------- tablas
  function tablas() {
    document.getElementById("t-diagnostico").innerHTML = tablaResiduos([
      ["Visitas", (t) => fmt.n(diag(t).visitas)],
      ["Kg recogidos", (t) => kg(diag(t).kg)],
      ["Visitas a contenedores casi vacíos", (t) => fmt.pct(diag(t).pct_casi_vacios)],
      ["Visitas con el contenedor desbordado", (t) => fmt.pct(diag(t).pct_desbordes), "destacada"],
      ["Km aproximados de las rutas fijas", (t) => `${fmt.n(diag(t).km)} km`],
      ["Coste de las rutas", (t) => fmt.eur(diag(t).coste_rutas)],
      ["Coste de los desbordes", (t) => fmt.eur(diag(t).coste_desbordes)],
      ["Coste por kg, solo rutas", (t) => cent(diag(t).eur_kg)],
      ["Coste por kg, con desbordes", (t) => cent(diag(t).eur_kg_con_desbordes), "destacada"],
    ]);

    const ruta = (ind, extra = []) => tablaResiduos([
      ["Contenedores", (t) => fmt.n(ind(t).contenedores)],
      ["Viajes", (t) => fmt.n(ind(t).viajes)],
      ["Recorrido", (t) => fmt.km(ind(t).km)],
      ["Vuelta a la base", (t) => ind(t).hora_fin],
      ["Kg esperados", (t) => kg(ind(t).kg_esperados)],
      ["Coste de la ruta", (t) => fmt.eur(ind(t).coste_ruta, 2), "destacada"],
      ["Desbordes esperados", (t) => fmt.n(ind(t).desbordes_nuevos_esperados, 2)],
      ["Coste total esperado (ruta + desbordes)", (t) => fmt.eur(ind(t).coste_total_esperado, 2)],
      ["Aplazados", (t) => (ind(t).aplazados.length ? ind(t).aplazados.join(", ") : "ninguno")],
      ...extra,
    ]);
    document.getElementById("t-ruta-con").innerHTML = ruta(ind1);
    document.getElementById("t-ruta-sin").innerHTML = ruta(ind2, [
      ["Desbordes esperados según los sensores", (t) => fmt.n(ind2s(t).desbordes_nuevos_esperados, 2), "alerta-fila"],
      ["Coste total según los sensores", (t) => fmt.eur(ind2s(t).coste_total_esperado, 2), "alerta-fila"],
    ]);

    document.getElementById("t-validacion").innerHTML = tablaResiduos([
      ["Recogidas después del 31/08", (t) => fmt.n(val(t).recogidas)],
      ["Error medio de los kg", (t) => `<strong>${fmt.n(val(t).error_medio_kg, 1)} kg</strong>`, "destacada"],
      ["… con la regla ingenua", (t) => `${fmt.n(val(t).error_medio_kg_ingenuo, 1)} kg`],
      ["Desbordes observados / previstos", (t) => `${val(t).desbordes_observados} / ${fmt.n(val(t).desbordes_previstos, 1)}`],
      ["Desbordes anticipados con el 7 %", (t) => `<strong>${val(t).anticipados} de ${val(t).desbordes_observados}</strong>`, "destacada"],
      ["Falsas alarmas", (t) => `${val(t).falsas_alarmas} de ${val(t).sin_desborde}`],
      ["… con la regla ingenua (anticipados / falsas alarmas)", (t) => `${val(t).anticipados_ingenuo} / ${val(t).falsas_alarmas_ingenuo}`],
      ["Brier (regla ingenua)", (t) => `${fmt.n(val(t).brier, 3)} (${fmt.n(val(t).brier_ingenuo, 3)})`],
    ]);

    // el mismo día, juzgado con los sensores
    const filasDia = TIPOS.flatMap((t) => [
      { t, esc: "con", nombre: "con sensores", i: ind1(t) },
      { t, esc: "sin", nombre: "sin sensores", i: ind2s(t) },
    ]);
    document.getElementById("t-dia").innerHTML = `<table class="tabla"><thead><tr><th></th><th class="n">Contenedores</th><th class="n">Ruta</th><th class="n">Desbordes</th><th class="n">Total</th></tr></thead><tbody>${
      filasDia.map((f) => `<tr class="${f.esc === "con" ? "primera" : ""}"><td><i class="punto ${f.esc}"></i>${MC.nombre(f.t)[0].toUpperCase() + MC.nombre(f.t).slice(1)}, ${f.nombre}</td><td class="n">${f.i.contenedores}</td><td class="n">${fmt.eur(f.i.coste_ruta, 2)}</td><td class="n">${fmt.n(f.i.desbordes_nuevos_esperados, 2)}</td><td class="n"><strong>${fmt.eur(f.i.coste_total_esperado, 2)}</strong></td></tr>`).join("")
    }</tbody></table><p class="nota">Desbordes esperados hasta la siguiente ruta, calculados en las dos rutas con los niveles que marcaban los sensores.</p>`;

    // los contenedores de más valor para un piloto
    const n = D.simulacion.decision.TEX.sensores || 6;
    const mejores = D.simulacion.valor_sensor_por_contenedor.filter((d) => d.tipo === "TEX").sort((a, b) => b.valor_eur - a.valor_eur).slice(0, n);
    document.getElementById("t-piloto").innerHTML = `<table class="tabla"><thead><tr><th class="n">#</th><th>Contenedor</th><th class="n">Visitas ahorradas</th><th class="n">Desbordes evitados</th><th class="n">Valor</th></tr></thead><tbody>${
      mejores.map((d, i) => { const c = MC.contenedores.get(d.id); return `<tr><td class="n">${i + 1}</td><td><strong>${d.id}</strong><span class="sub">${c.barrio} · ${c.ubicacion}</span></td><td class="n">${fmt.n(d.visitas_ahorradas, 1)}</td><td class="n">${fmt.n(d.desbordes_evitados, 1)}</td><td class="n">${fmt.eur(d.valor_eur)}</td></tr>`; }).join("")
    }</tbody></table><p class="nota">Al año, de media en las réplicas piloto. Con sensor se visita menos: en alguno eso cuesta algún desborde más, pero ahorra muchas visitas.</p>`;
  }

  // ---------------------------------------------------------------- tarjetas del índice de preguntas
  function tarjetas(lista) {
    document.getElementById("tarjetas-preguntas").innerHTML = lista.map((c) =>
      `<li><a href="#p${c.n}"><span class="tarjeta-n">P${c.n}</span><span class="tarjeta-tema">${c.tema}</span><span class="tarjeta-texto">${c.texto}</span><span class="tarjeta-ir" aria-hidden="true">→</span></a></li>`).join("");
  }

  // ---------------------------------------------------------------- fórmulas (KaTeX; si no carga, el texto TeX)
  function formulas(raiz = document) {
    raiz.querySelectorAll("[data-tex]").forEach((el) => {
      if (el.dataset.hecha) return;
      el.dataset.hecha = "1";
      if (!window.katex) { el.textContent = el.dataset.tex; el.classList.add("tex-crudo"); return; }
      katex.render(el.dataset.tex, el, { displayMode: el.classList.contains("formula"), throwOnError: false, output: "html" });
    });
  }

  // ---------------------------------------------------------------- mini gráfico: factor de cada mes
  function factoresMes() {
    const caja = document.getElementById("g-meses-modelo");
    const t = MC.estado.tipo, f = modelo(t).factores_mensuales;
    const W = Math.max(160, caja.clientWidth || 200), H = 74, m = { t: 6, b: 16 };
    const x = d3.scaleBand().domain(d3.range(12)).range([0, W]).padding(0.22);
    const y = d3.scaleLinear().domain([0.5, d3.max(f) * 1.05]).range([H - m.b, m.t]);
    caja.innerHTML = "";
    const svg = d3.select(caja).append("svg").attr("viewBox", `0 0 ${W} ${H}`).attr("width", "100%").attr("role", "img")
      .attr("aria-label", `Factor de cada mes en ${MC.nombre(t)}`);
    const meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
    svg.selectAll("rect").data(f.map((v, i) => ({ v, i }))).join("rect").attr("x", (d) => x(d.i)).attr("width", x.bandwidth())
      .attr("y", (d) => Math.min(y(d.v), y(1))).attr("height", (d) => Math.abs(y(d.v) - y(1))).attr("rx", 1.5)
      .attr("class", (d) => (d.v >= 1 ? "barra-mes alto" : "barra-mes bajo"))
      .on("mousemove", (ev, d) => MC.tip.mostrar(MC.filasTip(meses[d.i], [["Factor", fmt.n(d.v, 2)]]), ev))
      .on("mouseleave", () => MC.tip.ocultar());
    svg.append("line").attr("class", "cero").attr("x1", 0).attr("x2", W).attr("y1", y(1)).attr("y2", y(1));
    svg.selectAll("text").data("EFMAMJJASOND".split("")).join("text").attr("class", "eje").attr("x", (d, i) => x(i) + x.bandwidth() / 2)
      .attr("y", H - 3).attr("text-anchor", "middle").text((d) => d);
    caja.insertAdjacentHTML("beforeend", `<p class="mini-pie">Factor de cada mes, ${MC.nombre(t)} (1 = mes medio)</p>`);
  }

  // ---------------------------------------------------------------- calibración de la validación
  MC.figura("g-calibracion", {
    alto: 300,
    tabla: (t) => ({
      columnas: [{ t: "Tramo", k: "tramo" }, { t: "Recogidas", k: "casos", n: true }, { t: "Prevista", n: true, f: (d) => fmt.pct(100 * d.prevista, 0) }, { t: "Observada", n: true, f: (d) => fmt.pct(100 * d.observada, 0) }],
      filas: val(t).calibracion,
    }),
    dibujar(svg, ancho, alto, t, animar) {
      const datos = val(t).calibracion.filter((d) => d.casos > 0);
      const m = { t: 10, r: 16, b: 40, l: 62 };
      const lado = Math.min(ancho - m.l - m.r, alto - m.t - m.b);
      const x = d3.scaleLinear().domain([-0.06, 1.04]).range([m.l, m.l + lado]);
      const y = d3.scaleLinear().domain([-0.06, 1.04]).range([m.t + lado, m.t]);
      const r = d3.scaleSqrt().domain([0, d3.max(datos, (d) => d.casos)]).range([0, 14]);
      const ticks = [0, 0.25, 0.5, 0.75, 1];
      svg.append("g").attr("class", "rejilla").selectAll("line").data(ticks).join("line")
        .attr("x1", x(0)).attr("x2", x(1)).attr("y1", (d) => y(d)).attr("y2", (d) => y(d));
      svg.append("g").selectAll("text").data(ticks).join("text").attr("class", "eje").attr("x", m.l - 8).attr("y", (d) => y(d)).attr("dy", "0.32em").attr("text-anchor", "end").text((d) => fmt.pct(100 * d, 0));
      svg.append("g").selectAll("text").data(ticks).join("text").attr("class", "eje").attr("x", (d) => x(d)).attr("y", m.t + lado + 16).attr("text-anchor", "middle").text((d) => fmt.pct(100 * d, 0));
      svg.append("text").attr("class", "anotacion").attr("x", m.l + lado / 2).attr("y", m.t + lado + 34).attr("text-anchor", "middle").text("probabilidad prevista");
      svg.append("text").attr("class", "anotacion").attr("transform", `translate(10,${m.t + lado / 2}) rotate(-90)`).attr("text-anchor", "middle").text("frecuencia observada");
      svg.append("line").attr("class", "guia").attr("x1", x(0)).attr("y1", y(0)).attr("x2", x(1)).attr("y2", y(1)).attr("stroke-dasharray", "3 4");
      const pts = svg.append("g").selectAll("circle").data(datos).join("circle")
        .attr("cx", (d) => x(d.prevista)).attr("cy", (d) => y(d.observada)).attr("r", animar ? 0 : (d) => r(d.casos))
        .attr("class", "punto-calibracion")
        .on("mousemove", (ev, d) => MC.tip.mostrar(MC.filasTip(`Prevista ${d.tramo.replace("(-0.01", "(0")}`, [["Recogidas", fmt.n(d.casos)], ["Prevista (media)", fmt.pct(100 * d.prevista, 0)], ["Observada", fmt.pct(100 * d.observada, 0)]]), ev))
        .on("mouseleave", () => MC.tip.ocultar());
      if (animar) pts.transition().duration(700).delay((d, i) => 80 * i).attr("r", (d) => r(d.casos));
      const leyendaX = m.l + lado + 24;
      if (leyendaX + 120 < ancho) {
        svg.append("text").attr("class", "anotacion").attr("x", leyendaX).attr("y", m.t + 12).text("Tamaño: recogidas");
        svg.append("text").attr("class", "anotacion").attr("x", leyendaX).attr("y", m.t + 30).text("de cada tramo.");
        svg.append("text").attr("class", "anotacion fuerte").attr("x", leyendaX).attr("y", m.t + 62).text(`Previstos ${fmt.n(val(t).desbordes_previstos)} desbordes,`);
        svg.append("text").attr("class", "anotacion fuerte").attr("x", leyendaX).attr("y", m.t + 80).text(`observados ${val(t).desbordes_observados}.`);
      }
    },
  });

  // ---------------------------------------------------------------- enlaces a la herramienta con el escenario puesto
  function enlaces() {
    document.querySelectorAll("[data-ir-esc]").forEach((a) => a.addEventListener("click", () => MC.herramienta.escenario(a.dataset.irEsc)));
  }

  function rellenar(v) {
    document.querySelectorAll("#preguntas [data-v]").forEach((el) => { if (el.dataset.v in v) el.innerHTML = v[el.dataset.v]; });
  }

  MC.preguntas = {
    iniciar() {
      const fijos = valoresFijos();
      rellenar(fijos);
      tarjetas(fijos._tarjetas);
      tablas();
      const porTipo = () => { rellenar(valoresTipo(MC.estado.tipo)); factoresMes(); };
      porTipo();
      MC.alCambiarTipo(porTipo);
      formulas();
      enlaces();
    },
    redibujar() { factoresMes(); },
  };
})();
