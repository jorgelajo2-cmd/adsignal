"""
La INTERPRETACIÓN del informe: qué argumentos (ángulos) usa cada marca, qué ofertas,
y las conclusiones.

Dos modos:
- Claude (si hay ANTHROPIC_API_KEY): lee los textos y redacta. Recibe las métricas ya
  calculadas y se le prohíbe inventar números.
- Reglas (sin clave): clasifica por palabras clave y redacta con plantillas. Menos fino,
  pero gratis y siempre disponible.
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter

from . import perfil, titulares
from .lectura import ARGUMENTOS
from .solicitud import Solicitud

MODELO = "claude-opus-5-5"

def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _pct(parte: float, total: float) -> int:
    return round(100 * parte / total) if total else 0


# ----------------------------------------------------------------------------- reglas
def _conclusion(m: dict, con_alcance: bool) -> str:
    """Lo que distingue a esta marca. Como mucho dos frases, sin repetir la ficha."""
    frases = []
    if con_alcance and m["cuota_alcance"] >= m["cuota"] + 10:
        frases.append(f"Pocos anuncios que llegan lejos: tiene el {m['cuota']} % de los anuncios "
                      f"y el {m['cuota_alcance']} % del alcance.")
    elif con_alcance and m["cuota"] >= m["cuota_alcance"] + 10:
        frases.append(f"Muchos anuncios con poco recorrido: tiene el {m['cuota']} % de los anuncios "
                      f"pero el {m['cuota_alcance']} % del alcance.")
    if m["activos"] >= 4 and 2 * m["nuevos"] >= m["activos"]:
        frases.append(f"Está en plena campaña: {m['nuevos']} de sus {m['activos']} anuncios son de los últimos 7 días.")
    elif m["activos"] >= 4 and (m["mediana_dias"] or 0) >= 30:
        frases.append(f"Mantiene lo que tiene: la mitad de sus anuncios lleva {m['mediana_dias']} días o más.")
    if len(frases) < 2 and m["ofertas"] and m["ofertas"][0]["mensajes"] >= 2:
        frases.append(f"Su oferta más repetida es «{m['ofertas'][0]['texto']}».")
    return " ".join(frases[:2])


def _hallazgos(met: dict) -> list[dict]:
    """Los datos que merece la pena saber, cada uno con su cifra y lo que significa."""
    marcas = met["marcas"]
    salida = []

    def dato(titulo, cifra, detalle):
        salida.append({"titulo": titulo, "cifra": cifra, "detalle": detalle})

    if met["nuevos"] or met.get("nuevos_anterior"):
        antes = met.get("nuevos_anterior", 0)
        cambio = met["nuevos"] - antes
        comparado = ("lo mismo que" if not cambio else f"{abs(cambio)} {'más' if cambio > 0 else 'menos'} que")
        lanzadora = max(marcas, key=lambda m: m["nuevos"])
        dato("Anuncios lanzados esta semana", str(met["nuevos"]),
             f"Son {comparado} la semana anterior ({antes}, contando solo los que siguen activos). "
             f"Quien más ha lanzado es {lanzadora['nombre']}, con {lanzadora['nuevos']}.")
    total_mensajes = sum(m["n_mensajes"] for m in marcas)
    args = Counter()
    for m in marcas:
        args.update(m["argumentos"])
    if total_mensajes and args and args.most_common(1)[0][1]:
        arg, n = args.most_common(1)[0]
        dato("El argumento más repetido", arg,
             f"{ARGUMENTOS[arg][0]}. Aparece en {_pct(n, total_mensajes)} de cada 100 mensajes.")
    usan = Counter(o for m in marcas for o in {o["texto"] for o in m["ofertas"]})
    if usan and usan.most_common(1)[0][1] >= 2:
        oferta, n = usan.most_common(1)[0]
        dato("La oferta más compartida", oferta, f"La usan {n} de las {len(marcas)} marcas analizadas.")
    record = max((m for m in marcas if m["max_dias"] is not None), key=lambda m: m["max_dias"], default=None)
    if record and met["mediana_dias"] is not None:
        dato("Cuánto aguanta un anuncio", f"{met['mediana_dias']} días",
             f"La mitad lleva más de ese tiempo. El récord es de {record['nombre']}: {record['max_dias']} días.")
    concentradas = [m for m in marcas if m.get("concentracion") is not None and m["alcance"]]
    if concentradas:
        m = max(concentradas, key=lambda x: x["concentracion"])
        if m["concentracion"] >= 50:
            dato("Quién se la juega a pocas piezas", f"{m['concentracion']} %",
                 f"Es la parte del alcance de {m['nombre']} que sale de solo tres mensajes. Merece la pena leerlos.")
    eficientes = [m for m in marcas if m["activos"] >= 3 and m["alcance"]]
    if len(eficientes) >= 2:
        m = max(eficientes, key=lambda x: x["alcance_por_anuncio"])
        medio = round(sum(x["alcance"] for x in eficientes) / sum(x["activos"] for x in eficientes))
        if medio and m["alcance_por_anuncio"] >= 1.5 * medio:
            veces = f"{m['alcance_por_anuncio'] / medio:.1f}".replace(".", ",")
            dato("El anuncio que más rinde en alcance", f"×{veces}",
                 f"Cada anuncio de {m['nombre']} llega, de media, a {veces} veces más gente que el conjunto.")
    return salida[:6]


_CUENTA_COMO = {
    "Precio": "hable de precio, descuento o ahorro", "Urgencia": "meta prisa con un plazo o plazas limitadas",
    "Novedad": "presente algo nuevo", "Comunidad": "invite a formar parte o cite a otros clientes",
    "Resultados": "prometa un logro o una mejora", "Calidad": "destaque el producto o su calidad",
    "Comodidad": "venda facilidad, rapidez o cercanía", "Confianza": "ofrezca garantías, opiniones o experiencia",
}


def _huecos(met: dict) -> list[dict]:
    """Lo que casi nadie está haciendo. No garantiza que funcione: es terreno libre para probar."""
    marcas = met["marcas"]
    total = sum(m["n_mensajes"] for m in marcas)
    if len(marcas) < 2 or total < 8:
        return []
    salida = []
    args = Counter({a: 0 for a in ARGUMENTOS})
    for m in marcas:
        args.update(m["argumentos"])
    poco = sorted((n, a) for a, n in args.items() if _pct(n, total) <= 12)
    for n, a in poco[:2]:
        quien = sum(1 for m in marcas if m["argumentos"].get(a))
        usan = ("Ninguna de las marcas analizadas lo usa" if not quien else
                f"{'Solo 1' if quien == 1 else quien} de {len(marcas)} marcas lo {'usa' if quien == 1 else 'usan'}")
        salida.append({"titulo": f"{'Nadie' if not quien else 'Casi nadie'} habla de {a.lower()}", "cifra": f"{_pct(n, total)} %",
                       "detalle": f"{usan}. Cuenta como {a.lower()} un texto que {_CUENTA_COMO[a]}.",
                       "prueba": f"Un anuncio centrado en {a.lower()} destacaría frente a lo que se está publicando."})
    sin_oferta = _pct(sum(1 for m in marcas for g in m["mensajes"] if not g["ofertas"]),
                      sum(len(m["mensajes"]) for m in marcas))
    gratis = [m for m in marcas if any(o["tipo"] == "Gratis o regalo" for o in m["ofertas"])]
    if len(gratis) <= len(marcas) // 3:
        salida.append({"titulo": "Poca gente regala algo", "cifra": f"{len(gratis)} de {len(marcas)}",
                       "detalle": "Marcas que anuncian algo gratis o de regalo.",
                       "prueba": "Probar un gancho gratuito pequeño (una prueba, un envío) y medirlo."})
    elif sin_oferta >= 70:
        salida.append({"titulo": "La mayoría no ofrece nada concreto", "cifra": f"{sin_oferta} %",
                       "detalle": "De los mensajes no menciona oferta, precio ni condición.",
                       "prueba": "Un mensaje con una promesa concreta y medible frente a otro sin ella."})
    dias = [sum(m["ritmo"]["dias_semana"][i] for m in marcas) for i in range(7)]
    if sum(dias) >= 30:
        flojo = min(range(7), key=dias.__getitem__)
        if _pct(dias[flojo], sum(dias)) <= 7:
            nombre = perfil.DIAS[flojo].lower()
            salida.append({"titulo": f"El {nombre} está tranquilo", "cifra": f"{_pct(dias[flojo], sum(dias))} %",
                           "detalle": ("Ningún anuncio activo empezó ese día." if not dias[flojo] else
                                       f"De los anuncios activos empezó un {nombre}."),
                           "prueba": f"Lanzar en {nombre} y comparar el alcance de los primeros días."})
    canales = Counter()
    for m in marcas:
        for p in m["plataformas"]:
            canales[p["nombre"]] += round(p["pct"] * m["activos"] / 100)
    for canal in ("Threads", "Messenger", "Audience Network"):
        parte = _pct(canales.get(canal, 0), met["total_anuncios"])
        if parte <= 10:
            salida.append({"titulo": f"{canal} está casi vacío", "cifra": f"{parte} %",
                           "detalle": f"De los anuncios analizados sale en {canal}.",
                           "prueba": f"Añadir {canal} como ubicación en una campaña pequeña y revisar el coste."})
            break
    return salida[:4]


def _por_reglas(sol: Solicitud, met: dict) -> dict:
    marcas = met["marcas"]
    con_alcance = met.get("alcance_total", 0) > 0
    por_marca = {}
    for m in marcas:
        top = [a for a, n in Counter(m["argumentos"]).most_common(3) if n]
        por_marca[m["page_id"]] = {
            "angulos": top,
            "ofertas": [o["texto"] for o in m["ofertas"][:4]],
            "tono": "",
            "conclusion": _conclusion(m, con_alcance),
        }
    cabecera = titulares.portada(met, f"{sol.industria}|{sol.id}|{met['fecha_ref']}")
    hallazgos = _hallazgos(met)
    return _sin_partir({
        "fuente": "reglas", "titular": cabecera["titular"], "subtitulo": cabecera["subtitulo"],
        "portada": cabecera, "hallazgos": hallazgos, "huecos": _huecos(met),
        "tendencias": [{"titulo": f"{h['titulo']}: {h['cifra']}", "detalle": h["detalle"]} for h in hallazgos[:3]],
        "marcas": por_marca})


def _sin_partir(valor):
    """«42 %» no se parte en dos líneas: espacio de no separación en todos los textos."""
    if isinstance(valor, str):
        return valor.replace(" %", "\u00a0%")
    if isinstance(valor, list):
        return [_sin_partir(v) for v in valor]
    if isinstance(valor, dict):
        # los textos de los anuncios se dejan tal cual
        return {k: v if k == "cita" else _sin_partir(v) for k, v in valor.items()}
    return valor


# ----------------------------------------------------------------------------- Claude
ESQUEMA = {
    "type": "object",
    "properties": {
        "titular": {"type": "string"},
        "subtitulo": {"type": "string"},
        "tendencias": {"type": "array", "items": {
            "type": "object",
            "properties": {"titulo": {"type": "string"}, "detalle": {"type": "string"}},
            "required": ["titulo", "detalle"], "additionalProperties": False}},
        "marcas": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "page_id": {"type": "string"},
                "angulos": {"type": "array", "items": {"type": "string"}},
                "ofertas": {"type": "array", "items": {"type": "string"}},
                "tono": {"type": "string"},
                "conclusion": {"type": "string"},
            },
            "required": ["page_id", "angulos", "ofertas", "tono", "conclusion"], "additionalProperties": False}},
    },
    "required": ["titular", "subtitulo", "tendencias", "marcas"],
    "additionalProperties": False,
}

SISTEMA = """Eres analista de publicidad digital. Escribes informes de competencia a partir de anuncios de la Biblioteca de anuncios de Meta.

