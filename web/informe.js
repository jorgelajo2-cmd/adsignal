/* AdSignal: el informe interactivo.
   Los datos llegan en <script id="datos">. Todo texto que venga de un anuncio se escribe
   con textContent: nunca se interpreta como HTML. */
(function () {
  "use strict";

  const D = JSON.parse(document.getElementById("datos").textContent);
  const COLORES = ["#4f74ff", "#d95926", "#199e70", "#c98500", "#d55181", "#0ca30c", "#9085e9", "#e66767"];
  // El color es de la marca: no cambia al filtrar ni al reordenar
  D.marcas.forEach((m, i) => { m.color = COLORES[i % COLORES.length]; });
  const marcaPorId = new Map(D.marcas.map((m) => [m.id, m]));

  const hayAlcance = D.marcas.some((m) => m.alcance > 0);
  const estado = {
    marcas: new Set(D.marcas.map((m) => m.id)),
    medida: hayAlcance ? "alcance" : "activos",
    explorador: { texto: "", argumento: "", oferta: "", orden: hayAlcance ? "alcance" : "recientes", cuantos: 12 },
  };
  let impresion = matchMedia("print").matches;

  /* ------------------------------------------------------------------ utilidades */
  function poner(e, atributos, hijos) {
    for (const [k, v] of Object.entries(atributos || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "style") Object.entries(v).forEach(([p, x]) => e.style.setProperty(p, x));
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else e.setAttribute(k, v === true ? "" : v);
    }
    hijos.flat(Infinity).forEach((h) => h !== null && h !== undefined && h !== false && h !== "" && e.append(h.nodeType ? h : String(h)));
    return e;
  }
  const el = (etiqueta, atributos, ...hijos) => poner(document.createElement(etiqueta), atributos, hijos);
  const svg = (etiqueta, atributos, ...hijos) => poner(document.createElementNS("http://www.w3.org/2000/svg", etiqueta), atributos, hijos);

  const num = (n) => Number(n).toLocaleString("es-ES");
  function corto(n) {
    if (n >= 1e6) return (n / 1e6).toLocaleString("es-ES", { maximumFractionDigits: 1 }) + " M";
    if (n >= 1e4) return Math.round(n / 1e3).toLocaleString("es-ES") + " mil";
    return num(n);
  }
  const pct = (parte, total) => (total ? (100 * parte) / total : 0);
  const pctTexto = (v) => (v > 0 && v < 0.5 ? "<1\u00a0%" : Math.round(v) + "\u00a0%");
  const veces = (v) => v.toLocaleString("es-ES", { maximumFractionDigits: 1 });
  const plural = (n, uno, varios) => `${num(n)} ${n === 1 ? uno : varios}`;
  const suma = (lista, f) => lista.reduce((s, x) => s + f(x), 0);
  const mejor = (lista, f) => lista.reduce((a, b) => (a === null || f(b) > f(a) ? b : a), null);
  const visibles = () => D.marcas.filter((m) => estado.marcas.has(m.id));
  const FECHA = new Date(D.fecha + "T12:00:00");
  function diaMes(restar) {
    const d = new Date(FECHA);
    d.setDate(d.getDate() - restar);
    return d.toLocaleDateString("es-ES", { day: "numeric", month: "short" }).replace(".", "");
  }
  const semana = (i) => ({ desde: diaMes((11 - i) * 7 + 6), hasta: diaMes((11 - i) * 7) });
  const punto = (m) => el("i", { class: "punto", style: { "--c": m.color }, "aria-hidden": "true" });
  const nombreMarca = (m, fijo) => (fijo ? el("span", { class: "marca-btn" }, punto(m), el("span", {}, m.nombre))
    : el("button", { type: "button", class: "marca-btn", onclick: () => abrirFicha(m), title: `Ver la ficha de ${m.nombre}` }, punto(m), el("span", {}, m.nombre)));
  const pista = (ancho, color) => el("span", { class: "pista" }, el("i", { style: { width: ancho + "%", ...(color ? { "--c": color } : {}) } }));
  const recorta = (t, n) => (t.length > n ? t.slice(0, n - 1).trimEnd() + "…" : t);
  const vacio = (texto) => el("p", { class: "vacio" }, texto);
  const rampa = (menos, mas) => el("div", { class: "rampa" }, menos, el("i", {}), mas);

  const TONOS = ["marca", "noche", "cielo", "hielo", "blanco", "cristal"];
  /* Arco de rayas: la parte encendida es el porcentaje */
  function arcoTicks(parte, texto, rayas = 64) {
    const s = svg("svg", { viewBox: "0 0 200 112", "aria-hidden": "true" });
    for (let i = 0; i < rayas; i++) {
      const a = Math.PI + (Math.PI * i) / (rayas - 1);
      s.append(svg("line", { x1: (100 + Math.cos(a) * 62).toFixed(2), y1: (102 + Math.sin(a) * 62).toFixed(2), x2: (100 + Math.cos(a) * 96).toFixed(2), y2: (102 + Math.sin(a) * 96).toFixed(2), class: i < Math.round((rayas * parte) / 100) ? "on" : "" }));
    }
    s.append(svg("text", { x: 100, y: 102 }, texto));
    return s;
  }
  /* Barras pequeñas; las últimas «destacadas» van en naranja */
  function miniBarras(valores, ancho, alto, destacadas) {
    const max = Math.max(1, ...valores), paso = ancho / valores.length, w = paso * 0.62;
    return svg("svg", { class: "minibarras", viewBox: `0 0 ${ancho} ${alto}`, preserveAspectRatio: "none", "aria-hidden": "true" }, valores.map((v, i) => {
      const h = v ? Math.max(w, (alto * v) / max) : w;
      return svg("rect", { x: (i * paso).toFixed(1), y: (alto - h).toFixed(1), width: w.toFixed(1), height: h.toFixed(1), rx: (w / 2).toFixed(1), class: !v ? "vacia" : i >= valores.length - destacadas ? "ultima" : "" });
    }));
  }

  /* ------------------------------------------------------------------ globo de ayuda */
  const globo = el("div", { class: "globo", role: "tooltip", hidden: true });
  document.body.append(globo);
  function conGlobo(nodo, lineas) {
    const mostrar = () => {
      globo.replaceChildren(...lineas().map((l, i) => el(i ? "span" : "b", {}, l)));
      // dentro de un diálogo abierto, para que quede por encima
      (nodo.closest("dialog") || document.body).append(globo);
      globo.hidden = false;
      const r = nodo.getBoundingClientRect(), g = globo.getBoundingClientRect();
      globo.style.left = Math.min(innerWidth - g.width - 8, Math.max(8, r.left + r.width / 2 - g.width / 2)) + "px";
      globo.style.top = (r.top - g.height - 8 < 8 ? r.bottom + 8 : r.top - g.height - 8) + "px";
    };
    const ocultar = () => { globo.hidden = true; };
    nodo.addEventListener("pointerenter", mostrar);
    nodo.addEventListener("focus", mostrar);
    nodo.addEventListener("pointerleave", ocultar);
    nodo.addEventListener("blur", ocultar);
    nodo.addEventListener("click", ocultar);
    return nodo;
  }
  addEventListener("scroll", () => { globo.hidden = true; }, { passive: true, capture: true });

  function tabla(cabeceras, filas) {
    return el("div", { class: "scroll-x" }, el("table", {},
      el("thead", {}, el("tr", {}, cabeceras.map((c, i) => el("th", { scope: "col", class: i ? "num" : "" }, c)))),
      el("tbody", {}, filas.map((f) => el("tr", {}, f.map((c, i) => el(i ? "td" : "th", { class: i ? "num" : "", scope: i ? null : "row" }, c)))))));
  }

  /* Mapa de calor marca × columna */
  function calor({ clase, columnas, valor, texto, fuerza, ayuda, alPulsar, cab }) {
    const caja = el("div", { class: "calor " + clase, style: { "--n": columnas.length } });
    caja.append(el("span", {}), ...columnas.map((c, j) => (cab ? cab(c, j) : el("span", { class: "cab-col" }, c))));
    visibles().forEach((m) => {
      caja.append(nombreMarca(m));
      columnas.forEach((c, j) => {
        const v = valor(m, c, j);
        if (!v) { caja.append(el("span", { class: "celda cero", "aria-label": `${m.nombre}: sin datos o ninguno` })); return; }
        const f = Math.min(1, Math.max(0.06, fuerza(v)));
        const atr = { class: "celda" + (f > 0.55 ? " clara" : ""), style: { "--f": f.toFixed(2) } };
        const nodo = alPulsar ? el("button", { ...atr, type: "button", onclick: () => alPulsar(m, c, j) }, texto(v)) : el("span", { ...atr, tabindex: "0" }, texto(v));
        caja.append(conGlobo(nodo, () => ayuda(m, c, j, v)));
      });
    });
    return el("div", { class: "scroll-x" }, caja);
  }

  /* ------------------------------------------------------------------ cálculos compartidos */
  const nombresCanales = () => [...new Set(D.marcas.flatMap((m) => m.plataformas.map((p) => p.nombre)))];
  const canal = (m, c) => m.plataformas.find((p) => p.nombre === c)?.pct || 0;
  const conOferta = (m) => pct(m.mensajes.filter((g) => g.ofertas.length || g.argumentos.includes("Precio")).length, m.mensajes.length);
  const ofertasVisibles = () => ofertasDe(visibles());
  function ofertasDe(marcas) {
    const mapa = new Map();
    marcas.forEach((m) => m.ofertas.forEach((o) => {
      const x = mapa.get(o.texto) || { texto: o.texto, tipo: o.tipo, marcas: [], total: 0 };
      x.marcas.push({ m, n: o.mensajes });
      x.total += o.mensajes;
      mapa.set(o.texto, x);
    }));
    return [...mapa.values()].sort((a, b) => b.marcas.length - a.marcas.length || b.total - a.total);
  }
  function agrupa(campo, clave) {
    const mapa = new Map();
    visibles().forEach((m) => campo(m).forEach((x) => {
      const k = x[clave];
      const g = mapa.get(k) || { nombre: k, total: 0, marcas: [] };
      const n = x.mensajes ?? x.anuncios;
      g.total += n;
      g.marcas.push({ m, n });
      mapa.set(k, g);
    }));
    return [...mapa.values()].sort((a, b) => b.total - a.total);
  }
  const argumentoComun = () => Object.keys(D.argumentos)
    .map((a) => ({ a, n: suma(visibles(), (m) => m.argumentos[a] || 0) })).sort((x, y) => y.n - x.n);
  function primeraFrase(texto) {
    // sin el aviso de publicidad con el que empiezan algunos anuncios
    const limpio = texto.replace(/\s+/g, " ").trim().replace(/^#?(publi|publicidad|ad)\b[\s.:|·\-–—]+/i, "");
    const corte = limpio.match(/^.{25,}?[.!?…](\s|$)/);
    return recorta(corte ? corte[0].trim() : limpio, 130);
  }

  /* ------------------------------------------------------------------ paneles
     Cada uno: grafico(grande) → nodo; tabla() → nodo; lectura() → la frase que lo explica. */
  const PANELES = {
    presencia: {
      grafico() {
        const ms = visibles();
        const tAn = suma(ms, (m) => m.activos), tAl = suma(ms, (m) => m.alcance);
        const total = estado.medida === "alcance" ? tAl : tAn;
        const orden = [...ms].sort((a, b) => b[estado.medida] - a[estado.medida]);
        const reparto = el("div", { class: "reparto" }, orden.filter((m) => m[estado.medida] > 0).map((m) => {
          const v = pct(m[estado.medida], total);
          const b = el("button", { type: "button", style: { "--f": v.toFixed(2), "--c": m.color }, onclick: () => abrirAnuncios({ marca: m.id }), "aria-label": `${m.nombre}: ${pctTexto(v)}` }, v >= 9 ? pctTexto(v) : "");
          return conGlobo(b, () => [m.nombre, `${pctTexto(v)} ${estado.medida === "alcance" ? "del alcance" : "de los anuncios"} de las marcas elegidas`]);
        }));
        const columnas = [
          hayAlcance && { k: "alcance", nombre: "Alcance", de: (m) => pct(m.alcance, tAl), bruto: (m) => `${corto(m.alcance)} personas` },
          { k: "activos", nombre: "Anuncios activos", de: (m) => pct(m.activos, tAn), bruto: (m) => plural(m.activos, "anuncio", "anuncios") },
        ].filter(Boolean);
        columnas.sort((a) => (a.k === estado.medida ? -1 : 1));
        const max = Math.max(1, ...ms.flatMap((m) => columnas.map((c) => c.de(m))));
        const caja = el("div", { class: "presencia", style: { "--cols": columnas.length } });
        caja.append(el("span", {}), ...columnas.map((c) => el("span", { class: "cab-col" + (c.k === estado.medida ? " activa" : "") }, c.nombre)));
        orden.forEach((m) => {
          caja.append(nombreMarca(m));
          columnas.forEach((c) => {
            const v = c.de(m);
            const b = el("button", { type: "button", class: "barra" + (c.k === estado.medida ? " activa" : ""), onclick: () => abrirAnuncios({ marca: m.id }), "aria-label": `${m.nombre}, ${c.nombre}: ${pctTexto(v)}. Ver sus anuncios` },
              pista((100 * v) / max, m.color), el("b", {}, pctTexto(v)), el("small", {}, c.bruto(m)));
            caja.append(b);
          });
        });
        return el("div", {}, reparto, caja);
      },
      tabla() {
        const ms = visibles();
        const tAn = suma(ms, (m) => m.activos), tAl = suma(ms, (m) => m.alcance);
        return tabla(["Marca", "Alcance (personas)", "% del alcance", "Anuncios activos", "% de anuncios"],
          ms.map((m) => [m.nombre, num(m.alcance), pctTexto(pct(m.alcance, tAl)), num(m.activos), pctTexto(pct(m.activos, tAn))]));
      },
      lectura() {
        const ms = [...visibles()].sort((a, b) => b[estado.medida] - a[estado.medida]);
        const que = estado.medida === "alcance" ? "del alcance" : "de los anuncios";
        const total = suma(ms, (m) => m[estado.medida]);
        if (ms.length < 2 || !total) return "";
        const [a, b] = ms;
        const pa = pct(a[estado.medida], total), pb = pct(b[estado.medida], total);
        if (b[estado.medida] && a[estado.medida] / b[estado.medida] >= 1.5) return `${a.nombre} tiene el ${pctTexto(pa)} ${que}: ${veces(a[estado.medida] / b[estado.medida])} veces lo de ${b.nombre}, que va segunda.`;
        if (pa - pb <= 5) return `${a.nombre} (${pctTexto(pa)}) y ${b.nombre} (${pctTexto(pb)}) van igualadas en cabeza.`;
        return `${a.nombre} va por delante con el ${pctTexto(pa)} ${que}; le sigue ${b.nombre}, con el ${pctTexto(pb)}.`;
      },
    },

    eficiencia: {
      grafico() {
        const ms = [...visibles()].sort((a, b) => b.porAnuncio - a.porAnuncio);
        const max = Math.max(1, ...ms.map((m) => m.porAnuncio));
        const media = suma(ms, (m) => m.alcance) / Math.max(1, suma(ms, (m) => m.activos));
        return el("div", { class: "filas eficiencia" }, ms.map((m) => el("div", { class: "fila" }, nombreMarca(m),
          conGlobo(el("span", { class: "con-media", tabindex: "0" }, pista((100 * m.porAnuncio) / max), ms.length > 1 && el("i", { class: "media", style: { left: (100 * media) / max + "%" } })),
            () => [m.nombre, `${num(m.porAnuncio)} personas por anuncio`, `${plural(m.activos, "anuncio", "anuncios")}, ${corto(m.alcance)} personas en total`]),
          el("b", {}, corto(m.porAnuncio)))), ms.length > 1 && el("p", { class: "nota" }, `La raya vertical es la media de las marcas elegidas: ${corto(Math.round(media))} personas por anuncio.`));
      },
      tabla() { return tabla(["Marca", "Personas por anuncio", "Alcance", "Anuncios"], visibles().map((m) => [m.nombre, num(m.porAnuncio), num(m.alcance), num(m.activos)])); },
      lectura() {
        const ms = visibles().filter((m) => m.porAnuncio > 0).sort((a, b) => b.porAnuncio - a.porAnuncio);
        if (ms.length < 2) return "";
        const a = ms[0], z = ms[ms.length - 1];
        return `Cada anuncio de ${a.nombre} llega a ${corto(a.porAnuncio)} personas de media, ${veces(a.porAnuncio / z.porAnuncio)} veces más que uno de ${z.nombre}.`;
      },
    },

    concentracion: {
      grafico() {
        const ms = visibles().filter((m) => m.concentracion !== null && m.alcance).sort((a, b) => b.concentracion - a.concentracion);
        if (!ms.length) return vacio("Ninguna de las marcas elegidas tiene más de tres mensajes con alcance.");
        return el("div", { class: "esferas" }, ms.map((m) => conGlobo(el("button", { type: "button", class: "esfera", onclick: () => abrirAnuncios({ marca: m.id }) },
          arcoTicks(m.concentracion, m.concentracion + "%", 40), nombreMarca(m, true)),
          () => [m.nombre, `Sus 3 mensajes principales suman el ${m.concentracion} % de su alcance`])));
      },
      tabla() { return tabla(["Marca", "% del alcance en 3 mensajes", "Mensajes"], visibles().map((m) => [m.nombre, m.concentracion === null ? "—" : m.concentracion + " %", num(m.nMensajes)])); },
      lectura() {
        const ms = visibles().filter((m) => m.concentracion !== null && m.alcance).sort((a, b) => b.concentracion - a.concentracion);
        if (!ms.length) return "";
        const a = ms[0], z = ms[ms.length - 1];
        const frase = `${a.nombre} es la más dependiente: tres mensajes suman el ${a.concentracion} % de su alcance.`;
        return ms.length > 1 ? `${frase} ${z.nombre} reparte más (${z.concentracion} %).` : frase;
      },
    },

    lanzamientos: {
      grafico() {
        const max = Math.max(1, ...visibles().flatMap((m) => m.semanas));
        return el("div", {}, calor({
          clase: "semanas", columnas: Array.from({ length: 12 }, (_, i) => i),
          cab: (i) => el("span", { class: "cab-col" }, i === 11 ? "Últimos 7 días" : semana(i).desde),
          valor: (m, i) => m.semanas[i], texto: num, fuerza: (n) => Math.sqrt(n / max),
          ayuda: (m, i, j, n) => [`${m.nombre}: ${plural(n, "anuncio", "anuncios")}`, `Empezaron entre el ${semana(i).desde} y el ${semana(i).hasta}`, "Clic para verlos"],
          alPulsar: (m, i) => abrirAnuncios({ marca: m.id, semana: i }),
        }), rampa("Pocos", "Muchos"));
      },
      tabla() { return tabla(["Marca", ...Array.from({ length: 12 }, (_, i) => semana(i).desde)], visibles().map((m) => [m.nombre, ...m.semanas.map(num)])); },
      lectura() {
        const totales = Array.from({ length: 12 }, (_, i) => suma(visibles(), (m) => m.semanas[i]));
        const n = Math.max(...totales);
        if (!n) return "";
        const i = totales.lastIndexOf(n), m = mejor(visibles(), (x) => x.semanas[i]);
        const cuando = i === 11 ? "en los últimos 7 días" : `la semana del ${semana(i).desde}`;
        return `El mayor empujón fue ${cuando}: ${plural(n, "anuncio", "anuncios")}, ${m.semanas[i] === n ? "todos de" : `${num(m.semanas[i])} de ellos de`} ${m.nombre}.`;
      },
    },

    momento: {
      grafico() {
        const ms = [...visibles()].sort((a, b) => b.ritmo.semana - a.ritmo.semana || b.ritmo.anterior - a.ritmo.anterior);
        return el("div", { class: "momento" }, ms.map((m) => {
          const d = m.ritmo.semana - m.ritmo.anterior, max = Math.max(1, ...m.semanas);
          return el("div", { class: "fila" }, nombreMarca(m),
            miniBarras(m.semanas, 150, 34, 1),
            el("span", { class: "valor" }, num(m.ritmo.semana)),
            conGlobo(el("em", { class: "delta" + (d > 0 ? " sube" : d < 0 ? " baja" : ""), tabindex: "0" }, `${d > 0 ? "↑" : d < 0 ? "↓" : "="} ${Math.abs(d)}`),
              () => [m.nombre, `${m.ritmo.semana} esta semana, ${m.ritmo.anterior} la anterior (que siguen activos)`]));
        }));
      },
      tabla() { return tabla(["Marca", "Últimos 7 días", "7 días anteriores"], visibles().map((m) => [m.nombre, num(m.ritmo.semana), num(m.ritmo.anterior)])); },
      lectura() {
        const m = mejor(visibles(), (x) => x.ritmo.semana - x.ritmo.anterior);
        if (!m) return "";
        const d = m.ritmo.semana - m.ritmo.anterior;
        return d > 0 ? `${m.nombre} es quien más ha subido el ritmo: de ${m.ritmo.anterior} a ${m.ritmo.semana} anuncios nuevos.` : "Ninguna de las marcas elegidas ha lanzado más que la semana anterior.";
      },
    },

    dias: {
      grafico() {
        const totales = D.dias.map((_, i) => suma(visibles(), (m) => m.ritmo.dias_semana[i]));
        const max = Math.max(1, ...totales), todos = suma(totales, (x) => x);
        return el("div", { class: "capsulas" }, totales.map((n, i) => conGlobo(el("div", { tabindex: "0" }, el("b", {}, num(n)), el("span", { class: "tubo" }, el("i", { style: { "--h": (100 * n) / max + "%" } })), D.dias[i].slice(0, 3)),
          () => [D.dias[i], `${plural(n, "anuncio", "anuncios")} (${pctTexto(pct(n, todos))})`])));
      },
      tabla() { return tabla(["Marca", ...D.dias], visibles().map((m) => [m.nombre, ...m.ritmo.dias_semana.map(num)])); },
      lectura() {
        const totales = D.dias.map((_, i) => suma(visibles(), (m) => m.ritmo.dias_semana[i]));
        const todos = suma(totales, (x) => x);
        if (!todos) return "";
        const a = totales.indexOf(Math.max(...totales));
        return `El ${D.dias[a].toLowerCase()} concentra ${Math.round(pct(totales[a], todos))} de cada 100 lanzamientos.`;
      },
    },

    duracion: {
      grafico() {
        const ms = visibles();
        const TOPE = Math.min(180, Math.max(30, ...ms.flatMap((m) => m.mensajes.map((g) => g.dias || 0))));
        const x = (d) => (100 * Math.min(d, TOPE)) / TOPE;
        const maxAl = Math.max(1, ...ms.flatMap((m) => m.mensajes.map((g) => g.alcance)));
        const caja = el("div", { class: "puntos" });
        ms.forEach((m) => {
          const carril = el("div", { class: "carril" });
          [7, 30, 90].filter((d) => d < TOPE).forEach((d) => carril.append(el("i", { class: "guia", style: { left: x(d) + "%" } })));
          // los grandes primero: los pequeños quedan encima y se pueden pulsar
          [...m.mensajes].filter((g) => g.dias !== null).sort((a, b) => b.alcance - a.alcance).forEach((g, i) => {
            const lado = 9 + 19 * Math.sqrt(g.alcance / maxAl);
            const b = el("button", { type: "button", class: "burbuja", style: { left: x(g.dias) + "%", top: 22 + ((i * 37) % 57) + "%", width: lado + "px", height: lado + "px", "--c": m.color }, onclick: () => abrirAnuncios({ marca: m.id, mensaje: g }), "aria-label": `${m.nombre}: anuncio con ${g.dias} días activo` });
            carril.append(conGlobo(b, () => [`${plural(g.dias, "día", "días")} activo`, hayAlcance ? `Alcance: ${corto(g.alcance)} personas` : plural(g.copias, "copia", "copias"), recorta(g.texto || g.titulo || "Anuncio sin texto fijo", 90)]));
          });
          if (m.mediana !== null) carril.append(conGlobo(el("span", { class: "mediana", tabindex: "0", style: { left: x(m.mediana) + "%" } }), () => [`Mediana: ${plural(m.mediana, "día", "días")}`, "La mitad de sus anuncios lleva más tiempo y la otra mitad, menos"]));
          caja.append(nombreMarca(m), carril);
        });
        const marcasEje = [0, 7, 30, 90, 180].filter((d) => d < TOPE).concat(TOPE).filter((d, i, a) => i === a.length - 1 || x(a[i + 1]) - x(d) > 5);
        caja.append(el("span", {}), el("div", { class: "eje" }, marcasEje.map((d) => el("span", { style: { left: x(d) + "%" } }, d === TOPE && TOPE === 180 ? "180+ días" : d === TOPE ? `${d} días` : String(d)))));
        return caja;
      },
      tabla() { return tabla(["Marca", ...D.tramos, "Mediana (días)", "Récord (días)"], visibles().map((m) => [m.nombre, ...m.tramos.map(num), m.mediana ?? "—", m.maximo ?? "—"])); },
      lectura() {
        const ms = visibles().filter((m) => m.maximo !== null);
        if (!ms.length) return "";
        const vieja = mejor(ms, (m) => m.maximo), rapida = mejor(ms, (m) => -m.mediana);
        const frase = `La pieza más veterana es de ${vieja.nombre}: ${plural(vieja.maximo, "día", "días")}.`;
        const hasta = rapida.mediana ? `no pasa de ${plural(rapida.mediana, "día", "días")}` : "ha empezado hoy mismo";
        return ms.length > 1 ? `${frase} ${rapida.nombre} es quien más renueva: la mitad de sus anuncios ${hasta}.` : frase;
      },
    },

    argumentos: {
      grafico() {
        return el("div", {}, calor({
          clase: "argumentos", columnas: Object.keys(D.argumentos),
          cab: (a) => conGlobo(el("span", { class: "cab-col", tabindex: "0" }, a), () => [a, D.argumentos[a]]),
          valor: (m, a) => pct(m.argumentos[a] || 0, m.nMensajes), texto: pctTexto, fuerza: (v) => v / 100,
          ayuda: (m, a) => [`${m.nombre} · ${a}`, `${m.argumentos[a]} de sus ${plural(m.nMensajes, "mensaje", "mensajes")}`, D.argumentos[a], "Clic para leerlos"],
          alPulsar: (m, a) => abrirAnuncios({ marca: m.id, argumento: a }),
        }), rampa("0 %", "100 %"));
      },
      tabla() {
        const nombres = Object.keys(D.argumentos);
        return tabla(["Marca", "Mensajes", ...nombres], visibles().map((m) => [m.nombre, num(m.nMensajes), ...nombres.map((a) => pctTexto(pct(m.argumentos[a] || 0, m.nMensajes)))]));
      },
      lectura() {
        const orden = argumentoComun();
        if (!orden[0]?.n) return "Los textos de las marcas elegidas no usan ninguno de estos argumentos.";
        const a = orden[0].a, m = mejor(visibles(), (x) => pct(x.argumentos[a] || 0, x.nMensajes)), raro = orden[orden.length - 1];
        return `${a} es el argumento común y ${m.nombre} quien más lo usa (${pctTexto(pct(m.argumentos[a], m.nMensajes))}). El menos explotado: ${raro.a.toLowerCase()}.`;
      },
    },

    enfoque: {
      grafico() {
        const ms = [...visibles()].sort((a, b) => conOferta(b) - conOferta(a));
        return el("div", { class: "filas enfoque" }, ms.map((m) => el("div", { class: "fila" }, nombreMarca(m),
          conGlobo(el("span", { tabindex: "0" }, pista(conOferta(m))), () => [m.nombre, `${pctTexto(conOferta(m))} de sus mensajes habla de precio u oferta`]),
          el("b", {}, pctTexto(conOferta(m))))), el("div", { class: "extremos" }, el("span", {}), el("div", {}, el("span", {}, "Marca y producto"), el("span", {}, "Todo precio y oferta")), el("b", {})));
      },
      tabla() { return tabla(["Marca", "Mensajes con precio u oferta", "Mensajes analizados"], visibles().map((m) => [m.nombre, pctTexto(conOferta(m)), num(m.mensajes.length)])); },
      lectura() {
        const ms = [...visibles()].sort((a, b) => conOferta(b) - conOferta(a));
        if (ms.length < 2) return "";
        const a = ms[0], z = ms[ms.length - 1];
        return `${a.nombre} es la que más empuja por precio (${pctTexto(conOferta(a))} de sus mensajes); ${z.nombre}, la que menos (${pctTexto(conOferta(z))}).`;
      },
    },

    redaccion: {
      grafico() {
        const celda = (v) => el("td", { class: "num" }, v + " %", pista(v));
        return el("div", { class: "scroll-x" }, el("table", { class: "redaccion" },
          el("thead", {}, el("tr", {}, ["Marca", "Caracteres", "Emojis", "Preguntas", "Cifras"].map((c, i) => el("th", { class: i ? "num" : "", scope: "col" }, c)))),
          el("tbody", {}, visibles().map((m) => el("tr", {}, el("th", { scope: "row" }, nombreMarca(m)),
            m.redaccion.con_texto ? [el("td", { class: "num" }, num(m.redaccion.largo)), celda(m.redaccion.emoji), celda(m.redaccion.pregunta), celda(m.redaccion.cifra)]
              : el("td", { colspan: "4" }, "Sin textos fijos"))))));
      },
      tabla() { return tabla(["Marca", "Mensajes con texto", "Longitud habitual", "Con emojis", "Con preguntas", "Con cifras"], visibles().map((m) => [m.nombre, num(m.redaccion.con_texto), m.redaccion.largo ?? "—", m.redaccion.emoji + " %", m.redaccion.pregunta + " %", m.redaccion.cifra + " %"])); },
      lectura() {
        const ms = visibles().filter((m) => m.redaccion.con_texto).sort((a, b) => b.redaccion.largo - a.redaccion.largo);
        if (ms.length < 2) return "";
        const a = ms[0], z = ms[ms.length - 1];
        return `${a.nombre} escribe largo (${num(a.redaccion.largo)} caracteres) y ${z.nombre} va al grano (${num(z.redaccion.largo)}).`;
      },
    },

    palabras: {
      grafico(grande) {
        const lista = agrupa((m) => m.palabras, "palabra").slice(0, grande ? 60 : 28);
        if (!lista.length) return vacio("No hay textos suficientes.");
        const max = lista[0].total, min = lista[lista.length - 1].total;
        // orden alfabético: el tamaño, no la posición, indica cuánto se usa
        return el("div", { class: "nube" }, [...lista].sort((a, b) => a.nombre.localeCompare(b.nombre, "es")).map((p) => {
          const f = max === min ? 0.5 : (p.total - min) / (max - min);
          const b = el("button", { type: "button", class: f > 0.5 ? "fuerte" : "", style: { "--f": f.toFixed(2) }, onclick: () => abrirAnuncios({ palabra: p.nombre }) }, p.nombre);
          return conGlobo(b, () => [`«${p.nombre}»`, plural(p.total, "mensaje", "mensajes"), p.marcas.map((x) => `${x.m.nombre} ${x.n}`).join(", ")]);
        }));
      },
      tabla() { return tabla(["Palabra", "Mensajes", "Marcas"], agrupa((m) => m.palabras, "palabra").slice(0, 60).map((p) => [p.nombre, num(p.total), p.marcas.map((x) => x.m.nombre).join(", ")])); },
      lectura() {
        const [a, b] = agrupa((m) => m.palabras, "palabra");
        return a && b ? `«${a.nombre}» y «${b.nombre}» son las más repetidas, con ${num(a.total)} y ${num(b.total)} mensajes.` : "";
      },
    },

    llamadas: {
      grafico() {
        const lista = agrupa((m) => m.redaccion.llamadas, "verbo").slice(0, 8);
        if (!lista.length) return vacio("Sus mensajes no usan verbos de llamada a la acción reconocibles.");
        const max = lista[0].total;
        return el("div", { class: "llamadas" }, lista.map((v) => el("div", { class: "fila" }, el("span", { class: "marca-btn" }, v.nombre),
          conGlobo(el("span", { tabindex: "0" }, pista((100 * v.total) / max)), () => [`«${v.nombre}»`, v.marcas.map((x) => `${x.m.nombre}: ${x.n}`).join(", ")]),
          el("b", {}, num(v.total)))));
      },
      tabla() { return tabla(["Verbo", "Mensajes", "Marcas"], agrupa((m) => m.redaccion.llamadas, "verbo").map((v) => [v.nombre, num(v.total), v.marcas.map((x) => x.m.nombre).join(", ")])); },
      lectura() {
        const [a] = agrupa((m) => m.redaccion.llamadas, "verbo");
        return a ? `«${a.nombre}» es la petición más habitual: la usan ${plural(a.marcas.length, "marca", "marcas")} en ${plural(a.total, "mensaje", "mensajes")}.` : "";
      },
    },

    ganchos: {
      grafico() {
        const lista = visibles().map((m) => ({ m, g: m.mensajes.find((g) => g.texto) })).filter((x) => x.g);
        if (!lista.length) return vacio("Las marcas elegidas no tienen anuncios con texto fijo.");
        return el("div", { class: "ganchos" }, lista.map(({ m, g }, i) => el("button", { type: "button", class: "gancho t-" + TONOS[i % TONOS.length], onclick: () => abrirAnuncios({ marca: m.id, mensaje: g }) },
          el("q", {}, primeraFrase(g.texto)), el("span", {}, el("span", { class: "marca-btn" }, punto(m), el("span", {}, m.nombre)), hayAlcance ? `${corto(g.alcance)} personas` : plural(g.dias || 0, "día", "días")))));
      },
      tabla() { return tabla(["Marca", "Primera frase", "Alcance", "Días"], visibles().flatMap((m) => m.mensajes.filter((g) => g.texto).slice(0, 5).map((g) => [m.nombre, primeraFrase(g.texto), num(g.alcance), g.dias ?? "—"]))); },
      lectura() { return ""; },
    },

    ofertas: {
      grafico(grande) {
        const lista = ofertasVisibles();
        if (!lista.length) return vacio("Las marcas elegidas no mencionan ofertas, precios ni condiciones en sus textos.");
        const tope = grande ? lista.length : impresion ? 12 : 9;
        const n = visibles().length;
        const caja = el("div", { class: "ofertas" }, lista.slice(0, tope).map((o, i) => el("div", { class: "oferta t-" + TONOS[(i + Math.floor(i / 3)) % TONOS.length] },
          el("span", { class: "tipo" }, o.tipo, el("em", {}, `${o.marcas.length} de ${plural(n, "marca", "marcas")}`)),
          el("button", { type: "button", class: "nombre", onclick: () => abrirAnuncios({ oferta: o.texto }) }, o.texto),
          pista((100 * o.marcas.length) / n),
          el("div", { class: "quien" }, o.marcas.map(({ m, n: veces_ }) => conGlobo(el("button", { type: "button", class: "ficha", onclick: () => abrirAnuncios({ marca: m.id, oferta: o.texto }) }, punto(m), el("span", {}, m.nombre), el("small", {}, num(veces_))),
            () => [m.nombre, `${plural(veces_, "mensaje", "mensajes")} con «${o.texto}»`, "Clic para leerlos"]))))));
        return el("div", {}, caja, lista.length > tope && el("button", { type: "button", class: "mas", onclick: () => ampliar("ofertas") }, `Ver las ${lista.length} ofertas`));
      },
      tabla() { return tabla(["Oferta", "Tipo", "Marcas que la usan", "Mensajes"], ofertasVisibles().map((o) => [o.texto, o.tipo, o.marcas.map((x) => x.m.nombre).join(", "), num(o.total)])); },
      lectura() {
        const lista = ofertasVisibles();
        if (!lista.length || visibles().length < 2) return "";
        const a = lista[0], solas = lista.filter((o) => o.marcas.length === 1).length;
        const comun = a.marcas.length > 1 ? `«${a.texto}» es la promesa más compartida (${a.marcas.length} marcas).` : "Ninguna oferta se repite entre marcas.";
        return solas ? `${comun} ${plural(solas, "oferta es", "ofertas son")} de una sola marca.` : comun;
      },
    },

    edades: {
      grafico() {
        if (!visibles().some((m) => m.publico.con_edad)) return vacio("Meta no ha entregado la segmentación por edad de estos anuncios.");
        return el("div", {}, calor({
          clase: "edades", columnas: D.tramosEdad, valor: (m, c, j) => m.publico.edades[j] || 0, texto: (v) => String(Math.round(v)), fuerza: (v) => v / 100,
          ayuda: (m, c, j, v) => [`${m.nombre} · ${c} años`, `${pctTexto(v)} de sus anuncios incluye esta edad`],
        }), rampa("Ninguno", "Todos"));
      },
      tabla() { return tabla(["Marca", ...D.tramosEdad], visibles().map((m) => [m.nombre, ...m.publico.edades.map((v) => (v === null ? "—" : v + " %"))])); },
      lectura() {
        const ms = visibles().filter((m) => m.publico.con_edad);
        if (!ms.length) return "";
        const peso = suma(ms, (m) => m.publico.con_edad);
        const medias = D.tramosEdad.map((_, j) => suma(ms, (m) => m.publico.edades[j] * m.publico.con_edad) / peso);
        // los menores casi nunca se incluyen: se comparan los tramos adultos
        const adultas = medias.slice(1);
        const a = medias.indexOf(Math.max(...adultas), 1), z = medias.indexOf(Math.min(...adultas), 1);
        if (medias[a] - medias[z] < 5) return "Apenas filtran por edad: todos los tramos adultos reciben casi los mismos anuncios.";
        return `El tramo de ${D.tramosEdad[a]} años es el más buscado (${pctTexto(medias[a])} de los anuncios) y el de ${D.tramosEdad[z]} el menos (${pctTexto(medias[z])}).`;
      },
    },

    genero: {
      grafico() {
        const ms = visibles().filter((m) => m.publico.genero);
        if (!ms.length) return vacio("Meta no ha entregado la segmentación por género.");
        const partes = [["todos", "Todos"], ["mujeres", "Solo mujeres"], ["hombres", "Solo hombres"]];
        return el("div", {}, el("div", { class: "filas" }, ms.map((m) => el("div", { class: "fila" }, nombreMarca(m),
          conGlobo(el("span", { class: "apilada", tabindex: "0" }, partes.filter(([k]) => m.publico.genero[k]).map(([k]) => el("i", { class: "g-" + k, style: { "--f": m.publico.genero[k] } }))), () => [m.nombre, ...partes.map(([k, n]) => `${n}: ${m.publico.genero[k]} %`)]),
          el("b", {}, m.publico.genero.todos + " %")))),
          el("div", { class: "claves" }, partes.map(([k, n]) => el("span", {}, el("i", { class: "g-" + k }), n))));
      },
      tabla() { return tabla(["Marca", "Todos", "Solo mujeres", "Solo hombres"], visibles().filter((m) => m.publico.genero).map((m) => [m.nombre, m.publico.genero.todos + " %", m.publico.genero.mujeres + " %", m.publico.genero.hombres + " %"])); },
      lectura() {
        const ms = visibles().filter((m) => m.publico.genero);
        if (!ms.length) return "";
        const a = mejor(ms, (m) => 100 - m.publico.genero.todos);
        if (a.publico.genero.todos >= 95) return "Ninguna segmenta por género de forma apreciable.";
        const g = a.publico.genero.mujeres >= a.publico.genero.hombres ? "mujeres" : "hombres";
        return `${a.nombre} es quien más segmenta: dirige solo a ${g} el ${a.publico.genero[g]} % de sus anuncios.`;
      },
    },

    lugares: {
      grafico(grande) {
        const ms = visibles().filter((m) => m.lugares.con_dato);
        if (!ms.length) return vacio("Meta no ha entregado las zonas de segmentación.");
        const pais = suma(ms, (m) => m.lugares.todo_el_pais * m.lugares.con_dato) / suma(ms, (m) => m.lugares.con_dato);
        const lista = agrupa((m) => m.lugares.zonas, "nombre").slice(0, grande ? 30 : 8);
        const max = lista[0]?.total || 1;
        return el("div", {}, el("p", { class: "destacado" }, el("b", {}, pctTexto(pais)), el("span", {}, "de los anuncios apunta a toda España")),
          el("div", { class: "zonas" }, lista.map((z) => el("div", { class: "fila" }, el("span", { class: "marca-btn" }, el("span", {}, z.nombre)), pista((100 * z.total) / max), el("b", {}, num(z.total)),
            el("div", { class: "quien" }, z.marcas.map((x) => conGlobo(el("span", { class: "ficha", tabindex: "0" }, punto(x.m), el("small", {}, num(x.n))), () => [x.m.nombre, `${plural(x.n, "anuncio", "anuncios")} en ${z.nombre}`])))))));
      },
      tabla() { return tabla(["Zona", "Anuncios", "Marcas"], agrupa((m) => m.lugares.zonas, "nombre").map((z) => [z.nombre, num(z.total), z.marcas.map((x) => x.m.nombre).join(", ")])); },
      lectura() {
        const [a] = agrupa((m) => m.lugares.zonas, "nombre");
        return a ? `${a.nombre} es la zona concreta más repetida: ${plural(a.total, "anuncio", "anuncios")} de ${plural(a.marcas.length, "marca", "marcas")}. Cada marca solo muestra sus 10 zonas principales.` : "";
      },
    },

    idiomas: {
      grafico() {
        const nombres = [...new Set(D.marcas.flatMap((m) => m.idiomas.map((i) => i.nombre)))].slice(0, 4);
        const ms = visibles().filter((m) => m.idiomas.length);
        if (!ms.length) return vacio("Meta no ha indicado el idioma de estos anuncios.");
        const resto = (m) => Math.max(0, 100 - suma(m.idiomas.filter((i) => nombres.includes(i.nombre)), (i) => i.pct));
        const falta = ms.some((m) => resto(m) > 1);
        return el("div", {}, el("div", { class: "filas" }, ms.map((m) => el("div", { class: "fila" }, nombreMarca(m),
          conGlobo(el("span", { class: "apilada", tabindex: "0" }, m.idiomas.filter((i) => nombres.includes(i.nombre)).map((i) => el("i", { class: "i-" + nombres.indexOf(i.nombre), style: { "--f": i.pct } })), resto(m) > 1 ? el("i", { class: "i-sin", style: { "--f": resto(m) } }) : null),
            () => [m.nombre, ...m.idiomas.map((i) => `${i.nombre}: ${i.pct} %`), ...(resto(m) > 1 ? [`Otros o sin dato: ${resto(m)} %`] : [])]),
          el("b", {}, m.idiomas[0].pct + " %")))), el("div", { class: "claves" }, nombres.map((n, i) => el("span", {}, el("i", { class: "i-" + i }), n)), falta ? el("span", {}, el("i", { class: "i-sin" }), "Otros o sin dato") : null));
      },
      tabla() { return tabla(["Marca", "Idiomas"], visibles().map((m) => [m.nombre, m.idiomas.map((i) => `${i.nombre} ${i.pct} %`).join(", ") || "—"])); },
      lectura() {
        const ms = visibles().filter((m) => m.idiomas.length);
        const otras = ms.filter((m) => m.idiomas.some((i) => i.nombre !== "Castellano"));
        if (!ms.length) return "";
        if (!otras.length) return ms.every((m) => suma(m.idiomas, (i) => i.pct) >= 99) ? "Todas publican solo en castellano." : "Donde Meta indica el idioma, todas publican en castellano.";
        const m = mejor(otras, (x) => suma(x.idiomas.filter((i) => i.nombre !== "Castellano"), (i) => i.pct));
        const i = mejor(m.idiomas.filter((x) => x.nombre !== "Castellano"), (x) => x.pct);
        return `${m.nombre} es quien más sale del castellano: ${i.pct} % de sus anuncios en ${i.nombre.toLowerCase()}.`;
      },
    },

    canales: {
      grafico() {
        const canales = nombresCanales();
        return el("div", {}, calor({
          clase: "canales", columnas: canales, valor: canal, texto: pctTexto, fuerza: (v) => v / 100,
          ayuda: (m, c, j, v) => [`${m.nombre} en ${c}`, `${pctTexto(v)} de sus anuncios sale aquí`],
        }), rampa("0 %", "100 %"));
      },
      tabla() { const canales = nombresCanales(); return tabla(["Marca", ...canales], visibles().map((m) => [m.nombre, ...canales.map((c) => pctTexto(canal(m, c)))])); },
      lectura() {
        const total = suma(visibles(), (m) => m.activos);
        const medias = nombresCanales().map((c) => ({ c, v: suma(visibles(), (m) => canal(m, c) * m.activos) / (total || 1) })).sort((a, b) => b.v - a.v);
        if (medias.length < 2) return "";
        return `${medias[0].c} está en el ${pctTexto(medias[0].v)} de los anuncios; ${medias[medias.length - 1].c}, en el ${pctTexto(medias[medias.length - 1].v)}.`;
      },
    },
  };

  /* ------------------------------------------------------------------ portada: las losetas del resumen */
  const cabecera = (titulo, etiqueta) => el("div", { class: "cab" }, el("span", {}, titulo), etiqueta ? el("em", {}, etiqueta) : null);
  const pon = (id, ...piezas) => document.getElementById(id)?.replaceChildren(...piezas.flat().filter(Boolean));
  const pills = (ms, extra) => el("div", { class: "pills" }, ms.map((m) => el("span", {}, punto(m), m.nombre, extra ? " " + extra(m) : null)));
  const enlaceMeta = (url) => (String(url).startsWith("https://www.facebook.com/") ? el("div", { class: "pills" }, el("a", { href: url, target: "_blank", rel: "noopener" }, "Ver el anuncio en Meta")) : null);
  const clavePrincipal = hayAlcance ? "alcance" : "activos";

  function pintarEstrella() {
    const p = D.portada, marcas = (p.marcas || []).map((id) => marcaPorId.get(id)).filter(Boolean);
    if (p.diseno === "duelo" && p.duelo?.length === 2) {
      const lado = (d) => { const m = marcaPorId.get(d.id); return el("div", {}, el("span", { class: "quien-es" }, punto(m), m.nombre), el("b", { class: "num-xl" }, d.valor.replace(/\s%/, "%")), el("span", { class: "nota-l" }, d.nota)); };
      const [a, b] = p.duelo, resto = 100 - a.parte - b.parte;
      pon("estrella", cabecera("Cara a cara", p.tipo === "duelo" ? "Alcance" : "Volumen y alcance"), el("div", { class: "versus" }, lado(a), lado(b)),
        el("div", { class: "partida" }, [a, b].map((d) => el("i", { style: { "--f": Math.max(1, d.parte), "--c": marcaPorId.get(d.id).color } })), resto > 1 ? el("i", { style: { "--f": resto } }) : null),
        el("p", { class: "nota-l", style: { "margin-top": "12px" } }, p.tipo === "duelo" ? "El tramo apagado es el resto de marcas." : "Dos formas de medir lo mismo, y dos ganadoras distintas."));
    } else if (p.diseno === "cita" && p.cita) {
      pon("estrella", cabecera("La pieza que resiste", `${p.cita.dias} días`), el("p", { class: "cita-xl" }, `“${recorta(p.cita.texto.replace(/\s+/g, " "), 130)}”`), pills(marcas.slice(0, 1)), enlaceMeta(p.cita.url));
    } else if (p.diseno === "lista") {
      pon("estrella", cabecera("La promesa común", `${marcas.length} marcas`), el("p", { class: "oferta-xl" }, p.oferta), pills(marcas));
    } else if (p.diseno === "barra") {
      const total = suma(D.marcas, (m) => m[clavePrincipal]), max = Math.max(...D.marcas.map((m) => m[clavePrincipal]));
      pon("estrella", cabecera("Reparto", `${D.marcas.length} marcas`), el("div", { class: "al-fondo" }, el("b", { class: "num-xl" }, pctTexto(pct(max, total)).replace(/\s/, "")), el("span", { class: "nota-l" }, "es lo máximo que reúne una sola marca")),
        el("div", { class: "partida" }, D.marcas.filter((m) => m[clavePrincipal]).map((m) => el("i", { style: { "--f": pct(m[clavePrincipal], total), "--c": m.color } }))),
        el("div", { class: "leyenda" }, D.marcas.map((m) => el("span", {}, punto(m), el("b", {}, pctTexto(pct(m[clavePrincipal], total))), m.nombre))));
    } else if (p.cifra?.serie) {
      const max = Math.max(1, ...p.cifra.serie);
      pon("estrella", cabecera("Acelerón", marcas[0]?.nombre), el("div", { style: { "margin-top": "16px" } }, el("b", { class: "num-xl" }, p.cifra.valor), el("span", { class: "nota-l" }, p.cifra.nota)),
        el("div", { class: "capsulas", style: { "grid-template-columns": "repeat(12, minmax(0, 1fr))", gap: "6px" } }, p.cifra.serie.map((v) => el("div", {}, el("span", { class: "tubo" }, el("i", { style: { "--h": (100 * v) / max + "%" } }))))),
        el("p", { class: "nota-l centrado" }, "Sus lanzamientos de las últimas 12 semanas"));
    } else if (p.cifra) {
      const arco = arcoTicks(p.cifra.parte ?? 100, String(p.cifra.valor).replace(/\s%/, "%"));
      arco.setAttribute("class", "arco");
      arco.querySelector("text").setAttribute("style", "font-size:40px;font-weight:500;letter-spacing:-2.5px");
      pon("estrella", cabecera(p.tipo === "argumento" ? "El argumento común" : p.tipo === "solo" ? "En marcha" : "Cuota de alcance", p.tipo === "argumento" ? `${marcas.length} marcas` : marcas[0]?.nombre),
        arco, el("p", { class: "nota-l centrado" }, p.cifra.nota));
    }
  }

  /* curva suave que no se sale de los valores reales */
  function suave(pts) {
    let d = `M${pts[0][0]},${pts[0][1]}`;
    for (let i = 0; i < pts.length - 1; i++) {
      const [x0, y0] = pts[Math.max(0, i - 1)], [x1, y1] = pts[i], [x2, y2] = pts[i + 1], [x3, y3] = pts[Math.min(pts.length - 1, i + 2)];
      const lim = (v) => Math.min(Math.max(v, Math.min(y1, y2)), Math.max(y1, y2));
      d += ` C${x1 + (x2 - x0) / 6},${lim(y1 + (y2 - y0) / 6)} ${x2 - (x3 - x1) / 6},${lim(y2 - (y3 - y1) / 6)} ${x2},${y2}`;
    }
    return d;
  }

  function pintarPortada() {
    pintarEstrella();
    const todas = D.marcas, tipo = D.portada.tipo;

    const dias = D.dias.map((_, i) => suma(todas, (m) => m.ritmo.dias_semana[i])), maxD = Math.max(1, ...dias), nDias = suma(dias, (x) => x);
    const favorito = D.dias[dias.indexOf(Math.max(...dias))];
    pon("p-dias", cabecera("Día de lanzamiento", "Activos"), el("div", { style: { "margin-top": "14px" } }, el("b", { class: "num-xl" }, favorito.slice(0, 3)), el("span", { class: "nota-l" }, `el preferido: ${pctTexto(pct(Math.max(...dias), nDias))} de los anuncios`)),
      el("div", { class: "capsulas" }, dias.map((n, i) => conGlobo(el("div", { tabindex: "0" }, el("span", { class: "tubo" }, el("i", { style: { "--h": (100 * n) / maxD + "%" } })), "LMXJVSD"[i]), () => [D.dias[i], plural(n, "anuncio", "anuncios")]))));

    const total = suma(todas, (m) => m[clavePrincipal]), orden = [...todas].filter((m) => m[clavePrincipal]);
    pon("p-atencion", el("div", { class: "cab" }, el("span", {}, hayAlcance ? "Quién ocupa la atención" : "Quién publica más"), el("em", {}, hayAlcance ? `${corto(total)} de alcance` : plural(total, "anuncio", "anuncios"))),
      el("div", { class: "codigo" }, orden.map((m) => conGlobo(el("button", { type: "button", style: { "--f": Math.max(1.5, pct(m[clavePrincipal], total)), "--c": m.color }, onclick: () => abrirFicha(m), "aria-label": m.nombre }), () => [m.nombre, pctTexto(pct(m[clavePrincipal], total))]))),
      el("div", { class: "leyenda" }, todas.map((m) => el("span", {}, punto(m), el("b", {}, pctTexto(pct(m[clavePrincipal], total))), m.nombre))));

    const serie = Array.from({ length: 30 }, (_, i) => suma(todas, (m) => m.serie[i]));
    const tope = Math.max(10, Math.ceil(Math.max(...serie) / 10) * 10), ip = serie.indexOf(Math.max(...serie));
    const pts = serie.map((v, i) => [36 + (i * 500) / 29, 190 - (168 * v) / tope]);
    const semanaN = suma(serie.slice(-7), (x) => x), previa = suma(serie.slice(-14, -7), (x) => x), dif = semanaN - previa;
    const g = svg("svg", { class: "curva", viewBox: "0 0 540 222", role: "img", "aria-label": `Anuncios lanzados por día en los últimos 30 días. Máximo ${serie[ip]} el ${diaMes(29 - ip)}.` },
      svg("defs", {}, svg("linearGradient", { id: "degradado", x1: 0, y1: 0, x2: 0, y2: 1 }, svg("stop", { offset: 0, style: "stop-color: var(--dato)", "stop-opacity": ".3" }), svg("stop", { offset: 1, style: "stop-color: var(--dato)", "stop-opacity": "0" }))),
      [0, 0.5, 1].map((f) => [svg("line", { class: "rej", x1: 36, x2: 540, y1: 190 - 168 * f, y2: 190 - 168 * f }), svg("text", { x: 0, y: 194 - 168 * f }, Math.round(tope * f))]),
      svg("path", { class: "area", d: `${suave(pts)} L536,190 L36,190Z` }), svg("path", { class: "trazo", d: suave(pts) }));
    if (serie[ip]) {
      const [px, py] = pts[ip], cx = Math.min(464, Math.max(108, px));
      g.append(svg("circle", { class: "pico", cx: px, cy: py, r: 7 }), svg("g", { class: "etiqueta" }, svg("rect", { x: cx - 76, y: py - 42, width: 152, height: 28, rx: 14 }), svg("text", { x: cx, y: py - 23.5, style: "fill:#0a0a0a" }, `${diaMes(29 - ip)}: ${plural(serie[ip], "anuncio", "anuncios")}`)));
    }
    [0, 10, 20, 29].forEach((i) => g.append(svg("text", { x: pts[i][0], y: 216, "text-anchor": i === 29 ? "end" : "middle" }, diaMes(29 - i))));
    pon("p-curva", cabecera("Lanzamientos por día", `${dif > 0 ? "↑" : dif < 0 ? "↓" : "="} ${Math.abs(dif)} esta semana`), el("p", { class: "nota-l", style: { "margin-top": "8px" } }, "Anuncios activos hoy según el día en que empezaron. Últimos 30 días."), g);

    // si la portada ya cuenta la oferta o el acelerón, la loseta cuenta otra cosa
    const ofertas = ofertasDe(todas);
    if (ofertas.length && tipo !== "oferta") {
      const o = ofertas[0];
      pon("p-oferta", cabecera(o.marcas.length > 1 ? "La oferta que se repite" : "Una oferta destacada", o.tipo), el("p", { class: "oferta-xl" }, o.texto), pills(o.marcas.map((x) => x.m)),
        el("p", { class: "nota-l", style: { "margin-top": "10px" } }, `La usan ${o.marcas.length} de ${plural(todas.length, "marca", "marcas")}`));
    } else {
      const orden_ = Object.keys(D.argumentos).map((a) => ({ a, n: suma(todas, (m) => m.argumentos[a] || 0) })).sort((x, y) => y.n - x.n)[0];
      const msjs = suma(todas, (m) => m.nMensajes);
      pon("p-oferta", cabecera("El argumento más usado", `${pctTexto(pct(orden_.n, msjs))} de los mensajes`), el("p", { class: "oferta-xl" }, orden_.n ? orden_.a : "Sin uno claro"),
        el("p", { class: "nota-l", style: { "margin-top": "14px" } }, orden_.n ? D.argumentos[orden_.a] : ""), orden_.n ? pills(todas.filter((m) => m.argumentos[orden_.a])) : null);
    }

    const n = suma(todas, (m) => m.activos);
    const plat = nombresCanales().map((c) => ({ c, v: suma(todas, (m) => canal(m, c) * m.activos) / (n || 1) })).sort((a, b) => b.v - a.v).slice(0, 5);
    pon("p-plat", cabecera("Plataformas", "% anuncios"), el("div", { class: "al-fondo" }, plat.map((x) => el("div", { class: "medidor" }, el("div", {}, el("span", {}, x.c), el("b", {}, pctTexto(x.v).replace(/\s/, ""))), el("i", {}, el("i", { style: { "--w": x.v + "%" } }))))));

    const subida = (m) => m.ritmo.semana - m.ritmo.anterior;
    const acelera = mejor(todas, subida), veloz = mejor(todas, (m) => m.nuevos), vieja = mejor(todas.filter((m) => m.maximo !== null), (m) => m.maximo);
    const ritmoDe = (titulo, m, cifra, nota) => pon("p-acelera", cabecera(titulo, "7 días"), el("div", { class: "acelera" }, el("div", {}, el("b", { class: "num-xl" }, cifra), el("p", {}, m.nombre), el("span", { class: "nota-l" }, nota)), miniBarras(m.semanas, 260, 100, 1)));
    if (tipo !== "ofensiva" && acelera && subida(acelera) > 0) {
      ritmoDe("Quién pisa el acelerador", acelera, "+" + subida(acelera), `anuncios nuevos más que la semana anterior: de ${acelera.ritmo.anterior} a ${acelera.ritmo.semana}`);
    } else if (tipo !== "ofensiva" && veloz?.nuevos) {
      ritmoDe("Quién más lanza", veloz, num(veloz.nuevos), `anuncios nuevos, de ${veloz.activos} activos`);
    } else if (vieja) {
      pon("p-acelera", cabecera("El anuncio más veterano", "Récord"), el("div", { class: "acelera" }, el("div", {}, el("b", { class: "num-xl" }, num(vieja.maximo)), el("p", {}, vieja.nombre), el("span", { class: "nota-l" }, "días activo sin apagarse")), miniBarras(vieja.semanas, 260, 100, 1)));
    }
  }

  /* ------------------------------------------------------------------ anuncios */
  const todosLosMensajes = () => visibles().flatMap((m) => m.mensajes.map((g) => ({ m, g })));
  const ORDENES = {
    alcance: ["Más alcance", (a, b) => b.g.alcance - a.g.alcance],
    recientes: ["Más recientes", (a, b) => (a.g.dias_reciente ?? 1e6) - (b.g.dias_reciente ?? 1e6) || b.g.alcance - a.g.alcance],
    duraderos: ["Más duraderos", (a, b) => (b.g.dias ?? -1) - (a.g.dias ?? -1)],
    copias: ["Más repetidos", (a, b) => b.g.copias - a.g.copias || b.g.alcance - a.g.alcance],
  };
  if (!hayAlcance) delete ORDENES.alcance;
  const contiene = (m, g, busca) => `${m.nombre} ${g.titulo} ${g.texto}`.toLocaleLowerCase("es").includes(busca);

  function tarjeta({ m, g }) {
    const texto = g.texto || "";
    const seguro = typeof g.url === "string" && g.url.startsWith("https://www.facebook.com/");
    const dato = (valor, nombre) => el("div", {}, el("b", {}, valor), el("span", {}, nombre));
    const t = el("article", { class: "anuncio" },
      el("header", {}, nombreMarca(m), g.nuevo && el("em", { class: "nuevo" }, "Nuevo")),
      g.titulo && el("h4", {}, recorta(g.titulo, 110)),
      el("p", { class: "texto" }, texto || "Anuncio de catálogo: Meta no entrega un texto fijo."),
      texto.length > 220 && el("button", { type: "button", class: "leer", onclick: (e) => { const abierto = t.classList.toggle("abierto"); e.target.textContent = abierto ? "Recoger" : "Leer entero"; } }, "Leer entero"),
      (g.ofertas.length || g.argumentos.length) ? el("div", { class: "etiquetas" },
        g.ofertas.slice(0, 4).map((o) => el("span", { class: "oferta-tag" }, o[1])),
        g.argumentos.slice(0, 4).map((a) => el("span", {}, a))) : null,
      el("div", { class: "cifras" },
        hayAlcance && dato(corto(g.alcance), "alcance"),
        dato(g.dias === null ? "—" : num(g.dias), g.dias === 1 ? "día activo" : "días activo"),
        dato(num(g.copias), g.copias === 1 ? "anuncio" : "anuncios iguales")),
      seguro && el("a", { href: g.url, target: "_blank", rel: "noopener" }, "Ver el anuncio en Meta"));
    return t;
  }

  /* ------------------------------------------------------------------ explorador */
  function pintarExplorador() {
    const f = estado.explorador, caja = document.getElementById("lista");
    if (!caja) return;
    if (impresion) {  // en papel: los tres principales de cada marca
      caja.replaceChildren(...D.marcas.flatMap((m) => m.mensajes.slice(0, 3).map((g) => tarjeta({ m, g }))));
      return;
    }
    const busca = f.texto.trim().toLocaleLowerCase("es");
    const lista = todosLosMensajes().filter(({ m, g }) =>
      (!f.argumento || g.argumentos.includes(f.argumento)) &&
      (!f.oferta || g.ofertas.some((o) => o[1] === f.oferta)) &&
      (!busca || contiene(m, g, busca))).sort(ORDENES[f.orden][1]);
    caja.replaceChildren(...(lista.length ? lista.slice(0, f.cuantos).map(tarjeta) : [vacio("Ningún anuncio cumple esos filtros. Quita alguno para ver más.")]));
    document.getElementById("cuenta").textContent = plural(lista.length, "mensaje", "mensajes");
    const mas = document.getElementById("ver-mas");
    mas.hidden = lista.length <= f.cuantos;
    mas.textContent = `Ver ${Math.min(12, lista.length - f.cuantos)} más`;
  }
  function montarExplorador() {
    const caja = document.getElementById("controles");
    const f = estado.explorador;
    const cambia = (k) => (e) => { f[k] = e.target.value; f.cuantos = 12; pintarExplorador(); };
    const selector = (nombre, k, opciones) => el("label", {}, el("span", {}, nombre),
      el("select", { onchange: cambia(k) }, opciones.map(([v, t]) => el("option", { value: v, selected: f[k] === v }, t))));
    const ofertas = [...new Set(D.marcas.flatMap((m) => m.ofertas.map((o) => o.texto)))].sort((a, b) => a.localeCompare(b, "es"));
    caja.replaceChildren(
      el("label", { class: "busqueda" }, el("span", {}, "Buscar en los textos"), el("input", { type: "search", placeholder: "Por ejemplo: matrícula", value: f.texto || null, oninput: cambia("texto") })),
      selector("Argumento", "argumento", [["", "Todos"], ...Object.keys(D.argumentos).map((a) => [a, a])]),
      selector("Oferta", "oferta", [["", "Todas"], ...ofertas.map((o) => [o, o])]),
      selector("Ordenar por", "orden", Object.entries(ORDENES).map(([k, v]) => [k, v[0]])));
  }

  /* ------------------------------------------------------------------ cajón lateral */
  const cajon = document.getElementById("cajon");
  function abreCajon(titulo, subtitulo, cuerpo) {
    document.getElementById("cajon-titulo").replaceChildren(titulo);
    document.getElementById("cajon-sub").textContent = subtitulo;
    const c = document.getElementById("cajon-cuerpo");
    c.replaceChildren(...cuerpo);
    if (!cajon.open) cajon.showModal();
    c.scrollTop = 0;
  }
  function abrirAnuncios(filtro) {
    const m = D.marcas.find((x) => x.id === filtro.marca);
    let lista = (m ? m.mensajes.map((g) => ({ m, g })) : todosLosMensajes());
    const partes = [];
    if (filtro.mensaje) lista = [{ m, g: filtro.mensaje }];
    if (filtro.argumento) { lista = lista.filter(({ g }) => g.argumentos.includes(filtro.argumento)); partes.push(`argumento «${filtro.argumento}»`); }
    if (filtro.oferta) { lista = lista.filter(({ g }) => g.ofertas.some((o) => o[1] === filtro.oferta)); partes.push(`oferta «${filtro.oferta}»`); }
    if (filtro.palabra) { const b = filtro.palabra.toLocaleLowerCase("es"); lista = lista.filter((x) => contiene({ nombre: "" }, x.g, b)); partes.push(`con la palabra «${filtro.palabra}»`); }
    if (filtro.semana !== undefined) {
      const s = semana(filtro.semana);
      lista = lista.filter(({ g }) => g.semanas.includes(filtro.semana));
      partes.push(`con anuncios empezados del ${s.desde} al ${s.hasta}`);
    }
    lista.sort((hayAlcance ? ORDENES.alcance : ORDENES.recientes)[1]);
    const sub = filtro.mensaje ? "Un mensaje" : `${plural(lista.length, "mensaje", "mensajes")}${partes.length ? ": " + partes.join(", ") : ""}`;
    abreCajon(m ? m.nombre : "Marcas elegidas", sub, lista.length ? lista.slice(0, 60).map(tarjeta) : [vacio("No hay mensajes que mostrar para esta selección.")]);
  }
  function abrirFicha(m) {
    const dato = (v, n) => el("div", {}, el("b", {}, v), el("span", {}, n));
    const resumen = el("div", { class: "bloque-ficha resumen-marca" },
      hayAlcance && dato(corto(m.alcance), "alcance acumulado"), dato(num(m.activos), "anuncios activos"),
      dato(num(m.nuevos), "nuevos en 7 días"), dato(m.mediana === null ? "—" : num(m.mediana), "días activo (mediana)"),
      hayAlcance && dato(corto(m.porAnuncio), "personas por anuncio"), m.redaccion.largo !== null && dato(num(m.redaccion.largo), "caracteres por texto"));
    const top = Object.entries(m.argumentos).filter(([, n]) => n).sort((a, b) => b[1] - a[1]).slice(0, 4);
    const barras = top.length ? el("div", { class: "bloque-ficha mini-barras" }, el("h3", {}, "De qué habla"), top.map(([a, n]) => el("button", { type: "button", onclick: () => abrirAnuncios({ marca: m.id, argumento: a }) },
      el("span", {}, a), pista(pct(n, m.nMensajes), m.color), el("b", {}, pctTexto(pct(n, m.nMensajes)))))) : null;
    const ofertas = m.ofertas.length ? el("div", { class: "bloque-ficha" }, el("h3", {}, "Lo que ofrece"), el("div", { class: "quien" }, m.ofertas.slice(0, 8).map((o) => el("button", { type: "button", class: "ficha", onclick: () => abrirAnuncios({ marca: m.id, oferta: o.texto }) }, el("span", {}, o.texto), el("small", {}, num(o.mensajes)))))) : null;
    abreCajon(el("span", { class: "titulo-marca" }, punto(m), m.nombre), m.conclusion || "Ficha de la marca",
      [resumen, barras, ofertas, el("h3", {}, hayAlcance ? "Sus mensajes con más alcance" : "Sus mensajes"), ...m.mensajes.slice(0, 6).map((g) => tarjeta({ m, g })),
        m.nMensajes > 6 && el("button", { type: "button", class: "mas", onclick: () => abrirAnuncios({ marca: m.id }) }, `Ver sus ${Math.min(m.nMensajes, 60)} mensajes`)].filter(Boolean));
  }

  /* ------------------------------------------------------------------ pintar un panel */
  function ponLectura(nodo, texto) {
    nodo.hidden = !texto;
    nodo.querySelector("b").textContent = texto;
  }
  function contenido(id, vista, grande) {
    const p = PANELES[id];
    if (!visibles().length) return [vacio("Elige al menos una marca."), ""];
    return [vista === "tabla" ? p.tabla() : p.grafico(grande), p.lectura()];
  }

  /* ------------------------------------------------------------------ panel ampliado */
  const lupa = document.getElementById("lupa");
  const ids = [...document.querySelectorAll("[data-panel]")].map((n) => n.dataset.panel).filter((k) => PANELES[k]);
  const grande = { id: null, vista: "grafico" };
  function pintarLupa() {
    if (!grande.id) return;
    const origen = document.querySelector(`[data-panel="${grande.id}"]`);
    lupa.className = "lupa t-" + origen.dataset.tono;
    document.getElementById("lupa-titulo").textContent = origen.querySelector("h3").textContent;
    document.getElementById("lupa-como").textContent = origen.querySelector(".como").textContent;
    const [nodo, frase] = contenido(grande.id, grande.vista, true);
    document.getElementById("lupa-cuerpo").replaceChildren(nodo);
    ponLectura(document.getElementById("lupa-lectura"), frase);
    lupa.querySelectorAll("[data-vista]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.vista === grande.vista)));
  }
  function ampliar(id) {
    grande.id = id;
    if (!lupa.open) lupa.showModal();
    pintarLupa();
  }
  const pasar = (paso) => { grande.id = ids[(ids.indexOf(grande.id) + paso + ids.length) % ids.length]; pintarLupa(); };
  lupa.querySelectorAll("[data-vista]").forEach((b) => b.addEventListener("click", () => { grande.vista = b.dataset.vista; pintarLupa(); }));
  lupa.querySelector("[data-anterior]").addEventListener("click", () => pasar(-1));
  lupa.querySelector("[data-siguiente]").addEventListener("click", () => pasar(1));
  lupa.addEventListener("keydown", (e) => {
    if (e.target.closest("select, input")) return;
    if (e.key === "ArrowRight") pasar(1);
    if (e.key === "ArrowLeft") pasar(-1);
  });
  [lupa, cajon].forEach((d) => {
    d.querySelector("[data-cerrar]").addEventListener("click", () => d.close());
    d.addEventListener("click", (e) => e.target === d && d.close());  // clic fuera
    d.addEventListener("close", () => { globo.hidden = true; });
  });

  /* ------------------------------------------------------------------ filtros y arranque */
  function pintarFiltros() {
    const caja = document.getElementById("filtro-marcas");
    const todas = estado.marcas.size === D.marcas.length;
    caja.replaceChildren(
      el("button", { type: "button", class: "chip", "aria-pressed": String(todas), onclick: () => { estado.marcas = new Set(D.marcas.map((m) => m.id)); pintar(); } }, "Todas"),
      ...D.marcas.map((m) => el("button", {
        type: "button", class: "chip", style: { "--c": m.color }, "aria-pressed": String(!todas && estado.marcas.has(m.id)),
        onclick: () => {
          if (todas) estado.marcas = new Set([m.id]);  // desde «Todas», un clic aísla la marca
          else if (estado.marcas.has(m.id)) estado.marcas.delete(m.id);
          else estado.marcas.add(m.id);
          if (!estado.marcas.size) estado.marcas = new Set(D.marcas.map((x) => x.id));
          pintar();
        },
      }, punto(m), m.nombre)));
    document.querySelectorAll("[data-medida]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.medida === estado.medida)));
  }
  function pintarPaneles() {
    ids.forEach((id) => {
      const panel = document.querySelector(`[data-panel="${id}"]`);
      const [nodo, frase] = contenido(id, "grafico", false);
      panel.querySelector(".cuerpo").replaceChildren(nodo);
      ponLectura(panel.querySelector(".lectura"), frase);
    });
  }
  function pintar() {
    globo.hidden = true;
    const chips = document.getElementById("filtro-marcas");
    const foco = document.activeElement?.closest("#filtro-marcas") ? [...chips.children].indexOf(document.activeElement) : -1;
    pintarFiltros();
    if (foco >= 0) chips.children[foco]?.focus();
    pintarPaneles();
    estado.explorador.cuantos = 12;
    pintarExplorador();
    pintarLupa();
  }

  document.querySelectorAll("[data-medida]").forEach((b) => b.addEventListener("click", () => {
    estado.medida = b.dataset.medida;
    if (ORDENES.alcance) estado.explorador.orden = estado.medida === "alcance" ? "alcance" : "recientes";
    montarExplorador();
    pintar();
  }));
  document.querySelectorAll("[data-ampliar]").forEach((b) => b.addEventListener("click", () => { grande.vista = "grafico"; ampliar(b.dataset.ampliar); }));
  document.querySelectorAll("[data-ficha]").forEach((b) => b.addEventListener("click", () => abrirFicha(marcaPorId.get(b.dataset.ficha))));
  document.querySelectorAll("[data-color]").forEach((n) => { const m = marcaPorId.get(n.dataset.color); if (m) n.style.setProperty("--c", m.color); });
  document.getElementById("ver-mas").addEventListener("click", () => { estado.explorador.cuantos += 12; pintarExplorador(); });

  // El índice señala la sección que se está leyendo
  const enlaces = [...document.querySelectorAll(".indice a")];
  function marcaSeccion() {
    let actual = null;
    enlaces.forEach((a) => { const s = document.querySelector(a.getAttribute("href")); if (s && s.getBoundingClientRect().top < innerHeight * 0.35) actual = a; });
    enlaces.forEach((a) => a.classList.toggle("aqui", a === actual));
    if (actual) { const n = actual.parentElement; n.scrollTo({ left: actual.offsetLeft - n.clientWidth / 2 + actual.clientWidth / 2 }); }
  }
  let pendiente = false;
  addEventListener("scroll", () => { if (!pendiente) { pendiente = true; requestAnimationFrame(() => { pendiente = false; marcaSeccion(); }); } }, { passive: true });

  // Al imprimir: todas las marcas, sin controles
  let guardadas = null;
  addEventListener("beforeprint", () => { guardadas = estado.marcas; estado.marcas = new Set(D.marcas.map((m) => m.id)); impresion = true; pintar(); });
  addEventListener("afterprint", () => { if (guardadas) estado.marcas = guardadas; impresion = matchMedia("print").matches; pintar(); });

  pintarPortada();
  montarExplorador();
  pintar();
  marcaSeccion();
  document.documentElement.classList.add("listo");
})();
