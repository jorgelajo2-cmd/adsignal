/* AdSignal: el informe interactivo.
   Los datos llegan en <script id="datos">. Todo texto que venga de un anuncio se escribe
   con textContent: nunca se interpreta como HTML. */
(function () {
  "use strict";

  const D = JSON.parse(document.getElementById("datos").textContent);
  const COLORES = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#0ca30c", "#9085e9", "#e66767"];
  // El color es de la marca: no cambia al filtrar ni al reordenar
  D.marcas.forEach((m, i) => { m.color = COLORES[i % COLORES.length]; });

  const hayAlcance = D.marcas.some((m) => m.alcance > 0);
  const estado = {
    marcas: new Set(D.marcas.map((m) => m.id)),
    medida: hayAlcance ? "alcance" : "activos",
    explorador: { texto: "", argumento: "", oferta: "", orden: hayAlcance ? "alcance" : "recientes", cuantos: 12 },
  };
  let impresion = matchMedia("print").matches;

  /* ------------------------------------------------------------------ utilidades */
  function el(etiqueta, atributos, ...hijos) {
    const e = document.createElement(etiqueta);
    for (const [k, v] of Object.entries(atributos || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") e.className = v;
      else if (k === "style") Object.entries(v).forEach(([p, x]) => e.style.setProperty(p, x));
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else e.setAttribute(k, v === true ? "" : v);
    }
    hijos.flat().forEach((h) => h !== null && h !== undefined && h !== false && e.append(h.nodeType ? h : String(h)));
    return e;
  }
  const num = (n) => Number(n).toLocaleString("es-ES");
  function corto(n) {
    if (n >= 1e6) return (n / 1e6).toLocaleString("es-ES", { maximumFractionDigits: 1 }) + " M";
    if (n >= 1e4) return Math.round(n / 1e3).toLocaleString("es-ES") + " mil";
    return num(n);
  }
  const pct = (parte, total) => (total ? (100 * parte) / total : 0);
  const pctTexto = (v) => (v > 0 && v < 0.5 ? "<1 %" : Math.round(v) + " %");
  const plural = (n, uno, varios) => `${num(n)} ${n === 1 ? uno : varios}`;
  const visibles = () => D.marcas.filter((m) => estado.marcas.has(m.id));
  const FECHA = new Date(D.fecha + "T12:00:00");
  function diaMes(restar) {
    const d = new Date(FECHA);
    d.setDate(d.getDate() - restar);
    return d.toLocaleDateString("es-ES", { day: "numeric", month: "short" }).replace(".", "");
  }
  const semana = (i) => ({ desde: diaMes((11 - i) * 7 + 6), hasta: diaMes((11 - i) * 7) });
  const punto = (m) => el("i", { class: "punto", style: { background: m.color }, "aria-hidden": "true" });
  const nombreMarca = (m) => el("button", { type: "button", class: "marca-btn", onclick: () => abrirFicha(m), title: `Ver la ficha de ${m.nombre}` }, punto(m), el("span", {}, m.nombre));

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
      const x = Math.min(innerWidth - g.width - 8, Math.max(8, r.left + r.width / 2 - g.width / 2));
      const y = r.top - g.height - 8 < 8 ? r.bottom + 8 : r.top - g.height - 8;
      globo.style.left = x + "px";
      globo.style.top = y + "px";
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
  const vacio = (texto) => el("p", { class: "vacio" }, texto);

  /* ------------------------------------------------------------------ paneles */
  const PANELES = {
    presencia: {
      titulo: "¿Quién tiene más presencia?",
      grafico() {
        const ms = visibles();
        const tAn = ms.reduce((s, m) => s + m.activos, 0), tAl = ms.reduce((s, m) => s + m.alcance, 0);
        const columnas = [
          hayAlcance && { k: "alcance", nombre: "Alcance", de: (m) => pct(m.alcance, tAl), bruto: (m) => `${corto(m.alcance)} personas` },
          { k: "activos", nombre: "Anuncios activos", de: (m) => pct(m.activos, tAn), bruto: (m) => plural(m.activos, "anuncio", "anuncios") },
        ].filter(Boolean);
        columnas.sort((a) => (a.k === estado.medida ? -1 : 1));
        const orden = [...ms].sort((a, b) => b[estado.medida] - a[estado.medida]);
        const max = Math.max(1, ...ms.flatMap((m) => columnas.map((c) => c.de(m))));
        const caja = el("div", { class: "presencia", style: { "--cols": columnas.length } });
        caja.append(el("span", {}), ...columnas.map((c) => el("span", { class: "cab" + (c.k === estado.medida ? " activa" : "") }, c.nombre)));
        orden.forEach((m) => {
          caja.append(nombreMarca(m));
          columnas.forEach((c) => {
            const v = c.de(m);
            const b = el("button", { type: "button", class: "barra" + (c.k === estado.medida ? " activa" : ""), onclick: () => abrirAnuncios({ marca: m.id }), "aria-label": `${m.nombre}, ${c.nombre}: ${pctTexto(v)}. Ver sus anuncios` },
              el("span", { class: "pista" }, el("i", { style: { width: (100 * v) / max + "%", background: m.color } })),
              el("b", {}, pctTexto(v)), el("small", {}, c.bruto(m)));
            caja.append(conGlobo(b, () => [m.nombre, `${pctTexto(v)} ${c.k === "alcance" ? "del alcance" : "de los anuncios"} de las marcas elegidas`, c.bruto(m), "Clic para ver sus anuncios"]));
          });
        });
        return caja;
      },
      tabla() {
        const ms = visibles();
        const tAn = ms.reduce((s, m) => s + m.activos, 0), tAl = ms.reduce((s, m) => s + m.alcance, 0);
        return tabla(["Marca", "Alcance (personas)", "% del alcance", "Anuncios activos", "% de anuncios", "Alcance por anuncio"],
          ms.map((m) => [m.nombre, num(m.alcance), pctTexto(pct(m.alcance, tAl)), num(m.activos), pctTexto(pct(m.activos, tAn)), num(Math.round(m.alcance / m.activos))]));
      },
    },

    lanzamientos: {
      titulo: "¿Cuándo han lanzado sus anuncios?",
      grafico() {
        const ms = visibles();
        const max = Math.max(1, ...ms.flatMap((m) => m.semanas));
        const caja = el("div", { class: "calor semanas" });
        caja.append(el("span", {}), ...Array.from({ length: 12 }, (_, i) => el("span", { class: "cab" }, i === 11 ? "Últimos 7 días" : semana(i).desde)));
        ms.forEach((m) => {
          caja.append(nombreMarca(m));
          m.semanas.forEach((n, i) => {
            const s = semana(i);
            if (!n) { caja.append(el("span", { class: "celda cero", "aria-label": `${m.nombre}, del ${s.desde} al ${s.hasta}: ninguno` })); return; }
            const fuerza = Math.sqrt(n / max);
            const c = el("button", { type: "button", class: "celda" + (fuerza > .62 ? " clara" : ""), style: { "--f": fuerza.toFixed(2) }, onclick: () => abrirAnuncios({ marca: m.id, semana: i }) }, num(n));
            caja.append(conGlobo(c, () => [`${m.nombre}: ${plural(n, "anuncio", "anuncios")}`, `Empezaron entre el ${s.desde} y el ${s.hasta}`, "Clic para verlos"]));
          });
        });
        return el("div", { class: "scroll-x" }, caja);
      },
      tabla() {
        return tabla(["Marca", ...Array.from({ length: 12 }, (_, i) => semana(i).desde)], visibles().map((m) => [m.nombre, ...m.semanas.map(num)]));
      },
    },

    duracion: {
      titulo: "¿Qué anuncios aguantan más?",
      grafico() {
        const ms = visibles();
        const TOPE = Math.min(180, Math.max(30, ...ms.flatMap((m) => m.mensajes.map((g) => g.dias || 0))));
        const x = (d) => (100 * Math.min(d, TOPE)) / TOPE;
        const maxAl = Math.max(1, ...ms.flatMap((m) => m.mensajes.map((g) => g.alcance)));
        const caja = el("div", { class: "puntos" });
        ms.forEach((m) => {
          const pista = el("div", { class: "carril" });
          [7, 30, 90].filter((d) => d < TOPE).forEach((d) => pista.append(el("i", { class: "guia", style: { left: x(d) + "%" } })));
          // los grandes primero: los pequeños quedan encima y se pueden pulsar
          [...m.mensajes].filter((g) => g.dias !== null).sort((a, b) => b.alcance - a.alcance).forEach((g, i) => {
            const lado = 9 + 19 * Math.sqrt(g.alcance / maxAl);
            const b = el("button", { type: "button", class: "burbuja", style: { left: x(g.dias) + "%", top: 22 + ((i * 37) % 57) + "%", width: lado + "px", height: lado + "px", background: m.color }, onclick: () => abrirAnuncios({ marca: m.id, mensaje: g }), "aria-label": `${m.nombre}: anuncio con ${g.dias} días activo` });
            pista.append(conGlobo(b, () => [`${plural(g.dias, "día", "días")} activo`, hayAlcance ? `Alcance: ${corto(g.alcance)} personas` : plural(g.copias, "copia", "copias"), recorta(g.texto || g.titulo || "Anuncio sin texto fijo", 90)]));
          });
          if (m.mediana !== null) pista.append(conGlobo(el("span", { class: "mediana", tabindex: "0", style: { left: x(m.mediana) + "%" } }), () => [`Mediana: ${plural(m.mediana, "día", "días")}`, "La mitad de sus anuncios lleva más tiempo y la otra mitad, menos"]));
          caja.append(nombreMarca(m), pista);
        });
        const marcasEje = [0, 7, 30, 90, 180].filter((d) => d < TOPE).concat(TOPE).filter((d, i, a) => i === a.length - 1 || x(a[i + 1]) - x(d) > 5);
        caja.append(el("span", {}), el("div", { class: "eje" }, marcasEje.map((d) => el("span", { style: { left: x(d) + "%" } }, d === TOPE && TOPE === 180 ? "180+ días" : d === TOPE ? `${d} días` : String(d)))));
        return caja;
      },
      tabla() {
        return tabla(["Marca", ...D.tramos, "Mediana (días)", "Récord (días)"],
          visibles().map((m) => [m.nombre, ...m.tramos.map(num), m.mediana ?? "—", m.maximo ?? "—"]));
      },
    },

    argumentos: {
      titulo: "¿Con qué argumentos intentan convencer?",
      grafico() {
        const ms = visibles();
        const nombres = Object.keys(D.argumentos);
        const caja = el("div", { class: "calor argumentos", style: { "--n": nombres.length } });
        caja.append(el("span", {}), ...nombres.map((a) => conGlobo(el("span", { class: "cab", tabindex: "0" }, a), () => [a, D.argumentos[a]])));
        ms.forEach((m) => {
          caja.append(nombreMarca(m));
          nombres.forEach((a) => {
            const n = m.argumentos[a] || 0, v = pct(n, m.nMensajes);
            if (!n) { caja.append(el("span", { class: "celda cero", "aria-label": `${m.nombre}, ${a}: ningún mensaje` })); return; }
            const f = v / 100;
            const c = el("button", { type: "button", class: "celda" + (f > .55 ? " clara" : ""), style: { "--f": Math.max(.08, f).toFixed(2) }, onclick: () => abrirAnuncios({ marca: m.id, argumento: a }) }, pctTexto(v));
            caja.append(conGlobo(c, () => [`${m.nombre} · ${a}`, `${n} de sus ${plural(m.nMensajes, "mensaje", "mensajes")}`, D.argumentos[a], "Clic para leerlos"]));
          });
        });
        return el("div", { class: "scroll-x" }, caja);
      },
      tabla() {
        const nombres = Object.keys(D.argumentos);
        return tabla(["Marca", "Mensajes", ...nombres], visibles().map((m) => [m.nombre, num(m.nMensajes), ...nombres.map((a) => pctTexto(pct(m.argumentos[a] || 0, m.nMensajes)))]));
      },
    },

    ofertas: {
      titulo: "¿Qué ofrecen?",
      grafico(grande) {
        const lista = ofertasVisibles();
        if (!lista.length) return vacio("Las marcas elegidas no mencionan ofertas, precios ni condiciones en sus textos.");
        const tope = grande || impresion ? lista.length : 12;
        const caja = el("div", { class: "ofertas" });
        D.tiposOferta.forEach((tipo) => {
          const deTipo = lista.slice(0, tope).filter((o) => o.tipo === tipo);
          if (!deTipo.length) return;
          caja.append(el("h3", {}, tipo));
          deTipo.forEach((o) => {
            const fichas = o.marcas.map(({ m, n }) => {
              const b = el("button", { type: "button", class: "ficha", onclick: () => abrirAnuncios({ marca: m.id, oferta: o.texto }) }, punto(m), el("span", {}, m.nombre), el("small", {}, num(n)));
              return conGlobo(b, () => [m.nombre, `${plural(n, "mensaje", "mensajes")} con «${o.texto}»`, "Clic para leerlos"]);
            });
            caja.append(el("div", { class: "oferta" }, el("button", { type: "button", class: "nombre", onclick: () => abrirAnuncios({ oferta: o.texto }) }, o.texto), el("div", { class: "quien" }, fichas)));
          });
        });
        if (lista.length > tope) caja.append(el("button", { type: "button", class: "mas", onclick: () => ampliar("ofertas") }, `Ver las ${lista.length} ofertas`));
        return caja;
      },
      tabla() {
        return tabla(["Oferta", "Tipo", "Marcas que la usan", "Mensajes"], ofertasVisibles().map((o) => [o.texto, o.tipo, o.marcas.map((x) => x.m.nombre).join(", "), num(o.total)]));
      },
    },

    canales: {
      titulo: "¿Dónde publican?",
      grafico() {
        const ms = visibles();
        const canales = [...new Set(D.marcas.flatMap((m) => m.plataformas.map((p) => p.nombre)))];
        const caja = el("div", { class: "calor canales", style: { "--n": canales.length } });
        caja.append(el("span", {}), ...canales.map((c) => el("span", { class: "cab" }, c)));
        ms.forEach((m) => {
          caja.append(nombreMarca(m));
          canales.forEach((c) => {
            const v = m.plataformas.find((p) => p.nombre === c)?.pct || 0;
            if (!v) { caja.append(el("span", { class: "celda cero", "aria-label": `${m.nombre}, ${c}: ninguno` })); return; }
            const f = v / 100;
            caja.append(conGlobo(el("span", { class: "celda" + (f > .55 ? " clara" : ""), tabindex: "0", style: { "--f": Math.max(.08, f).toFixed(2) } }, pctTexto(v)), () => [`${m.nombre} en ${c}`, `${pctTexto(v)} de sus anuncios sale aquí`]));
          });
        });
        return el("div", { class: "scroll-x" }, caja);
      },
      tabla() {
        const canales = [...new Set(D.marcas.flatMap((m) => m.plataformas.map((p) => p.nombre)))];
        return tabla(["Marca", ...canales], visibles().map((m) => [m.nombre, ...canales.map((c) => pctTexto(m.plataformas.find((p) => p.nombre === c)?.pct || 0))]));
      },
    },
  };

  function ofertasVisibles() {
    const mapa = new Map();
    visibles().forEach((m) => m.ofertas.forEach((o) => {
      const x = mapa.get(o.texto) || { texto: o.texto, tipo: o.tipo, marcas: [], total: 0 };
      x.marcas.push({ m, n: o.mensajes });
      x.total += o.mensajes;
      mapa.set(o.texto, x);
    }));
    return [...mapa.values()].sort((a, b) => b.marcas.length - a.marcas.length || b.total - a.total);
  }

  /* ------------------------------------------------------------------ anuncios */
  const recorta = (t, n) => (t.length > n ? t.slice(0, n - 1).trimEnd() + "…" : t);
  const todosLosMensajes = () => visibles().flatMap((m) => m.mensajes.map((g) => ({ m, g })));
  const ORDENES = {
    alcance: ["Más alcance", (a, b) => b.g.alcance - a.g.alcance],
    recientes: ["Más recientes", (a, b) => (a.g.dias_reciente ?? 1e6) - (b.g.dias_reciente ?? 1e6) || b.g.alcance - a.g.alcance],
    duraderos: ["Más duraderos", (a, b) => (b.g.dias ?? -1) - (a.g.dias ?? -1)],
    copias: ["Más repetidos", (a, b) => b.g.copias - a.g.copias || b.g.alcance - a.g.alcance],
  };
  if (!hayAlcance) delete ORDENES.alcance;

  function tarjeta({ m, g }) {
    const texto = g.texto || "";
    const cuerpo = el("p", { class: "texto" }, texto || "Anuncio de catálogo: Meta no entrega un texto fijo.");
    const seguro = typeof g.url === "string" && g.url.startsWith("https://www.facebook.com/");
    const dato = (valor, nombre) => el("div", {}, el("b", {}, valor), el("span", {}, nombre));
    const t = el("article", { class: "anuncio", style: { "--c": m.color } },
      el("header", {}, nombreMarca(m), g.nuevo && el("em", { class: "nuevo" }, "Nuevo")),
      g.titulo && el("h4", {}, recorta(g.titulo, 110)),
      cuerpo,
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
    if (impresion) {  // en papel: los tres con más alcance de cada marca
      caja.replaceChildren(...D.marcas.flatMap((m) => m.mensajes.slice(0, 3).map((g) => tarjeta({ m, g }))));
      return;
    }
    const busca = f.texto.trim().toLocaleLowerCase("es");
    const lista = todosLosMensajes().filter(({ m, g }) =>
      (!f.argumento || g.argumentos.includes(f.argumento)) &&
      (!f.oferta || g.ofertas.some((o) => o[1] === f.oferta)) &&
      (!busca || `${m.nombre} ${g.titulo} ${g.texto}`.toLocaleLowerCase("es").includes(busca))).sort(ORDENES[f.orden][1]);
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
      el("label", { class: "busqueda" }, el("span", {}, "Buscar en los textos"), el("input", { type: "search", placeholder: "Por ejemplo: matrícula", oninput: cambia("texto") })),
      selector("Argumento", "argumento", [["", "Todos"], ...Object.keys(D.argumentos).map((a) => [a, a])]),
      selector("Oferta", "oferta", [["", "Todas"], ...ofertas.map((o) => [o, o])]),
      selector("Ordenar por", "orden", Object.entries(ORDENES).map(([k, v]) => [k, v[0]])));
    document.getElementById("ver-mas").addEventListener("click", () => { f.cuantos += 12; pintarExplorador(); });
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
    if (filtro.mensaje) { lista = [{ m, g: filtro.mensaje }]; }
    if (filtro.argumento) { lista = lista.filter(({ g }) => g.argumentos.includes(filtro.argumento)); partes.push(`argumento «${filtro.argumento}»`); }
    if (filtro.oferta) { lista = lista.filter(({ g }) => g.ofertas.some((o) => o[1] === filtro.oferta)); partes.push(`oferta «${filtro.oferta}»`); }
    if (filtro.semana !== undefined) {
      const s = semana(filtro.semana);
      lista = lista.filter(({ g }) => g.semanas.includes(filtro.semana));
      partes.push(`con anuncios empezados del ${s.desde} al ${s.hasta}`);
    }
    lista.sort((hayAlcance ? ORDENES.alcance : ORDENES.recientes)[1]);
    const sub = filtro.mensaje ? "Un mensaje" : `${plural(lista.length, "mensaje", "mensajes")}${partes.length ? ": " + partes.join(", ") : ""}`;
    abreCajon(m ? m.nombre : "Todas las marcas elegidas", sub, lista.length ? lista.slice(0, 60).map(tarjeta) : [vacio("No hay mensajes que mostrar para esta selección.")]);
  }
  function abrirFicha(m) {
    const dato = (v, n) => el("div", {}, el("b", {}, v), el("span", {}, n));
    const resumen = el("div", { class: "resumen-marca" },
      hayAlcance && dato(corto(m.alcance), "alcance acumulado"), dato(num(m.activos), "anuncios activos"),
      dato(num(m.nuevos), "nuevos en 7 días"), dato(m.mediana === null ? "—" : num(m.mediana), "días activo (mediana)"));
    const top = Object.entries(m.argumentos).filter(([, n]) => n).sort((a, b) => b[1] - a[1]).slice(0, 4);
    const barras = top.length ? el("div", { class: "mini-barras" }, el("h3", {}, "De qué habla"), top.map(([a, n]) => el("button", { type: "button", onclick: () => abrirAnuncios({ marca: m.id, argumento: a }) },
      el("span", {}, a), el("span", { class: "pista" }, el("i", { style: { width: pct(n, m.nMensajes) + "%", background: m.color } })), el("b", {}, pctTexto(pct(n, m.nMensajes)))))) : null;
    const ofertas = m.ofertas.length ? el("div", {}, el("h3", {}, "Lo que ofrece"), el("div", { class: "quien" }, m.ofertas.slice(0, 8).map((o) => el("button", { type: "button", class: "ficha", onclick: () => abrirAnuncios({ marca: m.id, oferta: o.texto }) }, el("span", {}, o.texto), el("small", {}, num(o.mensajes)))))) : null;
    abreCajon(el("span", { class: "titulo-marca" }, punto(m), m.nombre), m.conclusion || "Ficha de la marca",
      [resumen, barras, ofertas, el("h3", {}, hayAlcance ? "Sus mensajes con más alcance" : "Sus mensajes"), ...m.mensajes.slice(0, 6).map((g) => tarjeta({ m, g })),
        m.nMensajes > 6 && el("button", { type: "button", class: "mas", onclick: () => abrirAnuncios({ marca: m.id }) }, `Ver sus ${Math.min(m.nMensajes, 60)} mensajes`)].filter(Boolean));
  }

  /* ------------------------------------------------------------------ panel ampliado */
  const lupa = document.getElementById("lupa");
  const ids = Object.keys(PANELES).filter((k) => document.querySelector(`[data-panel="${k}"]`));
  const grande = { id: null, vista: "grafico" };
  function pintarLupa() {
    if (!grande.id) return;
    const p = PANELES[grande.id];
    const origen = document.querySelector(`[data-panel="${grande.id}"]`);
    document.getElementById("lupa-titulo").textContent = p.titulo;
    document.getElementById("lupa-como").textContent = origen.querySelector(".como").textContent;
    const cuerpo = document.getElementById("lupa-cuerpo");
    cuerpo.replaceChildren(visibles().length ? (grande.vista === "tabla" ? p.tabla() : p.grafico(true)) : vacio("Elige al menos una marca."));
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
      const cuerpo = document.querySelector(`[data-panel="${id}"] .cuerpo`);
      cuerpo.replaceChildren(PANELES[id].grafico(false));
    });
  }
  function pintar() {
    globo.hidden = true;
    const foco = document.activeElement?.closest("#filtro-marcas") ? [...document.getElementById("filtro-marcas").children].indexOf(document.activeElement) : -1;
    pintarFiltros();
    if (foco >= 0) document.getElementById("filtro-marcas").children[foco]?.focus();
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
  document.querySelectorAll("[data-ficha]").forEach((b) => b.addEventListener("click", () => abrirFicha(D.marcas.find((m) => m.id === b.dataset.ficha))));
  document.querySelectorAll("[data-color]").forEach((n) => { const m = D.marcas.find((x) => x.id === n.dataset.color); if (m) n.style.setProperty("--c", m.color); });

  // Al imprimir: todas las marcas, sin controles
  let guardadas = null;
  addEventListener("beforeprint", () => { guardadas = estado.marcas; estado.marcas = new Set(D.marcas.map((m) => m.id)); impresion = true; pintar(); });
  addEventListener("afterprint", () => { if (guardadas) estado.marcas = guardadas; impresion = matchMedia("print").matches; pintar(); });

  montarExplorador();
  pintar();
  document.documentElement.classList.add("listo");
})();
