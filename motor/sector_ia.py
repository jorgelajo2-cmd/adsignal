"""
La LECTURA DEL SECTOR con IA: cada mercado tiene su propio lenguaje.

En viajes se compite por destinos, «vuelo + hotel» y precio desde; en banca, por cuentas sin
comisiones y bonificaciones; en cosmética, por ingredientes y resultados. Una lista fija de
palabras clave no puede saber eso. Aquí Claude lee TODOS los mensajes del informe y:

  1. construye el mapa de ESTE sector: qué se anuncia (productos), qué se promete (propuestas),
     con qué mecánica comercial (ganchos) y cómo se cuenta (formatos);
  2. clasifica cada mensaje en ese mapa.

Claude solo etiqueta. Las cifras (cuántos mensajes, cuánto alcance, qué marcas) las calcula el
código a partir de esas etiquetas, así que siguen siendo exactas y comprobables.
Si la IA no está disponible, el informe usa las reglas de lectura.py.
"""
from __future__ import annotations

import json
import sys
from collections import Counter

from . import metricas

MODELO = "claude-opus-5-5"
MAX_POR_MARCA = 80  # mensajes por marca que se leen (los de más alcance, más los duraderos y recientes)
ETAPAS = ("Descubrimiento", "Consideración", "Conversión")

_CAT = {"type": "object", "properties": {"nombre": {"type": "string"}, "descripcion": {"type": "string"}},
        "required": ["nombre", "descripcion"], "additionalProperties": False}
_LISTA = {"type": "array", "items": _CAT}
ESQUEMA = {
    "type": "object",
    "properties": {
        "como_se_compite": {"type": "string"},
        "productos": _LISTA,
        "propuestas": _LISTA,
        "ganchos": _LISTA,
        "formatos": _LISTA,
        "mensajes": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "producto": {"type": "string"},
                "propuestas": {"type": "array", "items": {"type": "string"}},
                "gancho": {"type": "string"},
                "oferta": {"type": "string"},
                "formato": {"type": "string"},
                "etapa": {"type": "string", "enum": list(ETAPAS)},
            },
            "required": ["id", "producto", "propuestas", "gancho", "oferta", "formato", "etapa"],
            "additionalProperties": False}},
    },
    "required": ["como_se_compite", "productos", "propuestas", "ganchos", "formatos", "mensajes"],
    "additionalProperties": False,
}

SISTEMA = """Eres analista de publicidad especializado en el sector que se te indica. Recibes todos los mensajes publicitarios activos en Meta de las marcas analizadas, con su marca, titular, texto, alcance y días en marcha.

Tu trabajo tiene dos pasos.

PASO 1. Construye el mapa de ESTE sector a partir de lo que realmente aparece en los anuncios. Nada de categorías genéricas de marketing que valdrían para cualquier sector: usa las que usaría un profesional de este mercado.
- "productos" (3 a 8): las líneas de producto o servicio que se anuncian. Ejemplo en viajes: «Cruceros», «Vuelo + hotel», «Actividades en destino». En banca: «Cuenta nómina», «Hipoteca», «Tarjeta».
- "propuestas" (4 a 9): las promesas o razones de compra con las que compiten las marcas de este sector. Ejemplo en viajes: «Precio cerrado», «Viajar sin planificar», «Experiencias únicas», «Asesoramiento de agencia». Deben ser distintas entre sí y cada una debe aparecer en al menos 2 mensajes.
- "ganchos" (0 a 7): las mecánicas comerciales concretas que se usan en este sector. Ejemplo: «Precio desde», «Descuento porcentual», «Regalo por contratar», «Financiación», «Bonificación». Si casi nadie hace ofertas, pocas o ninguna.
- "formatos" (3 a 6): cómo está contado el anuncio. Ejemplo: «Creador en primera persona», «Catálogo de producto y precio», «Inspiración de destino», «Marca institucional», «Testimonio de cliente», «Consejo útil».
- Nombres cortos (de 1 a 4 palabras), en español de España, que se entiendan sin explicación. Descripción: una frase que diga qué cuenta como tal.
- "como_se_compite": 2 a 4 frases sobre cómo se compite en este mercado según estos anuncios: qué se vende, qué se promete y qué diferencia a unos de otros. Sin cifras.

PASO 2. Clasifica CADA mensaje recibido (todos los id):
- "producto": un nombre de "productos", o "" si no se sabe.
- "propuestas": de 0 a 2 nombres de "propuestas", solo si el texto lo dice o lo muestra claramente.
- "gancho": un nombre de "ganchos", o "" si no hay oferta concreta.
- "oferta": la oferta concreta tal como aparece, corta y completa («Desde 249 €», «Hasta −50 %», «Primer mes gratis»), o "" si no hay.
- "formato": un nombre de "formatos".
- "etapa": «Descubrimiento» (dar a conocer, inspirar), «Consideración» (explicar, comparar, convencer) o «Conversión» (empujar a comprar o contratar ya).
Usa exactamente los nombres que has definido. No inventes nada que no esté en el texto."""


def _seleccion(m: dict) -> list[dict]:
    """Los mensajes con texto que se leen de una marca."""
    con_texto = [g for g in m["mensajes"] if not g.get("sin_texto")]
    return con_texto[:MAX_POR_MARCA]


def _entrada(sector: str, met: dict) -> tuple[list[dict], dict[str, dict]]:
    filas, por_id = [], {}
    for i, m in enumerate(met["marcas"]):
        for j, g in enumerate(_seleccion(m)):
            mid = f"{i}.{j}"
            por_id[mid] = g
            filas.append({"id": mid, "marca": m["nombre"], "titular": g["titulo"][:160], "texto": g["texto"][:450],
                          "alcance": g["alcance"], "dias": g["dias"]})
    return filas, por_id


