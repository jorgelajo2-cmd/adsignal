/* AdSignal · movimiento e interacción del informe.
   El informe se ve completo sin este código (PDF, vistas previas, lectores sin JS): aquí solo se
   añade el fondo animado, la entrada de los elementos al hacer scroll, la animación de los gráficos
   y lo que pasa al pasar el puntero por ellos. */
(function () {
  "use strict";
  var html = document.documentElement;
  var quieto = matchMedia("(prefers-reduced-motion: reduce)").matches || matchMedia("print").matches;
  var $$ = function (sel, raiz) { return Array.prototype.slice.call((raiz || document).querySelectorAll(sel)); };

  /* ---------- fondo: shader azul oscuro ---------- */
  function shader() {
    var canvas = document.querySelector(".shader");
    if (!canvas) return;
    var gl = canvas.getContext("webgl", { antialias: false, alpha: false, preserveDrawingBuffer: false });
    if (!gl) return;
    var vs = "attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}";
    var fs = [
      "precision mediump float;uniform vec2 r;uniform float t;",
      "float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}",
      "float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1.,0.)),f.x),mix(h(i+vec2(0.,1.)),h(i+vec2(1.,1.)),f.x),f.y);}",
      "float fbm(vec2 p){float v=0.,a=.5;for(int i=0;i<5;i++){v+=a*n(p);p=p*2.03+vec2(1.7,9.2);a*=.5;}return v;}",
      "void main(){",
      " vec2 p=(gl_FragCoord.xy-.5*r)/r.y;float s=t*.035;",
      " vec2 q=vec2(fbm(p*1.3+vec2(s,-s*.6)),fbm(p*1.3+vec2(-s*.8,s)+3.1));",
      " float f=fbm(p*1.1+q*1.8+vec2(s*.5,-s*.3));",
      " vec3 c0=vec3(.012,.018,.04),c1=vec3(.03,.06,.17),c2=vec3(.09,.16,.5),c3=vec3(.29,.42,1.);",
      " vec3 col=mix(c0,c1,smoothstep(.3,.8,f));",
      " col=mix(col,c2,smoothstep(.55,.95,f*q.y+.18)*.55);",
      " col+=c3*pow(smoothstep(.6,1.,f),3.)*.28;",
      " col+=c2*.45*smoothstep(.75,0.,length(vec2(p.x*.6,p.y-.62)));",
      " col*=mix(.5,1.,smoothstep(1.3,.15,length(p*vec2(.8,1.))));",
      " gl_FragColor=vec4(col,1.);}"
    ].join("\n");
    function comp(tipo, src) { var s = gl.createShader(tipo); gl.shaderSource(s, src); gl.compileShader(s); return s; }
    var prog = gl.createProgram();
    gl.attachShader(prog, comp(gl.VERTEX_SHADER, vs));
    gl.attachShader(prog, comp(gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return;
    gl.useProgram(prog);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    var loc = gl.getAttribLocation(prog, "p");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    var uR = gl.getUniformLocation(prog, "r"), uT = gl.getUniformLocation(prog, "t");
    var escala = 0.5; // media resolución: el fondo es borroso por naturaleza y así no pesa
    function medir() {
      canvas.width = Math.max(1, Math.round(innerWidth * escala));
      canvas.height = Math.max(1, Math.round(innerHeight * escala));
      gl.viewport(0, 0, canvas.width, canvas.height);
    }
    medir();
    addEventListener("resize", medir);
    var t0 = performance.now(), ultimo = 0;
    function pinta(ahora) {
      gl.uniform2f(uR, canvas.width, canvas.height);
      gl.uniform1f(uT, quieto ? 12 : (ahora - t0) / 1000 + 12);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    }
    function bucle(ahora) {
      if (!document.hidden && ahora - ultimo > 33) { pinta(ahora); ultimo = ahora; }
      requestAnimationFrame(bucle);
    }
    pinta(performance.now());
    canvas.classList.add("vivo");
    if (!quieto) requestAnimationFrame(bucle);
  }

  /* ---------- cifras que cuentan hacia arriba ---------- */
  function contar(el) {
    var m = /^([\d.]+(?:,\d+)?)(.*)$/.exec(el.textContent.trim());
    if (!m || el.dataset.contado) return;
    el.dataset.contado = "1";
    var txt = m[1], resto = m[2], dec = (txt.split(",")[1] || "").length;
    var fin = parseFloat(txt.replace(/\./g, "").replace(",", "."));
    if (!isFinite(fin) || fin === 0) return;
    var t0 = performance.now(), dur = 1300;
    function fmt(v) {
      var s = v.toFixed(dec).replace(".", ",");
      if (!dec && v >= 1000 && /\./.test(txt)) s = Math.round(v).toLocaleString("es-ES");
      return s + resto;
    }
    (function paso(ahora) {
      var p = Math.min(1, (ahora - t0) / dur), e = 1 - Math.pow(2, -10 * p);
      el.textContent = fmt(p === 1 ? fin : fin * e);
      if (p < 1) requestAnimationFrame(paso);
    })(t0);
  }

  /* ---------- anillo: el tramo señalado manda ---------- */
  function anillo(g) {
    var b = g.querySelector(".g-centro b"), s = g.querySelector(".g-centro span");
    function marca(k) {
      $$(".g-tramo", g).forEach(function (c) { c.classList.toggle("apagado", k !== null && c.dataset.k !== k); });
      $$(".g-leyenda li", g).forEach(function (li) { li.classList.toggle("on", li.dataset.k === k); });
      var c = k === null ? null : g.querySelector('.g-tramo[data-k="' + k + '"]');
      b.textContent = c ? c.dataset.p + " %" : b.dataset.defecto;
      s.textContent = c ? c.dataset.n : s.dataset.defecto;
    }
    $$(".g-tramo, .g-leyenda li", g).forEach(function (el) {
      el.addEventListener("pointerenter", function () { marca(el.dataset.k); });
    });
    g.addEventListener("pointerleave", function () { marca(null); });
  }

  /* ---------- segmentos: barra y leyenda se señalan entre sí ---------- */
  function segmentos(g) {
    function marca(k) {
      $$(".g-seg-barra i", g).forEach(function (i) { i.classList.toggle("apagado", k !== null && i.dataset.k !== k); });
      $$(".g-leyenda li", g).forEach(function (li) { li.classList.toggle("on", li.dataset.k === k); });
    }
    $$("[data-k]", g).forEach(function (el) { el.addEventListener("pointerenter", function () { marca(el.dataset.k); }); });
    g.addEventListener("pointerleave", function () { marca(null); });
  }

  /* ---------- área: una guía sigue al puntero ---------- */
  function area(g) {
    var d;
    try { d = JSON.parse(g.dataset.serie); } catch (e) { return; }
    var svg = g.querySelector("svg"), guia = g.querySelector(".g-guia");
    var halo = g.querySelector(".g-punto-halo"), punto = g.querySelector(".g-punto"), pill = g.querySelector(".g-ultimo");
    var ultimo = d.v.length - 1;
    function num(v) { return String(v).replace(".", ","); }
    function ve(i) {
      var x = d.x[i], y = d.y[i];
      guia.setAttribute("x1", x); guia.setAttribute("x2", x);
      halo.setAttribute("cx", x); halo.setAttribute("cy", y);
      punto.setAttribute("cx", x); punto.setAttribute("cy", y);
      pill.style.left = (x / d.w * 100) + "%";
      pill.style.top = (y / d.h * 100) + "%";
      pill.innerHTML = "<b>" + num(d.v[i]) + "</b> " + (i === ultimo ? d.u : "") + (d.e[i] && i !== ultimo ? "<em>" + d.e[i] + "</em>" : "");
      pill.classList.toggle("izq", x / d.w < .25);
      g.classList.toggle("activo", i !== ultimo);
    }
    svg.addEventListener("pointermove", function (ev) {
      var r = svg.getBoundingClientRect();
      var i = Math.round((ev.clientX - r.left) / r.width * ultimo);
      ve(Math.max(0, Math.min(ultimo, i)));
    });
    svg.addEventListener("pointerleave", function () { ve(ultimo); });
  }

  /* ---------- brillo que sigue al puntero en las tarjetas de cristal ---------- */
  function brillo() {
    $$(".cristal").forEach(function (c) {
      c.addEventListener("pointermove", function (ev) {
        var r = c.getBoundingClientRect();
        c.style.setProperty("--mx", (ev.clientX - r.left) + "px");
        c.style.setProperty("--my", (ev.clientY - r.top) + "px");
      });
    });
  }

  /* ---------- entrada al hacer scroll ---------- */
  function entrada() {
    var elementos = $$(".rv, [data-grafico]");
    function ver(el) {
      el.classList.add("visto");
      if (quieto) return; // PDF y «reducir movimiento»: las cifras ya están en su valor final
      $$(".cifra b, .datos b, .g-centro b", el).concat(el.matches(".cifra, .datos li") ? $$("b", el) : []).forEach(contar);
    }
    if (quieto || !("IntersectionObserver" in window)) { elementos.forEach(ver); return; }
    html.classList.add("anima");
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { ver(e.target); io.unobserve(e.target); } });
    }, { threshold: 0.18, rootMargin: "0px 0px -6% 0px" });
    elementos.forEach(function (el) { io.observe(el); });
    // si alguien imprime desde el navegador, todo en su estado final
    addEventListener("beforeprint", function () { elementos.forEach(function (el) { el.classList.add("visto"); }); });
  }

  function iniciar() {
    shader();
    entrada();
    $$('[data-grafico="anillo"]').forEach(anillo);
    $$('[data-grafico="segmentos"]').forEach(segmentos);
    $$('[data-grafico="area"]').forEach(area);
    if (!quieto) brillo();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar); else iniciar();
})();
