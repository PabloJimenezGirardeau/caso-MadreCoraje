/* Piezas comunes: datos, formatos en español, estado del residuo, tooltip y figuras. */
(function () {
  "use strict";
  const D = window.DATOS;
  const MC = (window.MC = { D });

  // ---------- formatos ----------
  const loc = d3.formatLocale({ decimal: ",", thousands: ".", grouping: [3], currency: ["", " €"] });
  const NB = " ";
  const MENOS = "−";
  const f0 = loc.format(",.0f"), f1 = loc.format(",.1f"), f2 = loc.format(",.2f");
  const conSigno = (s, x) => (x < 0 ? MENOS + s.replace("-", "") : x > 0 ? "+" + s : s);
  MC.fmt = {
    n: (x, d = 0) => (d === 0 ? f0(x) : d === 1 ? f1(x) : f2(x)).replace("-", MENOS),
    eur: (x, d = 0) => (d === 0 ? f0(x) : d === 1 ? f1(x) : f2(x)).replace("-", MENOS) + NB + "€",
    eurSigno: (x, d = 0) => conSigno(d === 0 ? f0(Math.abs(x)) : f2(Math.abs(x)), Math.round(x * 10 ** d) / 10 ** d) + NB + "€",
    pct: (x, d = 1) => (d === 0 ? f0(x) : f1(x)) + NB + "%",
    km: (x) => f1(x) + NB + "km",
    p: (x) => (x < 0.001 ? "<" + NB + "0,1" : f1(100 * x)) + NB + "%",
  };
  const fmt = MC.fmt;

  // ---------- utilidades ----------
  MC.minutos = (hhmm) => { const [h, m] = hhmm.split(":").map(Number); return h * 60 + m; };
  MC.hora = (min) => `${String(Math.floor(min / 60)).padStart(2, "0")}:${String(Math.round(min % 60)).padStart(2, "0")}`;
  MC.porId = (filas) => new Map(filas.map((f) => [f.id, f]));
  MC.lista = (v) => (Array.isArray(v) ? v : typeof v === "string" ? v.replace(/[\[\]']/g, "").split(",").map((s) => s.trim()).filter(Boolean) : []);
  MC.reducido = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  MC.nombre = (t) => D.parametros.residuos[t].nombre;
  MC.contenedores = MC.porId(D.contenedores);
  MC.politicas = (t) => D.simulacion.resumen_politicas.filter((r) => r.tipo === t);
  MC.politica = (t, nombre) => MC.politicas(t).find((r) => r.politica === nombre);

  // ---------- estado: residuo elegido ----------
  const oyentes = [];
  MC.estado = { tipo: "TEX" };
  MC.alCambiarTipo = (fn) => oyentes.push(fn);
  MC.ponerTipo = (t) => {
    if (t === MC.estado.tipo) return;
    MC.estado.tipo = t;
    document.querySelectorAll(".residuo button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.tipo === t));
    oyentes.forEach((fn) => fn(t));
  };

  // ---------- tooltip ----------
  const tip = document.getElementById("tooltip");
  MC.tip = {
    mostrar(html, ev) { tip.innerHTML = html; tip.hidden = false; this.mover(ev); },
    mover(ev) {
      if (!ev) return;
      const x = ev.clientX ?? 0, y = ev.clientY ?? 0, r = tip.getBoundingClientRect();
      let left = x + 14, top = y + 14;
      if (left + r.width > window.innerWidth - 8) left = x - r.width - 14;
      if (top + r.height > window.innerHeight - 8) top = y - r.height - 14;
      tip.style.left = left + "px"; tip.style.top = top + "px";
    },
    ocultar() { tip.hidden = true; },
  };
  MC.filasTip = (titulo, filas) =>
    `<b>${titulo}</b>` + filas.filter(Boolean).map(([k, v]) => `<div class="t-fila"><span>${k}</span><span>${v}</span></div>`).join("");

  // ---------- figuras: dibujo, tabla y redibujo ----------
  const figuras = [];
  MC.figura = function (id, { dibujar, tabla, alto }) {
    const fig = document.getElementById(id);
    const lienzo = fig.querySelector(".lienzo");
    const cap = fig.querySelector("figcaption");
    let enTabla = false;
    let boton = null;
    if (tabla && cap) {
      boton = document.createElement("button");
      boton.type = "button"; boton.className = "ver-tabla"; boton.textContent = "Ver tabla";
      boton.addEventListener("click", () => { enTabla = !enTabla; boton.textContent = enTabla ? "Ver gráfico" : "Ver tabla"; pintar(false); });
      cap.appendChild(boton);
    }
    function pintar(animar) {
      lienzo.innerHTML = "";
      if (enTabla) { lienzo.appendChild(MC.tabla(tabla(MC.estado.tipo), true)); return; }
      const ancho = Math.max(280, lienzo.clientWidth || fig.clientWidth);
      const svg = d3.select(lienzo).append("svg").attr("viewBox", `0 0 ${ancho} ${alto}`).attr("width", ancho).attr("height", alto);
      dibujar(svg, ancho, alto, MC.estado.tipo, animar && !MC.reducido, lienzo);
    }
    const f = { pintar, fig, visto: false };
    figuras.push(f);
    return f;
  };
  MC.repintar = (animar) => figuras.forEach((f) => f.pintar(animar));
  MC.figuraDe = (el) => figuras.find((f) => f.fig === el);
  let espera;
  window.addEventListener("resize", () => { clearTimeout(espera); espera = setTimeout(() => MC.repintar(false), 150); });
  MC.alCambiarTipo(() => MC.repintar(true));

  MC.tabla = function ({ columnas, filas }, envolver) {
    const t = document.createElement("table");
    t.className = "tabla";
    t.innerHTML =
      "<thead><tr>" + columnas.map((c) => `<th class="${c.n ? "n" : ""}">${c.t}</th>`).join("") + "</tr></thead><tbody>" +
      filas.map((f) => "<tr>" + columnas.map((c) => `<td class="${c.n ? "n" : ""}">${c.f ? c.f(f) : f[c.k]}</td>`).join("") + "</tr>").join("") +
      "</tbody>";
    if (!envolver) return t;
    const d = document.createElement("div"); d.className = "tabla-vista"; d.appendChild(t); return d;
  };

  // ---------- ejes con el estilo de la página ----------
  MC.ejeY = (g, y, ancho, ticks, formato) => {
    g.attr("class", "rejilla").selectAll("line").data(y.ticks(ticks)).join("line")
      .attr("x1", 0).attr("x2", ancho).attr("y1", (d) => y(d)).attr("y2", (d) => y(d));
  };
  MC.textoEje = (g, y, ticks, formato, x = -8) => {
    g.attr("class", "eje").selectAll("text").data(y.ticks(ticks)).join("text")
      .attr("x", x).attr("y", (d) => y(d)).attr("dy", "0.32em").attr("text-anchor", "end").text(formato);
  };

  // ---------- nombres de parámetros de la sensibilidad ----------
  MC.parametro = {
    coste_desborde_factor: { nombre: "Coste del desborde", valor: (v, t) => fmt.eur(v * D.parametros.residuos[t].coste_desborde_eur) },
    riesgo_max: { nombre: "Umbral de riesgo", valor: (v) => fmt.pct(100 * v, 0) },
    sigma_sensor: { nombre: "Error del sensor", valor: (v) => `σ${NB}=${NB}${fmt.n(v)}` },
    duracion_rachas_dias: { nombre: "Duración de las rachas", valor: (v) => `${fmt.n(v)}${NB}días` },
    fin_de_semana: { nombre: "Efecto del fin de semana", valor: (v) => (v === 1 ? "sin efecto" : `×${fmt.n(v, 1)}`) },
    lecturas_perdidas: { nombre: "Lecturas perdidas", valor: (v) => fmt.pct(100 * v, 0) },
  };
})();
