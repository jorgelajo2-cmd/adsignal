"""
Lo que se puede leer en el texto de un anuncio, con reglas que cualquiera puede comprobar:
qué argumentos usa, qué ofrece y si en realidad es una oferta de empleo.

Las etiquetas salen siempre escritas igual («Matrícula gratis», «Desde 19,90 €/mes»): así se
pueden contar y comparar entre marcas, y nunca se enseña un trozo de frase cortado.
"""
from __future__ import annotations

import re
import unicodedata


def normalizar(texto: str) -> str:
    """Minúsculas y sin acentos, conservando la longitud de las palabras."""
    sin = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return sin.lower()


# argumento → (qué significa, expresión sobre el texto sin acentos)
ARGUMENTOS: dict[str, tuple[str, str]] = {
    "Precio": ("Habla de precio, descuento o ahorro",
               r"\b(precios?|descuentos?|rebajas?|barat[oa]s?|ahorr[a-z]*|ofertas?|promocion(es)?|2x1|3x2|sin permanencia)\b"),
    "Urgencia": ("Mete prisa: plazo o plazas limitadas",
                 r"\b(ultim[oa]s? (dias?|horas?|plazas?|unidades)|solo (hoy|esta semana|este mes|por tiempo)|hasta el \d|"
                 r"antes de que|plazas limitadas|tiempo limitado|aprovecha ya|no te lo pierdas|se acaba)\b"),
    "Novedad": ("Presenta algo nuevo: lanzamiento o apertura",
                r"\b(nuev[oa]s?|estren[a-z]*|lanzamiento|apertura|abrimos|ya disponible|recien llegad[oa]s?)\b"),
    "Comunidad": ("Invita a formar parte o cita a otros clientes",
                  r"\b(comunidad|unete|miles de|socios|ya confian|personas ya|como tu)\b"),
    "Resultados": ("Promete un logro o una mejora",
                   r"\b(resultados?|consigue|transforma[a-z]*|tus objetivos|tu objetivo|mejora tu|se notan?)\b"),
    "Calidad": ("Destaca el producto o su calidad",
                r"\b(calidad|premium|disenad[oa]s?|artesan[a-z]*|los mejores|el mejor|la mejor|ultima generacion)\b"),
    "Comodidad": ("Fácil, rápido, cerca o desde el móvil",
                  r"\b(app|facil[a-z]*|en minutos|cuando quieras|donde quieras|online|a domicilio|cerca de ti|24 horas|24h|sin colas)\b"),
    "Confianza": ("Garantías, opiniones o experiencia",
                  r"\b(garantia[a-z]*|devolvemos|opiniones|valorad[oa]s?|anos de experiencia|expertos?|desde (18|19)\d\d)\b"),
}
_ARGUMENTOS = {nombre: re.compile(patron) for nombre, (_, patron) in ARGUMENTOS.items()}
_PRECIO = re.compile(r"\d(?:[.,]\d+)?\s?(?:€|eur\b|euros?\b)|\d\s?%\s?(?:de )?(?:descuento|dto)|[-−]\s?\d{1,2}\s?%", re.I)

_EMPLEO = re.compile(
    r"\b(estamos (contratando|buscando (personal|profesionales|candidat))|ofertas? de (empleo|trabajo)|"
    r"unete a (nuestro|un gran) equipo|trabaja con nosotros|buscamos [^.!?\n]{0,40}(para (nuestro|el) equipo|incorporar)|"
    r"vacantes?|(envia|mandanos|manda) tu (cv|curriculum)|como personal trainer en|eres personal trainer\?|"
    r"incorporate a nuestro equipo)"
)


def es_oferta_de_empleo(texto: str) -> bool:
    return bool(_EMPLEO.search(normalizar(texto)))


def argumentos(texto: str) -> list[str]:
    n = normalizar(texto)
    hallados = [a for a, r in _ARGUMENTOS.items() if r.search(n)]
    # «€» se pierde en algunos textos normalizados: el precio se comprueba sobre el original
    if "Precio" not in hallados and _PRECIO.search(texto):
        hallados.insert(0, "Precio")
    return hallados


