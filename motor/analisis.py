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
    if len(frases) < 2 and m["ofertas"]:
        frases.append(f"Su oferta más repetida es «{m['ofertas'][0]['texto']}».")
    return " ".join(frases[:2])


def _por_reglas(sol: Solicitud, met: dict) -> dict:
    marcas = met["marcas"]
    con_alcance = met.get("alcance_total", 0) > 0
    sector_args, por_marca = Counter(), {}
    for m in marcas:
        sector_args.update(m["argumentos"])
        top = [a for a, n in Counter(m["argumentos"]).most_common(3) if n]
        por_marca[m["page_id"]] = {
            "angulos": top,
            "ofertas": [o["texto"] for o in m["ofertas"][:4]],
            "tono": "",
            "conclusion": _conclusion(m, con_alcance),
        }

    total_mensajes = sum(m["n_mensajes"] for m in marcas)
    lider = marcas[0] if marcas else None
    publica_mas = max(marcas, key=lambda m: m["activos"], default=None)

    if not lider:
        titular = "No hemos encontrado anuncios activos."
    elif len(marcas) == 1:
        titular = f"{lider['nombre']} tiene {_plural(lider['activos'], 'anuncio activo', 'anuncios activos')} en {sol.nombre_pais}."
    elif con_alcance and lider["cuota_alcance"] >= 35:
        # La cuota es sobre las marcas del informe, no sobre todo el sector
        titular = f"{lider['nombre']} se lleva el {lider['cuota_alcance']} % del alcance de las marcas analizadas."
    elif con_alcance:
        titular = f"{lider['nombre']} es la que llega a más gente de las marcas analizadas."
    else:
        titular = f"{publica_mas['nombre']} publica el {publica_mas['cuota']} % de los anuncios de las marcas analizadas."

    if lider and con_alcance and publica_mas is not lider:
        subtitulo = (f"Quien más anuncios publica es {publica_mas['nombre']} ({publica_mas['activos']}), "
                     "pero publicar más no es llegar a más gente.")
    else:
        subtitulo = (f"{_plural(met['total_anuncios'], 'anuncio activo', 'anuncios activos')} de "
                     f"{_plural(met['n_marcas'], 'marca', 'marcas')} en {sol.nombre_pais}. "
                     f"{met['nuevos']} {'empezó' if met['nuevos'] == 1 else 'empezaron'} en los últimos 7 días.")

    tendencias = []
    mas_activa = max(marcas, key=lambda m: m["nuevos"], default=None)
    if mas_activa and mas_activa["nuevos"] >= 2:
        tendencias.append({"titulo": f"{mas_activa['nombre']} es quien más está lanzando",
                           "detalle": f"{mas_activa['nuevos']} anuncios nuevos en los últimos 7 días, "
                                      f"de {met['nuevos']} entre todas las marcas."})
    if total_mensajes and sector_args and sector_args.most_common(1)[0][1]:
        arg, n = sector_args.most_common(1)[0]
        tendencias.append({"titulo": f"El argumento más repetido: {arg.lower()}",
                           "detalle": f"{ARGUMENTOS[arg][0]}. Aparece en {_pct(n, total_mensajes)} de cada 100 mensajes."})
    usan = Counter(o for m in marcas for o in {o["texto"] for o in m["ofertas"]})
    if usan and usan.most_common(1)[0][1] >= 2:
        oferta, n = usan.most_common(1)[0]
        tendencias.append({"titulo": f"«{oferta}» se repite",
                           "detalle": f"La usan {n} de las {len(marcas)} marcas analizadas."})
    if met["mediana_dias"] is not None and len(tendencias) < 3:
        tendencias.append({"titulo": "Cuánto duran los anuncios",
                           "detalle": f"La mitad lleva {met['mediana_dias']} días o más activos."})
    return {"fuente": "reglas", "titular": titular, "subtitulo": subtitulo, "tendencias": tendencias[:3], "marcas": por_marca}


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
- "titular": la conclusión más interesante del sector en una frase. "subtitulo": el dato que la respalda.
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
    # Si a Claude se le olvida alguna marca, la completamos con las reglas
    for pid, a in base["marcas"].items():
        ia["marcas"].setdefault(pid, a)
    return ia
