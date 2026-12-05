"""
Cómo se comporta cada marca más allá de cuánto publica: a quién apunta, cuándo lanza,
cómo escribe y de qué palabras tira. Todo sale de campos que ya entrega la API.

Ojo con el público: es la segmentación que la marca configuró en el anuncio (a quién
apunta), no quién acabó viéndolo.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date
from statistics import median

from .lectura import normalizar

TRAMOS_EDAD = (("13-17", 13, 17), ("18-24", 18, 24), ("25-34", 25, 34), ("35-44", 35, 44),
               ("45-54", 45, 54), ("55-64", 55, 64), ("65+", 65, 200))
DIAS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
IDIOMAS = {"es": "Castellano", "ca": "Catalán", "gl": "Gallego", "eu": "Euskera", "en": "Inglés",
           "fr": "Francés", "pt": "Portugués", "it": "Italiano", "de": "Alemán"}
_PAIS = {"spain", "espana", "españa"}

# Verbos con los que un anuncio pide hacer algo
LLAMADAS = {
    "apuntate": "Apúntate", "reserva": "Reserva", "descubre": "Descubre", "compra": "Compra", "pide": "Pide",
    "consigue": "Consigue", "unete": "Únete", "prueba": "Prueba", "aprovecha": "Aprovecha",
    "inscribete": "Inscríbete", "solicita": "Solicita", "calcula": "Calcula", "descarga": "Descarga",
    "entra": "Entra", "visita": "Visita", "empieza": "Empieza", "contrata": "Contrata", "ahorra": "Ahorra",
    "registrate": "Regístrate", "ven": "Ven", "elige": "Elige", "disfruta": "Disfruta", "llevate": "Llévate",
}

# Palabras que no dicen nada sobre el mensaje
_VACIAS = set("""
a al algo alguna algunas alguno algunos ante antes aqui asi aun aunque cada casi como con contra cual cuales
cuando de del desde donde dos el ella ellas ellos en entre era eres es esa esas ese eso esos esta estaba estan
estar estas este esto estos estoy fue ha hace hacer han has hasta hay he la las le les lo los mas me mi mis mismo
mucha muchas mucho muchos muy nada ni no nos nosotros nuestra nuestras nuestro nuestros o os otra otras otro
otros para pero poco por porque puede puedes que quien quienes se sea ser si sin sobre solo son su sus tal
tambien tan tanto te tenemos tener ti tiene tienen tienes toda todas todavia todo todos tras tu tus tuyo un una
unas uno unos usted va van vas ven vez vos y ya yo vuestro vuestra este estos mejor nuevo nueva ahora hoy aqui
https http www com es net org the and for you your of to in on with dia dias mes ano anos gratis descubre
bien pronto gran mejor cada solo mucho siente sienta
""".split())
# Expresiones que partidas en dos palabras no se entienden
_COMPUESTAS = {"black friday": "Black Friday", "cyber monday": "Cyber Monday"}
# Meta devuelve algunas zonas en inglés
_ZONAS = {"balearic islands": "Islas Baleares", "canary islands": "Canarias", "basque country": "País Vasco",
          "catalonia": "Cataluña", "andalusia": "Andalucía", "valencian community": "Comunidad Valenciana",
          "community of madrid": "Comunidad de Madrid", "castile and leon": "Castilla y León",
          "castile-la mancha": "Castilla-La Mancha", "navarre": "Navarra", "aragon": "Aragón",
          "region of murcia": "Región de Murcia", "seville": "Sevilla", "biscay": "Vizcaya"}
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿✅❤⭐]")
_PALABRA = re.compile(r"[a-zñ]{4,}")


def _pct(parte: float, total: float) -> int:
    return round(100 * parte / total) if total else 0


def _edades(ad: dict) -> tuple[int, int] | None:
    valores = [int(m.group()) for v in ad.get("target_ages") or [] if (m := re.search(r"\d+", str(v)))]
    if not valores:
        return None
    alto = max(valores)
    return min(valores), 200 if alto >= 65 else alto


def publico(ads: list[dict]) -> dict:
    rangos = [r for ad in ads if (r := _edades(ad))]
    generos = Counter(str(ad.get("target_gender") or "").lower() for ad in ads if ad.get("target_gender"))
    n_generos = sum(generos.values())
    return {
        # % de anuncios cuyo rango de edad incluye cada tramo
        "edades": [_pct(sum(lo <= hasta and hi >= desde for lo, hi in rangos), len(rangos)) if rangos else None
                   for _, desde, hasta in TRAMOS_EDAD],
        "genero": {k: _pct(generos[v], n_generos) for k, v in (("todos", "all"), ("mujeres", "women"), ("hombres", "men"))}
        if n_generos else None,
        "con_edad": len(rangos),
    }


def _tramo_de(rango: str) -> int | None:
    """«25-34» o «65+» → índice en TRAMOS_EDAD."""
    m = re.search(r"\d+", str(rango))
    if not m:
        return None
    edad = int(m.group())
    return next((i for i, (_, lo, hi) in enumerate(TRAMOS_EDAD) if lo <= edad <= hi), None)


def entrega(ads: list[dict], pais: str = "ES") -> dict | None:
    """
    A quién LLEGARON de verdad sus anuncios (no a quién apuntaban): Meta da, para los anuncios
    servidos en la UE, el alcance por edad y sexo. Se suma el de todos los anuncios de la marca.
    """
    edades, sexos = [0] * len(TRAMOS_EDAD), Counter()
    for ad in ads:
        for pais_dato in ad.get("age_country_gender_reach_breakdown") or []:
            if not isinstance(pais_dato, dict) or str(pais_dato.get("country", pais)).upper() != pais.upper():
                continue
            for b in pais_dato.get("age_gender_breakdowns") or []:
                if not isinstance(b, dict):
                    continue
                h, m, d = (int(b.get(k) or 0) for k in ("male", "female", "unknown"))
                i = _tramo_de(b.get("age_range", ""))
                if i is not None:
                    edades[i] += h + m + d
                sexos.update({"hombres": h, "mujeres": m, "otros": d})
    total = sum(edades)
    if not total:
        return None
    conocido = sexos["hombres"] + sexos["mujeres"]
    return {
        "alcance": total,
        "edades": [_pct(v, total) for v in edades],
        "mujeres": _pct(sexos["mujeres"], conocido) if conocido else None,
        "hombres": _pct(sexos["hombres"], conocido) if conocido else None,
    }


_APPS = ("play.google", "apps.apple", "itunes.apple", "app.adjust", "onelink.me", "app.link")
_MENSAJERIA = ("wa.me", "whatsapp", "m.me", "messenger")


def destinos(ads: list[dict]) -> dict:
    """Adónde lleva el clic: web propia, tienda de apps o conversación (dominio que muestra el anuncio)."""
    tipos, dominios, con_dato = Counter(), Counter(), 0
    for ad in ads:
        enlaces = [str(c).strip().lower() for c in ad.get("ad_creative_link_captions") or [] if c]
        if not enlaces:
            continue
        con_dato += 1
        d = enlaces[0].removeprefix("https://").removeprefix("http://").removeprefix("www.").split("/")[0]
        if any(a in d for a in _APPS):
            tipos["App"] += 1
        elif any(a in d for a in _MENSAJERIA):
            tipos["Mensajería"] += 1
        else:
            tipos["Web"] += 1
            if "." in d and " " not in d:
                dominios[d] += 1
    return {"con_dato": con_dato,
            "tipos": [{"nombre": k, "pct": _pct(v, con_dato)} for k, v in tipos.most_common()],
            "dominios": [{"nombre": k, "anuncios": v} for k, v in dominios.most_common(3)]}


def lugares(ads: list[dict], maximo: int = 10) -> dict:
    """Dónde apuntan: % de anuncios que incluyen toda España y las zonas concretas más repetidas."""
    cuenta, con_dato, todo_el_pais = Counter(), 0, 0
    for ad in ads:
        zonas = [z for z in ad.get("target_locations") or [] if isinstance(z, dict) and not z.get("excluded")]
        if not zonas:
            continue
        con_dato += 1
        nombres = {str(z.get("name", "")).split(",")[0].strip() for z in zonas}
        nombres = {_ZONAS.get(normalizar(n), n) for n in nombres}
        if any(normalizar(n) in {normalizar(p) for p in _PAIS} for n in nombres):
            todo_el_pais += 1
            nombres = {n for n in nombres if normalizar(n) not in {normalizar(p) for p in _PAIS}}
        cuenta.update(n for n in nombres if n)
    return {"con_dato": con_dato, "todo_el_pais": _pct(todo_el_pais, con_dato),
            "zonas": [{"nombre": n, "anuncios": c} for n, c in cuenta.most_common(maximo)]}


def idiomas(ads: list[dict]) -> list[dict]:
    cuenta = Counter(str(i).lower() for ad in ads for i in dict.fromkeys(ad.get("languages") or []))
    return [{"nombre": IDIOMAS.get(k, k.upper()), "pct": _pct(v, len(ads))} for k, v in cuenta.most_common(4)]


def ritmo(ads: list[dict], fecha_ref: date) -> dict:
    semana, anterior, por_dia = 0, 0, [0] * 7
    for ad in ads:
        try:
            inicio = date.fromisoformat(str(ad.get("ad_delivery_start_time"))[:10])
        except ValueError:
            continue
        d = max((fecha_ref - inicio).days, 0)
        semana += d < 7
        anterior += 7 <= d < 14
        por_dia[inicio.weekday()] += 1
    return {"semana": semana, "anterior": anterior, "dias_semana": por_dia}


def redaccion(mensajes: list[dict]) -> dict:
    """Cómo escribe la marca, sobre sus mensajes con texto."""
    textos = [(g["texto"], f"{g['titulo']}\n{g['texto']}") for g in mensajes if g["texto"]]
    n = len(textos)
    llamadas = Counter()
    for _, completo in textos:
        llamadas.update({v for p in re.findall(r"[a-z]+", normalizar(completo)) if (v := LLAMADAS.get(p))})
    return {
        "con_texto": n,
        "largo": round(median(len(t) for t, _ in textos)) if textos else None,
        "emoji": _pct(sum(bool(_EMOJI.search(c)) for _, c in textos), n),
        "pregunta": _pct(sum("?" in c for _, c in textos), n),
        "cifra": _pct(sum(bool(re.search(r"\d", c)) for _, c in textos), n),
        "llamadas": [{"verbo": v, "mensajes": c} for v, c in llamadas.most_common(5)],
    }


def palabras(mensajes: list[dict], nombre_marca: str, maximo: int = 40) -> list[dict]:
    """Las palabras con contenido que más mensajes usan (cada mensaje cuenta una vez)."""
    propias = set(_PALABRA.findall(normalizar(nombre_marca)))
    cuenta: Counter = Counter()
    escrita: dict[str, Counter] = {}
    for g in mensajes:
        vistas = {}
        texto = f"{g['titulo']} {g['texto']}".lower()
        for expresion, escrito in _COMPUESTAS.items():
            texto, veces = re.subn(r"\b" + expresion.replace(" ", r"[ _-]*") + r"\b", " ", texto)
            if veces:
                vistas[expresion] = escrito
        for p in re.findall(r"[^\W\d_]{4,}", texto):
            clave = normalizar(p)
            # las llamadas a la acción tienen su propio apartado
            if clave not in _VACIAS and clave not in propias and clave not in LLAMADAS and _PALABRA.fullmatch(clave):
                vistas[clave] = p
        cuenta.update(vistas.keys())
        for clave, p in vistas.items():
            escrita.setdefault(clave, Counter())[p] += 1
    return [{"palabra": escrita[k].most_common(1)[0][0], "mensajes": n} for k, n in cuenta.most_common(maximo)]