# ----------------------------------------------------------------------------- ofertas
TIPOS_OFERTA = ("Gratis o regalo", "Descuento", "Precio", "Condiciones", "Campaña")

_COSAS_GRATIS = {
    "matricula": "Matrícula", "inscripcion": "Inscripción", "cuota de alta": "Alta", "alta": "Alta",
    "envio": "Envío", "envios": "Envío", "devolucion": "Devolución", "devoluciones": "Devolución",
    "instalacion": "Instalación", "primer mes": "Primer mes", "primera cuota": "Primera cuota",
    "primera clase": "Primera clase", "primera consulta": "Primera consulta", "primera sesion": "Primera sesión",
    "primera semana": "Primera semana", "clase de prueba": "Clase de prueba", "dia de prueba": "Día de prueba",
    "prueba": "Prueba", "diagnostico": "Diagnóstico", "estudio": "Estudio", "consulta": "Consulta",
    "presupuesto": "Presupuesto", "valoracion": "Valoración", "revision": "Revisión", "parking": "Parking",
    "montaje": "Montaje",
}
_ALT = "|".join(sorted((re.escape(k) for k in _COSAS_GRATIS), key=len, reverse=True))
_ENTRE = r"(?:\s+(?:y|de|totalmente|completamente|es|sale|te sale|incluid[oa]|100\s?%)){0,3}\s+"
_GRATIS = r"(?:gratis|gratuit[oa]s?)"
_COSA_GRATIS = re.compile(rf"\b({_ALT})\b{_ENTRE}{_GRATIS}|\b{_GRATIS}\s+(?:la |el |tu |de )?({_ALT})\b")
_PLAZO_GRATIS = re.compile(rf"\b(\d{{1,2}})\s+(semanas?|mes(?:es)?|dias?|clases?|sesiones?){_ENTRE}{_GRATIS}")
_REGALO = re.compile(r"\b(?:llevate|consigue|te regalamos)\s+(?:una?|tu)\s+(mochila|toalla|botella|camiseta|bolsa|neceser|regalo|auriculares|reloj)\b")
_PLAZOS = {"semana": ("semana", "semanas"), "mes": ("mes", "meses"), "dia": ("día", "días"), "clase": ("clase", "clases"),
           "sesion": ("sesión", "sesiones")}
_DESCUENTO = re.compile(
    r"(hasta\s+(?:un\s+)?)?(?:[-−]\s?(\d{1,2})\s?%|(\d{1,2})\s?%\s?(?:de\s+)?(?:descuento|dto|off|rebaja|menos))|"
    r"(?:descuento|rebajas?|ahorra)\s+(?:de\s+|del\s+)?(hasta\s+(?:un\s+|el\s+)?)?(\d{1,2})\s?%")
_CIFRA = r"(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d{1,6}(?:[.,]\d{1,2})?)"
_IMPORTE = re.compile(rf"{_CIFRA}\s?(?:€|eur\b|euros?\b)(\s?(?:/|al |por )\s?(mes|semana|ano|dia)\b)?")
_CON_EUR_DELANTE = re.compile(rf"(?<!\d)(?<!\d\s)€\s?{_CIFRA}")  # «10 € 50 plazas» no son 50 €
_PERIODOS = {"mes": "mes", "semana": "semana", "ano": "año", "dia": "día"}


def _importe(cifra: str) -> str:
    """«15.2» y «15,20» son lo mismo: siempre con coma y dos decimales, salvo que sean cero."""
    if m := re.fullmatch(r"(\d+)[.,](\d{1,2})", cifra):
        return m.group(1) if int(m.group(2)) == 0 else f"{m.group(1)},{m.group(2):0<2}"
    return cifra


_DESDE = re.compile(r"\bdesde\s+(solo\s+)?$")


def precio_suelto(tipo: str, etiqueta: str) -> bool:
    """Un importe sin más: ni «desde» ni cuota por periodo. Puede ser una mención de pasada."""
    return tipo == "Precio" and not etiqueta.startswith("Desde") and "/" not in etiqueta


