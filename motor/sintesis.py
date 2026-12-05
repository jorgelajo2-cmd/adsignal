"""
La SÍNTESIS: de todo lo que calcula el motor, qué se cuenta y cómo.

El motor mide muchas cosas; el informe enseña pocas y bien explicadas. Este módulo decide el
relato: una introducción (qué se ha analizado y cuándo), unos pocos capítulos con un solo gráfico
cada uno, y las conclusiones. Un capítulo solo aparece si sus datos son suficientes: mejor no
enseñar un gráfico que enseñar uno que engañe.

Los títulos no son fijos. Cada capítulo se titula con lo que dicen SUS datos (no es lo mismo un
líder aplastante que un empate), y entre las formas posibles de decirlo se elige una distinta
según el sector y la fecha. Si Claude ha escrito títulos comprobados, mandan los suyos.
"""
from __future__ import annotations

import hashlib
from collections import Counter
from datetime import timedelta

from . import graficos
from .analisis import _formatos_que_rinden, _frase, _gente, _personas

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
EDADES = ("13-17", "18-24", "25-34", "35-44", "45-54", "55-64", "65+")


def corto(n: int) -> str:
    """1234567 → «1,2 M»; 45600 → «46 mil»."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".replace(".0", "").replace(".", ",") + " M"
    if n >= 10_000:
        return f"{round(n / 1000)} mil"
    return f"{n:,}".replace(",", ".")


def _coma(v: float) -> str:
    """2.5 → «2,5»; 6.0 → «6»."""
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _pct(v) -> str:
    return f"{v} %"


def _fecha(d, con_anio: bool = True) -> str:
    return f"{d.day} de {MESES[d.month - 1]}" + (f" de {d.year}" if con_anio else "")


def _agrupar(partes: list[tuple[str, float]], maximo: int = 5, resto: str = "Otros") -> list[tuple[str, float]]:
    """Ordena de mayor a menor y junta la cola en «Otros»."""
    partes = sorted((p for p in partes if p[1] > 0), key=lambda p: -p[1])
    if len(partes) <= maximo:
        return partes
    return partes[:maximo - 1] + [(resto, round(sum(v for _, v in partes[maximo - 1:]), 1))]


def _fraccion(pct: float) -> str:
    """42 → «casi la mitad»: las proporciones se entienden mejor dichas con palabras."""
    for desde, hasta, texto in ((70, 101, "más de dos tercios"), (60, 70, "casi dos tercios"), (52, 60, "más de la mitad"),
                                (46, 52, "la mitad"), (40, 46, "casi la mitad"), (34, 40, "más de un tercio"),
                                (30, 34, "un tercio"), (26, 30, "más de una cuarta parte"), (22, 26, "una cuarta parte")):
        if desde <= pct < hasta:
            return texto
    return f"el {_pct(pct)}"


class Voz:
    """Elige entre varias formas de decir lo mismo. Estable para un informe, distinta entre informes."""

    def __init__(self, sol, ia: dict | None = None):
        self.base = f"{sol.industria.lower()}|{sol.fecha.isoformat()}"
        self.ia = ia or {}

    def elige(self, clave: str, opciones: list[str]) -> str:
        n = int(hashlib.md5(f"{self.base}|{clave}".encode()).hexdigest(), 16)
        return opciones[n % len(opciones)]

    def titulo(self, clave: str, opciones: list[str]) -> str:
        return self.ia.get(clave) or self.elige(clave, opciones)


# ---------------------------------------------------------------- introducción

def _introduccion(sol, met: dict, voz: Voz, fecha_larga: str) -> dict:
    n, con_alcance = met["n_marcas"], met["alcance_total"] > 0
    sector = sol.industria.lower()
    mensajes = sum(m["n_mensajes"] for m in met["marcas"])
    nombres = [m["nombre"] for m in sorted(met["marcas"], key=lambda m: -(m["alcance"] or m["activos"]))]
    if n == 1:
        quien = "la marca que elegiste" if sol.marcas else "la única marca con presencia que encontramos"
    else:
        quien = "las marcas que elegiste" if sol.marcas else f"las {n} marcas con más presencia que encontramos"
    fin = sol.fecha
    if met["historial"]:
        inicio = fin - timedelta(weeks=12) + timedelta(days=1)
        periodo = voz.elige("intro-periodo", [
            f"Para medir el ritmo hemos mirado 12 semanas, del {_fecha(inicio, inicio.year != fin.year)} al {_fecha(fin)}, contando también los anuncios que ya se apagaron.",
            f"El ritmo se mide sobre las últimas 12 semanas (del {_fecha(inicio, inicio.year != fin.year)} al {_fecha(fin)}), incluidos los anuncios que ya no están activos.",
        ])
        periodo_corto = "12 semanas"
    else:
        inicio = fin - timedelta(days=29)
        periodo = voz.elige("intro-periodo", [
            f"Para medir el ritmo hemos mirado los lanzamientos de los últimos 30 días, del {_fecha(inicio, inicio.year != fin.year)} al {_fecha(fin)}.",
            f"El ritmo se mide sobre el último mes: del {_fecha(inicio, inicio.year != fin.year)} al {_fecha(fin)}.",
        ])
        periodo_corto = "30 días"
    fuente_cat = met["categorias"]["fuente"]
    apertura = voz.elige("intro-apertura", [
        f"Este informe analiza la publicidad de {quien} en {sector}: los anuncios que tenían activos en Facebook e Instagram el {fecha_larga}.",
        f"Qué anuncian {quien} en {sector}, cómo lo cuentan y a quién llegan. Es la foto de su publicidad en Facebook e Instagram a {fecha_larga}.",
        f"Hemos revisado la publicidad que {quien} tenían en marcha en Facebook e Instagram el {fecha_larga}.",
    ])
    volumen = voz.elige("intro-volumen", [
        f"Son {met['total_anuncios']} anuncios que, quitando repeticiones, se quedan en {mensajes} mensajes distintos.",
        f"En total, {met['total_anuncios']} anuncios y {mensajes} mensajes diferentes: muchas marcas publican el mismo texto varias veces.",
    ])
    fuente = ("Los datos salen de la Biblioteca de anuncios de Meta, el registro público de los anuncios de cada marca. "
              "Las cifras las calcula AdSignal" + (" y una IA lee cada mensaje para entender cómo se compite en este sector concreto." if fuente_cat == "ia" else
                                                   ", que además lee cada mensaje para clasificarlo con las categorías propias de este sector." if fuente_cat == "experto" else "."))
    cifras = [{"valor": str(n), "texto": "marcas" if n != 1 else "marca"},
              {"valor": str(met["total_anuncios"]), "texto": "anuncios activos"}]
    if con_alcance:
        cifras.append({"valor": corto(met["alcance_total"]), "texto": "de alcance acumulado"})
    cifras.append({"valor": periodo_corto, "texto": "de actividad analizada"})
    titulo = voz.titulo("intro", ["Qué hemos analizado", "El punto de partida", f"{sol.industria} en Meta, en cifras",
                                  "Antes de empezar", "El alcance de este informe"])
    return {"titulo": titulo, "parrafos": [apertura, f"{volumen} {periodo}", fuente], "cifras": cifras, "marcas": nombres}


# ---------------------------------------------------------------- capítulos

LECTURA = ["Cómo leerlo", "Ojo con esto", "Para interpretarlo", "La letra pequeña", "Un matiz"]


def _cap_atencion(met: dict, voz: Voz) -> dict:
    marcas = met["marcas"]
    if len(marcas) == 1:
        return {}
    con_alcance = met["alcance_total"] > 0
    clave = "cuota_alcance" if con_alcance else "cuota"
    orden = sorted(marcas, key=lambda m: -m[clave])
    top, seg = orden[0], orden[1]
    a, b = top[clave], seg[clave]
    medida = "del alcance" if con_alcance else "de los anuncios activos"
    if a >= 2 * max(b, 1):
        titulo = voz.elige("t-atencion", [f"{top['nombre']} se lleva {_fraccion(a)} de la atención", f"Hay un líder claro: {top['nombre']}",
                                          f"{top['nombre']} juega en otra liga", f"{top['nombre']} dobla a {seg['nombre']}",
                                          f"En {('alcance' if con_alcance else 'presencia')}, {top['nombre']} no tiene rival", f"El {_pct(a)} de la atención, para {top['nombre']}"])
        respuesta = voz.elige("r-atencion", [
            f"Con el {_pct(a)} {medida}, {top['nombre']} dobla a la siguiente, {seg['nombre']} ({_pct(b)}).",
            f"{top['nombre']} reúne el {_pct(a)} {medida} de las {len(marcas)} marcas; {seg['nombre']}, segunda, se queda en el {_pct(b)}.",
        ])
    elif a - b <= 6:
        titulo = voz.elige("t-atencion", [f"{top['nombre']} y {seg['nombre']}, codo con codo", f"Duelo por la atención: {top['nombre']} y {seg['nombre']}",
                                          "Dos marcas se reparten el protagonismo"])
        respuesta = f"{top['nombre']} tiene el {_pct(a)} {medida} y {seg['nombre']} el {_pct(b)}: casi un empate."
    elif a < 25:
        titulo = voz.elige("t-atencion", ["Nadie domina: la atención está muy repartida", f"Un mercado sin dueño claro",
                                          f"El líder no pasa del {_pct(a)}"])
        respuesta = f"La marca con más peso, {top['nombre']}, se queda en el {_pct(a)} {medida}. Ninguna de las {len(marcas)} marcas controla la conversación."
    else:
        titulo = voz.elige("t-atencion", [f"{top['nombre']} marca el paso; {seg['nombre']} le sigue", f"{top['nombre']} lidera, pero no está sola",
                                          f"{top['nombre']} va delante en {('alcance' if con_alcance else 'presencia')}",
                                          f"{top['nombre']} y {seg['nombre']} suman {_fraccion(a + b)} de la atención",
                                          f"Una líder, {top['nombre']}, y una aspirante, {seg['nombre']}", f"El {_pct(a)} es de {top['nombre']}"])
        respuesta = f"{top['nombre']} se lleva el {_pct(a)} {medida} y {seg['nombre']} el {_pct(b)}. Entre las dos suman el {_pct(a + b)}."
    partes = _agrupar([(m["nombre"], m[clave]) for m in orden], 5, "Resto")
    grafico = graficos.anillo(partes, _pct(a), top["nombre"])

    datos = []
    if con_alcance:
        datos.append({"valor": _gente(met["alcance_total"]), "texto": "Personas alcanzadas sumando todos los anuncios activos. Si alguien ve dos anuncios, cuenta dos."})
        ahora = max(marcas, key=lambda m: m.get("cuota_alcance_30d") or 0)
        if (ahora.get("cuota_alcance_30d") or 0) > 0:
            if ahora is top:
                datos.append({"valor": _pct(ahora["cuota_alcance_30d"]), "texto": f"Del alcance del último mes también es de {top['nombre']}: no vive de campañas antiguas."})
            else:
                datos.append({"valor": ahora["nombre"], "texto": f"Manda en el último mes: el {_pct(ahora['cuota_alcance_30d'])} del alcance de lo lanzado en 30 días es suyo."})
        eficaces = [m for m in marcas if m["activos"] >= 3 and m["alcance_por_anuncio"]]
        if len(eficaces) >= 2:
            e = max(eficaces, key=lambda m: m["alcance_por_anuncio"])
            datos.append({"valor": corto(e["alcance_por_anuncio"]), "texto": f"Personas por anuncio de {e['nombre']}, la que más saca de cada pieza."})
    else:
        datos.append({"valor": str(met["total_anuncios"]), "texto": "Anuncios activos en total. Meta no da el alcance de estos anuncios, así que se compara por número de anuncios."})
    return {
        "id": "atencion", "tema": "Atención", "titulo": voz.ia.get("atencion") or titulo, "respuesta": respuesta,
        "grafico": grafico, "titulo_grafico": "Reparto del alcance" if con_alcance else "Reparto de los anuncios", "datos": datos,
        "lectura": voz.elige("l-atencion", [
            "El alcance es la mejor pista pública de cuánto invierte cada marca: llegar a más gente cuesta más.",
            "Meta no publica el gasto, pero el alcance se le parece mucho: para llegar a más personas hay que pagar más."]
            if con_alcance else ["Más anuncios activos no siempre es más inversión, pero sí más presencia."]),
    }


def _cap_ritmo(met: dict, voz: Voz) -> dict:
    marcas = met["marcas"]
    if met["historial"]:
        semanas = [0] * 12
        for m in marcas:
            for i, v in enumerate((m.get("historial") or {}).get("semanas") or []):
                semanas[i] += v
        etiquetas = [f"hace {11 - i} semanas" if i < 10 else ("la semana pasada" if i == 10 else "esta semana") for i in range(12)]
        grafico = graficos.area(semanas, ["Hace 12 semanas", "Hace 6", "Esta semana"], "esta semana", "ritmo", etiquetas)
        titulo_g = "Anuncios lanzados cada semana, también los ya apagados"
    else:
        dias = [sum(m["serie_30d"][i] for m in marcas) for i in range(30)]
        if sum(dias) < 5:
            return {}
        # media de 7 días: el día a día es puro ruido (un lunes se lanzan 10 y el martes ninguno)
        media = [round(sum(dias[max(0, i - 6):i + 1]) / len(dias[max(0, i - 6):i + 1]), 1) for i in range(len(dias))][6:]
        etiquetas = [f"hace {len(media) - 1 - i} días" if i < len(media) - 1 else "hoy" for i in range(len(media))]
        grafico = graficos.area(media, ["Hace 24 días", "Hace 12", "Hoy"], "al día", "ritmo", etiquetas)
        titulo_g = "Anuncios nuevos al día · media de 7 días"
    nuevos, antes = met["nuevos"], met["nuevos_anterior"]
    activos = sorted((m for m in marcas if m["nuevos"]), key=lambda m: -m["nuevos"])
    lider = activos[0] if activos else None
    if not nuevos:
        titulo = voz.elige("t-ritmo", ["Nadie estrena campaña esta semana", "Una semana en pausa"])
        respuesta = "En los últimos 7 días ninguna de las marcas ha lanzado anuncios nuevos: viven de lo que ya tenían en marcha."
    elif antes and nuevos >= antes * 1.3:
        titulo = voz.elige("t-ritmo", ["El sector pisa el acelerador", "Más estrenos que la semana pasada",
                                       f"{lider['nombre']} tira del ritmo", f"De {antes} a {nuevos} anuncios nuevos en una semana",
                                       f"{nuevos} estrenos en 7 días: algo se está moviendo", f"Semana de lanzamientos, con {lider['nombre']} al frente"])
        respuesta = f"{nuevos} anuncios nuevos en 7 días, frente a {antes} la semana anterior."
    elif antes and nuevos <= antes * .7:
        titulo = voz.elige("t-ritmo", ["El ritmo baja", "Semana más tranquila que la anterior", "Menos estrenos que hace una semana",
                                       f"De {antes} a {nuevos}: el sector levanta el pie", f"Solo {nuevos} anuncios nuevos esta semana",
                                       (f"Pocas novedades, y casi todas de {lider['nombre']}" if lider and lider['nuevos'] >= nuevos * .6 else "Pocas novedades esta semana"),
                                       "Toca mantener lo que ya funciona"])
        respuesta = f"{nuevos} anuncios nuevos en 7 días, cuando la semana anterior fueron {antes}."
    else:
        titulo = voz.elige("t-ritmo", [f"{lider['nombre']} es quien más lanza ahora", "Ritmo estable, con un protagonista",
                                       f"Lo nuevo de esta semana lleva la firma de {lider['nombre']}", f"{nuevos} anuncios nuevos, al ritmo de siempre",
                                       f"Ni más ni menos: {nuevos} estrenos en 7 días", f"{lider['nombre']} no para de probar mensajes"])
        respuesta = f"{nuevos} anuncios nuevos en los últimos 7 días" + (f", parecido a la semana anterior ({antes})." if antes else ".")
    if lider and nuevos:
        respuesta += " " + voz.elige("r-ritmo", [f"{lider['nombre']} pone {lider['nuevos']} de ellos.",
                                                  f"El {_pct(round(100 * lider['nuevos'] / nuevos))} son de {lider['nombre']}."])
    ranking = [{"valor": str(m["nuevos"]), "texto": f"{m['nombre']}: anuncio{'s' if m['nuevos'] != 1 else ''} nuevo{'s' if m['nuevos'] != 1 else ''} esta semana"} for m in activos[:3]]
    probadores = [m for m in marcas if ((m.get("historial") or {}).get("apagados_rapido") or 0) >= 40]
    if probadores:
        p = max(probadores, key=lambda m: m["historial"]["apagados_rapido"])
        ranking.append({"valor": _pct(p["historial"]["apagados_rapido"]), "texto": f"De los anuncios de {p['nombre']} se apagan en menos de una semana: prueba mensajes y se queda con los que funcionan."})
    return {
        "id": "ritmo", "tema": "Ritmo", "titulo": voz.ia.get("ritmo") or titulo, "respuesta": respuesta,
        "grafico": grafico, "titulo_grafico": titulo_g, "datos": ranking,
        "lectura": voz.elige("l-ritmo", [
            "Muchos lanzamientos seguidos suelen indicar una campaña nueva o que la marca está probando mensajes. Una semana tranquila no es mala señal: puede que lo que tiene ya funcione.",
            "Lanzar mucho no es lo mismo que invertir mucho: hay marcas que prueban veinte versiones y se quedan con dos."]),
    }


def _cap_sector(sol, met: dict, voz: Voz) -> dict:
    cat = met["categorias"]
    con_alcance = met["alcance_total"] > 0
    clave = "pct_alcance" if con_alcance else "pct"
    sector = sol.industria.lower()
    if met.get("sector"):
        mapa = met["sector"]
        prod = _agrupar([(c, v[clave]) for c, v in mapa["productos"]["total"].items()])
        form = _agrupar([(c, v[clave]) for c, v in mapa["formatos"]["total"].items()])
        medida = "del alcance" if con_alcance else "de los mensajes"
        grafico = (graficos.segmentos(prod, f"Qué se anuncia · % {medida}")
                   + graficos.segmentos(form, f"Cómo se cuentan los anuncios · % {medida}"))
        datos, opciones = [], []
        if prod:
            nombre, v = prod[0][0], mapa["productos"]["total"].get(prod[0][0])
            if v:
                datos.append({"valor": nombre, "texto": f"Es lo que más se anuncia: {_pct(v[clave])} {medida}, en {v['marcas']} de las {met['n_marcas']} marcas."})
                opciones += [f"En {sector} se anuncia sobre todo {nombre.lower()}", f"{nombre}, el producto que todos empujan"]
        rinden = _formatos_que_rinden(met)
        if rinden and con_alcance:
            f = rinden[0]
            datos.append({"valor": f["nombre"], "texto": f"Es solo el {_pct(f['pct'])} de los mensajes pero reúne el {_pct(f['pct_alcance'])} del alcance: el formato que más rinde."})
            opciones += [f"«{f['nombre']}» rinde más de lo que se usa"]
        titulo = voz.elige("t-sector", opciones or [f"Así se compite en {sector}"])
        glosario = {**{c: cat["productos"].get(c, "") for c, _ in prod}, **{c: cat["formatos"].get(c, "") for c, _ in form}}
        respuesta = cat.get("como_se_compite") or "Así se reparte lo que anuncian las marcas y cómo lo cuentan."
    else:
        total = sum(m["n_mensajes"] for m in met["marcas"]) or 1
        cuenta = Counter()
        for m in met["marcas"]:
            cuenta.update(m["argumentos"])
        filas = [(a, round(100 * v / total), _pct(round(100 * v / total))) for a, v in cuenta.most_common(6) if v]
        if not filas:
            return {}
        grafico = graficos.barras(filas)
        arg = filas[0][0]
        p0 = filas[0][1]
        opciones = [f"«{arg}», el argumento que todos repiten", f"En {sector} se vende con {arg.lower()}",
                    f"El discurso de {sector} gira en torno a {arg.lower()}", f"{_fraccion(p0).capitalize()} de los mensajes hablan de {arg.lower()}",
                    f"Todos tiran de {arg.lower()}", f"{arg}, la palabra que más se repite"]
        if len(filas) > 1:
            opciones += [f"{arg} y {filas[1][0].lower()}: así se vende {sector}", f"Entre {arg.lower()} y {filas[1][0].lower()}"]
        titulo = voz.elige("t-sector", opciones)
        respuesta = f"Aparece en el {_pct(filas[0][1])} de los mensajes. " + (f"Le sigue «{filas[1][0].lower()}», en el {_pct(filas[1][1])}." if len(filas) > 1 else "")
        datos = []
        if met.get("con_oferta") is not None:
            datos.append({"valor": _pct(met["con_oferta"]), "texto": "De los mensajes lleva una oferta concreta (precio, descuento o regalo)."})
        glosario = {a: cat["argumentos"].get(a, "") for a, *_ in filas}
    return {
        "id": "sector", "tema": "El sector", "titulo": voz.ia.get("sector") or titulo, "respuesta": respuesta, "grafico": grafico,
        "titulo_grafico": "El mapa del sector" if met.get("sector") else "Lo que más se repite en los mensajes",
        "datos": datos, "glosario": {k: v for k, v in glosario.items() if v and k != "Otros"},
        "lectura": ("Las categorías salen de leer todos los anuncios de este sector, no de una lista genérica."
                    if met.get("sector") else "Cada mensaje puede usar varios argumentos a la vez."),
    }


def _cap_mensajes(met: dict, voz: Voz) -> dict:
    lista = met.get("top_mensajes", {}).get("alcance") or []
    citas, vistas = [], set()
    for g in lista:  # una por marca: tres marcas distintas dicen más que tres piezas de la misma
        if g["page_id"] in vistas or not g.get("texto"):
            continue
        vistas.add(g["page_id"])
        citas.append({"marca": g["marca"], "texto": _frase(g["texto"], 170), "alcance": corto(g["alcance"]) if g["alcance"] else "",
                      "dias": g["dias"], "url": g.get("url", "")})
        if len(citas) == 3:
            break
    if not citas:
        return {}
    fuertes = [a for a in met.get("por_argumento") or [] if a["indice"] >= 1.15 and a["marcas"] >= 2 and a["mensajes"] >= 5]
    if fuertes:
        a = fuertes[0]
        veces = f"{a['indice']:.1f}".replace(".", ",")
        tema = a["argumento"].lower()
        titulo = voz.elige("t-mensajes", [f"Hablar de {tema} multiplica el alcance", f"Los anuncios que más llegan hablan de {tema}",
                                          f"{a['argumento']}: el mensaje que más lejos llega", f"{a['argumento']} llega {veces} veces más lejos",
                                          f"El mensaje que funciona: {tema}", f"Cuando se habla de {tema}, la gente mira"])
        respuesta = f"Los mensajes que lo usan llegan a {veces} veces más personas al día que la media de las marcas analizadas."
    else:
        titulo = voz.elige("t-mensajes", ["Lo que dicen los anuncios que más llegan", "Los mensajes que merece la pena leer",
                                          f"{len(citas)} anuncios para estudiar con calma" if len(citas) > 1 else "El anuncio que hay que estudiar"])
        respuesta = "Son los que a más gente han llegado, uno por marca." if len(citas) > 1 else "Es el que a más gente ha llegado."
    datos = []
    if met.get("con_oferta") is not None:
        datos.append({"valor": _pct(met["con_oferta"]), "texto": "De los mensajes lleva una oferta concreta: precio, descuento o regalo."})
    ofertas = Counter(o["tipo"] for m in met["marcas"] for o in m["ofertas"])
    if ofertas:
        tipo, n = ofertas.most_common(1)[0]
        datos.append({"valor": tipo, "texto": f"La oferta más usada: la ponen {n} de las {met['n_marcas']} marcas" + (", así que ya no diferencia a nadie." if n >= max(3, met["n_marcas"] * .75) else ".")})
    return {
        "id": "mensajes", "tema": "Mensajes", "titulo": voz.ia.get("mensajes") or titulo, "respuesta": respuesta,
        "citas": citas, "datos": datos,
        "lectura": voz.elige("l-mensajes", [
            "Que un mensaje llegue lejos depende también del presupuesto que tenga detrás. Que aguante muchos días en marcha sí suele indicar que funciona.",
            "El alcance mide la difusión, no las ventas. Pero ninguna marca mantiene semanas un anuncio que no le funciona."]),
    }


def _cap_publico(met: dict, voz: Voz) -> dict:
    reales = [m["publico"]["real"] for m in met["marcas"] if (m.get("publico") or {}).get("real")]
    if len(reales) < max(2, met["n_marcas"] // 2):
        return {}  # sin audiencia real de la mayoría, mejor no enseñar nada
    total = sum(r["alcance"] for r in reales) or 1
    edades = [round(sum(r["edades"][i] * r["alcance"] for r in reales) / total) for i in range(len(EDADES))]
    filas = [(e, v, _pct(v)) for e, v in zip(EDADES, edades) if not (e == "13-17" and v == 0)]
    orden = sorted(range(len(edades)), key=lambda i: -edades[i])
    a, b = sorted(orden[:2])
    desde, hasta = EDADES[a].split("-")[0], EDADES[b].replace("+", "").split("-")[-1]
    respuesta = f"El {_pct(edades[a] + edades[b])} de las personas alcanzadas tiene entre {desde} y {hasta} años."
    con_sexo = [r for r in reales if r.get("mujeres") is not None]
    datos, mujeres = [], None
    if con_sexo:
        alc = sum(r["alcance"] for r in con_sexo) or 1
        mujeres = round(sum(r["mujeres"] * r["alcance"] for r in con_sexo) / alc)
        datos.append({"valor": _pct(mujeres), "texto": "Mujeres entre las personas alcanzadas."})
        datos.append({"valor": _pct(100 - mujeres), "texto": "Hombres."})
    mayores = edades[-1] + edades[-2]
    if mayores <= 10:
        datos.append({"valor": _pct(mayores), "texto": "Mayores de 55: casi nadie les habla. Puede ser un hueco."})
    opciones = [f"El público está entre los {desde} y los {hasta} años", f"Se habla sobre todo a gente de {desde} a {hasta} años"]
    if mujeres is not None and (mujeres >= 62 or mujeres <= 38):
        opciones.append(f"Los anuncios llegan sobre todo a {'mujeres' if mujeres >= 62 else 'hombres'}")
    return {
        "id": "publico", "tema": "Público", "titulo": voz.ia.get("publico") or voz.elige("t-publico", opciones), "respuesta": respuesta,
        "grafico": graficos.columnas(filas), "titulo_grafico": "Alcance por edad, todas las marcas", "datos": datos,
        "lectura": "Es la audiencia real que Meta publica para los anuncios servidos en la Unión Europea: a quién llegaron de verdad, no a quién apuntaban.",
    }


def _cap_inversion(met: dict, an: dict, voz: Voz) -> dict:
    inv = an.get("inversion")
    con = [m for m in met["marcas"] if m.get("inversion")]
    if not inv or len(con) < 2:
        return {}
    from .experto.inversion import corta, horquilla
    orden = sorted(con, key=lambda m: -m["inversion"]["medio"])
    filas = [(m["nombre"], m["inversion"]["medio"], corta(m["inversion"]["lo"], m["inversion"]["hi"])) for m in orden[:7]]
    top, seg = orden[0], orden[1]
    ct = top["inversion"]["cuota"]
    titulo = voz.elige("t-inversion", [
        f"{top['nombre']} pone {_fraccion(ct)} del dinero", f"Quién invierte más: {top['nombre']}",
        f"El sector mueve {inv['texto']} al mes", f"Detrás del alcance, el dinero: {top['nombre']} va delante",
        f"{top['nombre']} y {seg['nombre']}, los que más invierten", "Cuánto se está gastando cada marca"])
    respuesta = (f"Estimamos que las {len(con)} marcas invierten {inv['texto']} al mes en Meta. "
                 f"{top['nombre']} pondría el {_pct(ct)}: {horquilla(top['inversion']['lo'], top['inversion']['hi'])}.")
    datos = [{"valor": corta(inv["lo"], inv["hi"]), "texto": "Inversión mensual estimada del sector en Facebook e Instagram, sumando todas las marcas."}]
    ef = [m for m in con if m["inversion"]["cuota"] and m["cuota"]]
    if ef:
        e = max(ef, key=lambda m: m["cuota"] - m["inversion"]["cuota"])
        if e["cuota"] - e["inversion"]["cuota"] >= 8:
            datos.append({"valor": _pct(e["cuota"]), "texto": f"De los anuncios son de {e['nombre']}, pero solo el {_pct(e['inversion']['cuota'])} de la inversión estimada: muchas piezas con poco presupuesto cada una."})
    cpm = inv.get("cpm") or (0, 0)
    datos.append({"valor": f"{_coma(cpm[0])}–{_coma(cpm[1])} €", "texto": f"Coste por mil impresiones de referencia para un negocio de tipo «{(inv.get('modelo') or '').lower()}»."})
    return {
        "id": "inversion", "tema": "Inversión", "titulo": voz.ia.get("inversion") or titulo, "respuesta": respuesta,
        "grafico": graficos.barras(filas), "titulo_grafico": "Inversión mensual estimada por marca", "datos": datos,
        "lectura": ("Es una estimación, no un dato de Meta: alcance del último mes × frecuencia típica × coste por mil impresiones "
                    "del sector. La cifra exacta puede variar; la comparación entre marcas es bastante más fiable."),
    }


# ---------------------------------------------------------------- marcas

def _marcas(sol, met: dict, an: dict) -> list[dict]:
    con_alcance = met["alcance_total"] > 0
    salida = []
    for m in sorted(met["marcas"], key=lambda m: -(m["alcance"] if con_alcance else m["activos"])):
        a = an["marcas"].get(m["page_id"], {})
        salida.append({
            "nombre": m["nombre"],
            "cifra": _pct((m["cuota_alcance"] if con_alcance else m["cuota"]) or "<1"),
            "cifra_texto": "del alcance" if con_alcance else "de los anuncios",
            "chips": [c for c in (a.get("estrategia"), a.get("posicionamiento")) if c],
            "resumen": a.get("estrategia_texto") or a.get("conclusion", ""),
            "filas": ([("Se diferencia", a["distintivo_texto"])] if a.get("distintivo_texto") else [])
                     + ([("Inversión estimada", a["inversion"] + " al mes")] if a.get("inversion") else []),
            "aprender": a.get("aprender", ""),
            "datos": [(str(m["activos"]), "anuncios"), (str(m["nuevos"]), "nuevos 7 d"),
                      (str(m["mediana_dias"]) if m["mediana_dias"] is not None else "—", "días mediana")],
            "biblioteca": (f"https://www.facebook.com/ads/library/?active_status=active&ad_type=all"
                           f"&country={sol.pais}&view_all_page_id={m['page_id']}") if str(m["page_id"]).isdigit() else "",
        })
    return salida


# ---------------------------------------------------------------- todo junto

def _repite(texto: str, huecos: list[dict]) -> bool:
    """El hueco ya tiene su propio apartado: no se repite en conclusiones ni recomendaciones."""
    return any(h["titulo"] and texto.startswith(h["titulo"]) for h in huecos)


def construir(sol, met: dict, an: dict, fecha_larga: str) -> dict:
    voz = Voz(sol, an.get("titulos"))
    huecos = (an.get("huecos") or [])[:3]
    capitulos = [c for c in (_cap_atencion(met, voz), _cap_inversion(met, an, voz), _cap_ritmo(met, voz), _cap_sector(sol, met, voz),
                             _cap_mensajes(met, voz), _cap_publico(met, voz)) if c]
    experto = an.get("lecturas_cap") or {}
    for i, c in enumerate(capitulos, 1):
        c["num"] = f"{i:02d}"
        c["etiqueta_lectura"] = voz.elige(f"lectura-{c['id']}", LECTURA)
        if experto.get(c["id"]) and c["id"] != "inversion":  # la de inversión ya explica su método en la lectura
            c["experto"] = experto[c["id"]]
            c["etiqueta_experto"] = voz.elige(f"experto-{c['id']}", ["Por qué importa", "La lectura de AdSignal", "Qué hay detrás", "Lo que significa"])
    sector = sol.industria.lower()
    inv = an.get("inversion")
    return {
        "cpm": f"{_coma(inv['cpm'][0])}–{_coma(inv['cpm'][1])} €" if inv and inv.get("cpm") else "",
        "intro": _introduccion(sol, met, voz, fecha_larga),
        "capitulos": capitulos,
        "conclusiones": [x for x in an.get("resumen") or [] if not (huecos and _repite(x["texto"], huecos))][:5],
        "oportunidades": huecos,
        "recomendaciones": [x for x in an.get("recomendaciones") or [] if not (huecos and _repite(x["texto"], huecos))][:4],
        "marcas": _marcas(sol, met, an),
        "alcance": _personas(met["alcance_total"]) if met["alcance_total"] else "",
        "titulos": {
            "conclusiones": voz.titulo("conclusiones", ["Lo que nos llevamos", "En resumen", "Las conclusiones",
                                                        f"Qué significa todo esto para {sector}", "Lo importante, en pocas líneas"]),
            "oportunidades": voz.elige("oportunidades", ["Dónde hay hueco", "Lo que nadie está haciendo", "Terreno libre"]),
            "recomendaciones": voz.elige("recomendaciones", ["Qué haríamos nosotros", "Si compitiéramos aquí", "Próximos pasos",
                                                             "Por dónde empezaríamos"]),
            "marcas": voz.elige("marcas", ["Cómo juega cada una", "El detalle de cada competidor", "Marca a marca",
                                           "Cada marca, por separado"]),
        },
    }
