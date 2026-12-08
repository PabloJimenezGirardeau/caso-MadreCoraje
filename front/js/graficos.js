/* Gráficos de los capítulos 01, 03 y 04 (D3). */
(function () {
  "use strict";
  const { D, fmt } = MC;
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const C = {};
  const colores = () => Object.assign(C, {
    tinta: css("--tinta"), tinta2: css("--tinta-2"), tinta3: css("--tinta-3"), regla: css("--regla"), rejilla: css("--rejilla"),
    papel: css("--papel"), sin: css("--sin"), con: css("--con"), desborde: css("--desborde"), fijas: css("--fijas"),
  });
  const T = (sel, ms, i = 0, paso = 0) => sel.transition().duration(ms).delay(i * paso).ease(d3.easeCubicOut);

  // Barra con el extremo de datos redondeado (4 px) y la base recta.
  function barraV(x, y0, ancho, alto, r = 3) {
    if (alto <= 0) return "";
    r = Math.min(r, ancho / 2, alto);
    const y = y0 - alto;
    return `M${x},${y0}V${y + r}Q${x},${y} ${x + r},${y}H${x + ancho - r}Q${x + ancho},${y} ${x + ancho},${y + r}V${y0}Z`;
  }
  function barraH(x0, x1, y, alto, r = 3) {
    const izq = Math.min(x0, x1), der = Math.max(x0, x1), w = der - izq;
    if (w <= 0) return "";
    r = Math.min(r, alto / 2, w);
    if (x1 >= x0) return `M${izq},${y}H${der - r}Q${der},${y} ${der},${y + r}V${y + alto - r}Q${der},${y + alto} ${der - r},${y + alto}H${izq}Z`;
    return `M${der},${y}H${izq + r}Q${izq},${y} ${izq},${y + r}V${y + alto - r}Q${izq},${y + alto} ${izq + r},${y + alto}H${der}Z`;
  }
  MC.barraH = barraH;

  // ---------------------------------------------------------------- 01 · desbordes por contenedor
  MC.figura("g-desbordes", {
    alto: 360,
    tabla: (t) => ({
      columnas: [
        { t: "Contenedor", k: "id" }, { t: "Barrio", k: "barrio" }, { t: "Ubicación", k: "ubicacion" },
        { t: "Visitas", k: "visitas", n: 1 }, { t: "Desbordes", k: "desbordes", n: 1 }, { t: "Casi vacíos", k: "casi_vacios", n: 1 },
      ],
      filas: D.diagnostico.contenedores.filter((d) => d.tipo === t).sort((a, b) => b.desbordes - a.desbordes),
    }),
    dibujar(svg, W, H, t, animar) {
      colores();
      const des = D.diagnostico.resumen.desequilibrio[t];
      const peores = new Set(des.peores);
      const filas = D.diagnostico.contenedores.filter((d) => d.tipo === t).sort((a, b) => b.desbordes - a.desbordes || b.visitas - a.visitas);
      const m = { t: 56, r: 8, b: 28, l: 34 };
      const w = W - m.l - m.r, h = H - m.t - m.b;
      const x = d3.scaleBand().domain(filas.map((d) => d.id)).range([0, w]).paddingInner(0.2);
      const y = d3.scaleLinear().domain([0, d3.max(filas, (d) => d.desbordes) || 1]).nice().range([h, 0]);
      const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);
      MC.ejeY(g.append("g"), y, w, 4);
      MC.textoEje(g.append("g"), y, 4, (d) => fmt.n(d));
      const bw = Math.min(24, x.bandwidth());
      const barras = g.append("g").selectAll("path").data(filas).join("path")
        .attr("fill", (d) => (peores.has(d.id) ? C.tinta : C.regla))
        .attr("d", (d) => barraV(x(d.id) + (x.bandwidth() - bw) / 2, h, bw, animar ? 0 : h - y(d.desbordes)));
      if (animar) T(barras, 700, 0).delay((d, i) => i * 12).attr("d", (d) => barraV(x(d.id) + (x.bandwidth() - bw) / 2, h, bw, h - y(d.desbordes)));
      g.append("line").attr("class", "cero").attr("x1", 0).attr("x2", w).attr("y1", h).attr("y2", h);
      // marcas de los que no desbordan nunca
      const ceros = filas.filter((d) => d.desbordes === 0);
      g.append("g").selectAll("circle").data(ceros).join("circle")
        .attr("cx", (d) => x(d.id) + x.bandwidth() / 2).attr("cy", h - 4).attr("r", 2).attr("fill", C.tinta3);
      // zonas de interacción (más grandes que la barra)
      g.append("g").selectAll("rect").data(filas).join("rect")
        .attr("x", (d) => x(d.id)).attr("width", x.step()).attr("y", 0).attr("height", h).attr("fill", "transparent")
        .on("mousemove", (ev, d) => MC.tip.mostrar(MC.filasTip(`${d.id} · ${d.barrio}`, [
          ["Ubicación", d.ubicacion], ["Visitas en 2025", fmt.n(d.visitas)], ["Desbordado al llegar", fmt.n(d.desbordes)],
          ["Casi vacío al llegar", fmt.n(d.casi_vacios)], ["Llenado medio", fmt.pct(100 * d.llenado_medio, 0)],
        ]), ev))
        .on("mouseleave", () => MC.tip.ocultar());
      // anotaciones: llave sobre los peores y sobre los que nunca desbordan
      const n = des.peores.length;
      const xa0 = x(filas[0].id), xa1 = x(filas[n - 1].id) + x.bandwidth();
      const ya = Math.max(y(filas[0].desbordes) - 14, 0); // sin pisar la etiqueta del eje
      const llave = (x0, x1, yy) => `M${x0},${yy + 6}V${yy}H${x1}V${yy + 6}`;
      g.append("path").attr("class", "guia").attr("d", llave(xa0, xa1, ya));
      g.append("text").attr("class", "anotacion fuerte").attr("x", xa0).attr("y", ya - 26).text(`${n} contenedores`);
      g.append("text").attr("class", "anotacion").attr("x", xa0).attr("y", ya - 10).text(`${fmt.pct(des.pct_desbordes_de_los_peores, 0)} de los desbordes`);
      if (ceros.length) {
        const xb0 = x(ceros[0].id), xb1 = x(ceros[ceros.length - 1].id) + x.bandwidth();
        const yb = h - 34;
        g.append("path").attr("class", "guia").attr("d", llave(xb0, xb1, yb));
        g.append("text").attr("class", "anotacion fuerte").attr("x", xb1).attr("y", yb - 26).attr("text-anchor", "end").text(`${ceros.length} sin ningún desborde`);
        g.append("text").attr("class", "anotacion").attr("x", xb1).attr("y", yb - 10).attr("text-anchor", "end").text(`y el ${fmt.pct(des.sin_desbordes_pct_visitas, 0)} de las visitas`);
      }
      g.append("text").attr("class", "eje").attr("x", -m.l).attr("y", -m.t + 12).style("font-size", "11px").style("fill", C.tinta3).text("desbordes en el año");
    },
  });

  // ---------------------------------------------------------------- 01 · mes a mes
  const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
  MC.figura("g-meses", {
    alto: 260,
    tabla: (t) => ({
      columnas: [
        { t: "Mes", f: (d) => MESES[d.mes - 1] }, { t: "Visitas", k: "visitas", n: 1 },
        { t: "Desbordado", f: (d) => fmt.pct((100 * d.desbordes) / d.visitas), n: 1 },
        { t: "Casi vacío", f: (d) => fmt.pct((100 * d.casi_vacios) / d.visitas), n: 1 },
      ],
      filas: D.diagnostico.meses.filter((d) => d.tipo === t),
    }),
    dibujar(svg, W, H, t, animar) {
      colores();
      const filas = D.diagnostico.meses.filter((d) => d.tipo === t).sort((a, b) => a.mes - b.mes);
      const series = [
        { k: "desbordes", nombre: "Desbordado", color: C.desborde },
        { k: "casi_vacios", nombre: "Casi vacío", color: C.tinta3 },
      ].map((s) => ({ ...s, puntos: filas.map((d) => ({ mes: d.mes, v: (100 * d[s.k]) / d.visitas, d })) }));
      const m = { t: 16, r: 110, b: 28, l: 40 };
      const w = W - m.l - m.r, h = H - m.t - m.b;
      const x = d3.scalePoint().domain(d3.range(1, 13)).range([0, w]).padding(0.3);
      const y = d3.scaleLinear().domain([0, d3.max(series.flatMap((s) => s.puntos), (p) => p.v)]).nice().range([h, 0]);
      const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);
      // verano sombreado
      g.append("rect").attr("x", x(7) - x.step() / 2).attr("width", x.step() * 3).attr("y", 0).attr("height", h).attr("fill", C.rejilla).attr("opacity", 0.5);
      g.append("text").attr("class", "anotacion").attr("x", x(8)).attr("y", 12).attr("text-anchor", "middle").text("verano");
      MC.ejeY(g.append("g"), y, w, 4);
      MC.textoEje(g.append("g"), y, 4, (d) => fmt.pct(d, 0));
      g.append("g").attr("class", "eje").selectAll("text").data(d3.range(1, 13)).join("text")
        .attr("x", (d) => x(d)).attr("y", h + 18).attr("text-anchor", "middle").text((d) => MESES[d - 1]);
      g.append("line").attr("class", "cero").attr("x1", 0).attr("x2", w).attr("y1", h).attr("y2", h);
      const linea = d3.line().x((p) => x(p.mes)).y((p) => y(p.v)).curve(d3.curveMonotoneX);
      series.forEach((s, i) => {
        const path = g.append("path").attr("fill", "none").attr("stroke", s.color).attr("stroke-width", 2).attr("stroke-linecap", "round").attr("stroke-linejoin", "round").attr("d", linea(s.puntos));
        if (animar) {
          const L = path.node().getTotalLength();
          path.attr("stroke-dasharray", `${L} ${L}`).attr("stroke-dashoffset", L);
          T(path, 1400, i, 250).attr("stroke-dashoffset", 0).on("end", () => path.attr("stroke-dasharray", null));
        }
        g.append("g").selectAll("circle").data(s.puntos).join("circle")
          .attr("cx", (p) => x(p.mes)).attr("cy", (p) => y(p.v)).attr("r", 4).attr("fill", s.color).attr("stroke", C.papel).attr("stroke-width", 2);
        const u = s.puntos[s.puntos.length - 1];
        g.append("text").attr("class", "anotacion").attr("x", w + 12).attr("y", y(u.v)).attr("dy", "0.32em").text(`${s.nombre} · ${fmt.pct(u.v, 0)}`);
      });
      // separar etiquetas finales si chocan
      const etiquetas = g.selectAll("text.anotacion").filter(function () { return +this.getAttribute("x") === w + 12; }).nodes();
      if (etiquetas.length === 2) {
        const [a, b] = etiquetas.map((n) => +n.getAttribute("y"));
        if (Math.abs(a - b) < 14) { const mid = (a + b) / 2; etiquetas[0].setAttribute("y", mid + (a <= b ? -8 : 8)); etiquetas[1].setAttribute("y", mid + (a <= b ? 8 : -8)); }
      }
      g.append("g").selectAll("rect").data(filas).join("rect")
        .attr("x", (d) => x(d.mes) - x.step() / 2).attr("width", x.step()).attr("y", 0).attr("height", h).attr("fill", "transparent")
        .on("mousemove", (ev, d) => MC.tip.mostrar(MC.filasTip(MESES[d.mes - 1], [
          ["Visitas", fmt.n(d.visitas)], ["Desbordado al llegar", fmt.pct((100 * d.desbordes) / d.visitas)], ["Casi vacío al llegar", fmt.pct((100 * d.casi_vacios) / d.visitas)],
        ]), ev))
        .on("mouseleave", () => MC.tip.ocultar());
    },
  });

  // ---------------------------------------------------------------- 03 · coste por política
  const ORDEN = ["rutas fijas", "sin sensores", "sensores en el 10 %", "sensores en el 25 %", "sensores en el 50 %", "sensores en el 75 %", "con sensores"];
  const etiquetaPolitica = (p, n) => (p === "con sensores" ? `Sensores en todos (${n})` : p.startsWith("sensores en el") ? `Sensores en el ${p.slice(15)} (${n})` : p[0].toUpperCase() + p.slice(1));
  const colorPolitica = (p) => (p === "rutas fijas" ? C.fijas : p === "sin sensores" ? C.sin : C.con);
  MC.etiquetaPolitica = etiquetaPolitica;

  MC.figura("g-politicas", {
    alto: 330,
    tabla: (t) => ({
      columnas: [
        { t: "Política", f: (d) => etiquetaPolitica(d.politica, d.sensores) },
        { t: "Ruta", f: (d) => fmt.eur(d.coste_ruta), n: 1 }, { t: "Desbordes", f: (d) => fmt.eur(d.coste_desbordes), n: 1 },
        { t: "Sensores", f: (d) => fmt.eur(d.coste_sensores), n: 1 }, { t: "Total", f: (d) => fmt.eur(d.coste_total), n: 1 },
        { t: "Desbordes/año", f: (d) => fmt.n(d.desbordes, 1), n: 1 },
      ],
      filas: ORDEN.map((p) => MC.politica(t, p)),
    }),
    dibujar(svg, W, H, t, animar) {
      colores();
      const filas = ORDEN.map((p) => MC.politica(t, p));
      const elegida = D.simulacion.decision[t].politica;
      const m = { t: 8, r: 76, b: 28, l: 168 };
      const w = W - m.l - m.r, h = H - m.t - m.b;
      const y = d3.scaleBand().domain(ORDEN).range([0, h]).padding(0.3);
      const x = d3.scaleLinear().domain([d3.min(filas, (d) => d.coste_total_p5) * 0.92, d3.max(filas, (d) => d.coste_total_p95) * 1.02]).nice().range([0, w]);
      const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);
      g.append("g").attr("class", "rejilla").selectAll("line").data(x.ticks(5)).join("line").attr("x1", x).attr("x2", x).attr("y1", 0).attr("y2", h);
      g.append("g").attr("class", "eje").selectAll("text").data(x.ticks(5)).join("text").attr("x", x).attr("y", h + 18).attr("text-anchor", "middle").text((d) => fmt.eur(d));
      const fila = g.append("g").selectAll("g").data(filas).join("g").attr("transform", (d) => `translate(0,${y(d.politica) + y.bandwidth() / 2})`);
      fila.append("text").attr("x", -16).attr("dy", "0.32em").attr("text-anchor", "end").style("font-size", "13px")
        .style("fill", (d) => (d.politica === elegida ? C.tinta : C.tinta2)).style("font-weight", (d) => (d.politica === elegida ? 600 : 400))
        .text((d) => etiquetaPolitica(d.politica, d.sensores));
      fila.append("line").attr("stroke", (d) => colorPolitica(d.politica)).attr("stroke-width", 1.5).attr("stroke-linecap", "round")
        .attr("x1", (d) => x(animar ? d.coste_total : d.coste_total_p5)).attr("x2", (d) => x(animar ? d.coste_total : d.coste_total_p95))
        .call((s) => animar && T(s, 700, 0).delay((d, i) => 200 + i * 60).attr("x1", (d) => x(d.coste_total_p5)).attr("x2", (d) => x(d.coste_total_p95)));
      fila.append("circle").attr("r", 5.5).attr("fill", (d) => colorPolitica(d.politica)).attr("stroke", C.papel).attr("stroke-width", 2)
        .attr("cx", (d) => (animar ? x.range()[0] : x(d.coste_total)))
        .call((s) => animar && T(s, 900, 0).delay((d, i) => i * 60).attr("cx", (d) => x(d.coste_total)));
      fila.append("text").attr("class", "etiqueta-valor").attr("x", (d) => x(d.coste_total_p95) + 10).attr("dy", "0.32em")
        .text((d) => fmt.eur(d.coste_total)).append("tspan").attr("class", "anotacion").style("font-weight", 400).text((d) => (d.politica === elegida ? "  · lo más barato" : ""));
      fila.append("rect").attr("x", -m.l).attr("width", W).attr("y", -y.step() / 2).attr("height", y.step()).attr("fill", "transparent")
        .on("mousemove", (ev, d) => MC.tip.mostrar(MC.filasTip(etiquetaPolitica(d.politica, d.sensores), [
          ["Ruta (km, conductor, descargas)", fmt.eur(d.coste_ruta)], ["Desbordes", fmt.eur(d.coste_desbordes)], ["Sensores", fmt.eur(d.coste_sensores)],
          ["Total", fmt.eur(d.coste_total)], ["Réplicas p5 – p95", `${fmt.eur(d.coste_total_p5)} – ${fmt.eur(d.coste_total_p95)}`],
          ["Desbordes al año", fmt.n(d.desbordes, 1)], ["Visitas al año", fmt.n(d.visitas)],
        ]), ev))
        .on("mouseleave", () => MC.tip.ocultar());
    },
  });

  // ---------------------------------------------------------------- 03 · sensorización parcial
  const PARCIAL = ["sin sensores", "sensores en el 10 %", "sensores en el 25 %", "sensores en el 50 %", "sensores en el 75 %", "con sensores"];
  MC.figura("g-parcial", {
    alto: 320,
    tabla: (t) => ({
      columnas: [
        { t: "Sensores", k: "sensores", n: 1 }, { t: "Con − sin", f: (d) => fmt.eurSigno(d.dif_vs_sin), n: 1 },
        { t: "p5", f: (d) => fmt.eurSigno(d.dif_vs_sin_p5), n: 1 }, { t: "p95", f: (d) => fmt.eurSigno(d.dif_vs_sin_p95), n: 1 },
      ],
      filas: PARCIAL.map((p) => MC.politica(t, p)),
    }),
    dibujar(svg, W, H, t, animar) {
      colores();
      const filas = PARCIAL.map((p) => MC.politica(t, p));
      const m = { t: 24, r: 24, b: 40, l: 64 };
      const w = W - m.l - m.r, h = H - m.t - m.b;
      const x = d3.scaleLinear().domain([0, d3.max(filas, (d) => d.sensores)]).range([0, w]);
      const y = d3.scaleLinear().domain([Math.min(0, d3.min(filas, (d) => d.dif_vs_sin_p5)), d3.max(filas, (d) => d.dif_vs_sin_p95)]).nice().range([h, 0]);
      const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);
      MC.ejeY(g.append("g"), y, w, 5);
      MC.textoEje(g.append("g"), y, 5, (d) => fmt.eurSigno(d));
      g.append("g").attr("class", "eje").selectAll("text").data(filas).join("text").attr("x", (d) => x(d.sensores)).attr("y", h + 18).attr("text-anchor", "middle").text((d) => fmt.n(d.sensores));
      g.append("text").attr("class", "eje").attr("x", w).attr("y", h + 34).attr("text-anchor", "end").style("font-size", "11px").style("fill", C.tinta3).text("contenedores con sensor →");
      const area = d3.area().x((d) => x(d.sensores)).y0((d) => y(d.dif_vs_sin_p5)).y1((d) => y(d.dif_vs_sin_p95));
      g.append("path").attr("d", area(filas)).attr("fill", C.con).attr("opacity", 0.12);
      g.append("line").attr("class", "cero").attr("x1", 0).attr("x2", w).attr("y1", y(0)).attr("y2", y(0));
      g.append("text").attr("class", "anotacion").attr("x", w).attr("y", y(0) + 16).attr("text-anchor", "end").text("por debajo, los sensores compensan");
      const path = g.append("path").attr("fill", "none").attr("stroke", C.con).attr("stroke-width", 2).attr("stroke-linejoin", "round")
        .attr("d", d3.line().x((d) => x(d.sensores)).y((d) => y(d.dif_vs_sin))(filas));
      if (animar) {
        const L = path.node().getTotalLength();
        path.attr("stroke-dasharray", `${L} ${L}`).attr("stroke-dashoffset", L);
        T(path, 1300).attr("stroke-dashoffset", 0).on("end", () => path.attr("stroke-dasharray", null));
      }
      g.append("g").selectAll("circle").data(filas).join("circle").attr("cx", (d) => x(d.sensores)).attr("cy", (d) => y(d.dif_vs_sin)).attr("r", 4.5)
        .attr("fill", (d) => (d.sensores ? C.con : C.sin)).attr("stroke", C.papel).attr("stroke-width", 2);
      const mejor = filas.slice(1).reduce((a, b) => (b.dif_vs_sin < a.dif_vs_sin ? b : a));
      const u = filas[filas.length - 1];
      g.append("text").attr("class", "etiqueta-valor").attr("x", x(mejor.sensores) + 8).attr("y", y(mejor.dif_vs_sin) + 16).text(fmt.eurSigno(mejor.dif_vs_sin));
      g.append("text").attr("class", "etiqueta-valor").attr("x", x(u.sensores) - 8).attr("y", y(u.dif_vs_sin) - 10).attr("text-anchor", "end").text(fmt.eurSigno(u.dif_vs_sin));
      g.append("g").selectAll("rect").data(filas).join("rect")
        .attr("x", (d) => x(d.sensores) - 18).attr("width", 36).attr("y", 0).attr("height", h).attr("fill", "transparent")
        .on("mousemove", (ev, d) => MC.tip.mostrar(MC.filasTip(etiquetaPolitica(d.politica, d.sensores), [
          ["Con − sin sensores", fmt.eurSigno(d.dif_vs_sin)], ["Réplicas p5 – p95", `${fmt.eurSigno(d.dif_vs_sin_p5)} – ${fmt.eurSigno(d.dif_vs_sin_p95)}`],
          ["Coste de los sensores", fmt.eur(d.coste_sensores)],
        ]), ev))
        .on("mouseleave", () => MC.tip.ocultar());
    },
  });

  // ---------------------------------------------------------------- 04 · tornado
  MC.figura("g-tornado", {
    alto: 300,
    tabla: (t) => ({
      columnas: [
        { t: "Parámetro", f: (d) => MC.parametro[d.parametro].nombre },
        { t: "Mínimo", f: (d) => `${fmt.eurSigno(d.minimo)} (${MC.parametro[d.parametro].valor(d.valor_minimo, t)})`, n: 1 },
        { t: "Máximo", f: (d) => `${fmt.eurSigno(d.maximo)} (${MC.parametro[d.parametro].valor(d.valor_maximo, t)})`, n: 1 },
        { t: "¿Cambia la decisión?", f: (d) => (d.cambia_la_decision ? "sí" : "no") },
      ],
      filas: D.sensibilidad.tornado.filter((d) => d.tipo === t),
    }),
    dibujar(svg, W, H, t, animar) {
      colores();
      const filas = D.sensibilidad.tornado.filter((d) => d.tipo === t).sort((a, b) => b.rango - a.rango);
      const base = filas[0].base;
      const m = { t: 30, r: 64, b: 28, l: 180 };
      const w = W - m.l - m.r, h = H - m.t - m.b;
      const y = d3.scaleBand().domain(filas.map((d) => d.parametro)).range([0, h]).padding(0.42);
      const x = d3.scaleLinear().domain([Math.min(0, d3.min(filas, (d) => d.minimo)), d3.max(filas, (d) => d.maximo)]).nice().range([0, w]);
      const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);
      g.append("g").attr("class", "rejilla").selectAll("line").data(x.ticks(5)).join("line").attr("x1", x).attr("x2", x).attr("y1", 0).attr("y2", h);
      g.append("g").attr("class", "eje").selectAll("text").data(x.ticks(5)).join("text").attr("x", x).attr("y", h + 18).attr("text-anchor", "middle").text((d) => fmt.eurSigno(d));
      g.append("line").attr("class", "cero").attr("x1", x(0)).attr("x2", x(0)).attr("y1", -8).attr("y2", h);
      g.append("text").attr("class", "anotacion").attr("x", x(0)).attr("y", -14).attr("text-anchor", x(0) < 60 ? "start" : "middle").text("0: a la par");
      g.append("line").attr("stroke", C.tinta3).attr("x1", x(base)).attr("x2", x(base)).attr("y1", -8).attr("y2", h);
      g.append("text").attr("class", "anotacion").attr("x", x(base)).attr("y", -14).attr("text-anchor", "middle").text(`base ${fmt.eurSigno(base)}`);
      const fila = g.append("g").selectAll("g").data(filas).join("g").attr("transform", (d) => `translate(0,${y(d.parametro)})`);
      const bh = Math.min(16, y.bandwidth());
      fila.append("text").attr("x", -16).attr("y", bh / 2).attr("dy", "0.32em").attr("text-anchor", "end").style("font-size", "13px")
        .style("fill", (d) => (d.cambia_la_decision ? C.tinta : C.tinta2)).style("font-weight", (d) => (d.cambia_la_decision ? 600 : 400))
        .text((d) => MC.parametro[d.parametro].nombre);
      fila.append("path").attr("fill", (d) => (d.cambia_la_decision ? C.con : C.regla))
        .attr("d", (d) => (animar ? barraH(x(base), x(base) + 0.01, 0, bh) : barraH(x(d.minimo), x(d.maximo), 0, bh, 2)))
        .call((s) => animar && T(s, 800, 0).delay((d, i) => i * 70).attr("d", (d) => barraH(x(d.minimo), x(d.maximo), 0, bh, 2)));
      fila.filter((d) => d.rango === 0).append("circle").attr("cx", (d) => x(d.minimo)).attr("cy", bh / 2).attr("r", 5).attr("fill", C.regla).attr("stroke", C.papel).attr("stroke-width", 2);
      fila.filter((d) => d.rango === 0).append("text").attr("class", "anotacion").attr("x", (d) => x(d.minimo) + 10).attr("y", bh / 2).attr("dy", "0.32em")
        .style("font-size", "11px").text((d) => `${MC.parametro[d.parametro].valor(d.valor_minimo, t)} (un solo valor)`);
      // si la barra empieza pegada al eje, la etiqueta del mínimo va dentro para no pisar el nombre
      const dentro = (d) => x(d.minimo) < 48;
      fila.filter((d) => d.rango > 0).append("text").attr("class", "anotacion").attr("x", (d) => x(d.minimo) + (dentro(d) ? 6 : -6)).attr("y", bh / 2).attr("dy", "0.32em")
        .attr("text-anchor", (d) => (dentro(d) ? "start" : "end"))
        .style("font-size", "11px").text((d) => MC.parametro[d.parametro].valor(d.valor_minimo, t));
      fila.filter((d) => d.rango > 0).append("text").attr("class", "anotacion").attr("x", (d) => x(d.maximo) + 6).attr("y", bh / 2).attr("dy", "0.32em")
        .style("font-size", "11px").text((d) => MC.parametro[d.parametro].valor(d.valor_maximo, t));
      fila.append("rect").attr("x", -m.l).attr("width", W).attr("y", -(y.step() - bh) / 2).attr("height", y.step()).attr("fill", "transparent")
        .on("mousemove", (ev, d) => MC.tip.mostrar(MC.filasTip(MC.parametro[d.parametro].nombre, [
          [`Con ${MC.parametro[d.parametro].valor(d.valor_minimo, t)}`, fmt.eurSigno(d.minimo)],
          [`Con ${MC.parametro[d.parametro].valor(d.valor_maximo, t)}`, fmt.eurSigno(d.maximo)],
          ["¿Cambia la decisión?", d.cambia_la_decision ? "sí" : "no"],
        ]), ev))
        .on("mouseleave", () => MC.tip.ocultar());
    },
  });

  // ---------------------------------------------------------------- 04 · coste del desborde
  const filasDesborde = (t) => {
    const cd = D.parametros.residuos[t].coste_desborde_eur;
    return D.sensibilidad.diferencias.filter((d) => d.tipo === t && (d.parametro === "coste_desborde_factor" || d.parametro === "base"))
      .map((d) => ({ ...d, coste: (d.parametro === "base" ? 1 : d.valor) * cd })).sort((a, b) => a.coste - b.coste);
  };
  MC.figura("g-desborde", {
    alto: 320,
    tabla: (t) => ({
      columnas: [
        { t: "Coste del desborde", f: (d) => fmt.eur(d.coste), n: 1 }, { t: "Con − sin", f: (d) => fmt.eurSigno(d.dif_media), n: 1 },
        { t: "Réplicas", f: (d) => `${fmt.eurSigno(d.dif_min)} a ${fmt.eurSigno(d.dif_max)}`, n: 1 },
        { t: "Desbordes sin / con", f: (d) => `${fmt.n(d.desbordes_sin, 1)} / ${fmt.n(d.desbordes_con, 1)}`, n: 1 },
      ],
      filas: filasDesborde(t),
    }),
    dibujar(svg, W, H, t, animar) {
      colores();
      const filas = filasDesborde(t);
      const umbral = D.sensibilidad.umbral_desborde[t].coste_desborde_que_iguala;
      const hoy = D.parametros.residuos[t].coste_desborde_eur;
      const m = { t: 28, r: 24, b: 40, l: 64 };
      const w = W - m.l - m.r, h = H - m.t - m.b;
      const x = d3.scaleLinear().domain([0, d3.max(filas, (d) => d.coste)]).nice().range([0, w]);
      const y = d3.scaleLinear().domain([Math.min(0, d3.min(filas, (d) => d.dif_min)), d3.max(filas, (d) => d.dif_max)]).nice().range([h, 0]);
      const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);
      MC.ejeY(g.append("g"), y, w, 5);
      MC.textoEje(g.append("g"), y, 5, (d) => fmt.eurSigno(d));
      g.append("g").attr("class", "eje").selectAll("text").data(x.ticks(6)).join("text").attr("x", x).attr("y", h + 18).attr("text-anchor", "middle").text((d) => fmt.eur(d));
      g.append("text").attr("class", "eje").attr("x", w).attr("y", h + 34).attr("text-anchor", "end").style("font-size", "11px").style("fill", C.tinta3).text("coste de cada desborde →");
      g.append("path").attr("fill", C.con).attr("opacity", 0.12)
        .attr("d", d3.area().x((d) => x(d.coste)).y0((d) => y(d.dif_min)).y1((d) => y(d.dif_max))(filas));
      g.append("line").attr("class", "cero").attr("x1", 0).attr("x2", w).attr("y1", y(0)).attr("y2", y(0));
      // hoy
      g.append("line").attr("stroke", C.tinta3).attr("x1", x(hoy)).attr("x2", x(hoy)).attr("y1", -6).attr("y2", h);
      g.append("text").attr("class", "anotacion").attr("x", x(hoy) + 6).attr("y", -10).text(`hoy, ${fmt.eur(hoy)}`);
      const path = g.append("path").attr("fill", "none").attr("stroke", C.con).attr("stroke-width", 2)
        .attr("d", d3.line().x((d) => x(d.coste)).y((d) => y(d.dif_media))(filas));
      if (animar) {
        const L = path.node().getTotalLength();
        path.attr("stroke-dasharray", `${L} ${L}`).attr("stroke-dashoffset", L);
        T(path, 1300).attr("stroke-dashoffset", 0).on("end", () => path.attr("stroke-dasharray", null));
      }
      g.append("g").selectAll("circle").data(filas).join("circle").attr("cx", (d) => x(d.coste)).attr("cy", (d) => y(d.dif_media)).attr("r", 4.5)
        .attr("fill", C.con).attr("stroke", C.papel).attr("stroke-width", 2);
      if (umbral != null) {
        const cx = x(umbral), cy = y(0);
        g.append("circle").attr("cx", cx).attr("cy", cy).attr("r", 7).attr("fill", "none").attr("stroke", C.tinta).attr("stroke-width", 1.5);
        g.append("path").attr("class", "guia").attr("d", `M${cx},${cy + 9}V${cy + 44}H${cx - 14}`);
        g.append("text").attr("class", "anotacion fuerte").attr("x", cx - 18).attr("y", cy + 40).attr("text-anchor", "end").text(`≈${fmt.eur(Math.round(umbral / 5) * 5)}`);
        g.append("text").attr("class", "anotacion").attr("x", cx - 18).attr("y", cy + 54).attr("text-anchor", "end").text("a partir de aquí compensan");
      } else {
        const u = filas[filas.length - 1];
        g.append("text").attr("class", "anotacion fuerte").attr("x", x(u.coste)).attr("y", y(u.dif_media) - 16).attr("text-anchor", "end").text(`ni con ${fmt.eur(u.coste)} cruza el cero`);
      }
      g.append("g").selectAll("rect").data(filas).join("rect")
        .attr("x", (d) => x(d.coste) - 18).attr("width", 36).attr("y", 0).attr("height", h).attr("fill", "transparent")
        .on("mousemove", (ev, d) => MC.tip.mostrar(MC.filasTip(`Desborde a ${fmt.eur(d.coste)}`, [
          ["Con − sin sensores", fmt.eurSigno(d.dif_media)], ["Entre réplicas", `${fmt.eurSigno(d.dif_min)} a ${fmt.eurSigno(d.dif_max)}`],
          ["Desbordes al año sin / con", `${fmt.n(d.desbordes_sin, 1)} / ${fmt.n(d.desbordes_con, 1)}`],
        ]), ev))
        .on("mouseleave", () => MC.tip.ocultar());
    },
  });

  // ---------------------------------------------------------------- 04 · precio del sensor (interactivo)
  const SENS = ["sensores en el 10 %", "sensores en el 25 %", "sensores en el 50 %", "sensores en el 75 %", "con sensores"];
  const sensor = D.parametros.sensor;
  MC.difConPrecio = (fila, precio) => fila.dif_vs_sin + (fila.sensores * (precio - sensor.instalacion_eur)) / sensor.vida_util_anios;
  MC.precio = { valor: sensor.instalacion_eur };
  const figPrecio = MC.figura("g-precio", {
    alto: 300,
    dibujar(svg, W, H, t, animar) {
      colores();
      const precio = MC.precio.valor;
      const filas = SENS.map((p) => MC.politica(t, p)).map((d) => ({ ...d, dif: MC.difConPrecio(d, precio) }));
      // escala fija para todo el recorrido del deslizador: las barras se mueven, el eje no
      const extremos = SENS.map((p) => MC.politica(t, p)).flatMap((d) => [MC.difConPrecio(d, 0), MC.difConPrecio(d, 250)]);
      const m = { t: 20, r: 16, b: 44, l: 64 };
      const w = W - m.l - m.r, h = H - m.t - m.b;
      const x = d3.scaleBand().domain(filas.map((d) => d.politica)).range([0, w]).padding(0.45);
      const y = d3.scaleLinear().domain([Math.min(0, d3.min(extremos)), Math.max(0, d3.max(extremos))]).nice().range([h, 0]);
      const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);
      MC.ejeY(g.append("g"), y, w, 5);
      MC.textoEje(g.append("g"), y, 5, (d) => fmt.eurSigno(d));
      const bw = Math.min(40, x.bandwidth());
      const mejor = filas.reduce((a, b) => (b.dif < a.dif ? b : a));
      g.selectAll("path.b").data(filas).join("path").attr("class", "b")
        .attr("fill", (d) => (d.dif < 0 ? C.con : C.sin)).attr("opacity", (d) => (d === mejor && d.dif < 0 ? 1 : 0.85))
        .attr("d", (d) => {
          const x0 = x(d.politica) + (x.bandwidth() - bw) / 2, y0 = y(0), y1 = y(d.dif);
          const r = Math.min(3, Math.abs(y1 - y0));
          if (d.dif >= 0) return barraV(x0, y0, bw, y0 - y1, r);
          return `M${x0},${y0}V${y1 - r}Q${x0},${y1} ${x0 + r},${y1}H${x0 + bw - r}Q${x0 + bw},${y1} ${x0 + bw},${y1 - r}V${y0}Z`;
        });
      g.append("line").attr("class", "cero").attr("x1", 0).attr("x2", w).attr("y1", y(0)).attr("y2", y(0));
      g.selectAll("text.v").data(filas).join("text").attr("class", "etiqueta-valor v").attr("text-anchor", "middle")
        .attr("x", (d) => x(d.politica) + x.bandwidth() / 2).attr("y", (d) => (d.dif >= 0 ? y(d.dif) - 8 : y(d.dif) + 16)).text((d) => fmt.eurSigno(d.dif));
      g.selectAll("text.x").data(filas).join("text").attr("class", "eje x").attr("text-anchor", "middle")
        .attr("x", (d) => x(d.politica) + x.bandwidth() / 2).attr("y", h + 18).text((d) => `${d.sensores} sensores`);
      g.append("text").attr("class", "eje").attr("x", w).attr("y", h + 36).attr("text-anchor", "end").style("font-size", "11px").style("fill", C.tinta3).text("con − sin sensores (€/año)");
      g.append("g").selectAll("rect").data(filas).join("rect")
        .attr("x", (d) => x(d.politica)).attr("width", x.bandwidth()).attr("y", 0).attr("height", h).attr("fill", "transparent")
        .on("mousemove", (ev, d) => MC.tip.mostrar(MC.filasTip(etiquetaPolitica(d.politica, d.sensores), [
          [`Con − sin, instalando a ${fmt.eur(precio)}`, fmt.eurSigno(d.dif)],
          ["Instalación con la que queda a la par", fmt.eur(d.sensores ? precio - (d.dif * sensor.vida_util_anios) / d.sensores : NaN)],
        ]), ev))
        .on("mouseleave", () => MC.tip.ocultar());
    },
  });
  MC.pintarPrecio = () => figPrecio.pintar(false);
})();