def _llamar(sector: str, pais: str, filas: list[dict]) -> dict:
    import anthropic

    client = anthropic.Anthropic()
    contenido = (f"Sector: {sector}\nPaís: {pais}\nMensajes ({len(filas)}):\n"
                 + "\n".join(json.dumps(f, ensure_ascii=False) for f in filas))
    # Respuesta larga (una etiqueta por mensaje): en streaming, para no chocar con los tiempos de espera
    with client.beta.messages.stream(
        model=MODELO,
        max_tokens=64000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": ESQUEMA}},
        system=SISTEMA,
        messages=[{"role": "user", "content": contenido}],
    ) as stream:
        resp = stream.get_final_message()
    if resp.stop_reason != "end_turn":
        raise RuntimeError(f"Lectura del sector incompleta (stop_reason={resp.stop_reason})")
    return json.loads("".join(b.text for b in resp.content if b.type == "text"))


def _definiciones(lista: list[dict], maximo: int) -> dict[str, str]:
    salida = {}
    for c in lista:
        nombre = " ".join(str(c.get("nombre", "")).split())[:40]
        if nombre and nombre not in salida:
            salida[nombre] = " ".join(str(c.get("descripcion", "")).split())[:200]
    return dict(list(salida.items())[:maximo])


def aplicar(met: dict, res: dict, por_id: dict[str, dict]) -> bool:
    """Pone las etiquetas de Claude en cada mensaje y recalcula todo lo que depende de ellas."""
    productos = _definiciones(res.get("productos", []), 8)
    propuestas = _definiciones(res.get("propuestas", []), 9)
    ganchos = _definiciones(res.get("ganchos", []), 7)
    formatos = _definiciones(res.get("formatos", []), 6)
    etiquetas = {e["id"]: e for e in res.get("mensajes", []) if isinstance(e, dict) and e.get("id") in por_id}
    # Si la clasificación vuelve muy incompleta, no se fía de ella
    if not propuestas or not formatos or len(etiquetas) < 0.8 * len(por_id):
        return False

    for g in (g for m in met["marcas"] for g in m["mensajes"]):
        g.update({"argumentos": [], "ofertas": [], "producto": "", "formato": "", "etapa": "", "leido": False})
    for mid, g in por_id.items():
        e = etiquetas.get(mid)
        if not e:
            continue
        gancho = e["gancho"] if e["gancho"] in ganchos else ""
        oferta = " ".join(e["oferta"].split())[:60]
        g.update({
            "argumentos": [p for p in dict.fromkeys(e["propuestas"]) if p in propuestas][:2],
            "ofertas": [[gancho, oferta or gancho]] if gancho else [],
            "producto": e["producto"] if e["producto"] in productos else "",
            "formato": e["formato"] if e["formato"] in formatos else "",
            "etapa": e["etapa"] if e["etapa"] in ETAPAS else "",
            "leido": True,
        })
    met["categorias"] = {
        "fuente": "ia", "como_se_compite": " ".join(str(res.get("como_se_compite", "")).split()),
        "argumentos": propuestas, "tipos_oferta": list(ganchos), "ganchos": ganchos,
        "productos": productos, "formatos": formatos, "etapas": list(ETAPAS),
    }
    metricas.reagregar(met)
    met["sector"] = _mapa(met)
    return True


def _mapa(met: dict) -> dict:
    """Para cada dimensión del sector: cuánto pesa cada categoría en mensajes y en alcance, por marca y en total."""
    cat = met["categorias"]
    dimensiones = {"productos": ("producto", list(cat["productos"])), "formatos": ("formato", list(cat["formatos"])),
                   "etapas": ("etapa", list(ETAPAS))}
    salida = {}
    for dim, (campo, nombres) in dimensiones.items():
        filas, total_n, total_a = [], Counter(), Counter()
        leidos_todos = [g for m in met["marcas"] for g in m["mensajes"] if g.get("leido")]
        for m in met["marcas"]:
            leidos = [g for g in m["mensajes"] if g.get("leido")]
            n, a = Counter(g[campo] for g in leidos), Counter()
            for g in leidos:
                a[g[campo]] += g["alcance"]
            total_n.update(n)
            total_a.update(a)
            alc = sum(g["alcance"] for g in leidos)
            filas.append({"page_id": m["page_id"], "leidos": len(leidos),
                          "pct": {c: metricas._pct(n[c], len(leidos)) for c in nombres},
                          "pct_alcance": {c: metricas._pct(a[c], alc) for c in nombres}})
        alc_total = sum(g["alcance"] for g in leidos_todos)
        salida[dim] = {
            "categorias": nombres,
            "marcas": filas,
            "total": {c: {"pct": metricas._pct(total_n[c], len(leidos_todos)),
                          "pct_alcance": metricas._pct(total_a[c], alc_total),
                          "marcas": sum(1 for f in filas if f["pct"][c])} for c in nombres},
        }
    return salida


def enriquecer(sector: str, pais: str, met: dict, log=print) -> bool:
    """Lee el sector con Claude. Devuelve False (y deja la lectura por reglas) si no puede."""
    filas, por_id = _entrada(sector, met)
    if len(filas) < 5:
        return False
    try:
        res = _llamar(sector, pais, filas)
    except Exception as e:  # sin clave, sin conexión, rechazo… el informe sale con la lectura por reglas
        print(f"[sector_ia] lectura con IA no disponible ({type(e).__name__}: {str(e)[:200]})", file=sys.stderr)
        return False
    ok = aplicar(met, res, por_id)
    log(f"  lectura del sector con IA: {'hecha' if ok else 'descartada (incompleta)'} · {len(filas)} mensajes")
    return ok
