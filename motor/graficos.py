"""
Gráficos del informe, dibujados aquí en SVG y HTML.

Se ven completos sin JavaScript: así el PDF y cualquier vista previa enseñan exactamente lo mismo.
En el navegador, informe.js les añade movimiento (entrada al hacer scroll) e interacción (al pasar
el puntero), leyendo los atributos data-* que se ponen aquí.

Estilo: un solo color de marca (el azul de AdSignal) en varias intensidades, formas redondeadas,
mucho aire y un único elemento destacado por gráfico. El resto, en blanco translúcido.
"""
from __future__ import annotations

import json

from markupsafe import Markup, escape

# Escala de la marca, de más a menos intensa. Lo que sobra va en blanco translúcido.
AZULES = ("#4A6CFF", "#7D96FF", "#B4C3FF", "#DCE3FF")
NEUTROS = ("rgba(255,255,255,.26)", "rgba(255,255,255,.16)", "rgba(255,255,255,.10)")


def color(i: int) -> str:
    escala = AZULES + NEUTROS
    return escala[min(i, len(escala) - 1)]


def _n(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _es(v: float) -> str:
    """Número a la española: 3.5 → «3,5»."""
    return _n(v).replace(".", ",")


def barras(filas: list[tuple[str, float, str]], destacar: int | None = 0) -> Markup:
    """Barras horizontales: (etiqueta, valor, texto del valor). La destacada va en azul."""
    if not filas:
        return Markup("")
    maximo = max(v for _, v, _ in filas) or 1
    html = ['<div class="g-barras" data-grafico="barras">']
    for i, (etiqueta, valor, texto) in enumerate(filas):
        ancho = max(valor / maximo * 100, 1.2)
        html.append(
            f'<div class="g-fila{" on" if i == destacar else ""}" style="--d:{i * 70}ms"><span class="g-et">{escape(etiqueta)}</span>'
            f'<span class="g-pista"><i style="width:{_n(ancho)}%"></i></span><b>{escape(texto)}</b></div>')
    html.append("</div>")
    return Markup("".join(html))


def anillo(partes: list[tuple[str, float]], valor: str, texto: str) -> Markup:
    """Anillo de cuotas (suman 100). Extremos redondeados y un pequeño hueco entre tramos."""
    r, grosor, c = 78, 15, 100
    circ = 2 * 3.14159265 * r
    hueco = 6 + grosor  # el redondeo del trazo invade el hueco: se compensa
    total = sum(p for _, p in partes) or 1
    trazos, inicio = [], 0.0
    for i, (nombre, p) in enumerate(partes):
        largo = p / total * circ
        visible = max(largo - hueco, 0.01)
        trazos.append(
            f'<circle class="g-tramo" data-k="{i}" data-n="{escape(nombre)}" data-p="{escape(_es(p))}" style="--d:{i * 110}ms" '
            f'cx="{c}" cy="{c}" r="{r}" fill="none" stroke="{color(i)}" stroke-width="{grosor}" '
            f'stroke-linecap="round" stroke-dasharray="{_n(visible)} {_n(circ)}" '
            f'stroke-dashoffset="{_n(-(inicio + hueco / 2))}" transform="rotate(-90 {c} {c})"/>')
        inicio += largo
    leyenda = "".join(
        f'<li data-k="{i}"><i style="background:{color(i)}"></i><span>{escape(n)}</span><b>{escape(_es(p))}&nbsp;%</b></li>'
        for i, (n, p) in enumerate(partes))
    return Markup(
        f'<div class="g-anillo" data-grafico="anillo"><div class="g-anillo-svg">'
        f'<svg viewBox="0 0 200 200" role="img" aria-label="{escape(texto)}: {escape(valor)}">'
        f'<circle cx="{c}" cy="{c}" r="{r}" fill="none" stroke="rgba(255,255,255,.06)" stroke-width="{grosor}"/>'
        f'{"".join(trazos)}</svg><div class="g-centro"><b data-defecto="{escape(valor)}">{escape(valor)}</b>'
        f'<span data-defecto="{escape(texto)}">{escape(texto)}</span></div></div>'
        f'<ul class="g-leyenda">{leyenda}</ul></div>')


def _curva(puntos: list[tuple[float, float]]) -> str:
    """Curva suave que no se pasa de los puntos (interpolación monótona)."""
    if len(puntos) < 2:
        return ""
    n = len(puntos)
    dx = [puntos[i + 1][0] - puntos[i][0] for i in range(n - 1)]
    m = [(puntos[i + 1][1] - puntos[i][1]) / dx[i] for i in range(n - 1)]
    t = [m[0]] + [0.0 if m[i - 1] * m[i] <= 0 else (m[i - 1] + m[i]) / 2 for i in range(1, n - 1)] + [m[-1]]
    d = f"M{_n(puntos[0][0])},{_n(puntos[0][1])}"
    for i in range(n - 1):
        (x0, y0), (x1, y1), h = puntos[i], puntos[i + 1], dx[i] / 3
        d += f" C{_n(x0 + h)},{_n(y0 + t[i] * h)} {_n(x1 - h)},{_n(y1 - t[i + 1] * h)} {_n(x1)},{_n(y1)}"
    return d


def area(valores: list[float], ejes: list[str], unidad: str, gid: str = "a", etiquetas: list[str] | None = None) -> Markup:
    """Línea suave con relleno degradado. El último punto, marcado con su valor."""
    if len(valores) < 2:
        return Markup("")
    ancho, alto, arriba, abajo = 640, 230, 34, 12
    maximo = max(valores) or 1
    paso = ancho / (len(valores) - 1)
    pts = [(i * paso, arriba + (alto - arriba - abajo) * (1 - v / maximo)) for i, v in enumerate(valores)]
    linea = _curva(pts)
    relleno = f"{linea} L{_n(ancho)},{alto} L0,{alto} Z"
    rejilla = "".join(
        f'<line x1="0" x2="{ancho}" y1="{_n(arriba + (alto - arriba - abajo) * f)}" y2="{_n(arriba + (alto - arriba - abajo) * f)}"/>'
        for f in (0, .5, 1))
    xu, yu = pts[-1]
    datos = {"v": valores, "x": [round(x, 1) for x, _ in pts], "y": [round(y, 1) for _, y in pts],
             "e": etiquetas or [], "u": unidad, "w": ancho, "h": alto}
    ejes_html = "".join(f"<span>{escape(e)}</span>" for e in ejes)
    return Markup(
        f'<figure class="g-area" data-grafico="area" data-serie="{escape(json.dumps(datos, ensure_ascii=False))}">'
        f'<svg viewBox="0 0 {ancho} {alto}" role="img" aria-label="{escape(unidad)}">'
        f'<defs><linearGradient id="g-{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4A6CFF" stop-opacity=".45"/>'
        f'<stop offset="1" stop-color="#4A6CFF" stop-opacity="0"/></linearGradient></defs>'
        f'<g class="g-rejilla">{rejilla}</g><path class="g-relleno" d="{relleno}" fill="url(#g-{gid})"/>'
        f'<path class="g-linea" d="{linea}" pathLength="1"/>'
        f'<line class="g-guia" x1="{_n(xu)}" x2="{_n(xu)}" y1="{arriba - 10}" y2="{alto}"/>'
        f'<circle class="g-punto-halo" cx="{_n(xu)}" cy="{_n(yu)}" r="10"/><circle class="g-punto" cx="{_n(xu)}" cy="{_n(yu)}" r="4.5"/></svg>'
        f'<div class="g-ultimo" style="left:{_n(xu / ancho * 100)}%;top:{_n(yu / alto * 100)}%"><b>{escape(_es(valores[-1]))}</b> {escape(unidad)}</div>'
        f'<figcaption class="g-ejes">{ejes_html}</figcaption></figure>')


def columnas(filas: list[tuple[str, float, str]]) -> Markup:
    """Columnas en forma de cápsula: (etiqueta, valor, texto). La más alta, en azul."""
    if not filas:
        return Markup("")
    maximo = max(v for _, v, _ in filas) or 1
    mejor = max(range(len(filas)), key=lambda i: filas[i][1])
    html = ['<div class="g-columnas" data-grafico="columnas">']
    for i, (etiqueta, valor, texto) in enumerate(filas):
        html.append(
            f'<div class="g-col{" on" if i == mejor else ""}" style="--d:{i * 70}ms"><b>{escape(texto)}</b>'
            f'<span class="g-cap"><i style="height:{_n(max(valor / maximo * 100, 2))}%"></i></span>'
            f'<span class="g-et">{escape(etiqueta)}</span></div>')
    html.append("</div>")
    return Markup("".join(html))


def segmentos(partes: list[tuple[str, float]], titulo: str = "") -> Markup:
    """Una sola barra que suma 100, partida en tramos, con su leyenda debajo."""
    partes = [(n, p) for n, p in partes if p > 0]
    if not partes:
        return Markup("")
    tramos = "".join(f'<i data-k="{i}" style="flex:{_n(p)};background:{color(i)};--d:{i * 90}ms" title="{escape(n)}: {escape(_es(p))} %"></i>'
                     for i, (n, p) in enumerate(partes))
    leyenda = "".join(
        f'<li data-k="{i}"><i style="background:{color(i)}"></i><span>{escape(n)}</span><b>{escape(_es(p))}&nbsp;%</b></li>'
        for i, (n, p) in enumerate(partes))
    cab = f'<p class="g-seg-t">{escape(titulo)}</p>' if titulo else ""
    return Markup(f'<div class="g-seg" data-grafico="segmentos">{cab}<div class="g-seg-barra">{tramos}</div><ul class="g-leyenda">{leyenda}</ul></div>')
