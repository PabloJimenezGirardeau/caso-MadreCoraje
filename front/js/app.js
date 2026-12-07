/* Arranque: cifras del texto, portada, relato, simulador de precio, decisión y navegación. */
(function () {
  "use strict";
  const { D, fmt } = MC;
  const P = D.parametros;
  const plural = (n, uno, varios) => `${fmt.n(n)} ${n === 1 ? uno : varios}`;
  const lista = (xs) => (xs.length <= 1 ? xs.join("") : xs.slice(0, -1).join(", ") + " y " + xs[xs.length - 1]);

  // ---------------------------------------------------------------- cifras que dependen del residuo
  function valores(t) {
    const nombre = MC.nombre(t);
    const ind = D.diagnostico.resumen.indicadores[t];
    const des = D.diagnostico.resumen.desequilibrio[t];
    const e1 = D.escenario1.contenedores.filter((d) => d.tipo === t);
    const sel1 = e1.filter((d) => d.decision !== "no se recoge");
    const i1 = D.escenario1.resumen.indicadores[t];
    const i2 = D.escenario2.resumen.indicadores[t];
    const i2s = D.escenario2.resumen.indicadores_segun_sensores[t];
    const comp = D.escenario2.resumen.comparacion_escenario1[t];
    const fijas = MC.politica(t, "rutas fijas"), sin = MC.politica(t, "sin sensores"), con = MC.politica(t, "con sensores");
    const dec = D.simulacion.decision[t];
    const tornado = D.sensibilidad.tornado.filter((d) => d.tipo === t).sort((a, b) => b.rango - a.rango);
    const umbral = D.sensibilidad.umbral_desborde[t];

    // ruta sin sensores frente a con sensores
    const soloSin = comp.solo_sin_sensores, soloCon = comp.solo_con_sensores;
    let coinciden = `Coinciden en ${plural(comp.en_ambos.length, "contenedor", "contenedores")}.`;
    if (soloSin.length) coinciden += ` La ruta sin sensores añade ${plural(soloSin.length, "que no hacía falta", "que no hacían falta")}`;
    if (soloCon.length) coinciden += `${soloSin.length ? " y" : " La ruta sin sensores"} se deja <strong>${plural(soloCon.length, "que el sensor sí veía", "que el sensor sí veía")}</strong> (${lista(soloCon)})`;
    if (soloSin.length || soloCon.length) coinciden += ".";
    const deja = Object.entries(comp.p_no_sensores_de_los_que_deja || {}).sort((a, b) => b[1] - a[1]);
    const peor = deja.length
      ? `El peor olvido es ${deja[0][0]}: según su sensor, tenía un ${fmt.p(deja[0][1])} de probabilidad de desbordar antes de la siguiente ruta.`
      : `En ${nombre} no se deja ninguno que el sensor viera en riesgo: la ruta sin sensores solo recoge de más.`;

    // sensorización parcial
    const parciales = MC.politicas(t).filter((d) => d.sensores > 0);
    const mejorParcial = parciales.reduce((a, b) => (b.dif_vs_sin < a.dif_vs_sin ? b : a));
    const textoParcial = mejorParcial.dif_vs_sin < 0
      ? `En ${nombre}, de las cantidades probadas, la más barata es poner sensores en los ${mejorParcial.sensores} primeros: ${fmt.eur(-mejorParcial.dif_vs_sin)} al año menos que sin sensores. Es poco, y las réplicas van de ${fmt.eurSigno(mejorParcial.dif_vs_sin_p5)} a ${fmt.eurSigno(mejorParcial.dif_vs_sin_p95)}: un empate dentro del ruido, útil como piloto, no una inversión que se pague sola con seguridad.`
      : `En ${nombre} ninguna cantidad de sensores compensa: incluso los ${mejorParcial.sensores} primeros cuestan ${fmt.eurSigno(mejorParcial.dif_vs_sin)} al año más que no poner ninguno. La subida diaria del aceite es menor que el error del propio sensor.`;

    // sensibilidad
    const cambia = tornado.filter((d) => d.cambia_la_decision);
    const textoTornado = cambia.length
      ? `De los ${tornado.length} parámetros simulados, ${cambia.length === 1 ? "solo uno da" : `${cambia.length} dan`} la vuelta a la decisión en ${nombre}: <strong>${lista(cambia.map((d) => MC.parametro[d.parametro].nombre.toLowerCase()))}</strong>. El resto la mueve, pero sin cruzar el cero. Lo más incierto del mundo simulado, la duración de las rachas, apenas pesa: los sensores ahorran sobre todo en ruta.`
      : `En ${nombre} ningún parámetro probado da la vuelta a la decisión: la diferencia se queda entre ${fmt.eurSigno(d3.min(tornado, (d) => d.minimo))} y ${fmt.eurSigno(d3.max(tornado, (d) => d.maximo))} al año, siempre a favor de no poner sensores. El precio del sensor, que no hace falta simular, se ve más abajo.`;
    const filasDes = D.sensibilidad.diferencias.filter((d) => d.tipo === t && d.parametro === "coste_desborde_factor");
    const cd = P.residuos[t].coste_desborde_eur;
    const evitados = `${fmt.n(d3.min(filasDes, (d) => d.desbordes_sin - d.desbordes_con))}–${fmt.n(d3.max(filasDes, (d) => d.desbordes_sin - d.desbordes_con))}`;
    const ruido = "Con desbordes caros las réplicas se separan mucho: la forma de la curva es aproximada.";
    const conCoste = filasDes.map((d) => ({ ...d, coste: d.valor * cd })).sort((a, b) => a.coste - b.coste);
    const ultimo = conCoste[conCoste.length - 1], cerca = conCoste.reduce((a, b) => (b.dif_media < a.dif_media ? b : a));
    const base = D.sensibilidad.diferencias.find((d) => d.tipo === t && d.parametro === "base");
    const textoDesborde = umbral.coste_desborde_que_iguala != null
      ? `Cuanto más cuesta un desborde, más vale evitarlo, y los sensores evitan unos ${evitados} al año. <strong>Sensorizar todo el ${nombre} compensa, frente a no poner ninguno, a partir de unos ${fmt.eur(Math.round(umbral.coste_desborde_que_iguala / 5) * 5)} por desborde</strong>, ${fmt.n(umbral.coste_desborde_que_iguala / cd, 1)} veces lo de hoy (interpolado entre los costes probados). ${ruido}`
      : t === "TEX"
        ? `Cuanto más cuesta un desborde, más vale evitarlo. Pero la ruta sin sensores también se vuelve más prudente: con ${fmt.eur(ultimo.coste)} por desborde ya solo desborda ${fmt.n(ultimo.desbordes_sin, 0)} veces al año (${fmt.n(base.desbordes_sin, 0)} hoy), y a los sensores les quedan ${fmt.n(ultimo.desbordes_sin - ultimo.desbordes_con, 0)} que evitar. <strong>Sensorizar todo el ${nombre} no compensa con ningún coste probado, ni con ${fmt.eur(umbral.probado_hasta)} por desborde</strong>, ${fmt.n(umbral.probado_hasta / cd, 0)} veces lo de hoy. Lo más cerca que se queda es ${fmt.eurSigno(cerca.dif_media)} al año, con ${fmt.eur(cerca.coste)}. ${ruido}`
        : `En ${nombre} no compensa ni con ${fmt.eur(umbral.probado_hasta)} por desborde (${fmt.eurSigno(umbral.dif_con_el_maximo)} al año): sin sensores ya desborda solo ${fmt.n(sin.desbordes, 0)} veces al año, y el sensor no las evita.`;

    return {
      nombre, frecuencia: P.residuos[t].frecuencia_dias, visitas: fmt.n(ind.visitas),
      pct_desbordes: fmt.pct(ind.pct_desbordes), pct_casi_vacios: fmt.pct(ind.pct_casi_vacios),
      n_peores: fmt.n(des.peores.length), pct_peores: fmt.pct(des.pct_desbordes_de_los_peores, 0),
      sin_desbordes: fmt.n(des.sin_desbordes), pct_visitas_sin_desbordes: fmt.pct(des.sin_desbordes_pct_visitas, 0),
      coste_rutas_2025: fmt.eur(ind.coste_rutas), coste_desbordes_2025: fmt.eur(ind.coste_desbordes),
      eur_kg_2025: `${fmt.n(100 * ind.eur_kg_con_desbordes, 1)} cént.`,
      n_llenos: fmt.n(e1.filter((d) => d.nivel >= 90).length), n_bajos: fmt.n(e1.filter((d) => d.nivel < 50).length),
      sigma: fmt.n(D.escenario1.resumen.parametros.sigma_sensor_puntos),
      n_e1: fmt.n(sel1.length), n_ya: fmt.n(sel1.filter((d) => d.p_ya > 0.5).length),
      viajes_e1: plural(i1.viajes, "viaje", "viajes"),
      cont_e1: fmt.n(i1.contenedores), km_e1: fmt.km(i1.km), fin_e1: i1.hora_fin, total_e1: fmt.eur(i1.coste_total_esperado, 2),
      cont_e2: fmt.n(i2.contenedores), km_e2: fmt.km(i2.km),
      texto_coinciden: coinciden,
      desb_e2_modelo: fmt.n(i2.desbordes_nuevos_esperados, 2), desb_e2_sensores: fmt.n(i2s.desbordes_nuevos_esperados, 2),
      peor_olvidado: peor, min_vaciado: fmt.n(P.residuos[t].min_vaciado),
      replicas: fmt.n(P.simulacion.replicas),
      ahorro_fijas: fmt.eur(fijas.dif_vs_sin), desb_fijas: fmt.n(fijas.desbordes, 0), desb_sin: fmt.n(sin.desbordes, 0), desb_con: fmt.n(con.desbordes, 0),
      coste_sensores: fmt.eur(con.coste_sensores),
      texto_parcial: textoParcial,
      replicas_sens: fmt.n(P.sensibilidad.replicas), texto_tornado: textoTornado, texto_desborde: textoDesborde,
      texto_concesion: `Los ${fmt.eur(cd)} de hoy cuentan limpieza, quejas y material. Lo que más preocupa a la entidad es perder la concesión del espacio público, y eso no tiene precio en el enunciado: es la pregunta que habría que hacerle a la delegación.`,
      vida: fmt.n(P.sensor.vida_util_anios), cuota: fmt.eur(P.sensor.cuota_eur_mes, 2),
      _i1: i1, _i2s: i2s, _dec: dec,
    };
  }

  // ---------------------------------------------------------------- cifras fijas (portada, márgenes, decisión)
  function valoresFijos() {
    const corr = D.sensibilidad.correlacion;
    const pc = (esc, rho) => corr.find((d) => d.escenario === esc && d.tipo === "TEX" && d.rho === rho);
    const ab = D.sensibilidad.modelo_a_b.filter((d) => d.tipo === "TEX");
    const abBase = ab.find((d) => d.factor_a === 1 && d.factor_b === 1), b2 = ab.find((d) => d.factor_a === 1 && d.factor_b === 2), b05 = ab.find((d) => d.factor_a === 1 && d.factor_b === 0.5);
    const cj = (p, t) => D.sensibilidad.conductor_jornada.find((d) => d.politica === p && d.tipo === t);
    const decT = D.simulacion.decision.TEX, decA = D.simulacion.decision.ACE;
    const fT = MC.politica("TEX", "rutas fijas"), fA = MC.politica("ACE", "rutas fijas");
    const p10 = MC.politica("TEX", decT.politica);
    const umbral = D.sensibilidad.umbral_desborde.TEX.coste_desborde_que_iguala;
    const uA = D.sensibilidad.umbral_desborde.ACE;
    const gratis = D.sensibilidad.precio_mejor_opcion.every((d) => d.tipo !== "ACE" || d.sensores === 0);
    const textoAceite = uA.coste_desborde_que_iguala == null
      ? `No cambia ni con un desborde a ${fmt.eur(uA.probado_hasta)}${gratis ? " ni con la instalación gratis" : ""}.`
      : `Compensaría con un desborde a ${fmt.eur(uA.coste_desborde_que_iguala)}.`;
    return {
      pct_desbordes_tex: fmt.pct(D.diagnostico.resumen.indicadores.TEX.pct_desbordes),
      ahorro_fijas_tex: fmt.eur(fT.dif_vs_sin),
      umbral_desborde: umbral != null ? `≈${fmt.eur(Math.round(umbral / 5) * 5)}` : fmt.eur(D.sensibilidad.umbral_desborde.TEX.probado_hasta),
      umbral_texto: umbral != null
        ? `tendría que costar un desborde de textil para que sensorizarlo todo compense (hoy, ${fmt.eur(P.residuos.TEX.coste_desborde_eur)})`
        : `por desborde de textil, y ni así compensa sensorizarlo todo (hoy, ${fmt.eur(P.residuos.TEX.coste_desborde_eur)})`,
      texto_correlacion: `La carga de cada viaje se planifica con los contenedores independientes (la correlación medida es casi nula). Si se llenaran a la vez, con correlación 0,2, la probabilidad de que un viaje de textil no quepa en el camión subiría al ${fmt.p(pc("con sensores", 0.2).prob_exceso_plan_actual)} con sensores y al ${fmt.p(pc("sin sensores", 0.2).prob_exceso_plan_actual)} sin ellos: los planes siguen por debajo del 5 %.`,
      texto_ab: `Si el modelo sin sensores se cree más incierto (ruido de cada recogida × 2), la ruta del textil pasa de ${abBase.contenedores} a ${b2.contenedores} contenedores y de ${fmt.eur(abBase.coste_ruta)} a ${fmt.eur(b2.coste_ruta)}, y recoge los ${MC.lista(b2.recoge_de_los_que_solo_ve_el_sensor).length} que solo veía el sensor. Más seguro (× 0,5), ${b05.contenedores} contenedores y ${fmt.eur(b05.coste_ruta)}. La regla del 7 % convierte la incertidumbre en ruta.`,
      texto_conductor: `Si se paga la jornada entera en vez de las horas de ruta, acortar rutas ya no ahorra conductor y los sensores de textil salen aún peor (${fmt.eurSigno(cj("con sensores", "TEX").dif_vs_sin)} al año). Las rutas fijas siguen costando ${fmt.eur(cj("rutas fijas", "TEX").dif_vs_sin)} más que las dinámicas.`,
      decision_fijas: `Recoger según el llenado en lugar de por calendario ahorra unos ${fmt.eur(Math.round((fT.dif_vs_sin + fA.dif_vs_sin) / 100) * 100)} al año (${fmt.eur(fT.dif_vs_sin)} en textil y ${fmt.eur(fA.dif_vs_sin)} en aceite) y deja los desbordes del textil en una sexta parte. No necesita sensores: basta el modelo con el histórico. Es lo que más ahorra con cualquiera de los valores probados.`,
      decision_ace: `Ninguna cantidad de sensores compensa: sin ellos el aceite ya desborda solo ${fmt.n(MC.politica("ACE", "sin sensores").desbordes, 0)} veces al año, y su llenado diario es menor que el error del sensor. ${textoAceite}`,
      piloto_n: fmt.n(decT.sensores),
      decision_tex: `De las cantidades probadas, la más barata es poner sensores en los ${decT.sensores} contenedores de más valor: se ahorran ${fmt.eur(decT.ahorro_frente_a_sin_sensores)} al año y la instalación se recupera en ${fmt.n(decT.anios_para_recuperar, 1)} años, pero las réplicas van de ${fmt.eurSigno(p10.dif_vs_sin_p5)} a ${fmt.eurSigno(p10.dif_vs_sin_p95)}: es un empate. Vale como piloto para probar la tecnología con poco riesgo, no como inversión segura; sensorizar todo no compensa.`,
    };
  }

  function rellenar(v) {
    document.querySelectorAll("[data-v]").forEach((el) => { if (el.dataset.v in v) el.innerHTML = v[el.dataset.v]; });
  }

  // ---------------------------------------------------------------- portada: los contenedores sobre el plano
  function portada() {
    const svg = d3.select("#puntos-portada");
    const nodo = svg.node();
    const W = nodo.parentNode.clientWidth || 500;
    const puntos = D.contenedores.map((d) => ({ ...d, type: "Feature", geometry: { type: "Point", coordinates: [d.lon, d.lat] } }));
    const fc = { type: "FeatureCollection", features: puntos };
    const proy = d3.geoMercator().fitWidth(W - 48, fc);
    const [[x0, y0], [x1, y1]] = d3.geoPath(proy).bounds(fc);
    proy.translate([proy.translate()[0] + 24 - x0, proy.translate()[1] + 24 - y0]);
    const H = Math.min(y1 - y0 + 48, window.innerHeight * 0.72);
    svg.attr("viewBox", `0 0 ${W} ${H}`).style("aspect-ratio", `${W} / ${H}`).style("overflow", "hidden").selectAll("*").remove();
    const base = puntos.find((d) => d.id === "BASE");
    const [bx, by] = proy([base.lon, base.lat]);
    const cont = puntos.filter((d) => d.id !== "BASE").map((d) => { const [x, y] = proy([d.lon, d.lat]); return { ...d, x, y, dist: Math.hypot(x - bx, y - by) }; });
    const maxD = d3.max(cont, (d) => d.dist);
    const tinta = getComputedStyle(document.documentElement).getPropertyValue("--tinta").trim();
    const tinta3 = getComputedStyle(document.documentElement).getPropertyValue("--tinta-3").trim();
    const papel = getComputedStyle(document.documentElement).getPropertyValue("--papel").trim();
    // anillos de distancia a la base, cada 2 km
    const kmPx = (() => { const a = proy([base.lon, base.lat]), b = proy([base.lon + 0.01, base.lat]); return Math.hypot(b[0] - a[0], b[1] - a[1]) / (0.01 * 111.32 * Math.cos((base.lat * Math.PI) / 180)); })();
    const anillos = d3.range(2, 12, 2).filter((k) => k * kmPx < maxD * 1.05);
    svg.append("g").selectAll("circle").data(anillos).join("circle").attr("cx", bx).attr("cy", by).attr("r", (k) => k * kmPx)
      .attr("fill", "none").attr("stroke", tinta3).attr("stroke-opacity", 0.28).attr("stroke-width", 1);
    svg.append("g").selectAll("text").data(anillos.filter((k) => bx - k * kmPx > 8)).join("text").attr("x", (k) => bx - k * kmPx + 4).attr("y", by - 5)
      .style("font", "400 10px 'IBM Plex Mono'").style("fill", tinta3).text((k) => `${k} km`);
    const g = svg.append("g");
    const pts = g.selectAll("circle").data(cont).join("circle").attr("cx", (d) => d.x).attr("cy", (d) => d.y).attr("r", 3.6)
      .attr("fill", (d) => (d.tipo === "TEX" ? tinta : papel)).attr("stroke", (d) => (d.tipo === "TEX" ? papel : tinta)).attr("stroke-width", (d) => (d.tipo === "TEX" ? 1.5 : 1.4))
      .on("mousemove", (ev, d) => MC.tip.mostrar(MC.filasTip(d.id, [["Barrio", d.barrio], ["Ubicación", d.ubicacion], ["Capacidad", `${fmt.n(d.capacidad_kg)} kg`]]), ev))
      .on("mouseleave", () => MC.tip.ocultar());
    svg.append("rect").attr("x", bx - 6).attr("y", by - 6).attr("width", 12).attr("height", 12).attr("rx", 1.5)
      .attr("transform", `rotate(45 ${bx} ${by})`).attr("fill", tinta).attr("stroke", papel).attr("stroke-width", 2);
    if (!MC.reducido) {
      pts.attr("r", 0).transition().delay((d) => 300 + (d.dist / maxD) * 1400).duration(600).ease(d3.easeBackOut.overshoot(2)).attr("r", 3.6);
    }
  }

  // ---------------------------------------------------------------- balanza del paso "juicio"
  function balanza(t, v) {
    const caja = document.getElementById("balanza");
    caja.innerHTML = "";
    const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
    const filas = [
      { nombre: "Con sensores", ruta: v._i1.coste_ruta, desb: v._i1.coste_desbordes_esperado, color: css("--con") },
      { nombre: "Sin sensores", ruta: v._i2s.coste_ruta, desb: v._i2s.coste_desbordes_esperado, color: css("--sin") },
    ];
    const W = caja.clientWidth || 340, H = 112, m = { l: 0, r: 64 };
    const x = d3.scaleLinear().domain([0, d3.max(filas, (d) => d.ruta + d.desb)]).range([0, W - m.l - m.r]);
    const svg = d3.select(caja).append("svg").attr("viewBox", `0 0 ${W} ${H}`).attr("width", "100%");
    const fila = svg.selectAll("g").data(filas).join("g").attr("transform", (d, i) => `translate(${m.l},${i * 50 + 18})`);
    fila.append("text").attr("y", -6).style("font-size", "12px").style("fill", css("--tinta-2")).text((d) => d.nombre);
    fila.append("rect").attr("height", 14).attr("width", (d) => Math.max(0, x(d.ruta) - 1)).attr("fill", (d) => d.color).attr("rx", 0);
    fila.append("path").attr("fill", css("--desborde")).attr("d", (d) => MC.barraH(x(d.ruta) + 1, x(d.ruta + d.desb), 0, 14, 3));
    fila.append("text").attr("class", "etiqueta-valor").attr("x", (d) => x(d.ruta + d.desb) + 8).attr("y", 11).text((d) => fmt.eur(d.ruta + d.desb, 2));
    fila.append("rect").attr("width", W).attr("height", 40).attr("y", -20).attr("fill", "transparent")
      .on("mousemove", (ev, d) => MC.tip.mostrar(MC.filasTip(d.nombre, [["Ruta", fmt.eur(d.ruta, 2)], ["Desbordes esperados", fmt.eur(d.desb, 2)], ["Total, según los sensores", fmt.eur(d.ruta + d.desb, 2)]]), ev))
      .on("mouseleave", () => MC.tip.ocultar());
    const ley = document.createElement("div");
    ley.className = "leyenda";
    ley.innerHTML = `<span><i style="background:linear-gradient(90deg, ${css("--con")} 50%, ${css("--sin")} 50%)"></i>ruta</span><span><i style="background:${css("--desborde")}"></i>desbordes esperados</span>`;
    caja.appendChild(ley);
  }

  // ---------------------------------------------------------------- simulador de precio
  function simulador() {
    const entrada = document.getElementById("precio"), salida = document.getElementById("precio-salida"), veredicto = document.getElementById("veredicto");
    const actualizar = () => {
      const precio = +entrada.value, t = MC.estado.tipo;
      MC.precio.valor = precio;
      salida.textContent = fmt.eur(precio);
      const opciones = MC.politicas(t).filter((d) => d.sensores > 0).map((d) => ({ ...d, dif: MC.difConPrecio(d, precio) }));
      const mejor = opciones.reduce((a, b) => (b.dif < a.dif ? b : a));
      veredicto.innerHTML = mejor.dif < 0
        ? `A ${fmt.eur(precio)}, en ${MC.nombre(t)} lo más barato es poner <strong>${mejor.sensores === Math.max(...opciones.map((o) => o.sensores)) ? "sensores en todos" : `${mejor.sensores} sensores`}</strong>: ${fmt.eur(-mejor.dif)} al año menos que sin sensores.`
        : `A ${fmt.eur(precio)}, en ${MC.nombre(t)} lo más barato es <strong>no poner sensores</strong>.`;
      MC.pintarPrecio();
    };
    entrada.addEventListener("input", actualizar);
    MC.alCambiarTipo(actualizar);
    actualizar();
  }

  // ---------------------------------------------------------------- hoja de ruta (selector de escenario y descarga)
  function hojaRuta() {
    let esc = "con";
    const botones = document.querySelectorAll("#selector-escenario button");
    const datosHoja = (t) => ({
      filas: (esc === "con" ? D.escenario1 : D.escenario2)["hoja_de_ruta_" + t],
      ind: (esc === "con" ? D.escenario1 : D.escenario2).resumen.indicadores[t],
    });
    const kg = (x) => fmt.n(x, 1) + "\u00a0kg";
    function pintar() {
      const t = MC.estado.tipo, { filas, ind } = datosHoja(t);
      document.getElementById("hoja-fichas").innerHTML = [
        ["Contenedores", fmt.n(ind.contenedores)], ["Viajes", fmt.n(ind.viajes)], ["Recorrido", fmt.km(ind.km)],
        ["Vuelta a la base", ind.hora_fin], ["Coste de la ruta", fmt.eur(ind.coste_ruta, 2)],
        ["Desbordes esperados", fmt.n(ind.desbordes_nuevos_esperados, 2)],
      ].map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");
      const cuerpo = filas.map((f) => f.contenedor === "BASE"
        ? `<tr class="descarga"><td></td><td colspan="6">Descarga en la base a las ${f.hora_llegada} · fin del viaje ${f.viaje}: ${kg(f.carga_acumulada_kg)} esperados, ${kg(f.kg_p95_viaje)} en el peor caso razonable (p95), probabilidad de que no quepa ${fmt.p(f.prob_no_cabe)}</td></tr>`
        : `<tr><td class="n">${f.orden}</td><td>${f.contenedor}${f.zona_centro === "sí" ? '<span class="marca-centro">centro</span>' : ""}</td><td>${f.barrio}</td><td>${f.ubicacion}</td><td class="n">${f.hora_llegada}</td><td class="n">${kg(f.kg_esperados)}</td><td class="n">${fmt.pct(f.nivel_estimado_pct, 0)}</td></tr>`).join("");
      document.getElementById("hoja-tabla").innerHTML = `<table class="tabla"><thead><tr><th class="n">Orden</th><th>Contenedor</th><th>Barrio</th><th>Ubicación</th><th class="n">Llegada</th><th class="n">Kg esperados</th><th class="n">Nivel estimado</th></tr></thead><tbody>${cuerpo}</tbody></table>`;
    }
    function descargar() {
      const t = MC.estado.tipo, { filas } = datosHoja(t);
      const num = (x, d = 1) => (x == null ? "" : x.toFixed(d).replace(".", ","));
      const lineas = [["orden", "viaje", "contenedor", "barrio", "ubicacion", "hora_llegada", "kg_esperados", "carga_acumulada_kg", "nivel_estimado_pct", "motivo", "zona_centro",
        "kg_p95_viaje", "margen_kg", "prob_no_cabe_pct"].join(";")];
      filas.forEach((f) => lineas.push([f.orden ?? "", f.viaje, f.contenedor === "BASE" ? "BASE (descarga)" : f.contenedor, f.barrio, f.ubicacion, f.hora_llegada,
        num(f.kg_esperados), num(f.carga_acumulada_kg), num(f.nivel_estimado_pct), f.motivo ?? "", f.zona_centro ?? "",
        num(f.kg_p95_viaje), num(f.margen_kg), f.prob_no_cabe == null ? "" : num(100 * f.prob_no_cabe, 2)].join(";")));
      const blob = new Blob(["\ufeff" + lineas.join("\r\n")], { type: "text/csv;charset=utf-8" });
      const enlace = Object.assign(document.createElement("a"), {
        href: URL.createObjectURL(blob),
        download: `hoja_de_ruta_${MC.nombre(t)}_${esc}_sensores_${P.general.fecha_plan}.csv`,
      });
      document.body.appendChild(enlace); enlace.click(); enlace.remove();
      setTimeout(() => URL.revokeObjectURL(enlace.href), 1000);
    }
    botones.forEach((b) => b.addEventListener("click", () => {
      esc = b.dataset.esc;
      botones.forEach((x) => x.setAttribute("aria-pressed", x === b));
      pintar();
    }));
    document.getElementById("descargar").addEventListener("click", descargar);
    MC.alCambiarTipo(pintar);
    pintar();
  }

  // ---------------------------------------------------------------- decisión y método
  function condiciones() {
    const tramos = D.sensibilidad.precio_mejor_opcion.filter((d) => d.tipo === "TEX");
    const n = (d) => (d.sensores === 0 ? "ningún sensor" : `${d.sensores} sensores`);
    const filas = tramos.map((d) => ({
      c: d.hasta_eur == null ? `más de ${fmt.eur(d.desde_eur)}` : d.desde_eur === 0 ? `menos de ${fmt.eur(d.hasta_eur)}` : `de ${fmt.eur(d.desde_eur)} a ${fmt.eur(d.hasta_eur)}`,
      u: n(d), h: d.incluye_precio_actual ? `hoy (${fmt.eur(P.sensor.instalacion_eur)})` : "",
    }));
    document.getElementById("t-condiciones").replaceWith(Object.assign(MC.tabla({
      columnas: [{ t: "Instalación por sensor", k: "c" }, { t: "Lo más barato", k: "u" }, { t: "", k: "h" }], filas,
    }), { id: "t-condiciones" }));
    const todos = D.sensibilidad.precio_sensor.find((d) => d.tipo === "TEX" && d.politica === "con sensores");
    const mayor = d3.max(tramos, (d) => d.sensores);
    const u = D.sensibilidad.umbral_desborde.TEX;
    const desborde = u.coste_desborde_que_iguala != null
      ? `compensaría si un desborde costara unos ${fmt.eur(Math.round(u.coste_desborde_que_iguala / 5) * 5)}`
      : `no compensa ni con un desborde a ${fmt.eur(u.probado_hasta)}`;
    document.getElementById("nota-condiciones").innerHTML =
      `Entre las cantidades simuladas, con la media de las réplicas.${mayor < todos.sensores ? ` Sensorizar los ${todos.sensores} solo iguala a no poner ninguno por debajo de unos ${fmt.eur(Math.round(todos.instalacion_que_iguala / 5) * 5)}, y a ese precio ya sale más barato poner menos.` : ""} Con el precio de hoy, sensorizarlos todos ${desborde} (hoy ${fmt.eur(P.residuos.TEX.coste_desborde_eur)}).`;
  }

  function metodo() {
    const r = D.recuento, motor = D.motor.heuristica_vs_exacto;
    const iguales = motor.filter((d) => d.comparable_30 && Math.abs(d.exceso_pct_30) < 0.001).length;
    const v = D.escenario2.resumen.validacion.TEX;
    const c25 = D.simulacion.comprobacion_2025.find((d) => d.tipo === "TEX" && d.indicador === "pct_desbordes");
    const dinT = MC.politicas("TEX").filter((d) => d.politica !== "rutas fijas").map((d) => d.descargas_extra_por_100_viajes);
    const descargas = `${fmt.n(d3.min(dinT), 1)}–${fmt.n(d3.max(dinT), 1)}`;
    const dia = P.general.fecha_plan.split("-").reverse().slice(0, 2).join("/");
    const bloques = [
      ["Datos", `<span class="dato">${fmt.n(r.recogidas)}</span> recogidas entre ${r.recogidas_desde.slice(0, 7)} y ${r.recogidas_hasta.slice(0, 7)}, y <strong>${fmt.n(r.lecturas)}</strong> lecturas de sensores de los últimos meses.`],
      ["Estimación sin sensores", `<span class="dato">${fmt.n(v.error_medio_kg, 0)} kg</span> de error medio al predecir cada recogida de textil, frente a ${fmt.n(v.error_medio_kg_ingenuo, 0)} kg del método ingenuo, validado con las recogidas posteriores al entrenamiento.`],
      ["Rutas", `<span class="dato">${iguales}/${motor.length}</span> casos de prueba en los que la heurística iguala al óptimo que certifica CP-SAT. En las rutas del ${dia}, carga de cada viaje con un ${fmt.pct(100 * P.planificacion.riesgo_carga_viaje, 0)} de riesgo como máximo, comprobada por convolución; en el año simulado, con la aproximación normal: no cupieron ${descargas} de cada 100 viajes de textil.`],
      ["Simulación", `<span class="dato">${fmt.n(P.simulacion.replicas)} × 365</span> días por política. El mundo simulado reproduce 2025: ${fmt.pct(c25.simulado_media)} de visitas desbordadas frente al ${fmt.pct(c25.real_2025)} real.`],
    ];
    document.getElementById("metodo-rejilla").innerHTML = bloques.map(([h, p]) => `<div><h4>${h}</h4><p>${p}</p></div>`).join("");
  }

  // ---------------------------------------------------------------- relato: qué paso está activo
  function relato() {
    const pasos = [...document.querySelectorAll(".paso")];
    let activo = null;
    const activar = (el) => {
      if (el === activo) return;
      activo = el;
      pasos.forEach((p) => p.classList.toggle("activo", p === el));
      MC.mapa.paso(el.dataset.paso);
    };
    const obs = new IntersectionObserver((entradas) => {
      entradas.filter((e) => e.isIntersecting).forEach((e) => activar(e.target));
    }, { rootMargin: "-45% 0px -45% 0px" });
    pasos.forEach((p) => obs.observe(p));
    activar(pasos[0]);
  }

  // ---------------------------------------------------------------- aparición, índice, progreso y teclado
  function navegacion() {
    const enlaces = [...document.querySelectorAll(".indice a")];
    const secciones = enlaces.map((a) => document.querySelector(a.getAttribute("href")));
    const barra = document.querySelector(".progreso i");
    const alDesplazar = () => {
      const y = window.scrollY, total = document.documentElement.scrollHeight - window.innerHeight;
      barra.style.transform = `scaleX(${total > 0 ? y / total : 0})`;
      let actual = -1;
      secciones.forEach((s, i) => { if (s.getBoundingClientRect().top < window.innerHeight * 0.4) actual = i; });
      enlaces.forEach((a, i) => a.classList.toggle("activo", i === actual));
    };
    window.addEventListener("scroll", alDesplazar, { passive: true });
    alDesplazar();

    const apar = new IntersectionObserver((entradas) => {
      entradas.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("visto"); apar.unobserve(e.target); } });
    }, { rootMargin: "0px 0px -12% 0px" });
    document.querySelectorAll(".capitulo:not(.relato) .cabecera, .texto, .simulador, .margen, .veredictos li, .condiciones, .metodo-rejilla, .hoja").forEach((el) => { el.classList.add("aparece"); apar.observe(el); });

    // los gráficos se dibujan animados la primera vez que entran en pantalla
    const graf = new IntersectionObserver((entradas) => {
      entradas.forEach((e) => {
        if (!e.isIntersecting) return;
        graf.unobserve(e.target);
        const f = MC.figuraDe(e.target);
        if (f) f.pintar(true);
      });
    }, { rootMargin: "0px 0px -20% 0px" });
    document.querySelectorAll(".grafico").forEach((g) => graf.observe(g));

    // teclado: paradas como diapositivas
    const paradas = () => [...document.querySelectorAll("[data-parada]")];
    document.addEventListener("keydown", (ev) => {
      if (ev.target.closest("input, button, select, textarea, a") && ev.key !== "PageDown" && ev.key !== "PageUp") return;
      const sig = ev.key === "ArrowDown" || ev.key === "PageDown" || (ev.key === " " && !ev.shiftKey);
      const ant = ev.key === "ArrowUp" || ev.key === "PageUp" || (ev.key === " " && ev.shiftKey);
      if (!sig && !ant) return;
      ev.preventDefault();
      const lista = paradas();
      const pos = (el) => el.getBoundingClientRect().top + window.scrollY - (el.classList.contains("paso") ? (window.innerHeight - el.offsetHeight) / 2 : 56);
      const y = window.scrollY;
      const destino = sig ? lista.find((el) => pos(el) > y + 8) : [...lista].reverse().find((el) => pos(el) < y - 8);
      if (destino) window.scrollTo({ top: Math.max(0, pos(destino)), behavior: MC.reducido ? "auto" : "smooth" });
    });
  }

  // ---------------------------------------------------------------- arranque
  function iniciar() {
    rellenar(valoresFijos());
    const aplicar = (t) => { const v = valores(t); rellenar(v); balanza(t, v); };
    aplicar(MC.estado.tipo);
    MC.alCambiarTipo(aplicar);
    document.querySelectorAll(".residuo button").forEach((b) => b.addEventListener("click", () => MC.ponerTipo(b.dataset.tipo)));
    portada();
    condiciones();
    metodo();
    hojaRuta();
    simulador();
    MC.repintar(false);
    relato();
    navegacion();
    let espera;
    window.addEventListener("resize", () => { clearTimeout(espera); espera = setTimeout(() => { portada(); balanza(MC.estado.tipo, valores(MC.estado.tipo)); MC.mapa.tamano(); }, 150); });
  }
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(iniciar); else window.addEventListener("load", iniciar);
})();