Reglas:
- Escribe en español de España, frases cortas y directas, sin adornos ni jerga de IA.
- Usa SOLO los números que vienen en los datos. No inventes ni estimes cifras.
- Cada afirmación tiene que poder comprobarse en los textos o métricas recibidos. Si algo no se puede saber, no lo digas.
- "angulos": 1 a 3 argumentos principales de la marca, elegidos entre: Precio, Urgencia, Novedad, Comunidad, Resultados, Calidad, Comodidad, Confianza.
- "ofertas": promociones concretas que aparecen en los textos (máximo 3), escritas cortas y completas, como «Matrícula gratis» o «Desde 19,90 €/mes». Lista vacía si no hay.
- "tono": dos o tres palabras.
- "conclusion": una o dos frases con lo más útil para un competidor.
- "titular": la historia más llamativa de estos datos, en menos de 10 palabras. No uses siempre la misma estructura: puede ser una afirmación, un contraste o una pregunta, según lo que destaque (dominio, duelo, lanzamiento, oferta repetida, anuncio longevo…). Sin cifras si la frase queda mejor sin ellas.
- "subtitulo": una o dos frases con el dato que lo respalda, dejando claro que es entre las marcas analizadas.
- "alcance" es la suma de personas a las que ha llegado cada anuncio (repite personas, no es gasto). Para decir quién tiene más presencia usa el alcance, no el número de anuncios.
- "tendencias": exactamente 3, cada una con un título de pocas palabras y un detalle de una frase con un dato.
- Incluye en "marcas" todas las marcas recibidas, con su page_id."""


def _por_claude(sol: Solicitud, met: dict) -> dict:
    import anthropic

    datos = {
        "sector": sol.industria, "pais": sol.nombre_pais, "fecha": met["fecha_ref"],
        "totales": {k: met[k] for k in ("total_anuncios", "n_marcas", "nuevos", "mediana_dias", "plataformas")},
        "marcas": [{
            "page_id": m["page_id"], "nombre": m["nombre"], "activos": m["activos"], "cuota_anuncios_pct": m["cuota"],
            "alcance": m["alcance"], "cuota_alcance_pct": m["cuota_alcance"],
            "nuevos_7_dias": m["nuevos"], "mediana_dias_activo": m["mediana_dias"], "max_dias_activo": m["max_dias"],
            "creatividades_distintas": m["creatividades"], "plataformas": m["plataformas"],
            "textos": [{"texto": t["texto"][:400], "titulo": t.get("titulo", "")[:150], "dias_activo": t["dias"]}
                       for t in m["textos"][:25]],
        } for m in met["marcas"]],
    }
    client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model=MODELO,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # si el modelo rechaza la petición, la API la reintenta en otro modelo
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": ESQUEMA}},
        system=SISTEMA,
        messages=[{"role": "user", "content": "Datos del informe (JSON):\n" + json.dumps(datos, ensure_ascii=False)}],
    )
    if resp.stop_reason != "end_turn":
        raise RuntimeError(f"Respuesta incompleta de Claude (stop_reason={resp.stop_reason})")
    texto = "".join(b.text for b in resp.content if b.type == "text")
    salida = json.loads(texto)
    salida["marcas"] = {m["page_id"]: m for m in salida["marcas"]}
    salida["fuente"] = "claude"
    return salida


def analizar(sol: Solicitud, met: dict, usar_ia: bool | None = None) -> dict:
    """Devuelve titular, subtítulo, tendencias y el análisis de cada marca."""
    base = _por_reglas(sol, met)
    if usar_ia is None:
        usar_ia = bool(os.environ.get("ANTHROPIC_API_KEY"))
    if not usar_ia or not met["marcas"]:
        return base
    try:
        ia = _por_claude(sol, met)
    except Exception as e:  # sin conexión, sin saldo, rechazo… el informe sale igual, con reglas
        print(f"[analisis] Claude no disponible ({type(e).__name__}: {e}). Uso reglas.", file=sys.stderr)
        return base
    # El diseño de portada, los datos y los huecos los pone el código; Claude solo redacta
    for clave in ("portada", "hallazgos", "huecos"):
        ia[clave] = base[clave]
    ia["portada"] = base["portada"] | {"titular": ia["titular"], "subtitulo": ia["subtitulo"]}
    # Si a Claude se le olvida alguna marca, la completamos con las reglas
    for pid, a in base["marcas"].items():
        ia["marcas"].setdefault(pid, a)
    return ia