def _solo_el_desde_menor(halladas: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Un anuncio con varios destinos o productos dice «desde» muchas veces: vale el menor."""
    menores: dict[str, tuple[float, str]] = {}
    for _, etiqueta in halladas:
        if etiqueta.startswith("Desde "):
            cifra, _, periodo = etiqueta.removeprefix("Desde ").partition(" €")
            valor = float(cifra.replace(".", "").replace(",", "."))
            if periodo not in menores or valor < menores[periodo][0]:
                menores[periodo] = (valor, etiqueta)
    elegidas = {e for _, e in menores.values()}
    return [(t, e) for t, e in halladas if not e.startswith("Desde ") or e in elegidas]


def ofertas(texto: str) -> list[tuple[str, str]]:
    """[(tipo, etiqueta)] sin repetidos, en el orden de TIPOS_OFERTA."""
    n = normalizar(texto)
    halladas: list[tuple[str, str]] = []

    for m in _PLAZO_GRATIS.finditer(n):
        cantidad, unidad = int(m.group(1)), m.group(2)
        base = next(k for k in _PLAZOS if unidad.startswith(k))
        halladas.append(("Gratis o regalo", f"{cantidad} {_PLAZOS[base][cantidad != 1]} gratis"))
    for m in _COSA_GRATIS.finditer(n):
        cosa = _COSAS_GRATIS[m.group(1) or m.group(2)]
        halladas.append(("Gratis o regalo", f"{cosa} gratis"))
    for m in _REGALO.finditer(n):
        halladas.append(("Gratis o regalo", f"{m.group(1).capitalize()} de regalo"))

    for m in re.finditer(r"\b([23]x[12])\b", n):
        halladas.append(("Descuento", m.group(1)))
    for m in _DESCUENTO.finditer(n):
        pct = int(m.group(2) or m.group(3) or m.group(5))
        if 5 <= pct <= 90:
            hasta = "Hasta " if (m.group(1) or m.group(4)) else ""
            halladas.append(("Descuento", f"{hasta}−{pct} %"))

    for m in _IMPORTE.finditer(n):
        antes = n[max(0, m.start() - 28):m.start()]
        importe = f"{_importe(m.group(1))} €" + (f"/{_PERIODOS[m.group(3)]}" if m.group(3) else "")
        despues = n[m.end():m.end() + 18]
        if (re.search(r"(ahorr\w*|descuento de|regalo de|cheque de|bono de)\s*(de\s+)?(hasta\s+)?$", antes)
                or re.match(r"\s*(de\s+)?(regalo|descuento|ahorro|dto)\b", despues)):
            halladas.append(("Descuento", f"{importe} de ahorro o regalo"))
        else:
            desde = "Desde " if _DESDE.search(antes) else ""
            halladas.append(("Precio", desde + importe))
    for m in _CON_EUR_DELANTE.finditer(n):
        desde = "Desde " if _DESDE.search(n[max(0, m.start() - 28):m.start()]) else ""
        halladas.append(("Precio", f"{desde}{_importe(m.group(1))} €"))

    for patron, etiqueta in ((r"\bsin permanencia\b", "Sin permanencia"), (r"\bsin matricula\b", "Sin matrícula"),
                             (r"\bsin comisiones\b", "Sin comisiones"), (r"\bsin intereses\b", "Sin intereses")):
        if re.search(patron, n):
            halladas.append(("Condiciones", etiqueta))
    for patron, etiqueta in ((r"\bblack\s?friday\b", "Black Friday"), (r"\bcyber\s?monday\b", "Cyber Monday"),
                             (r"\brebajas de (enero|verano|invierno)\b", "Rebajas")):
        if re.search(patron, n):
            halladas.append(("Campaña", etiqueta))

    unicas = _solo_el_desde_menor(list(dict.fromkeys(halladas)))
    return sorted(unicas, key=lambda o: TIPOS_OFERTA.index(o[0]))
