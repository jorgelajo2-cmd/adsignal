"""
De los hallazgos al informe: qué se cuenta, en qué orden y con qué palabras.

1. Ordena los hallazgos por peso (importancia × confianza).
2. Elige con variedad: como mucho uno por clave y dos por tema, para que el informe no repita
   la misma idea con otras palabras.
3. El hallazgo de más peso es la TESIS: da el titular de portada.
4. Con los demás arma conclusiones, oportunidades, recomendaciones, títulos de capítulo,
   la ficha de cada marca (con su arquetipo estratégico) y la nota personal del email.

Devuelve el mismo diccionario que el análisis por reglas o por IA, así que el resto del sistema
no cambia.
"""
from __future__ import annotations

import hashlib
from collections import Counter

from .diagnosticos import Hallazgo, _p
from .modelos import modelo_de

TEMAS_PORTADA = {"estructura", "momentum", "mensaje", "oferta", "creatividad", "inversion", "estacionalidad", "embudo", "testing"}


def _elige(semilla: str, clave: str, opciones: list[str]) -> str:
    n = int(hashlib.md5(f"{semilla}|{clave}".encode()).hexdigest(), 16)
    return opciones[n % len(opciones)]


def seleccionar(hallazgos: list[Hallazgo], maximo: int = 8) -> list[Hallazgo]:
    vistos, por_tema, salida = set(), Counter(), []
    for h in hallazgos:
        if h.clave in vistos or por_tema[h.tema] >= 2:
            continue
        vistos.add(h.clave)
        por_tema[h.tema] += 1
        salida.append(h)
        if len(salida) >= maximo:
            break
    return salida


# ----------------------------------------------------------------------------- arquetipos de marca
def arquetipo(m: dict, con_alcance: bool, modelo) -> tuple[str, str]:
    """Cómo juega cada marca, en dos palabras y una frase con el dato que lo respalda."""
    h = m.get("historial") or {}
    s = m.get("senales") or {}
    inv = m.get("inversion") or {}
    if (h.get("apagados_rapido") or 0) >= 40 and h.get("lanzados_12s", 0) >= 15:
        return ("Laboratorio de anuncios",
                f"Lanzó {h['lanzados_12s']} anuncios en 12 semanas y apagó el {_p(h['apagados_rapido'])} en menos de una semana: prueba y se queda con lo que funciona.")
    if m["activos"] >= 4 and 2 * m["nuevos"] >= m["activos"]:
        return ("En plena ofensiva", f"{m['nuevos']} de sus {m['activos']} anuncios activos empezaron en los últimos 7 días.")
    if s.get("dinamico", 0) >= 20:
        return ("Catálogo en automático", f"El {_p(s['dinamico'])} de sus mensajes son anuncios de catálogo dinámico.")
    if (m.get("concentracion") or 0) >= 60:
        return ("Escala sus ganadores", f"El {_p(m['concentracion'])} de su alcance sale de solo 3 de sus {m['n_mensajes']} mensajes.")
    if con_alcance and m["cuota_alcance"] >= m["cuota"] + 10:
        return ("Pocas piezas, mucho alcance", f"Con el {_p(m['cuota'])} de los anuncios se lleva el {_p(m['cuota_alcance'])} del alcance.")
    if con_alcance and m["cuota"] >= m["cuota_alcance"] + 10:
        return ("Mucho volumen, poco recorrido", f"Publica el {_p(m['cuota'])} de los anuncios pero reúne el {_p(m['cuota_alcance'])} del alcance.")
    if m["activos"] <= 3:
        return ("Presencia testimonial", f"Solo tiene {m['activos']} anuncio{'s' if m['activos'] != 1 else ''} activo{'s' if m['activos'] != 1 else ''}.")
    if (m["mediana_dias"] or 0) >= 1.5 * modelo.vida_ref:
        return ("Campaña de fondo", f"La mitad de sus anuncios lleva {m['mediana_dias']} días o más: mantiene lo que funciona y renueva poco.")
    if inv.get("cuota", 0) >= 30:
        return ("Gran inversor", f"Estimamos que pone el {_p(inv['cuota'])} de la inversión del sector.")
    return ("Ritmo constante", f"{m['nuevos']} anuncio{'s' if m['nuevos'] != 1 else ''} nuevo{'s' if m['nuevos'] != 1 else ''} esta semana y "
            f"una vida típica de {m['mediana_dias'] or 0} días por anuncio.")


