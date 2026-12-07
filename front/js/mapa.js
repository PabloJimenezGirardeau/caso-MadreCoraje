/* Capítulo 02: el mapa del lunes 23, que cambia con cada paso del relato. */
(function () {
  "use strict";
  const { D, fmt } = MC;
  const J = D.parametros.jornada;
  const INICIO = MC.minutos(J.inicio);

  const mapa = L.map("mapa", { zoomControl: true, scrollWheelZoom: false, attributionControl: true, zoomSnap: 0.25 });
  mapa.zoomControl.setPosition("topright");
  // Fondo gris claro de Esri: no pide clave y funciona abriendo la página como archivo local.
  const ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/";
  L.tileLayer(ESRI + "World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
    maxZoom: 16, attribution: "Teselas © Esri — Esri, HERE, Garmin, © colaboradores de OpenStreetMap",
  }).addTo(mapa);
  L.tileLayer(ESRI + "World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}", { maxZoom: 16, opacity: 0.7 }).addTo(mapa);
  const renderer = L.svg({ padding: 0.5 });

  const capas = { depositos: L.layerGroup().addTo(mapa), rutas: L.layerGroup().addTo(mapa), camiones: L.layerGroup().addTo(mapa) };
  let estado = { tipo: null, paso: null, reproducido: false };
  let marcas = new Map();     // id -> {marker, el}
  let rutas = {};             // con / sin -> {viajes: [[latlng]], lineas: [L.Polyline], linea temporal}
  let camiones = {};

  const base = MC.contenedores.get("BASE");
  mapa.setView([base.lat, base.lon], 13);
  const ll = (id) => { const c = MC.contenedores.get(id); return [c.lat, c.lon]; };

  // ---------- datos del día para un residuo ----------
  function datosDia(t) {
    const e1 = MC.porId(D.escenario1.contenedores.filter((d) => d.tipo === t));
    const e2 = MC.porId(D.escenario2.contenedores.filter((d) => d.tipo === t));
    const hojas = { con: D.escenario1["hoja_de_ruta_" + t], sin: D.escenario2["hoja_de_ruta_" + t] };
    const orden = { con: new Map(), sin: new Map() };
    for (const k of ["con", "sin"]) hojas[k].forEach((f) => f.contenedor !== "BASE" && orden[k].set(f.contenedor, f));
    return { e1, e2, hojas, orden };
  }
  let dia = null;

  // ---------- depósitos ----------
  function icono(id) {
    return L.divIcon({
      className: "", iconSize: [10, 22], iconAnchor: [5, 22],
      html: `<div class="deposito" data-id="${id}"><div class="cuerpo"><div class="nivel"></div></div><span class="chapa con"></span><span class="chapa sin"></span></div>`,
    });
  }

  function construir(t) {
    capas.depositos.clearLayers(); capas.rutas.clearLayers(); capas.camiones.clearLayers();
    marcas = new Map(); rutas = {}; camiones = {};
    dia = datosDia(t);
    L.marker([base.lat, base.lon], {
      icon: L.divIcon({ className: "", iconSize: [16, 16], iconAnchor: [8, 8], html: '<div class="base-icono"></div>' }),
      zIndexOffset: 1000, keyboard: false,
    }).addTo(capas.depositos)
      .on("mouseover", (ev) => MC.tip.mostrar(MC.filasTip("Base · Guadalcacín", [["Salida", J.inicio], ["Descarga", "al llenarse y al final"]]), ev.originalEvent))
      .on("mouseout", () => MC.tip.ocultar());

    const ids = [...dia.e1.keys()];
    mapa.fitBounds(L.latLngBounds(ids.map(ll).concat([[base.lat, base.lon]])), { paddingTopLeft: [40, 90], paddingBottomRight: [40, 90], animate: false });
    ids.forEach((id) => {
      const c = MC.contenedores.get(id);
      const m = L.marker([c.lat, c.lon], { icon: icono(id), keyboard: false, riseOnHover: true }).addTo(capas.depositos);
      const el = m.getElement().querySelector(".deposito");
      m.on("mouseover", (ev) => MC.tip.mostrar(textoTip(id), ev.originalEvent)).on("mouseout", () => MC.tip.ocultar());
      marcas.set(id, { marker: m, el });
    });

    for (const k of ["con", "sin"]) {
      const viajes = [];
      let actual = [[base.lat, base.lon]];
      dia.hojas[k].forEach((f) => {
        if (f.contenedor === "BASE") { actual.push([base.lat, base.lon]); viajes.push(actual); actual = [[base.lat, base.lon]]; }
        else actual.push(ll(f.contenedor));
      });
      rutas[k] = { viajes, lineas: [], tiempo: lineaTemporal(dia.hojas[k], t) };
      camiones[k] = L.marker([base.lat, base.lon], {
        icon: L.divIcon({ className: "", iconSize: [14, 14], iconAnchor: [7, 7], html: `<div class="camion ${k}"></div>` }),
        zIndexOffset: 2000, keyboard: false, interactive: false,
      });
    }
    const fin = Math.max(rutas.con.tiempo.fin, rutas.sin.tiempo.fin);
    const tiempo = document.getElementById("tiempo");
    tiempo.min = INICIO; tiempo.max = Math.ceil(fin / 10) * 10 + 10; tiempo.value = INICIO;
  }

  function textoTip(id) {
    const a = dia.e1.get(id), b = dia.e2.get(id), c = MC.contenedores.get(id);
    const oc = dia.orden.con.get(id), os = dia.orden.sin.get(id);
    return MC.filasTip(`${id} · ${c.barrio}`, [
      ["Ubicación", c.ubicacion + (c.zona_restringida === "si" ? " (centro)" : "")],
      ["Lectura del sensor, 06:00", a.lectura == null ? "sin lectura" : fmt.pct(a.lectura, 0)],
      ["Nivel estimado con sensor", fmt.pct(a.nivel, 0)],
      ["Nivel estimado sin sensor", fmt.pct(b.nivel, 0)],
      ["Riesgo de desbordar (con / sin)", `${fmt.p(a.p_evitable)} / ${fmt.p(b.p_evitable)}`],
      ["Ruta con sensores", oc ? `parada ${oc.orden}, ${oc.hora_llegada}` : "no se recoge"],
      ["Ruta sin sensores", os ? `parada ${os.orden}, ${os.hora_llegada}` : "no se recoge"],
    ]);
  }

  // ---------- línea temporal de cada vehículo ----------
  function lineaTemporal(hoja, t) {
    const r = D.parametros.residuos[t];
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
    if (min <= INICIO) return { pos: lt.tramos[0].a, viaje: 1, hechos: 0, fase: "en la base" };
    for (const s of lt.tramos) {
      if (min >= s.t0 && min <= s.t1) {
        const u = s.t1 > s.t0 ? (min - s.t0) / (s.t1 - s.t0) : 1;
        const pos = [s.a[0] + (s.b[0] - s.a[0]) * u, s.a[1] + (s.b[1] - s.a[1]) * u];
        const fase = s.parado ? (s.en === "BASE" ? "descargando" : `vaciando ${s.en}`) : "en camino";
        return { pos, viaje: s.viaje, hechos: s.hechos + (s.parado && s.en !== "BASE" ? 1 : 0), fase };
      }
    }
    return { pos: [base.lat, base.lon], viaje: lt.viajes, hechos: lt.total, fase: "de vuelta" };
  }

  // ---------- dibujo de rutas ----------
  function dibujarRuta(k, animar, atenuada) {
    if (rutas[k].lineas.length) {
      rutas[k].lineas.forEach((l) => l.getElement() && l.getElement().classList.toggle("atenuada", !!atenuada));
      rutas[k].etiquetas.forEach((m) => m.getElement() && m.getElement().classList.toggle("atenuada", !!atenuada));
      return;
    }
    rutas[k].etiquetas = [];
    rutas[k].viajes.forEach((v, i) => {
      const linea = L.polyline(v, { renderer, className: `ruta ${k} v${i + 1}${atenuada ? " atenuada" : ""}`, interactive: false }).addTo(capas.rutas);
      rutas[k].lineas.push(linea);
      if (rutas[k].viajes.length > 1) {
        // V1, V2… a mitad del tramo más largo del viaje, donde no tapa ningún contenedor
        let largo = 0, sitio = v[0];
        for (let j = 1; j < v.length; j++) {
          const d = mapa.distance(v[j - 1], v[j]);
          if (d > largo) { largo = d; sitio = [(v[j - 1][0] + v[j][0]) / 2, (v[j - 1][1] + v[j][1]) / 2]; }
        }
        const etiqueta = L.marker(sitio, {
          icon: L.divIcon({ className: `etiqueta-viaje ${k}${atenuada ? " atenuada" : ""}`, iconSize: null, html: `V${i + 1}` }),
          interactive: false, keyboard: false, zIndexOffset: 1000,
        }).addTo(capas.rutas);
        rutas[k].etiquetas.push(etiqueta);
      }
      const p = linea.getElement();
      if (!animar || MC.reducido || !p) return;
      const L0 = p.getTotalLength();
      p.style.strokeDasharray = `${L0} ${L0}`;
      p.style.strokeDashoffset = L0;
      p.getBoundingClientRect();
      p.style.transition = `stroke-dashoffset ${1.6}s cubic-bezier(.45,.05,.25,1) ${i * 1.5}s`;
      p.style.strokeDashoffset = 0;
      p.addEventListener("transitionend", () => { p.style.strokeDasharray = ""; p.style.strokeDashoffset = ""; p.style.transition = ""; }, { once: true });
    });
  }
  function quitarRuta(k) {
    rutas[k].lineas.concat(rutas[k].etiquetas || []).forEach((l) => capas.rutas.removeLayer(l));
    rutas[k].lineas = []; rutas[k].etiquetas = [];
  }
  const claves = (k) => rutas[k].viajes.map((_, i) => `<i class="clave clave-${k} v${i + 1}"></i><span>viaje ${i + 1}</span>`);

  // ---------- estado de los depósitos ----------
  function pintarDepositos(opciones) {
    const { nivel = "con", tenue = () => false, riesgo = () => false, desbordado = () => false, chapas = {} } = opciones;
    marcas.forEach(({ el }, id) => {
      const fila = nivel === "con" ? dia.e1.get(id) : dia.e2.get(id);
      const v = Math.max(0, Math.min(100, fila.nivel));
      el.querySelector(".nivel").style.height = v + "%";
      el.classList.toggle("lleno", v >= 90);
      el.classList.toggle("desbordado", desbordado(id));
      el.classList.toggle("tenue", tenue(id));
      el.classList.toggle("riesgo", riesgo(id));
      el.classList.remove("vaciado");
      for (const k of ["con", "sin"]) {
        const ch = el.querySelector(".chapa." + k);
        const o = chapas[k] && dia.orden[k].get(id);
        ch.textContent = o ? o.orden : "";
        ch.classList.toggle("ver", !!o);
        const solo = chapas.con && chapas.sin && o && !dia.orden[k === "con" ? "sin" : "con"].get(id);
        ch.classList.toggle("solo-" + k, !!solo);
      }
    });
  }

  const recoge = (k) => (id) => dia.orden[k].has(id);
  const yaLleno = (id) => dia.e1.get(id).p_ya > 0.5;

  // ---------- leyenda ----------
  function leyenda(filas) {
    document.getElementById("leyenda-mapa").innerHTML = filas.map((f) => (f.titulo ? `<div class="titulo">${f.titulo}</div>` : `<div class="fila">${f}</div>`)).join("");
  }
  const mini = (pct, cls = "") => `<span class="deposito ${cls}" style="display:inline-block;transform:scale(.8)"><span class="cuerpo" style="display:block"><span class="nivel" style="display:block;height:${pct}%"></span></span></span>`;

  // ---------- pasos ----------
  const PASOS = {
    lecturas() {
      quitarRuta("con"); quitarRuta("sin"); parar(); capas.camiones.clearLayers();
      pintarDepositos({ nivel: "con" });
      leyenda([{ titulo: "Nivel estimado · 06:00" }, `${mini(20)} ${mini(55)} ${mini(95, "lleno")} <span>de vacío a lleno</span>`]);
    },
    riesgo() {
      quitarRuta("con"); quitarRuta("sin"); parar(); capas.camiones.clearLayers();
      pintarDepositos({ nivel: "con", tenue: (id) => !recoge("con")(id), riesgo: recoge("con"), desbordado: yaLleno });
      leyenda([{ titulo: "Riesgo > 7 %" }, `${mini(80, "riesgo")} <span>se recoge</span>`, `${mini(100, "desbordado")} <span>ya lleno o desbordado</span>`, `${mini(40, "tenue")} <span>puede esperar</span>`]);
    },
    "ruta-con"(animar) {
      quitarRuta("sin"); parar(); capas.camiones.clearLayers();
      dibujarRuta("con", animar, false);
      pintarDepositos({ nivel: "con", tenue: (id) => !recoge("con")(id), desbordado: yaLleno, chapas: { con: true } });
      leyenda([{ titulo: "Con sensores" }, ...claves("con"), `<span class="chapa-ley con">1</span><span>orden de la parada</span>`]);
    },
    "ruta-sin"(animar) {
      parar(); capas.camiones.clearLayers();
      dibujarRuta("con", false, true);
      dibujarRuta("sin", animar, false);
      pintarDepositos({ nivel: "sin", tenue: (id) => !recoge("con")(id) && !recoge("sin")(id), chapas: { sin: true, con: false } });
      leyenda([{ titulo: "Sin sensores · nivel estimado" }, ...claves("sin"), `<i class="clave clave-con" style="opacity:.35"></i><span>ruta con sensores</span>`]);
    },
    juicio() {
      parar(); capas.camiones.clearLayers();
      dibujarRuta("con", false, false); dibujarRuta("sin", false, false);
      const olvidado = (id) => recoge("con")(id) && !recoge("sin")(id);
      pintarDepositos({ nivel: "con", tenue: (id) => !recoge("con")(id) && !recoge("sin")(id), riesgo: olvidado, desbordado: (id) => olvidado(id) && dia.e1.get(id).nivel >= 85, chapas: { con: true, sin: true } });
      leyenda([{ titulo: "Nivel estimado con sensores" }, `<i class="clave clave-con"></i><span>con sensores</span>`, `<i class="clave clave-sin"></i><span>sin sensores</span>`, `${mini(90, "riesgo desbordado")} <span>lo deja la ruta sin sensores</span>`]);
    },
    reproducir() {
      dibujarRuta("con", false, false); dibujarRuta("sin", false, false);
      pintarDepositos({ nivel: "con", tenue: (id) => !recoge("con")(id) && !recoge("sin")(id), chapas: { con: true, sin: true } });
      camiones.con.addTo(capas.camiones); camiones.sin.addTo(capas.camiones);
      leyenda([{ titulo: "La mañana del 23" }, `<i class="clave clave-con"></i><span>con sensores</span>`, `<i class="clave clave-sin"></i><span>sin sensores</span>`, `${mini(0)} <span>ya vaciado</span>`]);
      mover(+document.getElementById("tiempo").value);
      if (!estado.reproducido && !MC.reducido) { estado.reproducido = true; reproducir(); }
    },
  };

  // ---------- reproductor ----------
  const boton = document.getElementById("play"), barraT = document.getElementById("tiempo");
  const reloj = document.getElementById("reloj"), estadoRuta = document.getElementById("estado-ruta");
  let animacion = null;
  function mover(min) {
    reloj.textContent = MC.hora(min);
    barraT.value = min;
    const lineas = [];
    for (const k of ["con", "sin"]) {
      const e = enMomento(rutas[k].tiempo, min);
      camiones[k].setLatLng(e.pos);
      lineas.push(`<span><i class="clave clave-${k}"></i>${e.hechos}/${rutas[k].tiempo.total} · ${e.fase}</span>`);
    }
    estadoRuta.innerHTML = lineas.join("");
    marcas.forEach(({ el }, id) => {
      const llega = ["con", "sin"].map((k) => dia.orden[k].get(id)).filter(Boolean).map((f) => MC.minutos(f.hora_llegada));
      el.classList.toggle("vaciado", llega.length > 0 && min >= Math.min(...llega) + 1);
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
      min += (ahora - antes) / 55; antes = ahora;
      if (min >= +barraT.max) { mover(+barraT.max); return parar(); }
      mover(min);
      animacion = requestAnimationFrame(paso);
    };
    animacion = requestAnimationFrame(paso);
  }
  boton.addEventListener("click", reproducir);
  barraT.addEventListener("input", () => { parar(); mover(+barraT.value); });

  // ---------- API ----------
  MC.mapa = {
    paso(nombre, animar = true) {
      if (!nombre || !PASOS[nombre]) return;
      if (estado.tipo !== MC.estado.tipo) { construir(MC.estado.tipo); estado.tipo = MC.estado.tipo; estado.reproducido = false; }
      const anterior = estado.paso;
      estado.paso = nombre;
      document.getElementById("reproductor").classList.toggle("ver", nombre === "reproducir");
      if (nombre !== "reproducir") { mover(INICIO); }
      PASOS[nombre](animar && anterior !== nombre);
    },
    tamano() { mapa.invalidateSize(); },
  };
  MC.alCambiarTipo(() => {
    parar();
    construir(MC.estado.tipo); estado.tipo = MC.estado.tipo; estado.reproducido = false;
    const p = estado.paso || "lecturas"; estado.paso = null; MC.mapa.paso(p, true);
  });
})();
