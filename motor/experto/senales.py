"""
Lo que un analista lee en cada mensaje además de su argumento: en qué punto del embudo está,
cómo abre (el gancho de la primera línea), si es una creatividad de catálogo dinámico, si la marca
está probando titulares distintos para el mismo texto, cómo trata al lector…

Trabaja sobre los mensajes ya agrupados por metricas.calcular (cada uno con sus copias, alcance,
días, titulares y plataformas) y deja el resultado en g["senales"] y m["senales"].
"""
from __future__ import annotations

import re
from collections import Counter

from ..lectura import normalizar
from .estadistica import pct

ETAPAS = ("Descubrimiento", "Consideración", "Conversión")

_CONVERSION = re.compile(
    r"\b(compra(lo|la)?|reserva(lo)?|contrata|pide (tu|ya|cita|presupuesto)|solicita|apuntate|inscribete|hazte (socio|cliente)|"
    r"llama( ya| al)?|descarga|registrate|consigue (tu|ya)|aprovecha|ultim[oa]s? (dias|plazas|unidades)|solo hoy|"
    r"calcula tu|abre tu cuenta|haz tu pedido|envianos|escribenos|whatsapp|pide (el|la|tu)|empieza (hoy|ya|ahora))\b")
_DESCUBRIMIENTO = re.compile(
    r"\b(descubre|conoce|imagina|vive|siente|suenos?|historia|nuestra mision|valores|desde (18|19|20)\d\d|"
    r"somos|nace|inspira|momentos?|bienvenid[oa]s?)\b")
_PRUEBA_SOCIAL = re.compile(r"\b(\d[\d.]* (clientes|clientas|personas|usuarios|socios|alumnos|pacientes|opiniones|familias|viajeros|asegurados|conductores)|"
                            r"miles de|ya confian|valorad[oa]s?|\d[,.]\d ?(/ ?5|estrellas))\b")
_URGENCIA = re.compile(r"\b(ultim[oa]s?|solo (hoy|hasta)|se acaba|termina|quedan|no te lo pierdas|ya)\b")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿✅❤⭐]")
_DINAMICO = re.compile(r"\{\{[^}]*\}\}|\bproduct\.(name|brand|price|description)\b")
_USTED = re.compile(r"\b(usted|ustedes|le ofrecemos|su (hogar|casa|familia|empresa|negocio|salud))\b")
_TU = re.compile(r"\b(tu|tus|te|ti|contigo|tuy[oa]s?)\b")

GANCHOS = ("Pregunta", "Cifra o precio", "Prueba social", "Urgencia", "Emoji", "Beneficio directo")


def _primera_linea(g: dict) -> str:
    texto = (g["texto"] or g["titulo"] or "").strip()
    return re.split(r"[\n.!?¡]", texto, maxsplit=1)[0][:140] if texto else ""


def gancho(g: dict) -> str:
    """Cómo abre el mensaje."""
    linea = _primera_linea(g)
    if not linea:
        return ""
    n = normalizar(linea)
    texto = (g["texto"] or "").lstrip()
    if "?" in texto[:160] or texto.startswith("¿"):
        return "Pregunta"
    if _EMOJI.match(texto):
        return "Emoji"
    if _PRUEBA_SOCIAL.search(n):
        return "Prueba social"
    if re.search(r"\d", linea) and re.search(r"(€|%|\beuros?\b|\d{2,})", linea):
        return "Cifra o precio"
    if _URGENCIA.search(n):
        return "Urgencia"
    return "Beneficio directo"


def etapa(g: dict) -> str:
    completo = normalizar(f"{g['titulo']}\n{g['texto']}")
    if g.get("ofertas") or _CONVERSION.search(completo):
        return "Conversión"
    if _DESCUBRIMIENTO.search(completo) and not re.search(r"(€|\d ?%)", completo):
        return "Descubrimiento"
    return "Consideración"


def leer_mensaje(g: dict) -> dict:
    completo = f"{g['titulo']}\n{g['texto']}"
    n = normalizar(completo)
    titulos = [t for t in (g["titulo"] or "").split(" · ") if t.strip()]
    return {
        "etapa": etapa(g),
        "gancho": gancho(g),
        "dinamico": bool(_DINAMICO.search(completo)),
        "variantes_titulo": len(titulos),
        "usted": bool(_USTED.search(n)) and not len(_TU.findall(n)) > 2,
        "largo": len(g["texto"] or ""),
        "solo_instagram": g.get("plataformas") == ["Instagram"],
        "prueba_social": bool(_PRUEBA_SOCIAL.search(n)),
    }


def leer(met: dict) -> None:
    """Añade las señales a cada mensaje y su resumen a cada marca y al total."""
    total = Counter()
    n_total = 0
    for m in met["marcas"]:
        mensajes = [g for g in m["mensajes"] if not g["sin_texto"]]
        for g in mensajes:
            g["senales"] = leer_mensaje(g)
        n = len(mensajes)
        c = Counter()
        for g in mensajes:
            s = g["senales"]
            c[f"etapa:{s['etapa']}"] += 1
            c[f"gancho:{s['gancho']}"] += 1
            c["dinamico"] += s["dinamico"]
            c["ab_titulos"] += s["variantes_titulo"] >= 2
            c["usted"] += s["usted"]
            c["solo_instagram"] += s["solo_instagram"]
            c["prueba_social"] += s["prueba_social"]
            c["copias_multiples"] += g["copias"] >= 3
        total.update(c)
        n_total += n
        m["senales"] = _resumen(c, n, mensajes)
    met["senales"] = _resumen(total, n_total, [g for m in met["marcas"] for g in m["mensajes"] if not g["sin_texto"]])


def _resumen(c: Counter, n: int, mensajes: list[dict]) -> dict:
    alcance = sum(g["alcance"] for g in mensajes) or 0
    alc_etapa = Counter()
    for g in mensajes:
        alc_etapa[g["senales"]["etapa"]] += g["alcance"]
    return {
        "n": n,
        "etapas": {e: pct(c[f"etapa:{e}"], n) for e in ETAPAS},
        "etapas_alcance": {e: pct(alc_etapa[e], alcance) for e in ETAPAS},
        "ganchos": {k: pct(c[f"gancho:{k}"], n) for k in GANCHOS},
        "dinamico": pct(c["dinamico"], n),
        "ab_titulos": pct(c["ab_titulos"], n),
        "usted": pct(c["usted"], n),
        "solo_instagram": pct(c["solo_instagram"], n),
        "prueba_social": pct(c["prueba_social"], n),
        "copias_multiples": pct(c["copias_multiples"], n),
        "copias_por_mensaje": round(sum(g["copias"] for g in mensajes) / n, 1) if n else 0,
    }
