/* Pestaña «Herramienta»: el plan del lunes 23 para el residuo y el escenario elegidos.
   Mapa con el nivel de cada contenedor y la ruta por viajes, indicadores del día, carga de cada
   viaje, hoja de ruta descargable y las dos rutas juzgadas con los niveles de los sensores. */
(function () {
  "use strict";
  const { D, fmt } = MC;
  const P = D.parametros, J = P.jornada;
  const INICIO = MC.minutos(J.inicio), FIN = MC.minutos(J.fin), FIN_CENTRO = MC.minutos(J.centro_fin);
  const FUENTE = { con: D.escenario1, sin: D.escenario2 };
  const NOMBRE_ESC = { con: "con sensores", sin: "sin sensores" };
  const otro = (k) => (k === "con" ? "sin" : "con");
  const $ = (id) => document.getElementById(id);
  const estado = { esc: "con", otra: false, real: false, tipo: null };
  const kg = (x) => fmt.n(x) + " kg";
  const duracion = (h) => { const m = Math.round(h * 60); return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`; };

  // ---------- fechas: siguiente oportunidad de cada residuo ----------
  const DIAS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
  const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
  const plan = new Date(P.general.fecha_plan + "T12:00:00");
  function siguienteRuta(t) {
    const d = new Date(plan);
    do d.setDate(d.getDate() + 1); while (!P.planificacion.dias_ruta[t].includes(DIAS[d.getDay()]));
    return `${DIAS[d.getDay()]} ${d.getDate()}`;
  }

  // ---------- estados de llenado: los mismos que anota el conductor ----------
  const ESTADOS = [
    { clase: "vacio", nombre: "casi vacío", texto: "menos del 25 %" },
    { clase: "medio", nombre: "medio", texto: "25–75 %" },
    { clase: "lleno", nombre: "lleno", texto: "75–100 %" },
    { clase: "desbordado", nombre: "desbordado", texto: "probable (> 50 %)" },
  ];
  const claseEstado = (nivel, pYa) => (pYa > 0.5 || nivel >= 100 ? "desbordado" : nivel >= 75 ? "lleno" : nivel >= 25 ? "medio" : "vacio");

  // ---------- datos del día para un residuo ----------
  let dia = null;
  function datosDia(t) {
    const r = P.residuos[t];
    const d = { t, filas: {}, hojas: {}, paradas: {}, viajes: {}, tiempo: {} };
    for (const k of ["con", "sin"]) {
      d.filas[k] = MC.porId(FUENTE[k].contenedores.filter((f) => f.tipo === t));
      d.hojas[k] = FUENTE[k]["hoja_de_ruta_" + t];
      d.paradas[k] = new Map(d.hojas[k].filter((f) => f.contenedor !== "BASE").map((f) => [f.contenedor, f]));
      // viajes: paradas hasta cada descarga en la base
      const viajes = [];
      let actual = { paradas: [], sale: INICIO };
      d.hojas[k].forEach((f) => {
        if (f.contenedor !== "BASE") { actual.paradas.push(f); return; }
        actual.base = f;
        actual.llega = MC.minutos(f.hora_llegada);
        viajes.push(actual);
        actual = { paradas: [], sale: actual.llega + r.min_descarga };
      });
      d.viajes[k] = viajes.map((v, i) => ({ ...v, n: i + 1 }));
      d.tiempo[k] = lineaTemporal(d.hojas[k], t);
    }
    return d;
  }
  const ind = (k) => FUENTE[k].resumen.indicadores[dia.t];
  const nivelDe = (id, k) => {
    const f = dia.filas[k].get(id);
    return estado.real && k === "sin" ? { nivel: f.nivel_con_sensores, pYa: dia.filas.con.get(id).p_ya } : { nivel: f.nivel, pYa: f.p_ya };
  };
  const olvidados = () => new Set(FUENTE.sin.resumen.comparacion_escenario1[dia.t].solo_con_sensores);

  // ---------- mapa ----------
  const mapa = L.map("mapa", { zoomControl: false, scrollWheelZoom: true, attributionControl: true, zoomSnap: 0.25, wheelPxPerZoomLevel: 120 });
  L.control.zoom({ position: "topright" }).addTo(mapa);
  // Fondo gris claro de Esri: no pide clave y funciona abriendo la página como archivo local.
  const ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/";
  L.tileLayer(ESRI + "World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
    maxZoom: 16, attribution: "Teselas © Esri — Esri, HERE, Garmin, © colaboradores de OpenStreetMap",
  }).addTo(mapa);
  L.tileLayer(ESRI + "World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}", { maxZoom: 16, opacity: 0.75 }).addTo(mapa);
  const renderer = L.svg({ padding: 0.5 });
  const capas = { otra: L.layerGroup().addTo(mapa), ruta: L.layerGroup().addTo(mapa), contenedores: L.layerGroup().addTo(mapa), camion: L.layerGroup().addTo(mapa) };
  const base = MC.contenedores.get("BASE");
  const ll = (id) => { const c = MC.contenedores.get(id); return [c.lat, c.lon]; };
  mapa.setView([base.lat, base.lon], 13);
  let marcas = new Map(); // id -> {marker, el}

  function construirMarcas() {
    capas.contenedores.clearLayers();
    marcas = new Map();
    L.marker([base.lat, base.lon], {
      icon: L.divIcon({ className: "", iconSize: [18, 18], iconAnchor: [9, 9], html: '<div class="base-icono"></div>' }),
      zIndexOffset: 3000, keyboard: false,
    }).addTo(capas.contenedores)
      .on("mouseover", (ev) => MC.tip.mostrar(MC.filasTip("Base · Guadalcacín", [["Salida", J.inicio], ["Vuelta, ya descargado", `antes de las ${J.fin}`]]), ev.originalEvent))
      .on("mouseout", () => MC.tip.ocultar());
    for (const id of dia.filas.con.keys()) {
      const m = L.marker(ll(id), {
        icon: L.divIcon({ className: "", iconSize: [12, 24], iconAnchor: [6, 24], html: `<div class="dep"><span class="dep-cuerpo"><span class="dep-nivel"></span></span><span class="dep-chapa"></span></div>` }),
        keyboard: false, riseOnHover: true,
      }).addTo(capas.contenedores);
      const el = m.getElement().querySelector(".dep");
      m.on("mouseover", (ev) => { MC.tip.mostrar(textoTip(id), ev.originalEvent); resaltarFila(id, true); })
        .on("mousemove", (ev) => MC.tip.mover(ev.originalEvent))
        .on("mouseout", () => { MC.tip.ocultar(); resaltarFila(id, false); });
      marcas.set(id, { marker: m, el });
    }
    limites = L.latLngBounds([...dia.filas.con.keys()].map(ll).concat([[base.lat, base.lon]]));
    encuadrar();
  }

  // Si la pestaña arranca oculta, el mapa mide 0 y el encuadre queda mal: se rehace al mostrarla.
  let limites = null, encuadrado = false;
  function encuadrar() {
    mapa.invalidateSize();
    const caja = document.getElementById("mapa");
    if (!limites || !caja.offsetWidth) return;
    mapa.fitBounds(limites, { paddingTopLeft: [270, 50], paddingBottomRight: [70, 100], animate: false });
    encuadrado = true;
  }

  function pintarMarcas() {
    const k = estado.esc, olv = estado.real && k === "sin" ? olvidados() : new Set();
    marcas.forEach(({ marker, el }, id) => {
      const { nivel, pYa } = nivelDe(id, k);
      const parada = dia.paradas[k].get(id);
      el.className = `dep ${claseEstado(nivel, pYa)} ${k}${parada ? " en-ruta" : ""}${olv.has(id) ? " olvidado" : ""}`;
      el.querySelector(".dep-nivel").style.height = Math.max(0, Math.min(100, nivel)) + "%";
      el.querySelector(".dep-chapa").textContent = parada ? parada.orden : olv.has(id) ? "!" : "";
      marker.setZIndexOffset(parada || olv.has(id) ? 1000 : 0);
    });
  }

  function textoTip(id) {
    const k = estado.esc, c = MC.contenedores.get(id), f = dia.filas[k].get(id), fc = dia.filas.con.get(id);
    const parada = dia.paradas[k].get(id);
    const centro = c.zona_restringida === "si";
    const filas = [["Ubicación", c.ubicacion + (centro ? " · centro, 08:00–11:00" : "")]];
    if (k === "con") {
      filas.push(["Lectura del sensor, 06:00", f.lectura == null ? "no llegó" : fmt.pct(f.lectura, 0)]);
      filas.push(["Nivel estimado", fmt.pct(f.nivel, 0)]);
    } else {
      filas.push(["Nivel estimado (histórico)", fmt.pct(f.nivel, 0)]);
      if (estado.real) filas.push(["Nivel según el sensor", fmt.pct(fc.nivel, 0)]);
      if (f.ultimo_vaciado) filas.push(["Último vaciado", `${f.ultimo_vaciado.slice(8, 10)}/${f.ultimo_vaciado.slice(5, 7)}, hace ${fmt.n(f.dias_desde_vaciado)} días`]);
    }
    filas.push([`Riesgo de desbordar antes del ${siguienteRuta(dia.t)}`, fmt.p(f.p_no)]);
    filas.push(parada
      ? ["Se recoge", `parada ${parada.orden} · ${parada.hora_llegada} · ${kg(parada.kg_esperados)}`]
      : ["Hoy", `puede esperar (riesgo < ${fmt.pct(100 * riesgoMax(k), 0)})`]);
    return MC.filasTip(`${id} · ${c.barrio}`, filas);
  }
  const riesgoMax = (k) => FUENTE[k].resumen.riesgo_max;

  // ---------- rutas ----------
  function centroDe(v) {
    let largo = 0, sitio = v[0];
    for (let j = 1; j < v.length; j++) {
      const d = mapa.distance(v[j - 1], v[j]);
      if (d > largo) { largo = d; sitio = [(v[j - 1][0] + v[j][0]) / 2, (v[j - 1][1] + v[j][1]) / 2]; }
    }
    return sitio;
  }
  const trazado = (v) => [[base.lat, base.lon], ...v.paradas.map((f) => ll(f.contenedor)), [base.lat, base.lon]];

  function dibujarRutas(animar) {
    capas.ruta.clearLayers(); capas.otra.clearLayers();
    const k = estado.esc, viajes = dia.viajes[k];
    if (estado.otra) {
      dia.viajes[otro(k)].forEach((v) => L.polyline(trazado(v), { renderer, className: `ruta-otra ${otro(k)}`, interactive: false }).addTo(capas.otra));
    }
    viajes.forEach((v, i) => {
      const puntos = trazado(v);
      L.polyline(puntos, { renderer, className: "ruta-borde", interactive: false }).addTo(capas.ruta);
      const linea = L.polyline(puntos, { renderer, className: `ruta ${k} v${i + 1}`, interactive: false }).addTo(capas.ruta);
      if (viajes.length > 1) {
        L.marker(centroDe(puntos), {
          icon: L.divIcon({ className: `etiqueta-viaje ${k}`, iconSize: null, html: `V${i + 1}` }),
          interactive: false, keyboard: false, zIndexOffset: 2000,
        }).addTo(capas.ruta);
      }
      const p = linea.getElement();
      if (!animar || MC.reducido || !p) return;
      const L0 = p.getTotalLength();
      p.style.strokeDasharray = `${L0} ${L0}`;
      p.style.strokeDashoffset = L0;
      p.getBoundingClientRect();
      p.style.transition = `stroke-dashoffset 1.2s cubic-bezier(.45,.05,.25,1) ${i * 1.1}s`;
      p.style.strokeDashoffset = 0;
      p.addEventListener("transitionend", () => { p.style.strokeDasharray = ""; p.style.strokeDashoffset = ""; p.style.transition = ""; }, { once: true });
    });
  }

  // ---------- leyenda ----------
  function leyenda() {
    const k = estado.esc, viajes = dia.viajes[k];
    const glifo = (clase, pct, extra = "") => `<span class="dep ${clase} ${extra}" aria-hidden="true"><span class="dep-cuerpo"><span class="dep-nivel" style="height:${pct}%"></span></span></span>`;
    const estados = ESTADOS.map((e, i) => `<div class="fila">${glifo(e.clase, [12, 50, 88, 100][i])}<span>${e.nombre}</span><span class="tenue">${e.texto}</span></div>`).join("");
    const rutas = viajes.map((v, i) => `<div class="fila"><i class="clave clave-${k} v${i + 1}"></i><span>viaje ${i + 1}</span><span class="tenue">${v.paradas.length} paradas</span></div>`).join("");
    const otra = estado.otra ? `<div class="fila"><i class="clave clave-${otro(k)} otra"></i><span>ruta ${NOMBRE_ESC[otro(k)]}</span></div>` : "";
    const olv = estado.real && k === "sin" ? `<div class="fila"><span class="chapa-ley olvidado">!</span><span>en riesgo según el sensor y fuera de la ruta</span></div>` : "";
    $("h-leyenda").innerHTML =
      `<div class="titulo">${k === "con" ? "Nivel medido" : estado.real ? "Nivel según los sensores" : "Nivel estimado"}</div>${estados}` +
      `<div class="titulo">Ruta ${NOMBRE_ESC[k]}</div>${rutas}<div class="fila"><span class="chapa-ley ${k}">1</span><span>orden de la parada</span></div>${otra}${olv}`;
  }

  // ---------- reproductor de la jornada ----------
  function lineaTemporal(hoja, t) {
    const r = P.residuos[t];
    const tramos = [];
    let pos = [base.lat, base.lon], sale = INICIO, viaje = 1, hechos = 0;
    hoja.forEach((f) => {
      const esBase = f.contenedor === "BASE";
      const destino = esBase ? [base.lat, base.lon] : ll(f.contenedor);
      const llega = Math.max(sale, MC.minutos(f.hora_llegada));
      tramos.push({ t0: sale, t1: llega, a: pos, b: destino, viaje, hechos });
      const espera = esBase ? r.min_descarga : r.min_vaciado;
      if (!esBase) hechos += 1;
      tramos.push({ t0: llega, t1: llega + espera, a: destino, b: destino, viaje, hechos, en: f.contenedor, parado: true });
      pos = destino; sale = llega + espera;
      if (esBase) viaje += 1;
    });
    return { tramos, fin: sale, total: hechos, viajes: viaje - 1 };
  }
  function enMomento(lt, min) {
    if (min <= INICIO) return { pos: lt.tramos[0].a, viaje: 1, hechos: 0, fase: "en la base, a punto de salir" };
    for (const s of lt.tramos) {
      if (min >= s.t0 && min <= s.t1) {
        const u = s.t1 > s.t0 ? (min - s.t0) / (s.t1 - s.t0) : 1;
        const pos = [s.a[0] + (s.b[0] - s.a[0]) * u, s.a[1] + (s.b[1] - s.a[1]) * u];
        const fase = s.parado ? (s.en === "BASE" ? "descargando en la base" : `vaciando ${s.en}`) : "en camino";
        return { pos, viaje: s.viaje, hechos: s.hechos + (s.parado && s.en !== "BASE" ? 1 : 0), fase, en: s.parado ? s.en : null };
      }
    }
    return { pos: [base.lat, base.lon], viaje: lt.viajes, hechos: lt.total, fase: "jornada terminada" };
  }
  const boton = $("play"), barraT = $("tiempo"), reloj = $("reloj"), estadoRuta = $("estado-ruta");
  let camion = null, animacion = null;
  function prepararReproductor() {
    parar();
    capas.camion.clearLayers();
    camion = L.marker([base.lat, base.lon], {
      icon: L.divIcon({ className: "", iconSize: [16, 16], iconAnchor: [8, 8], html: `<div class="camion ${estado.esc}"></div>` }),
      zIndexOffset: 4000, keyboard: false, interactive: false,
    }).addTo(capas.camion);
    barraT.min = INICIO;
    barraT.max = Math.ceil(dia.tiempo[estado.esc].fin / 10) * 10 + 10;
    mover(INICIO);
  }
  function mover(min) {
    const k = estado.esc, lt = dia.tiempo[k], e = enMomento(lt, min);
    reloj.textContent = MC.hora(min);
    barraT.value = min;
    barraT.style.setProperty("--avance", `${(100 * (min - barraT.min)) / (barraT.max - barraT.min)}%`);
    camion.setLatLng(e.pos);
    camion.getElement()?.querySelector(".camion").classList.toggle("quieto", min <= INICIO);
    estadoRuta.innerHTML = `<b>Viaje ${e.viaje}</b> · ${e.hechos} de ${lt.total} vaciados · ${e.fase}`;
    marcas.forEach(({ el }, id) => {
      const p = dia.paradas[k].get(id);
      el.classList.toggle("vaciado", !!p && min > INICIO && min >= MC.minutos(p.hora_llegada) + 1);
    });
    document.querySelectorAll("#hoja-tabla tr[data-id]").forEach((tr) => {
      const p = dia.paradas[k].get(tr.dataset.id);
      tr.classList.toggle("hecha", min > INICIO && min >= MC.minutos(p.hora_llegada) + 1 && tr.dataset.id !== e.en);
      tr.classList.toggle("actual", tr.dataset.id === e.en);
    });
  }
  function parar() { if (animacion) cancelAnimationFrame(animacion); animacion = null; boton.classList.remove("sonando"); }
  function reproducir() {
    if (animacion) return parar();
    let min = +barraT.value;
    if (min >= +barraT.max) min = INICIO;
    boton.classList.add("sonando");
    let antes = performance.now();
    const paso = (ahora) => {
      min += (ahora - antes) / 50; antes = ahora;
      if (min >= +barraT.max) { mover(+barraT.max); return parar(); }
      mover(min);
      animacion = requestAnimationFrame(paso);
    };
    animacion = requestAnimationFrame(paso);
  }
  boton.addEventListener("click", reproducir);
  barraT.addEventListener("input", () => { parar(); mover(+barraT.value); });

  // ---------- panel: cabecera e indicadores ----------
  function cabecera() {
    const t = dia.t, r = P.residuos[t];
    const vehiculo = t === "TEX" ? "Camión de textil" : "Furgoneta de aceite";
    $("h-vehiculo").textContent = `${vehiculo} · ${fmt.n(r.carga_util_kg)} kg por viaje · sale de Guadalcacín a las ${J.inicio} y vuelve antes de las ${J.fin}`;
    $("h-fuente").innerHTML = estado.esc === "con"
      ? `<i class="punto con"></i>Nivel de cada contenedor <strong>medido por su sensor</strong> a las 06:00 y corregido con su error (±${fmt.n(P.sensor.error_puntos)} puntos).`
      : `<i class="punto sin"></i>Nivel <strong>estimado con el histórico de recogidas</strong>, sin mirar los sensores.`;
    $("ver-otra-texto").textContent = `Comparar con la ruta ${NOMBRE_ESC[otro(estado.esc)]}`;
    $("ver-real-caja").hidden = estado.esc !== "sin";
  }

  function indicadores() {
    const k = estado.esc, i = ind(k), r = P.residuos[dia.t];
    const segun = FUENTE.sin.resumen.indicadores_segun_sensores[dia.t];
    const desb = k === "con"
      ? `hasta el ${siguienteRuta(dia.t)} · ${fmt.eur(i.coste_desbordes_esperado, 2)}`
      : `según el modelo · <span class="${segun.desbordes_nuevos_esperados > i.desbordes_nuevos_esperados ? "alerta" : ""}">${fmt.n(segun.desbordes_nuevos_esperados, 2)} según los sensores</span>`;
    const fichas = [
      ["Contenedores", fmt.n(i.contenedores), `de ${fmt.n(dia.filas[k].size)} · ${i.viajes} ${i.viajes === 1 ? "viaje" : "viajes"}`],
      ["Kg esperados", kg(i.kg_esperados), `máximo ${kg(r.carga_util_kg)} por viaje`],
      ["Recorrido", fmt.km(i.km), `${duracion(i.horas)} de jornada`],
      ["Vuelta a la base", i.hora_fin, `límite ${J.fin}`],
      ["Coste de la ruta", fmt.eur(i.coste_ruta, 2), `km ${fmt.eur(i.coste_km, 2)} · conductor ${fmt.eur(i.coste_conductor, 2)}`],
      ["Desbordes esperados", fmt.n(i.desbordes_nuevos_esperados, 2), desb],
    ];
    $("h-kpis").innerHTML = fichas.map(([k2, v, s]) => `<div><dt>${k2}</dt><dd>${v}</dd><p>${s}</p></div>`).join("");
  }

  // ---------- panel: viajes y carga ----------
  function viajes() {
    const k = estado.esc, cap = P.residuos[dia.t].carga_util_kg;
    $("h-viajes").innerHTML = dia.viajes[k].map((v) => {
      const b = v.base, centro = v.paradas.filter((f) => f.zona_centro === "sí");
      const lleno = Math.min(100, (100 * b.carga_acumulada_kg) / cap), p95 = Math.min(100, (100 * b.kg_p95_viaje) / cap);
      const textoCentro = centro.length
        ? `<p class="nota-viaje"><span class="marca-centro">centro</span> ${centro.map((f) => `${f.contenedor} a las ${f.hora_llegada}`).join(", ")}: dentro de la ventana, que cierra a las ${J.centro_fin}.</p>` : "";
      return `<div class="viaje">
        <div class="viaje-cabecera"><span class="viaje-nombre"><i class="clave clave-${k} v${v.n}"></i>Viaje ${v.n}</span>
          <span class="viaje-horas">${MC.hora(v.sale)} → ${b.hora_llegada} · ${v.paradas.length} paradas</span></div>
        <div class="carga" role="img" aria-label="Carga esperada ${kg(b.carga_acumulada_kg)} de ${kg(cap)}">
          <i class="${k}" style="width:${lleno}%"></i><b style="left:${p95}%"></b></div>
        <p class="viaje-datos"><strong>${kg(b.carga_acumulada_kg)}</strong> esperados de ${kg(cap)} · peor caso razonable (p95) ${kg(b.kg_p95_viaje)} · probabilidad de que no quepa ${fmt.p(b.prob_no_cabe)}</p>
        ${textoCentro}
      </div>`;
    }).join("");
  }

  // ---------- panel: hoja de ruta ----------
  function hoja() {
    const k = estado.esc;
    const barra = (n) => `<span class="mini-nivel"><i style="width:${Math.max(0, Math.min(100, n))}%"></i></span>${fmt.pct(n, 0)}`;
    let cuerpo = "";
    dia.viajes[k].forEach((v) => {
      cuerpo += `<tr class="viaje-fila"><td colspan="5"><i class="clave clave-${k} v${v.n}"></i>Viaje ${v.n} · sale de la base a las ${MC.hora(v.sale)}</td></tr>`;
      v.paradas.forEach((f) => {
        cuerpo += `<tr data-id="${f.contenedor}"><td class="n orden">${f.orden}</td>
          <td><span class="id">${f.contenedor}</span>${f.zona_centro === "sí" ? '<span class="marca-centro">centro</span>' : ""}<span class="sub">${f.barrio} · ${f.ubicacion}</span></td>
          <td class="n">${f.hora_llegada}</td><td class="n">${kg(f.kg_esperados)}</td><td class="n nivel">${barra(f.nivel_estimado_pct)}</td></tr>`;
      });
      const b = v.base;
      cuerpo += `<tr class="descarga"><td></td><td colspan="4">Descarga en la base a las ${b.hora_llegada} · ${kg(b.carga_acumulada_kg)} esperados</td></tr>`;
    });
    $("hoja-tabla").innerHTML = `<table class="tabla hoja-tabla"><thead><tr><th class="n">#</th><th>Contenedor</th><th class="n">Llegada</th><th class="n">Kg</th><th class="n">Nivel</th></tr></thead><tbody>${cuerpo}</tbody></table>`;
    const apl = ind(k).aplazados;
    $("hoja-aplazados").innerHTML = apl.length
      ? `<strong>Aplazados a la siguiente ruta:</strong> ${apl.join(", ")}. No caben en la jornada o en el vehículo y son los menos urgentes.`
      : `<strong>Aplazados:</strong> ninguno. Todos los contenedores que hay que recoger caben en la jornada y en el vehículo.`;
    $("hoja-tabla").querySelectorAll("tr[data-id]").forEach((tr) => {
      tr.addEventListener("mouseenter", () => resaltarMarca(tr.dataset.id, true));
      tr.addEventListener("mouseleave", () => resaltarMarca(tr.dataset.id, false));
    });
  }
  function resaltarFila(id, si) {
    const tr = $("hoja-tabla").querySelector(`tr[data-id="${id}"]`);
    if (tr) tr.classList.toggle("foco", si);
  }
  function resaltarMarca(id, si) {
    const m = marcas.get(id);
    if (!m) return;
    m.el.classList.toggle("foco", si);
    m.marker.setZIndexOffset(si ? 5000 : dia.paradas[estado.esc].has(id) ? 1000 : 0);
  }

  function descargar() {
    const k = estado.esc, t = dia.t, filas = dia.hojas[k];
    const num = (x, d = 1) => (x == null ? "" : x.toFixed(d).replace(".", ","));
    const columnas = ["orden", "viaje", "contenedor", "barrio", "ubicacion", "hora_llegada", "kg_esperados", "carga_acumulada_kg", "nivel_estimado_pct", "motivo", "zona_centro", "kg_p95_viaje", "margen_kg", "prob_no_cabe_pct"];
    const lineas = [columnas.join(";")];
    filas.forEach((f) => lineas.push([f.orden ?? "", f.viaje, f.contenedor === "BASE" ? "BASE (descarga)" : f.contenedor, f.barrio, f.ubicacion, f.hora_llegada,
      num(f.kg_esperados), num(f.carga_acumulada_kg), num(f.nivel_estimado_pct), f.motivo ?? "", f.zona_centro ?? "",
      num(f.kg_p95_viaje), num(f.margen_kg), f.prob_no_cabe == null ? "" : num(100 * f.prob_no_cabe, 2)].join(";")));
    const aplazados = ["", "", "Aplazados", ind(k).aplazados.join(", ") || "ninguno"];
    lineas.push(aplazados.concat(Array(columnas.length - aplazados.length).fill("")).join(";"));
    const blob = new Blob(["﻿" + lineas.join("\r\n")], { type: "text/csv;charset=utf-8" });
    const enlace = Object.assign(document.createElement("a"), {
      href: URL.createObjectURL(blob),
      download: `hoja_de_ruta_${MC.nombre(t)}_${k}_sensores_${P.general.fecha_plan}.csv`,
    });
    document.body.appendChild(enlace); enlace.click(); enlace.remove();
    setTimeout(() => URL.revokeObjectURL(enlace.href), 1000);
  }
  $("descargar").addEventListener("click", descargar);

  // ---------- panel: las dos rutas juzgadas con los sensores ----------
  function comparacion() {
    const t = dia.t, i1 = FUENTE.con.resumen.indicadores[t], i2 = FUENTE.sin.resumen.indicadores_segun_sensores[t];
    const comp = FUENTE.sin.resumen.comparacion_escenario1[t];
    const filas = [
      { k: "con", nombre: "Con sensores", ruta: i1.coste_ruta, desb: i1.coste_desbordes_esperado, n: i1.desbordes_nuevos_esperados },
      { k: "sin", nombre: "Sin sensores", ruta: i2.coste_ruta, desb: i2.coste_desbordes_esperado, n: i2.desbordes_nuevos_esperados },
    ];
    const max = Math.max(...filas.map((f) => f.ruta + f.desb));
    const barras = filas.map((f) => `<div class="cmp-fila${f.k === estado.esc ? " activa" : ""}">
        <span class="cmp-nombre"><i class="punto ${f.k}"></i>${f.nombre}</span>
        <span class="cmp-barra"><i class="${f.k}" style="width:${(100 * f.ruta) / max}%"></i><i class="desb" style="width:${(100 * f.desb) / max}%"></i></span>
        <span class="cmp-total">${fmt.eur(f.ruta + f.desb, 2)}</span>
        <span class="cmp-detalle">ruta ${fmt.eur(f.ruta, 2)} + ${fmt.n(f.n, 2)} desbordes esperados (${fmt.eur(f.desb, 2)})</span>
      </div>`).join("");
    const lista = (xs) => (xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} y ${xs[xs.length - 1]}`);
    const deja = comp.solo_con_sensores;
    const texto = deja.length
      ? `La ruta sin sensores se deja ${lista(deja.map((id) => `<strong>${id}</strong>`))}: el histórico ${deja.length === 1 ? "lo veía" : "los veía"} por debajo del ${fmt.pct(100 * riesgoMax("sin"), 0)} de riesgo, pero según ${deja.length === 1 ? "su sensor estaba" : "sus sensores estaban"} al ${lista(deja.map((id) => fmt.n(dia.filas.con.get(id).nivel)))} %.`
      : `La ruta sin sensores no se deja ningún contenedor que el sensor viera en riesgo.`;
    const n = comp.solo_sin_sensores.length;
    const extra = n ? ` A cambio recoge ${n === 1 ? "1 contenedor que la ruta con sensores no vacía" : `${n} contenedores que la ruta con sensores no vacía`}.` : "";
    const error = `Error medio del nivel estimado sin sensores frente al sensor: <strong>${fmt.n(comp.error_medio_nivel_vs_sensores, 1)} puntos</strong> en los ${comp.contenedores} contenedores.`;
    $("h-comparacion").innerHTML = `${barras}<div class="cmp-leyenda"><span><i class="ruta-ley"></i>ruta</span><span><i class="desb"></i>desbordes esperados según los sensores</span></div><p>${texto}${extra}</p><p class="tenue">${error}</p>`;
  }

  // ---------- actualizar ----------
  function actualizar({ tipoNuevo = false, animar = true } = {}) {
    if (tipoNuevo || !dia || dia.t !== MC.estado.tipo) { dia = datosDia(MC.estado.tipo); construirMarcas(); }
    document.querySelectorAll("#selector-escenario button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.esc === estado.esc));
    if (estado.esc !== "sin") estado.real = false;
    $("ver-real").checked = estado.real;
    cabecera(); indicadores(); viajes(); hoja(); comparacion();
    pintarMarcas(); dibujarRutas(animar); leyenda(); prepararReproductor();
  }

  document.querySelectorAll("#selector-escenario button").forEach((b) => b.addEventListener("click", () => {
    if (b.dataset.esc === estado.esc) return;
    estado.esc = b.dataset.esc; actualizar();
  }));
  $("ver-otra").addEventListener("change", (ev) => { estado.otra = ev.target.checked; dibujarRutas(false); leyenda(); });
  $("ver-real").addEventListener("change", (ev) => { estado.real = ev.target.checked; pintarMarcas(); leyenda(); });
  MC.alCambiarTipo(() => actualizar({ tipoNuevo: true }));

  MC.herramienta = {
    iniciar() { actualizar({ tipoNuevo: true }); },
    mostrar() { if (encuadrado) mapa.invalidateSize(); else encuadrar(); },
    escenario(k) { if (k !== estado.esc) { estado.esc = k; actualizar(); } },
    parar,
  };
})();
