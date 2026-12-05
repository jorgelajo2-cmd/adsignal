/* AdSignal: gráficos interactivos de las tarjetas de dashboard.
   Cada gráfico se declara en el HTML con data-chart y sus datos en JSON:
     data-chart="area"   data-values="[0,2,1,…]"             actividad (línea suave)
     data-chart="ring"   data-items='[["Marca",30],…]'        cuota
     data-chart="bars"   data-items='[["Marca",111],…]'       comparativa
   Sin puntero (PDF, impresión) se queda en su estado por defecto. */
(function () {
  "use strict";
  const html = document.documentElement;
  const quieto = () => html.classList.contains("static");
  const fmt = (n) => Number(n).toLocaleString("es-ES");
  const json = (el, k, d) => { try { return JSON.parse(el.dataset[k]); } catch (e) { return d; } };
  const mk = (tag, cls, padre) => { const e = document.createElement(tag); if (cls) e.className = cls; if (padre) padre.appendChild(e); return e; };
  const NS = "http://www.w3.org/2000/svg";

  function pill(chart) { return chart.querySelector(".pill") || mk("span", "pill", chart); }
  function ponPill(chart, nodo, texto) {
    // Posición sin transformaciones: vale también mientras la barra aún está creciendo
    const p = pill(chart);
    let x = 0, y = 0, n = nodo;
    while (n && n !== chart) { x += n.offsetLeft; y += n.offsetTop; n = n.offsetParent; }
    p.textContent = texto;
    p.style.left = (x + nodo.offsetWidth / 2) + "px";
    p.style.top = (y - 7) + "px";
  }

  /* --- área suave: la línea sigue al puntero --- */
  function curva(pts) {
    // interpolación monótona: suave y sin pasarse de los datos
    const n = pts.length, dx = [], m = [];
    for (let i = 0; i < n - 1; i++) { dx.push(pts[i + 1][0] - pts[i][0]); m.push((pts[i + 1][1] - pts[i][1]) / dx[i]); }
    const t = [m[0]];
    for (let i = 1; i < n - 1; i++) t.push(m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2);
    t.push(m[n - 2]);
    let d = `M${pts[0][0]},${pts[0][1]}`;
    for (let i = 0; i < n - 1; i++) {
      const h = dx[i] / 3, [x0, y0] = pts[i], [x1, y1] = pts[i + 1];
      d += ` C${x0 + h},${y0 + t[i] * h} ${x1 - h},${y1 - t[i + 1] * h} ${x1},${y1}`;
    }
    return d;
  }
  function area(chart) {
    const vals = json(chart, "values", []);
    if (vals.length < 2) return () => {};
    const unidad = chart.dataset.unit || "";
    const W = 300, H = 120, top = 14, max = Math.max(1, ...vals);
    const pts = vals.map((v, i) => [i * W / (vals.length - 1), top + (H - top - 4) * (1 - v / max)]);
    const caja = mk("div", "area", chart);
    const id = "ag" + Math.random().toString(36).slice(2, 7);
    caja.innerHTML = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">
      <defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3D63FF" stop-opacity=".45"/><stop offset="1" stop-color="#3D63FF" stop-opacity="0"/></linearGradient></defs>
      <path d="${curva(pts)} L${W},${H} L0,${H} Z" fill="url(#${id})"/>
      <path class="area-ln" d="${curva(pts)}" vector-effect="non-scaling-stroke"/></svg>
      <i class="area-guia"></i><i class="area-punto"></i>`;
    const guia = caja.querySelector(".area-guia"), punto = caja.querySelector(".area-punto");
    const ej = json(chart, "axis", null);
    if (ej) { const a = mk("div", "area-ejes", chart); ej.forEach((t) => (mk("span", "", a).textContent = t)); }
    const def = vals.length - 1;
    function activa(i) {
      const x = pts[i][0] / W * 100, y = pts[i][1] / H * 100;
      guia.style.left = punto.style.left = x + "%";
      punto.style.top = y + "%";
      const p = pill(chart);
      p.textContent = `${fmt(vals[i])} ${unidad}`.trim();
      // que la pastilla no se salga de la tarjeta por los bordes
      const mitad = p.offsetWidth / 2, px = caja.offsetLeft + caja.offsetWidth * x / 100;
      p.style.left = Math.min(Math.max(px, mitad + 2), chart.offsetWidth - mitad - 2) + "px";
      p.style.top = (caja.offsetTop + caja.offsetHeight * y / 100 - 12) + "px";
    }
    caja.addEventListener("pointermove", (e) => {
      const r = caja.getBoundingClientRect();
      activa(Math.max(0, Math.min(vals.length - 1, Math.round((e.clientX - r.left) / r.width * (vals.length - 1)))));
    });
    caja.addEventListener("pointerleave", () => activa(def));
    return () => activa(def);
  }

  /* --- anillo por tramos: el tramo señalado se ilumina --- */
  function ring(chart) {
    const items = json(chart, "items", []).filter((x) => x[1] > 0);
    if (!items.length) return () => {};
    const total = items.reduce((s, x) => s + x[1], 0);
    const R = 74, G = 13, C = 2 * Math.PI * R, hueco = 5 + G;
    const AZUL = ["#3D63FF", "#7D96FF", "#B4C3FF", "#DCE3FF", "rgba(255,255,255,.22)"];
    const wrap = mk("div", "ring", chart);
    let ini = 0;
    const arcos = items.map((x, k) => {
      const largo = x[1] / total * C, a = { k, ini, largo };
      ini += largo; return a;
    });
    wrap.innerHTML = `<svg viewBox="0 0 200 200" aria-hidden="true"><circle cx="100" cy="100" r="${R}" fill="none" stroke="rgba(255,255,255,.05)" stroke-width="${G}"/>` +
      arcos.map((a) => `<circle data-k="${a.k}" cx="100" cy="100" r="${R}" fill="none" stroke="${AZUL[Math.min(a.k, 4)]}" stroke-width="${G}" stroke-linecap="round"
        stroke-dasharray="${Math.max(a.largo - hueco, .01).toFixed(2)} ${C.toFixed(2)}" stroke-dashoffset="${(-(a.ini + hueco / 2)).toFixed(2)}" transform="rotate(-90 100 100)"/>`).join("") + "</svg>";
    const centro = mk("div", "ring-c", wrap);
    const cVal = mk("b", "", centro), cLbl = mk("span", "", centro);
    const segs = wrap.querySelectorAll("circle[data-k]");
    const leyenda = chart.closest(".hc")?.querySelectorAll(".hc-legend [data-i]") || [];
    function marca(k) {
      segs.forEach((s) => s.classList.toggle("off", +s.dataset.k !== k));
      cVal.textContent = Math.round(items[k][1] / total * 100) + " %";
      cLbl.textContent = items[k][0];
      leyenda.forEach((el) => el.classList.toggle("on", +el.dataset.i === k));
    }
    segs.forEach((s) => s.addEventListener("pointerenter", () => marca(+s.dataset.k)));
    leyenda.forEach((el) => el.addEventListener("pointerenter", () => marca(+el.dataset.i)));
    wrap.addEventListener("pointerleave", () => marca(0));
    return () => marca(0);
  }

  /* --- barras --- */
  function bars(chart) {
    const items = json(chart, "items", []);
    const unidad = chart.dataset.unit || "";
    const max = Math.max(1, ...items.map((x) => x[1]));
    const caja = mk("div", "vbars", chart);
    const cols = items.map(([nombre, v], i) => {
      const c = mk("div", "vbar", caja);
      const b = mk("i", "", c);
      b.style.setProperty("--h", Math.max(2, v / max * 100).toFixed(1) + "%");
      b.style.setProperty("--d", i * 60 + "ms");
      mk("span", "", c).textContent = nombre;
      return c;
    });
    const def = Math.min(items.length - 1, Math.max(0, +(chart.dataset.active ?? items.findIndex((x) => x[1] === max))));
    function activa(i) {
      cols.forEach((c, k) => c.classList.toggle("on", k === i));
      ponPill(chart, cols[i].firstChild, `${fmt(items[i][1])} ${unidad}`.trim());
    }
    cols.forEach((c, i) => c.addEventListener("pointerenter", () => activa(i)));
    caja.addEventListener("pointerleave", () => activa(def));
    return () => activa(def);
  }

  /* --- cifras que cuentan hacia arriba --- */
  function cuenta(el) {
    const fin = +el.dataset.count;
    if (!fin || quieto()) return;
    const t0 = performance.now(), dur = 1200;
    const paso = (t) => { const p = Math.min(1, (t - t0) / dur); el.textContent = fmt(Math.round(fin * (1 - Math.pow(1 - p, 3)))); if (p < 1) requestAnimationFrame(paso); };
    el.textContent = "0"; requestAnimationFrame(paso);
  }

  const TIPOS = { area, stems: area, ring, bars };
  function iniciar() {
    document.querySelectorAll(".hc").forEach((c) => c.addEventListener("pointermove", (e) => {
      const r = c.getBoundingClientRect();
      c.style.setProperty("--mx", (e.clientX - r.left) + "px");
      c.style.setProperty("--my", (e.clientY - r.top) + "px");
    }));
    const listos = [];
    document.querySelectorAll("[data-chart]").forEach((chart) => {
      const f = TIPOS[chart.dataset.chart];
      if (f) listos.push([chart, f(chart)]);
    });
    const muestra = (chart, ini) => { chart.classList.add("go"); ini(); setTimeout(ini, 60); };
    const aparecer = (el) => {
      el.classList.add("in");
      el.querySelectorAll("[data-count]").forEach(cuenta);
      listos.forEach(([c, ini]) => { if (el === c || el.contains(c)) muestra(c, ini); });
    };
    const rv = document.querySelectorAll(".rv");
    if (quieto() || !("IntersectionObserver" in window)) {
      rv.forEach((e) => e.classList.add("in"));
      listos.forEach(([c, ini]) => muestra(c, ini));
      return;
    }
    const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { aparecer(e.target); io.unobserve(e.target); } }), { threshold: .15 });
    rv.forEach((e) => io.observe(e));
    // gráficos fuera de un bloque .rv
    listos.forEach(([c, ini]) => { if (!c.closest(".rv")) io.observe(c); });
    // recoloca las pastillas si cambia el tamaño
    addEventListener("resize", () => listos.forEach(([c, ini]) => c.classList.contains("go") && ini()));
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar); else iniciar();
})();