def _carta(sol, tesis: Hallazgo | None, otros: list[Hallazgo], met: dict, semilla: str) -> str:
    sector = sol.industria.lower()
    abre = _elige(semilla, "c-abre", [
        f"He revisado uno a uno los {met['total_anuncios']} anuncios que tienen activos ahora las {met['n_marcas']} marcas de {sector} con más presencia en Meta.",
        f"Ya tienes tu informe de {sector}: {met['total_anuncios']} anuncios activos de {met['n_marcas']} marcas, leídos y resumidos en lo que importa.",
        f"Te dejo el informe de {sector}. Detrás hay {met['total_anuncios']} anuncios de {met['n_marcas']} marcas, y he intentado quedarme solo con lo útil.",
    ])
    frases = [abre]
    if tesis:
        texto = tesis.texto
        primera = texto.split(" ", 1)[0].strip("«»")
        if primera not in {m["nombre"] for m in met["marcas"]} and not primera[:1].isdigit():
            texto = texto[:1].lower() + texto[1:]
        frases.append(_elige(semilla, "c-tesis", ["Lo que más me ha llamado la atención: ", "Si te quedas con una sola idea, que sea esta: ",
                                                  "El dato clave: "]) + texto)
    hueco = next((h for h in otros if h.hueco), None)
    if hueco:
        frases.append(_elige(semilla, "c-hueco", ["Y hay un hueco claro: ", "También he visto una oportunidad: ", "Ojo a esto, que puede ser tu ventaja: "])
                      + hueco.hueco["titulo"][0].lower() + hueco.hueco["titulo"][1:] + ".")
    return " ".join(frases)


def construir(sol, met: dict, hallazgos: list[Hallazgo], base_marcas: dict, inv: dict | None) -> dict:
    semilla = f"{sol.industria.lower()}|{sol.fecha.isoformat()}|{sol.id}"
    modelo = modelo_de(sol.industria)
    elegidos = seleccionar(hallazgos)
    # la tesis: entre los hallazgos de portada con un peso parecido al mejor, uno elegido con semilla
    portada = [h for h in elegidos if h.tema in TEMAS_PORTADA]
    tesis = None
    if portada:
        cerca = [h for h in portada if h.peso >= .88 * portada[0].peso]
        tesis = cerca[int(hashlib.md5(f"{semilla}|tesis".encode()).hexdigest(), 16) % len(cerca)]
    elif elegidos:
        tesis = elegidos[0]

    if tesis:
        titular = _elige(semilla, "titular", tesis.titulos)
        subtitulo = tesis.texto
    else:
        titular, subtitulo = f"Así se anuncia {sol.industria.lower()} en Meta", "Lo que tienen activo las marcas con más presencia."

    no_huecos = [h for h in elegidos if h is not tesis and not h.hueco]
    resumen = [{"titulo": h.corto, "texto": f"{h.texto} {h.implica}".strip()} for h in ([tesis] if tesis else []) + no_huecos][:5]
    huecos = [{"titulo": h.hueco["titulo"], "cifra": h.hueco["cifra"], "detalle": h.hueco["detalle"], "prueba": h.hueco["prueba"]}
              for h in hallazgos if h.hueco][:3]
    recos, vistas = [], set()
    for h in hallazgos:
        if h.reco and h.reco[0] not in vistas:
            vistas.add(h.reco[0])
            recos.append({"titulo": h.reco[0], "texto": h.reco[1]})
        if len(recos) >= 4:
            break
    # títulos de capítulo: el hallazgo de más peso de cada capítulo
    titulos, lecturas_cap = {}, {}
    for h in hallazgos:
        if h.capitulo and h.capitulo not in titulos:
            opciones = [t for t in h.titulos if t != titular] or h.titulos
            titulos[h.capitulo] = _elige(semilla, f"cap-{h.capitulo}", opciones)
        # la lectura experta del capítulo: el porqué del hallazgo de más peso que lo tenga
        if h.capitulo and h.porque and h.capitulo not in lecturas_cap:
            lecturas_cap[h.capitulo] = f"{h.porque} {h.implica}".strip()

    con_alcance = met.get("alcance_total", 0) > 0
    marcas = {}
    for m in met["marcas"]:
        b = dict(base_marcas.get(m["page_id"], {}))
        etiqueta, texto = arquetipo(m, con_alcance, modelo)
        b["estrategia"], b["estrategia_texto"] = etiqueta, texto
        inv_m = m.get("inversion")
        if inv_m:
            from .inversion import horquilla
            b["inversion"] = horquilla(inv_m["lo"], inv_m["hi"])
        propios = [h for h in hallazgos if h.marca == m["page_id"]]
        if propios:
            b["conclusion"] = f"{propios[0].texto} {propios[0].porque}".strip()
        marcas[m["page_id"]] = b

    return {
        "fuente": "experto", "titular": titular, "subtitulo": subtitulo,
        "portada": {"titular": titular, "subtitulo": subtitulo, "tipo": tesis.clave if tesis else ""},
        "resumen": resumen,
        "hallazgos": [{"titulo": h.corto, "cifra": "", "detalle": h.texto} for h in elegidos],
        "huecos": huecos,
        "recomendaciones": recos,
        "tendencias": [{"titulo": r["titulo"], "detalle": r["texto"]} for r in resumen[:3]],
        "titulos": titulos,
        "carta": _carta(sol, tesis, elegidos + [h for h in hallazgos if h.hueco and h not in elegidos], met, semilla),
        "marcas": marcas,
        "inversion": inv,
        "lecturas": {h.clave: h.porque for h in elegidos if h.porque},
        "lecturas_cap": lecturas_cap,
        "modelo": modelo.nombre,
    }
