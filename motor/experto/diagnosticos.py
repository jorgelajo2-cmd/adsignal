"""
El razonamiento de un analista de paid media, escrito como reglas comprobables.

Cada diagnóstico mira los datos y, si encuentra algo que merece la pena contar, devuelve un
Hallazgo con:
  - importancia (cuánto pesa: tamaño del efecto × relevancia del tema para este tipo de negocio)
  - confianza (cuánto lo sostienen los datos: tamaño de muestra, intervalos)
  - los títulos posibles, construidos con los datos (así dos informes no se parecen)
  - el texto con las cifras, por qué pasa, qué implica, y qué haría alguien que compite aquí
Si los datos no llegan al umbral, el diagnóstico calla. Ninguna cifra sale de otro sitio que no
sean los datos del informe.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from ..lectura import normalizar
from ..perfil import TRAMOS_EDAD
from . import estadistica as est
from .inversion import horquilla
from .modelos import Modelo, modelo_de

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]

# Cuánto pesa cada tema según el tipo de negocio (1 = normal)
RELEVANCIA: dict[str, dict[str, float]] = {
    "suscripcion_local": {"geografia": 1.4, "oferta": 1.2, "estacionalidad": 1.3},
    "ecommerce_moda": {"creatividad": 1.4, "oferta": 1.2, "estacionalidad": 1.3, "testing": 1.3},
    "retail_consumo": {"oferta": 1.3, "estacionalidad": 1.3},
    "banca_finanzas": {"inversion": 1.3, "regulacion": 1.4, "embudo": 1.2, "mensaje": 1.2},
    "seguros": {"oferta": 1.2, "embudo": 1.2, "inversion": 1.2},
    "viajes_ocio": {"estacionalidad": 1.5, "oferta": 1.2, "creatividad": 1.2},
    "salud_privada": {"geografia": 1.4, "regulacion": 1.5, "embudo": 1.2},
    "formacion": {"estacionalidad": 1.4, "mensaje": 1.2, "embudo": 1.2},
    "automocion": {"oferta": 1.2, "inversion": 1.2},
    "hogar": {"oferta": 1.2, "estacionalidad": 1.2, "geografia": 1.1},
    "digital": {"testing": 1.3, "oferta": 1.2, "creatividad": 1.2},
    "servicios_b2b": {"mensaje": 1.3, "geografia": 1.2},
}


@dataclass
class Hallazgo:
    clave: str
    tema: str
    importancia: float
    confianza: float
    titulos: list[str]            # para portada y capítulo: frases cortas con datos
    corto: str                    # título en conclusiones
    texto: str                    # una o dos frases con las cifras
    porque: str = ""              # por qué pasa (lectura de experto)
    implica: str = ""             # qué significa para quien compite
    reco: tuple[str, str] | None = None   # (título, texto) de la recomendación
    hueco: dict | None = None     # {"cifra", "prueba"} si es una oportunidad libre
    capitulo: str = ""            # capítulo del informe al que da título
    marca: str = ""               # page_id si habla de una marca concreta
    cifras: list = field(default_factory=list)

    @property
    def peso(self) -> float:
        return self.importancia * (0.5 + 0.5 * self.confianza)


@dataclass
class Contexto:
    sol: object
    met: dict
    modelo: Modelo
    inversion: dict | None
    fecha: date

    @property
    def marcas(self) -> list[dict]:
        return self.met["marcas"]

    @property
    def con_alcance(self) -> bool:
        return self.met.get("alcance_total", 0) > 0

    @property
    def sector(self) -> str:
        return self.sol.industria.lower()

    def mensajes(self) -> list[dict]:
        return [g for m in self.marcas for g in m["mensajes"] if not g["sin_texto"]]


def _p(v) -> str:
    return f"{v} %"


def _dec(v: float) -> str:
    """3.0 → «3»; 2.5 → «2,5»."""
    return f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _num(n: float) -> str:
    return f"{round(n):,}".replace(",", ".")


def _personas(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".replace(".0", "").replace(".", ",") + " millones de personas"
    if n >= 10_000:
        return _num(round(n, -3)) + " personas"
    return _num(n) + " personas"


def _frase(texto: str, maximo: int = 90) -> str:
    t = re.sub(r"\s+", " ", texto or "").strip()
    corte = re.search(r"(?<=[.!?¡])\s", t[20:])
    if corte:
        t = t[:20 + corte.start()]
    t = t if len(t) <= maximo else t[:maximo - 1].rsplit(" ", 1)[0] + "…"
    return t.rstrip(".")


def _cita(g: dict) -> str:
    return _frase(g["texto"] or g.get("titulo") or "")


def _fraccion(pct: float) -> str:
    for desde, hasta, texto in ((70, 101, "más de dos tercios"), (60, 70, "casi dos tercios"), (52, 60, "más de la mitad"),
                                (46, 52, "la mitad"), (40, 46, "casi la mitad"), (34, 40, "más de un tercio"),
                                (30, 34, "un tercio"), (26, 30, "más de una cuarta parte"), (22, 26, "una cuarta parte")):
        if desde <= pct < hasta:
            return texto
    return f"el {_p(pct)}"


def _conf(n: int, minimo: int, bueno: int) -> float:
    if n < minimo:
        return 0.0
    return min(1.0, 0.4 + 0.6 * (n - minimo) / max(bueno - minimo, 1))


# =============================================================================== estructura
def estructura(c: Contexto) -> list[Hallazgo]:
    ms = c.marcas
    if len(ms) < 2:
        return []
    clave = "cuota_alcance" if c.con_alcance else "cuota"
    orden = sorted(ms, key=lambda m: -m[clave])
    top, seg = orden[0], orden[1]
    a, b = top[clave], seg[clave]
    medida = "del alcance" if c.con_alcance else "de los anuncios activos"
    indice = est.hhi([m[clave] for m in ms])
    n = len(ms)
    salida = []
    if a >= 40 and a >= 1.8 * max(b, 1):
        salida.append(Hallazgo(
            "dominio", "estructura", 0.75 + a / 250, _conf(c.met["total_anuncios"], 15, 120),
            [f"{top['nombre']} se lleva {_fraccion(a)} de la atención", f"{top['nombre']} juega en otra liga",
             f"El {_p(a)} de la atención es de {top['nombre']}", f"{top['nombre']} dobla a todo el sector"],
            f"{top['nombre']} domina el mercado",
            f"{top['nombre']} reúne el {_p(a)} {medida} de las {n} marcas; la segunda, {seg['nombre']}, se queda en el {_p(b)}.",
            porque="Una cuota así en Meta solo se sostiene con presupuesto continuo: es quien marca la conversación del sector.",
            implica=f"Competir de frente con {top['nombre']} por la misma audiencia es caro: la puja la fija ella.",
            reco=("No pelees donde ella manda", f"Busca el público, el producto o el mensaje que {top['nombre']} no cubre: "
                  "competir por la misma audiencia con menos presupuesto sale caro."),
            capitulo="atencion", marca=top["page_id"], cifras=[a, b]))
    elif a + b >= 55 and a - b <= 10:
        salida.append(Hallazgo(
            "duopolio", "estructura", 0.7, _conf(c.met["total_anuncios"], 15, 120),
            [f"{top['nombre']} y {seg['nombre']}, codo con codo", f"Duelo por la atención: {top['nombre']} contra {seg['nombre']}",
             f"Dos marcas suman {_fraccion(a + b)} de la atención", f"{top['nombre']} y {seg['nombre']} se reparten el sector"],
            f"Duelo entre {top['nombre']} y {seg['nombre']}",
            f"{top['nombre']} tiene el {_p(a)} {medida} y {seg['nombre']}, el {_p(b)}: entre las dos suman el {_p(a + b)}.",
            porque="Cuando dos marcas se reparten la atención, cada movimiento de una suele responderse con otro de la otra.",
            implica="El resto compite por las migajas, pero también puede colarse en lo que ninguna de las dos cuida.",
            reco=("Vigila el duelo", f"Lo que lancen {top['nombre']} y {seg['nombre']} marcará el precio de la atención: "
                  "sigue sus estrenos cada semana y evita coincidir con sus picos."),
            capitulo="atencion", cifras=[a, b, a + b]))
    elif indice < 1500 and n >= 5:
        salida.append(Hallazgo(
            "fragmentado", "estructura", 0.65, _conf(c.met["total_anuncios"], 20, 150),
            ["Nadie domina: la atención está muy repartida", "Un mercado sin dueño", f"El líder no pasa del {_p(a)}",
             f"{n} marcas y ninguna manda"],
            "Mercado sin dueño",
            f"La marca con más peso, {top['nombre']}, tiene el {_p(a)} {medida}. Ninguna de las {n} marcas controla la conversación.",
            porque="En un mercado repartido, nadie ha conseguido aún una ventaja de presupuesto o de mensaje que le despegue.",
            implica="Hay espacio para que una marca con un mensaje claro y constancia se convierta en la referencia.",
            reco=("Aprovecha que nadie manda", "Con constancia y un mensaje propio se puede ganar cuota rápido: "
                  "nadie tiene todavía la voz dominante."),
            capitulo="atencion", cifras=[a]))
    else:
        salida.append(Hallazgo(
            "lider", "estructura", 0.55, _conf(c.met["total_anuncios"], 15, 120),
            [f"{top['nombre']} marca el paso; {seg['nombre']} le sigue", f"{top['nombre']} lidera, pero no está sola",
             f"Una líder, {top['nombre']}, y una aspirante, {seg['nombre']}", f"{top['nombre']} va delante con el {_p(a)}"],
            f"{top['nombre']} lidera, sin dominar",
            f"{top['nombre']} tiene el {_p(a)} {medida}, por delante de {seg['nombre']} ({_p(b)}).",
            capitulo="atencion", cifras=[a, b]))
    return salida


# =============================================================================== inversión
def inversion(c: Contexto) -> list[Hallazgo]:
    inv = c.inversion
    if not inv or len(c.marcas) < 2:
        return []
    orden = sorted(c.marcas, key=lambda m: -m["inversion"]["medio"])
    top = orden[0]
    i = top["inversion"]
    salida = [Hallazgo(
        "inversion", "inversion", 0.72, 0.55,
        [f"{top['nombre']} invierte más que nadie", f"El sector mueve {inv['texto']} al mes en Meta",
         f"{top['nombre']}: {horquilla(i['lo'], i['hi'])} al mes, estimado"],
        "Quién pone el dinero",
        f"Estimamos que las {len(c.marcas)} marcas invierten {inv['texto']} al mes en Meta. "
        f"{top['nombre']} pone {horquilla(i['lo'], i['hi'])}, el {_p(i['cuota'])} del total estimado.",
        porque="La estimación parte del alcance de cada anuncio en el último mes y de los costes habituales del sector; "
               "la proporción entre marcas es más fiable que la cifra exacta.",
        implica="Es el orden de magnitud del presupuesto necesario para hacerse oír en este mercado.",
        reco=("Dimensiona tu presupuesto", f"Para tener voz propia aquí hay que pensar en {horquilla(orden[len(orden) // 2]['inversion']['lo'], orden[len(orden) // 2]['inversion']['hi'])} "
              "al mes, lo que estimamos que invierte una marca media del sector. Por debajo, mejor concentrar en un solo mensaje y un solo público."),
        capitulo="inversion", marca=top["page_id"])]
    # eficiencia: quien saca más alcance por euro no se puede medir (mismo CPM), pero sí quien invierte sin renovar
    return salida


# =============================================================================== momentum
def momentum(c: Contexto) -> list[Hallazgo]:
    ms, met = c.marcas, c.met
    salida = []
    if c.con_alcance and met.get("alcance_30d") and len(ms) >= 2:
        lider = ms[0]
        empuja = max(ms, key=lambda m: m["cuota_alcance_30d"] - m["cuota_alcance"])
        dif = empuja["cuota_alcance_30d"] - empuja["cuota_alcance"]
        if dif >= 8 and empuja is not lider:
            salida.append(Hallazgo(
                "gana_terreno", "momentum", 0.62 + dif / 200, _conf(empuja["activos"], 4, 30),
                [f"{empuja['nombre']} gana terreno", f"{empuja['nombre']} acelera mientras el resto mantiene",
                 f"Lo nuevo es de {empuja['nombre']}", f"{empuja['nombre']} pisa el acelerador"],
                f"{empuja['nombre']} gana terreno",
                f"De lo lanzado en el último mes, el {_p(empuja['cuota_alcance_30d'])} del alcance es de {empuja['nombre']}, "
                f"frente al {_p(empuja['cuota_alcance'])} de su acumulado.",
                porque="Cuando la cuota de lo reciente supera a la cuota de lo acumulado, la marca está subiendo su inversión ahora.",
                implica=f"Si mantiene el ritmo, en pocas semanas {empuja['nombre']} pesará más que hoy en la conversación.",
                reco=(f"Mira qué ha lanzado {empuja['nombre']}", "Sus anuncios del último mes son la mejor pista de hacia dónde va el mercado: "
                      "revisa qué promete y a quién se dirige antes de tu próxima campaña."),
                capitulo="ritmo", marca=empuja["page_id"], cifras=[empuja["cuota_alcance_30d"], empuja["cuota_alcance"]]))
        frena = lider["cuota_alcance"] - lider["cuota_alcance_30d"]
        if frena >= 12 and lider["cuota_alcance_30d"] > 0:
            salida.append(Hallazgo(
                "lider_frena", "momentum", 0.68, _conf(lider["activos"], 4, 30),
                [f"{lider['nombre']} vive de lo que ya tenía", f"El líder levanta el pie", f"{lider['nombre']} frena"],
                f"{lider['nombre']} levanta el pie",
                f"{lider['nombre']} tiene el {_p(lider['cuota_alcance'])} del alcance acumulado, pero solo el "
                f"{_p(lider['cuota_alcance_30d'])} del de lo lanzado en el último mes.",
                porque="Lidera por campañas antiguas que siguen activas; su inversión reciente es menor que su peso.",
                implica="Es una ventana: si el líder se relaja, la atención reciente está más disputada de lo que parece.",
                capitulo="ritmo", marca=lider["page_id"], cifras=[lider["cuota_alcance"], lider["cuota_alcance_30d"]]))
    nuevos, antes = met["nuevos"], met["nuevos_anterior"]
    if nuevos + antes >= 12 and antes:
        cambio = (nuevos - antes) / antes
        if abs(cambio) >= .3:
            sube = cambio > 0
            salida.append(Hallazgo(
                "ritmo_sector", "momentum", 0.5 + min(abs(cambio), 1) / 4, _conf(nuevos + antes, 12, 80),
                ([f"De {antes} a {nuevos} anuncios nuevos en una semana", "El sector pisa el acelerador", f"{nuevos} estrenos en 7 días"]
                 if sube else [f"De {antes} a {nuevos}: el sector levanta el pie", f"Solo {nuevos} anuncios nuevos esta semana",
                               "Semana más tranquila que la anterior"]),
                "El sector acelera" if sube else "El sector frena",
                f"{nuevos} anuncios nuevos en los últimos 7 días, frente a {antes} la semana anterior.",
                porque=("Un salto de estrenos suele anunciar una campaña nueva o una temporada que empieza."
                        if sube else "Menos estrenos suele significar que las marcas explotan lo que ya les funciona."),
                capitulo="ritmo", cifras=[nuevos, antes]))
    # ritmo frente a lo normal en este tipo de negocio
    if ms:
        por_marca = nuevos / len(ms)
        ref = c.modelo.lanza_ref
        if por_marca <= ref * .4 and met["total_anuncios"] >= 20:
            salida.append(Hallazgo(
                "renovacion_lenta", "creatividad", 0.6, _conf(met["total_anuncios"], 20, 150),
                ["El sector apenas renueva sus anuncios", "Mucha campaña de fondo, poca novedad", "Anuncios que no se cambian"],
                "Se renueva poco",
                f"Cada marca ha lanzado de media {_dec(por_marca)} anuncios esta semana, "
                f"cuando en un negocio de tipo «{c.modelo.nombre.lower()}» lo habitual ronda los {_dec(ref)}.",
                porque="Con poca renovación, el público ve los mismos anuncios una y otra vez: sube el coste y baja la respuesta (fatiga creativa).",
                implica="Quien llegue con piezas nuevas encontrará un público cansado de lo de siempre.",
                reco=("Renueva más que ellos", "Prepara varias versiones de tu anuncio principal y cámbialas cada pocas semanas: "
                      "en un mercado que renueva poco, lo nuevo destaca."),
                hueco={"cifra": _dec(por_marca),
                       "titulo": "Nadie renueva", "detalle": "Anuncios nuevos por marca esta semana, muy por debajo de lo normal en este tipo de negocio.",
                       "prueba": "Lanzar dos o tres versiones nuevas cada semana y quedarte con la que más alcance."},
                capitulo="ritmo", cifras=[round(por_marca, 1), ref]))
        elif por_marca >= ref * 2 and nuevos >= 15:
            salida.append(Hallazgo(
                "iteracion_alta", "testing", 0.55, _conf(nuevos, 15, 80),
                ["Un sector que no para de probar", f"{nuevos} anuncios nuevos en una semana", "Ritmo de laboratorio"],
                "Se prueba mucho",
                f"Cada marca lanza de media {_dec(por_marca)} anuncios a la semana, el doble o más de lo habitual "
                f"en un negocio de tipo «{c.modelo.nombre.lower()}».",
                porque="Tanto volumen suele indicar que las marcas prueban versiones y dejan que Meta elija las que funcionan.",
                implica="Para no quedarse atrás hace falta un sistema de producción de anuncios, no una pieza bonita al trimestre.",
                capitulo="ritmo", cifras=[round(por_marca, 1)]))
    return salida


# =============================================================================== creatividad y testing
def creatividad(c: Contexto) -> list[Hallazgo]:
    salida = []
    ref = c.modelo.vida_ref
    cansadas = [m for m in c.marcas if (m["mediana_dias"] or 0) >= 1.6 * ref and m["nuevos"] <= 1 and m["activos"] >= 4]
    if cansadas:
        m = max(cansadas, key=lambda x: x["mediana_dias"])
        salida.append(Hallazgo(
            "fatiga", "creatividad", 0.62, _conf(m["activos"], 4, 25),
            [f"{m['nombre']} lleva meses con los mismos anuncios", f"Riesgo de fatiga en {m['nombre']}",
             f"{m['mediana_dias']} días sin cambiar de anuncio"],
            f"{m['nombre']} no renueva",
            f"La mitad de los anuncios de {m['nombre']} lleva {m['mediana_dias']} días o más en marcha y esta semana "
            + ("no ha estrenado ninguno." if not m['nuevos'] else f"solo ha estrenado {m['nuevos']}."),
            porque="Un anuncio que dura mucho puede ser un ganador, pero sin piezas nuevas el público se cansa y cada impresión cuesta más.",
            implica=f"Es un buen momento para disputarle su público a {m['nombre']} con mensajes frescos.",
            capitulo="ritmo", marca=m["page_id"], cifras=[m["mediana_dias"], m["nuevos"]]))
    conc = [m for m in c.marcas if m.get("concentracion") is not None and m["alcance"]]
    if conc:
        m = max(conc, key=lambda x: x["concentracion"])
        if m["concentracion"] >= 60:
            salida.append(Hallazgo(
                "escala_ganadores", "creatividad", 0.6, _conf(m["n_mensajes"], 6, 30),
                [f"{m['nombre']} se la juega a pocas piezas", f"Tres anuncios sostienen a {m['nombre']}",
                 f"{m['nombre']} escala lo que funciona"],
                f"{m['nombre']} escala sus ganadores",
                f"El {_p(m['concentracion'])} del alcance de {m['nombre']} sale de 3 de sus {m['n_mensajes']} mensajes.",
                porque="Es la táctica clásica de performance: probar muchas piezas y meter el presupuesto en las pocas que funcionan.",
                implica="Esas tres piezas son lo más valioso que se puede estudiar de esta marca.",
                capitulo="mensajes", marca=m["page_id"], cifras=[m["concentracion"], m["n_mensajes"]]))
    dinamicas = [m for m in c.marcas if m.get("senales", {}).get("dinamico", 0) >= 20]
    if dinamicas:
        nombres = [m["nombre"] for m in dinamicas]
        salida.append(Hallazgo(
            "catalogo_dinamico", "creatividad", 0.58, 0.8,
            [f"{nombres[0]} anuncia con su catálogo en automático", "Anuncios de catálogo dinámico", "El catálogo se anuncia solo"],
            "Catálogo dinámico",
            (f"{nombres[0]} usa anuncios de catálogo dinámico" if len(nombres) == 1 else
             f"{len(nombres)} marcas ({', '.join(nombres[:3])}) usan anuncios de catálogo dinámico") +
            ": Meta muestra a cada persona el producto que más le puede interesar.",
            porque="Es la herramienta de quien vende online con muchas referencias y quiere recuperar a quien ya visitó la web.",
            implica="Sus anuncios no se pueden copiar uno a uno: lo que compiten es su catálogo, su precio y su retargeting.",
            capitulo="sector", cifras=[]))
    vol = [m for m in c.marcas if c.con_alcance and m["activos"] >= 8 and m["cuota"] >= m["cuota_alcance"] + 12]
    if vol:
        m = max(vol, key=lambda x: x["cuota"] - x["cuota_alcance"])
        salida.append(Hallazgo(
            "volumen_sin_alcance", "creatividad", 0.55, _conf(m["activos"], 8, 40),
            [f"{m['nombre']}: muchos anuncios, poco recorrido", f"Volumen no es alcance: el caso de {m['nombre']}",
             f"El volumen engaña: {m['nombre']} no es quien más llega"],
            f"{m['nombre']} publica mucho y llega poco",
            f"Tiene el {_p(m['cuota'])} de los anuncios activos pero solo el {_p(m['cuota_alcance'])} del alcance.",
            porque="Muchas piezas con poco presupuesto cada una: o está probando, o reparte demasiado.",
            capitulo="atencion", marca=m["page_id"], cifras=[m["cuota"], m["cuota_alcance"]]))
    return salida


def testing(c: Contexto) -> list[Hallazgo]:
    salida = []
    prob = [m for m in c.marcas if (m.get("historial") or {}).get("apagados_rapido") is not None]
    if prob:
        m = max(prob, key=lambda x: x["historial"]["apagados_rapido"])
        if m["historial"]["apagados_rapido"] >= 40:
            salida.append(Hallazgo(
                "prueba_descarta", "testing", 0.62, _conf(m["historial"]["lanzados_12s"], 15, 80),
                [f"{m['nombre']}, un laboratorio de anuncios", f"{m['nombre']} prueba y descarta", "Probar rápido, quedarse con lo bueno"],
                f"{m['nombre']} prueba y descarta",
                f"{m['nombre']} apagó en menos de una semana el {_p(m['historial']['apagados_rapido'])} de los "
                f"{m['historial']['lanzados_12s']} anuncios que lanzó en 12 semanas.",
                porque="Es testing estructurado: muchas versiones, decisión rápida y presupuesto solo para lo que funciona.",
                implica="Lo que esta marca mantiene encendido ha sobrevivido a sus propias pruebas: es lo que mejor le funciona.",
                reco=("Copia el método, no el anuncio", f"Haz como {m['nombre']}: varias versiones por semana, una semana para decidir "
                      "y presupuesto solo para las que funcionan."),
                capitulo="ritmo", marca=m["page_id"], cifras=[m["historial"]["apagados_rapido"]]))
    ab = [m for m in c.marcas if m.get("senales", {}).get("ab_titulos", 0) >= 30 and m.get("senales", {}).get("n", 0) >= 5]
    if ab:
        m = max(ab, key=lambda x: x["senales"]["ab_titulos"])
        salida.append(Hallazgo(
            "ab_titulares", "testing", 0.5, _conf(m["senales"]["n"], 5, 30),
            [f"{m['nombre']} prueba titulares", "Mismo texto, varios titulares", f"{m['nombre']} hace tests A/B"],
            f"{m['nombre']} hace tests A/B",
            f"El {_p(m['senales']['ab_titulos'])} de los mensajes de {m['nombre']} lleva varios titulares distintos para el mismo texto.",
            porque="Es la forma más barata de testing: se fija el mensaje y se prueba qué titular atrae más.",
            capitulo="mensajes", marca=m["page_id"], cifras=[m["senales"]["ab_titulos"]]))
    return salida


# =============================================================================== embudo y destino
def embudo(c: Contexto) -> list[Hallazgo]:
    s = c.met.get("senales") or {}
    n = s.get("n", 0)
    if n < 12:
        return []
    et = s["etapas"]
    salida = []
    if et["Conversión"] >= 75:
        salida.append(Hallazgo(
            "todo_conversion", "embudo", 0.6, _conf(n, 12, 80),
            ["Todos quieren vender ya; nadie construye marca", f"El {_p(et['Conversión'])} de los anuncios pide la venta",
             "Un sector atascado en la parte baja del embudo"],
            "Todo es venta inmediata",
            f"El {_p(et['Conversión'])} de los mensajes empuja a comprar o contratar ya; solo el {_p(et['Descubrimiento'])} da a conocer la marca.",
            porque="Los anuncios de venta dan resultados medibles a corto plazo, así que el presupuesto acaba ahí.",
            implica="Cuando todos piden la venta a la misma gente, el coste de esa gente sube. Construir marca es terreno libre.",
            reco=("Siembra antes de cosechar", "Dedica una parte del presupuesto a anuncios que den a conocer tu marca a quien aún no te busca: "
                  "en este mercado casi nadie lo hace."),
            hueco={"titulo": "Nadie construye marca", "cifra": _p(et["Descubrimiento"]),
                   "detalle": "De los mensajes busca dar a conocer o inspirar; el resto pide la venta.",
                   "prueba": "Una campaña de vídeo corto que cuente quién eres, dirigida a quien no te conoce."},
            capitulo="sector", cifras=[et["Conversión"], et["Descubrimiento"]]))
    elif et["Descubrimiento"] >= 40:
        salida.append(Hallazgo(
            "mucha_marca", "embudo", 0.52, _conf(n, 12, 80),
            ["Se habla mucho de marca y poco de oferta", "Un sector que inspira más que vende",
             f"El {_p(et['Descubrimiento'])} de los anuncios busca imagen"],
            "Mucha imagen, poca venta",
            f"El {_p(et['Descubrimiento'])} de los mensajes busca dar a conocer o inspirar; solo el {_p(et['Conversión'])} empuja a la compra.",
            porque="Suele pasar en mercados de compra meditada o de marcas grandes que cuidan su imagen.",
            implica="Un mensaje directo, con una razón para actuar hoy, tiene menos competencia.",
            capitulo="sector", cifras=[et["Descubrimiento"], et["Conversión"]]))
    # destino: conversaciones o app
    conversacion = [m for m in c.marcas if any(t["nombre"] == "Mensajería" and t["pct"] >= 30 for t in (m.get("destinos") or {}).get("tipos", []))]
    if conversacion:
        nombres = [m["nombre"] for m in conversacion]
        salida.append(Hallazgo(
            "a_conversacion", "embudo", 0.5, 0.7,
            [f"{nombres[0]} lleva los clics a WhatsApp", "Del anuncio a la conversación", "Vender hablando"],
            "Del anuncio a una conversación",
            (f"{nombres[0]} lleva" if len(nombres) == 1 else f"{len(nombres)} marcas llevan") +
            " buena parte de sus anuncios directamente a WhatsApp o Messenger en lugar de a la web.",
            porque="La conversación convierte mejor cuando la venta necesita confianza o resolver dudas, a cambio de más trabajo comercial.",
            capitulo="sector"))
    return salida


# =============================================================================== oferta y precio
_DESDE = re.compile(r"^Desde (\d[\d.]*(?:,\d+)?) €(?:/(mes))?$")
_CUOTA = re.compile(r"^(\d[\d.]*(?:,\d+)?) €/mes$")


def _precio_entrada(m: dict) -> float | None:
    valores = []
    for o in m["ofertas"]:
        t = o["texto"]
        mm = _DESDE.match(t) or _CUOTA.match(t)
        if mm:
            valores.append(float(mm.group(1).replace(".", "").replace(",", ".")))
    return min(valores) if valores else None


def _euros_txt(v: float) -> str:
    return (f"{v:.2f}".replace(".", ",").replace(",00", "")) + " €"


def oferta(c: Contexto) -> list[Hallazgo]:
    met, salida = c.met, []
    co = met.get("con_oferta")
    n = len(c.mensajes())
    if co is not None and n >= 10:
        if co >= 60:
            salida.append(Hallazgo(
                "guerra_ofertas", "oferta", 0.66, _conf(n, 10, 80),
                ["Todos compiten con ofertas", f"El {_p(co)} de los anuncios lleva una oferta", "Guerra de promociones",
                 f"En {c.sector} se vende con descuento"],
                "Se compite a golpe de oferta",
                f"El {_p(co)} de los mensajes lleva una promesa concreta: precio, descuento, regalo o condición.",
                porque="Cuando todos ofertan, la oferta deja de ser una razón para elegir y se convierte en el mínimo para entrar.",
                implica="Otra promoción más se pierde entre las demás; lo que destaca es una razón distinta.",
                reco=("Diferénciate fuera del precio", f"El {_p(co)} del mercado compite con ofertas: prueba un mensaje centrado en "
                      "por qué elegirte a ti, sin descuento, frente a tu anuncio con oferta."),
                capitulo="sector", cifras=[co]))
        elif co <= 20:
            salida.append(Hallazgo(
                "sin_ofertas", "oferta", 0.6, _conf(n, 10, 80),
                ["Casi nadie da una razón para actuar hoy", "Un sector que vende sin ofertas", f"Solo el {_p(co)} lleva una oferta"],
                "Casi nadie oferta",
                f"Solo el {_p(co)} de los mensajes incluye un precio, un descuento, un regalo o una condición.",
                porque="Las marcas se apoyan en la imagen o el producto; la promesa concreta queda libre.",
                implica="Una oferta clara y medible destacaría en un mercado que habla sobre todo de marca.",
                reco=("Prueba una promesa concreta", "Un precio claro, una prueba gratis o una condición ventajosa destacarían en un mercado sin ofertas."),
                hueco={"titulo": "Casi nadie promete algo concreto", "cifra": _p(co),
                       "detalle": "De los mensajes incluye un precio, un descuento, un regalo o una condición.",
                       "prueba": "Un anuncio con una promesa concreta y medible frente a tu anuncio actual."},
                capitulo="sector", cifras=[co]))
    usan = Counter(o for m in c.marcas for o in {o["texto"] for o in m["ofertas"] if o["tipo"] not in ("Precio visible", "Precio desde", "Cuota mensual", "Precio")})
    if usan:
        o, k = usan.most_common(1)[0]
        if k >= 3 or (k >= 2 and 2 * k >= len(c.marcas) and len(c.marcas) >= 3):
            salida.append(Hallazgo(
                "oferta_comun", "oferta", 0.55, 0.8,
                [f"«{o}» ya no diferencia a nadie", f"{k} marcas, la misma oferta", f"Todos dicen «{o}»"],
                f"«{o}» ya no diferencia",
                (f"La usan {k} de las {len(c.marcas)} marcas: se ha convertido en el estándar del sector." if 2 * k >= len(c.marcas) else
                 f"La usan {k} de las {len(c.marcas)} marcas: cada vez más competidores repiten la misma promesa."),
                porque="Una oferta que todos copian deja de ser ventaja y pasa a ser lo mínimo que espera el cliente.",
                implica=f"Si la usas, no te diferencia; si no la usas, te penaliza. Hay que sumar algo más.",
                capitulo="mensajes", cifras=[k]))
    precios = [(m, p) for m in c.marcas if (p := _precio_entrada(m)) is not None]
    if len(precios) >= 3:
        precios.sort(key=lambda x: x[1])
        bajo, alto = precios[0], precios[-1]
        if alto[1] >= bajo[1] * 1.4:
            salida.append(Hallazgo(
                "precio_entrada", "oferta", 0.6, 0.75,
                [f"De {_euros_txt(bajo[1])} a {_euros_txt(alto[1])}: la batalla del precio de entrada",
                 f"{bajo[0]['nombre']} entra por el precio más bajo", "El precio «desde» de cada marca"],
                "La batalla del precio de entrada",
                f"El precio de entrada más bajo que se anuncia es el de {bajo[0]['nombre']} ({_euros_txt(bajo[1])}); "
                f"el más alto, el de {alto[0]['nombre']} ({_euros_txt(alto[1])}).",
                porque="El precio «desde» es el ancla: es lo primero que compara quien está decidiendo.",
                implica="Si tu precio de entrada está por encima, el anuncio tiene que explicar en una línea qué incluye de más.",
                capitulo="sector", cifras=[bajo[1], alto[1]]))
    return salida


# =============================================================================== estacionalidad
_TEMPORADA = re.compile(
    r"\b(black friday|cyber monday|navidad(es)?|reyes|rebajas|san valentin|vuelta al cole|verano|semana santa|puente|"
    r"ano nuevo|propositos|septiembre|enero|dia de la madre|dia del padre|halloween|vacaciones|temporada)\b")


def estacionalidad(c: Contexto) -> list[Hallazgo]:
    ms = c.mensajes()
    if len(ms) < 12:
        return []
    mes = c.fecha.month
    siguiente = mes % 12 + 1
    motivo = c.modelo.temporadas.get(mes) or c.modelo.temporadas.get(siguiente)
    con = [g for g in ms if _TEMPORADA.search(normalizar(f"{g['titulo']} {g['texto']}"))]
    pct_t = est.pct(len(con), len(ms))
    if motivo:
        cuando = MESES[mes - 1] if c.modelo.temporadas.get(mes) else MESES[siguiente - 1]
        if pct_t <= 10:
            return [Hallazgo(
                "temporada_ignorada", "estacionalidad", 0.7, _conf(len(ms), 12, 80),
                [f"Llega {motivo} y casi nadie lo menciona", f"{motivo.capitalize()}: una temporada sin dueño",
                 f"Nadie habla aún de {motivo}"],
                f"Nadie aprovecha {motivo}",
                f"En un negocio de tipo «{c.modelo.nombre.lower()}», {cuando} es temporada alta por {motivo}, "
                + (f"pero ningún mensaje hace referencia a la temporada." if not con else
                 f"pero solo el {_p(pct_t)} de los mensajes hace referencia a la temporada."),
                porque="Las marcas siguen con sus campañas de siempre; el calendario es una razón de compra que se está desaprovechando.",
                implica="Quien llegue primero con un mensaje de temporada tendrá la conversación para sí.",
                reco=(f"Adelántate a {motivo}", f"Prepara ya un anuncio pensado para {motivo}: casi nadie en el sector lo está haciendo."),
                hueco={"titulo": f"Nadie habla de {motivo}", "cifra": _p(pct_t),
                       "detalle": f"De los mensajes menciona la temporada, aunque {cuando} es temporada alta en este tipo de negocio.",
                       "prueba": f"Un anuncio con un motivo de {motivo} y una fecha límite clara."},
                capitulo="ritmo", cifras=[pct_t])]
        if pct_t >= 30:
            return [Hallazgo(
                "temporada_llena", "estacionalidad", 0.55, _conf(len(ms), 12, 80),
                [f"Todo el sector empuja {motivo}", f"{motivo.capitalize()} llena los anuncios", f"El {_p(pct_t)} de los anuncios habla de {motivo}"],
                f"Todos empujan {motivo}",
                f"El {_p(pct_t)} de los mensajes se apoya en la temporada: {motivo}.",
                porque="Es temporada alta y todas las marcas suben su presión a la vez; la atención se encarece.",
                implica="Para destacar en plena temporada hace falta algo más que mencionarla.",
                capitulo="ritmo", cifras=[pct_t])]
    return []


# =============================================================================== mensaje
def mensaje(c: Contexto) -> list[Hallazgo]:
    salida = []
    ms = [g for g in c.mensajes() if g["alcance"]]
    nombres = c.met["categorias"]["argumentos"]
    if len(ms) >= 15 and c.con_alcance:
        todos = [g["alcance_dia"] for g in ms]
        mejores = []
        for a in nombres:
            con = [g for g in ms if a in g["argumentos"]]
            marcas = {g.get("_marca") for g in con}
            if len(con) < 5:
                continue
            r, lo, hi = est.razon_bootstrap([g["alcance_dia"] for g in con], todos)
            n_marcas = sum(1 for m in c.marcas if any(a in g["argumentos"] for g in m["mensajes"]))
            if lo > 1.05 and r >= 1.25 and n_marcas >= 2:
                mejores.append((r, a, len(con), n_marcas))
        if mejores:
            r, a, k, nm = max(mejores)
            veces = f"{r:.1f}".replace(".", ",")
            salida.append(Hallazgo(
                "argumento_rinde", "mensaje", 0.68 + min(r - 1, 1) / 5, _conf(k, 5, 40),
                [f"Hablar de {a.lower()} multiplica el alcance", f"{a}: el mensaje que más lejos llega",
                 f"{a} llega {veces} veces más lejos", f"Cuando se habla de {a.lower()}, la gente mira"],
                f"{a} es lo que más rinde",
                f"Los {k} mensajes que hablan de {a.lower()} (de {nm} marcas) llegan a {veces} veces más personas al día que la media.",
                porque="La ventaja se mantiene al remuestrear los datos, así que no depende de un solo anuncio con mucho presupuesto. "
                       "Aun así es una correlación: influye la inversión de cada marca.",
                implica=f"Es el ángulo con más evidencia a favor en este mercado ahora mismo.",
                reco=(f"Prueba {a.lower()}", f"Los mensajes de {a.lower()} llegan {veces} veces más lejos: pruébalo frente a tu mensaje actual "
                      "con el mismo presupuesto y quédate con el que gane."),
                capitulo="mensajes", cifras=[r, k, nm]))
    s = c.met.get("senales") or {}
    if s.get("n", 0) >= 15:
        g = s["ganchos"]
        dominante = max(g, key=g.get)
        if g[dominante] >= 50:
            raro = min(("Pregunta", "Cifra o precio"), key=lambda k: g.get(k, 0))
            salida.append(Hallazgo(
                "gancho_monotono", "mensaje", 0.5, _conf(s["n"], 15, 80),
                [f"Todos los anuncios empiezan igual", f"El {_p(g[dominante])} abre con {dominante.lower()}",
                 "Aperturas calcadas"],
                "Todos abren igual",
                f"El {_p(g[dominante])} de los mensajes abre con {dominante.lower()}; solo el {_p(g.get(raro, 0))} empieza con "
                f"{'una pregunta' if raro == 'Pregunta' else raro.lower()}.",
                porque="La primera línea decide si alguien sigue leyendo; si todas suenan igual, ninguna destaca.",
                implica=f"Abrir de otra manera ({raro.lower()}) es una forma barata de diferenciarse.",
                hueco={"titulo": f"Nadie abre con {'una pregunta' if raro == 'Pregunta' else raro.lower()}", "cifra": _p(g.get(raro, 0)),
                       "detalle": f"De los mensajes empieza con {'una pregunta' if raro == 'Pregunta' else raro.lower()}.",
                       "prueba": f"La misma oferta con una primera línea distinta: {'una pregunta sobre el problema del cliente' if raro == 'Pregunta' else 'una cifra concreta' if raro == 'Cifra o precio' else 'cuántos clientes ya confían'}."},
                capitulo="mensajes", cifras=[g[dominante]]))
        if s["prueba_social"] <= 8:
            salida.append(Hallazgo(
                "sin_prueba_social", "mensaje", 0.5, _conf(s["n"], 15, 80),
                ["Nadie cita a sus clientes", "Falta prueba social", "Sin opiniones ni cifras de clientes"],
                "Falta prueba social",
                f"Solo el {_p(s['prueba_social'])} de los mensajes cita opiniones, valoraciones o cuántos clientes tiene la marca.",
                porque="La prueba social reduce la duda en la compra; en este sector casi nadie la usa.",
                hueco={"titulo": "Nadie cita a sus clientes", "cifra": _p(s["prueba_social"]),
                       "detalle": "De los mensajes usa opiniones, valoraciones o número de clientes.",
                       "prueba": "Un anuncio que abra con una opinión real o con cuántos clientes ya confían en ti."},
                capitulo="mensajes", cifras=[s["prueba_social"]]))
    return salida


# =============================================================================== público y geografía
def publico(c: Contexto) -> list[Hallazgo]:
    reales = [(m, m["publico"]["real"]) for m in c.marcas if (m.get("publico") or {}).get("real")]
    salida = []
    if len(reales) >= max(2, len(c.marcas) // 2):
        total = sum(r["alcance"] for _, r in reales) or 1
        edades = [round(sum(r["edades"][i] * r["alcance"] for _, r in reales) / total) for i in range(len(TRAMOS_EDAD))]
        mayores = edades[-1] + edades[-2] if len(edades) >= 2 else 0
        con_sexo = [r for _, r in reales if r.get("mujeres") is not None]
        if con_sexo:
            alc = sum(r["alcance"] for r in con_sexo) or 1
            mujeres = round(sum(r["mujeres"] * r["alcance"] for r in con_sexo) / alc)
            if mujeres >= 65 or mujeres <= 35:
                quien = "mujeres" if mujeres >= 65 else "hombres"
                v = mujeres if mujeres >= 65 else 100 - mujeres
                salida.append(Hallazgo(
                    "sesgo_sexo", "publico", 0.55, 0.8,
                    [f"Los anuncios llegan sobre todo a {quien}", f"El {_p(v)} del público son {quien}", f"Un sector que habla a {quien}"],
                    f"Se habla sobre todo a {quien}",
                    f"El {_p(v)} de las personas alcanzadas son {quien}.",
                    porque="Meta reparte los anuncios hacia quien más responde; con el tiempo el público se va sesgando.",
                    implica=f"El otro {_p(100 - v)} está mucho menos disputado.",
                    capitulo="publico", cifras=[v]))
        if mayores <= 12:
            salida.append(Hallazgo(
                "mayores_fuera", "publico", 0.5, 0.75,
                ["Los mayores de 55 quedan fuera", "Nadie habla a los mayores de 55", f"Solo el {_p(mayores)} del alcance tiene más de 55"],
                "Los mayores de 55, olvidados",
                f"Solo el {_p(mayores)} de las personas alcanzadas tiene más de 55 años.",
                porque="Las marcas apuntan a públicos jóvenes por inercia o porque el algoritmo los encuentra más baratos.",
                hueco={"titulo": "Los mayores de 55 quedan fuera", "cifra": _p(mayores),
                       "detalle": "De las personas alcanzadas tiene más de 55 años.",
                       "prueba": "Una campaña con su propio mensaje para mayores de 55: compite con muy poca gente."},
                capitulo="publico", cifras=[mayores]))
        # segmentación amplia pero entrega concentrada: el algoritmo elige
        for m, r in reales:
            ed = m["publico"]["edades"]
            if m["publico"]["con_edad"] and None not in ed and min(ed[1:]) >= 90 and max(r["edades"]) >= 40:
                i = max(range(len(r["edades"])), key=lambda j: r["edades"][j])
                salida.append(Hallazgo(
                    "algoritmo_elige", "publico", 0.48, 0.7,
                    [f"{m['nombre']} deja que Meta elija a su público", "Segmentación abierta, público concreto"],
                    f"Meta elige el público de {m['nombre']}",
                    f"{m['nombre']} no filtra por edad, pero el {_p(r['edades'][i])} de su alcance tiene {TRAMOS_EDAD[i][0]} años.",
                    porque="Con segmentación amplia, el algoritmo concentra la entrega en quien más responde: es la forma moderna de segmentar.",
                    capitulo="publico", marca=m["page_id"], cifras=[r["edades"][i]]))
                break
    return salida


def geografia(c: Contexto) -> list[Hallazgo]:
    salida = []
    locales = [m for m in c.marcas if (m.get("lugares") or {}).get("con_dato", 0) >= 3 and m["lugares"]["todo_el_pais"] <= 30
               and m["lugares"]["zonas"]]
    if locales and len(c.marcas) >= 2:
        zonas = Counter()
        for m in locales:
            zonas.update({z["nombre"]: z["anuncios"] for z in m["lugares"]["zonas"]})
        top = [z for z, _ in zonas.most_common(3)]
        salida.append(Hallazgo(
            "local", "geografia", 0.55, 0.75,
            [f"{len(locales)} de {len(c.marcas)} marcas juegan en local", f"La batalla se libra en {top[0]}",
             "Publicidad de barrio: cada marca en su zona"],
            "Se compite ciudad a ciudad",
            f"{len(locales)} de las {len(c.marcas)} marcas apuntan sobre todo a zonas concretas, no a todo el país. "
            f"Las más disputadas: {', '.join(top)}.",
            porque="En negocios con local físico, cada anuncio solo tiene sentido cerca de un centro: la competencia real es por zona.",
            implica="La cuota que importa es la de tu ciudad, no la nacional.",
            capitulo="publico", cifras=[len(locales)]))
    total = c.met["total_anuncios"]
    if total >= 40:
        coof = sum(i["pct"] * m["activos"] for m in c.marcas for i in m.get("idiomas") or []
                   if i["nombre"] in ("Catalán", "Gallego", "Euskera")) / 100
        v = est.pct(coof, total)
        if v <= 3:
            salida.append(Hallazgo(
                "lenguas", "geografia", 0.42, 0.8,
                ["Nadie habla en catalán, gallego o euskera", "Las lenguas cooficiales, sin usar"],
                "Nadie usa las lenguas cooficiales",
                f"Solo el {_p(v)} de los anuncios está escrito en catalán, gallego o euskera.",
                hueco={"titulo": "Nadie habla en catalán, gallego o euskera", "cifra": _p(v),
                       "detalle": "De los anuncios está escrito en una lengua cooficial.",
                       "prueba": "Versionar los anuncios principales en catalán para Cataluña y Baleares y comparar."},
                capitulo="publico", cifras=[v]))
    return salida


# =============================================================================== piezas y regulación
def piezas(c: Contexto) -> list[Hallazgo]:
    top = (c.met.get("top_mensajes") or {})
    salida = []
    dur = [t for t in top.get("alcance") or [] if (t["dias"] or 0) >= 60]
    if dur and c.con_alcance:
        t = dur[0]
        salida.append(Hallazgo(
            "pieza_eterna", "creatividad", 0.6, 0.85,
            [f"El anuncio que {t['marca']} no quiere apagar", f"{t['dias']} días y sigue: la pieza de {t['marca']}",
             f"La pieza más rentable del sector es de {t['marca']}"],
            "La pieza que no se apaga",
            f"«{_cita(t)}», de {t['marca']}, lleva {t['dias']} días activo y ha llegado a {_personas(t['alcance'])}.",
            porque="Nadie mantiene tanto tiempo un anuncio que no funciona: es la mejor pista pública de un ganador.",
            implica="Estudia qué promete y cómo lo dice: ha superado meses de competencia.",
            capitulo="mensajes", cifras=[t["dias"], t["alcance"]]))
    emp = [t for t in top.get("empuje") or [] if t["alcance_dia"]]
    if emp:
        t = emp[0]
        salida.append(Hallazgo(
            "pieza_mes", "mensaje", 0.55, 0.8,
            [f"Lo que mejor funciona este mes es de {t['marca']}", f"El anuncio del mes: {t['marca']}"],
            "Lo que funciona este mes",
            f"«{_cita(t)}», de {t['marca']}, es lo lanzado en los últimos 30 días que más gente alcanza cada día "
            f"(unas {_personas(t['alcance_dia'])}).",
            reco=("Estudia lo que funciona este mes", f"«{_cita(t)}», de {t['marca']}, es lo que más empuja ahora. "
                  "Mira qué promete y cómo lo dice antes de preparar tu próxima campaña."),
            capitulo="mensajes", cifras=[t["alcance_dia"]]))
    return salida


def regulacion(c: Contexto) -> list[Hallazgo]:
    comp = c.modelo.compilado()
    if not comp.regulado:
        return []
    con = [(m, g) for m in c.marcas for g in m["mensajes"] if not g["sin_texto"]
           and comp.regulado.search(normalizar(f"{g['titulo']} {g['texto']}"))]
    if not con:
        return []
    marcas = sorted({m["nombre"] for m, _ in con})
    return [Hallazgo(
        "regulado", "regulacion", 0.5, 0.9,
        ["Promesas delicadas en algunos anuncios", "Ojo con lo que se promete"],
        "Promesas que pueden traer problemas",
        f"{len(con)} mensaje{'s' if len(con) != 1 else ''} de {', '.join(marcas[:3])} usa{'n' if len(con) != 1 else ''} afirmaciones delicadas. "
        f"{c.modelo.regulado[1]}",
        porque="En sectores regulados, una promesa de más puede acabar en una retirada del anuncio o en una reclamación.",
        capitulo="mensajes", cifras=[len(con)])]


DIAGNOSTICOS = (estructura, inversion, momentum, creatividad, testing, embudo, oferta, estacionalidad, mensaje,
                publico, geografia, piezas, regulacion)


def diagnosticar(sol, met: dict, inv: dict | None) -> list[Hallazgo]:
    modelo = modelo_de(sol.industria)
    c = Contexto(sol, met, modelo, inv, sol.fecha)
    rel = RELEVANCIA.get(modelo.clave, {})
    salida = []
    for d in DIAGNOSTICOS:
        try:
            for h in d(c):
                if h.confianza <= 0:
                    continue
                h.importancia *= rel.get(h.tema, 1.0)
                salida.append(h)
        except (KeyError, ValueError, ZeroDivisionError, TypeError) as e:  # un diagnóstico roto no tumba el informe
            import sys
            print(f"[experto] diagnóstico {d.__name__} omitido ({type(e).__name__}: {e})", file=sys.stderr)
    return sorted(salida, key=lambda h: -h.peso)
