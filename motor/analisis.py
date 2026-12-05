"""
La INTERPRETACIÓN del informe: qué está haciendo cada marca, qué significa y qué haría un
competidor con ello.

Produce, siempre a partir de las métricas ya calculadas:
- resumen:          lo esencial en 30 segundos, en lenguaje llano
- perfiles:         la estrategia de cada marca (cómo invierte, qué vende, en qué se diferencia,
                    su pieza clave, a quién llega y adónde lleva) y qué aprender de ella
- hallazgos:        los datos que cambiarían una decisión, cada uno con su cifra
- huecos:           lo que casi nadie hace, con la evidencia de por qué merece probarse
- recomendaciones:  qué haría alguien que compite en este mercado

Dos modos:
- Reglas (siempre): plantillas con umbrales, sin inventar nada. Es la base del informe.
- Claude (si hay ANTHROPIC_API_KEY): reescribe resumen, perfiles y recomendaciones leyendo
  también los textos. Recibe las cifras ya calculadas y cada texto se comprueba: si menciona
  una cifra que no está en los datos, se descarta y se queda el de las reglas.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter

from . import perfil, titulares
from .solicitud import Solicitud

MODELO = "claude-opus-5-5"


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{_num(n)} {singular if n == 1 else plural}"


def _pct(parte: float, total: float) -> int:
    return round(100 * parte / total) if total else 0


def _num(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _gente(n: int) -> str:
    """1234567 → «1,2 millones»; 45600 → «46.000»."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".replace(".0", "").replace(".", ",") + " millones"
    if n >= 10_000:
        return _num(round(n, -3))
    return _num(n)


def _personas(n: int) -> str:
    g = _gente(n)
    return f"{g} de personas" if g.endswith("millones") else f"{g} personas"


def _frase(texto: str, maximo: int = 110) -> str:
    """La primera frase de un anuncio, entera si cabe."""
    t = re.sub(r"\s+", " ", texto or "").strip()
    corte = re.search(r"(?<=[.!?¡])\s", t[20:])
    if corte:
        t = t[:20 + corte.start()]
    return t if len(t) <= maximo else t[:maximo - 1].rsplit(" ", 1)[0] + "…"


def _pieza(m: dict) -> dict | None:
    """Su mensaje con texto que más gente alcanza."""
    return next((g for g in m["mensajes"] if not g.get("sin_texto") and (g["texto"] or g["titulo"])), None)


def _cita(g: dict) -> str:
    # con varios titulares (pruebas A/B) el título llega como «A · B · C»: mejor citar el primero o el texto
    titulo = (g["titulo"] or "").split(" · ")[0]
    return _frase(titulo if len(titulo) > 25 or not g["texto"] else g["texto"]).rstrip(".")


# ----------------------------------------------------------------------------- perfil de cada marca
def _estrategia(m: dict, con_alcance: bool) -> tuple[str, str]:
    """Cómo invierte: la etiqueta y la frase con el dato que la respalda."""
    h = m.get("historial") or {}
    if m["activos"] >= 4 and 2 * m["nuevos"] >= m["activos"]:
        return ("En plena campaña",
                f"{m['nuevos']} de sus {m['activos']} anuncios activos empezaron en los últimos 7 días.")
    if (h.get("apagados_rapido") or 0) >= 40 and h.get("lanzados_12s", 0) >= 15:
        return ("Prueba y descarta",
                f"Ha lanzado {h['lanzados_12s']} anuncios en 12 semanas y apagó el {h['apagados_rapido']} % en menos "
                "de una semana: prueba mucho y deja correr lo que funciona.")
    if con_alcance and m["cuota_alcance"] >= m["cuota"] + 10:
        return ("Pocas piezas, mucho alcance",
                f"Con el {m['cuota']} % de los anuncios se lleva el {m['cuota_alcance']} % del alcance: "
                "concentra el presupuesto en pocas piezas.")
    if con_alcance and m["cuota"] >= m["cuota_alcance"] + 10:
        return ("Mucho volumen, poco alcance",
                f"Publica el {m['cuota']} % de los anuncios pero reúne el {m['cuota_alcance']} % del alcance: "
                "muchas piezas con poco recorrido cada una.")
    if m["activos"] <= 3:
        return ("Presencia mínima", f"Solo tiene {_plural(m['activos'], 'anuncio activo', 'anuncios activos')}: "
                                    "ahora mismo apenas invierte en Meta.")
    if (m["mediana_dias"] or 0) >= 45:
        return ("Siempre activa", f"La mitad de sus anuncios lleva {m['mediana_dias']} días o más: "
                                  "mantiene campañas de fondo y renueva poco.")
    if m["mediana_dias"] is None:
        return ("Ritmo constante", f"Tiene {_plural(m['activos'], 'anuncio activo', 'anuncios activos')}.")
    return ("Ritmo constante", f"Renueva con regularidad: {_plural(m['nuevos'], 'anuncio nuevo', 'anuncios nuevos')} "
                               f"esta semana y una duración típica de {m['mediana_dias']} días.")


def _posicionamiento(m: dict) -> tuple[str, str] | None:
    """¿Vende precio o vende marca? Por la parte de mensajes con una promesa concreta."""
    co = m.get("con_oferta")
    if co is None:
        return None
    precio = _pct(m["argumentos"].get("Precio", 0), m["n_mensajes"])
    if co >= 50 or precio >= 60:
        return "Vende precio", f"El {co} % de sus mensajes lleva una oferta concreta (precio, descuento o regalo)."
    if co <= 20 and precio <= 30:
        return "Vende marca", (f"Solo el {co} % de sus mensajes incluye una oferta: se apoya en el producto, "
                               "la experiencia o la marca.")
    return "Mixto", f"Combina marca y oferta: el {co} % de sus mensajes lleva una promesa concreta."


def _publico_texto(m: dict) -> str:
    real = m["publico"].get("real")
    tramos = [t for t, _, _ in perfil.TRAMOS_EDAD]
    if real:
        i = max(range(len(tramos)), key=lambda j: real["edades"][j])
        sexo = ""
        if real.get("mujeres") is not None and abs(real["mujeres"] - 50) >= 10:
            mayor = "mujeres" if real["mujeres"] > 50 else "hombres"
            sexo = f", {real[mayor]} % {mayor}"
        return f"Llega sobre todo a gente de {tramos[i]} años ({real['edades'][i]} % de su alcance{sexo})."
    edades = m["publico"]["edades"]
    if not m["publico"]["con_edad"] or any(v is None for v in edades):
        return ""
    adultos = edades[1:]
    if min(adultos) >= 90:
        return "No filtra por edad: apunta a todos los adultos."
    dentro = [tramos[j + 1] for j, v in enumerate(adultos) if v >= 60]
    if dentro:
        desde, hasta = dentro[0].split("-")[0].rstrip("+"), dentro[-1].split("-")[-1]
        return f"Apunta sobre todo a gente de {desde} a {hasta} años." if hasta != "65+" else f"Apunta sobre todo a mayores de {desde}."
    return ""


def _destino_texto(m: dict) -> str:
    d = m.get("destinos") or {}
    if not d.get("con_dato") or not d.get("tipos"):
        return ""
    principal = d["tipos"][0]
    if principal["nombre"] == "App":
        return f"Lleva a descargar su app en el {principal['pct']} % de los anuncios."
    if principal["nombre"] == "Mensajería":
        return f"Lleva a una conversación (WhatsApp o Messenger) en el {principal['pct']} % de los anuncios."
    web = f" ({d['dominios'][0]['nombre']})" if d.get("dominios") else ""
    return f"Lleva a su web{web}." if principal["pct"] >= 90 else f"Lleva a su web{web} en el {principal['pct']} % de los anuncios."


def _aprender(m: dict, estrategia: str) -> str:
    g = _pieza(m)
    if g and (g["dias"] or 0) >= 30:
        return f"Su pieza más vista lleva {g['dias']} días en marcha: «{_cita(g)}». Si la mantiene tanto, le funciona."
    if m.get("distintivo"):
        d = m["distintivo"]
        return (f"Se diferencia por {d['argumento'].lower()}: lo usa en el {d['propio']} % de sus mensajes, "
                f"frente al {d['resto']} % del resto.")
    if estrategia == "Prueba y descarta":
        return "Fíjate en lo que mantiene encendido: es lo que ha sobrevivido a sus propias pruebas."
    if m["ofertas"] and m["ofertas"][0]["mensajes"] >= 2:
        return f"Su gancho más repetido es «{m['ofertas'][0]['texto']}»."
    if g:
        return f"Su mensaje con más alcance abre así: «{_cita(g)}»."
    return ""


def _perfil(m: dict, con_alcance: bool) -> dict:
    estrategia, estrategia_texto = _estrategia(m, con_alcance)
    pos = _posicionamiento(m)
    g = _pieza(m)
    oferta = next((o["texto"] for o in m["ofertas"] if o["mensajes"] >= 2), m["ofertas"][0]["texto"] if m["ofertas"] else "")
    d = m.get("distintivo")
    return {
        "estrategia": estrategia, "estrategia_texto": estrategia_texto,
        "posicionamiento": pos[0] if pos else "", "posicionamiento_texto": pos[1] if pos else "",
        "distintivo": d["argumento"] if d else "",
        "distintivo_texto": (f"Usa {d['argumento'].lower()} en el {d['propio']} % de sus mensajes; el resto, en el {d['resto']} %."
                             if d else ""),
        "oferta": oferta,
        "pieza": {"cita": _cita(g), "alcance": g["alcance"], "dias": g["dias"], "url": g["url"]} if g else None,
        "publico": _publico_texto(m),
        "destino": _destino_texto(m),
        "aprender": _aprender(m, estrategia),
    }


# ----------------------------------------------------------------------------- huecos
_CUENTA_COMO = {
    "Precio": "hable de precio, descuento o ahorro", "Urgencia": "meta prisa con un plazo o plazas limitadas",
    "Novedad": "presente algo nuevo", "Comunidad": "invite a formar parte o cite a otros clientes",
    "Resultados": "prometa un logro o una mejora", "Calidad": "destaque el producto o su calidad",
    "Comodidad": "venda facilidad, rapidez o cercanía", "Confianza": "ofrezca garantías, opiniones o experiencia",
    "Inspiración": "haga soñar con experiencias o momentos", "Testimonio": "ponga a hablar a un cliente o a un creador",
}


_APUESTA = {"Testimonio": "usa testimonios ni creadores", "Inspiración": "hace soñar", "Urgencia": "mete prisa",
            "Novedad": "presenta novedades", "Comunidad": "habla de comunidad", "Resultados": "promete resultados",
            "Calidad": "presume de calidad", "Comodidad": "vende comodidad", "Confianza": "da garantías ni opiniones"}


def _formatos_que_rinden(met: dict, maximo_marcas: int = 99) -> list[dict]:
    """Formatos cuya parte del alcance supera claramente su parte de los mensajes."""
    total = (met.get("sector") or {}).get("formatos", {}).get("total", {})
    salida = [{"nombre": c, **v} for c, v in total.items()
              if v["pct"] >= 3 and v["pct_alcance"] >= max(1.5 * v["pct"], v["pct"] + 8) and v["marcas"] <= maximo_marcas]
    return sorted(salida, key=lambda x: -(x["pct_alcance"] - x["pct"]))


def _huecos(met: dict) -> list[dict]:
    """Lo que casi nadie está haciendo, con la evidencia disponible. No garantiza que funcione."""
    marcas = met["marcas"]
    total = sum(m["n_mensajes"] for m in marcas)
    if len(marcas) < 2 or total < 8:
        return []
    salida = []
    rinde = {x["argumento"]: x for x in met.get("por_argumento", [])}
    defs = met["categorias"]["argumentos"]
    args = Counter({a: 0 for a in defs})
    for m in marcas:
        args.update(m["argumentos"])
    # Argumentos poco usados; primero los que, cuando alguien los usa, llegan lejos
    poco = [(a, n) for a, n in args.items() if _pct(n, total) <= 12 and a != "Precio"]
    poco.sort(key=lambda x: (-(rinde.get(x[0], {}).get("indice") or 0), x[1]))
    for a, n in poco[:2]:
        quien = [m["nombre"] for m in marcas if m["argumentos"].get(a)]
        usan = ("Ninguna de las marcas analizadas lo usa" if not quien else
                f"Solo {quien[0]} lo usa" if len(quien) == 1 else f"Solo {len(quien)} de {len(marcas)} marcas lo usan")
        evidencia = ""
        if (r := rinde.get(a)) and r["indice"] >= 1.2:
            evidencia = (f" Y cuando aparece rinde: esos mensajes alcanzan {str(r['indice']).replace('.', ',')} veces "
                         "más personas al día que la media.")
        salida.append({"titulo": f"{'Nadie' if not quien else 'Casi nadie'} {_APUESTA.get(a, 'apuesta por ' + a.lower())}",
                       "cifra": f"{_pct(n, total)} %",
                       "detalle": f"{usan}. " + (f"Cuenta como {a.lower()} un texto que {_CUENTA_COMO[a]}." if a in _CUENTA_COMO and met['categorias']['fuente'] == 'reglas' else f"{defs[a]}".rstrip('.') + '.') + evidencia,
                       "prueba": f"Un anuncio centrado en {a.lower()} destacaría frente a lo que se está publicando."})

    # Ofertas: si nadie regala ni deja probar, o si casi nadie ofrece nada concreto
    gratis = [m for m in marcas if any(o["tipo"] == "Gratis o regalo" for o in m["ofertas"])]
    if met.get("con_oferta") is not None and met["con_oferta"] <= 25:
        salida.append({"titulo": "Casi nadie promete algo concreto", "cifra": f"{met['con_oferta']} %",
                       "detalle": "De los mensajes incluye un precio, un descuento, un regalo o una condición.",
                       "prueba": "Un mensaje con una promesa concreta y medible frente a otro sin ella."})
    elif met["categorias"]["fuente"] == "reglas" and len(gratis) <= len(marcas) // 4:
        salida.append({"titulo": "Nadie deja probar gratis" if not gratis else "Casi nadie regala nada",
                       "cifra": f"{len(gratis)} de {len(marcas)}",
                       "detalle": "Marcas que ofrecen algo gratis: una prueba, el envío, la primera cuota, un regalo.",
                       "prueba": "Un gancho gratuito pequeño (prueba, envío, primera consulta) bajaría la barrera de entrada."})

    # Formatos que casi nadie usa pero que rinden
    for f in _formatos_que_rinden(met, maximo_marcas=1)[:1]:
        salida.append({"titulo": f"Casi nadie usa «{f['nombre']}»", "cifra": f"{f['pct']} %",
                       "detalle": (f"De los mensajes, pero reúnen el {f['pct_alcance']} % del alcance. "
                                   f"{met['categorias']['formatos'].get(f['nombre'], '')}"),
                       "prueba": f"Probar una pieza con formato «{f['nombre']}» y comparar su alcance con tus anuncios actuales."})

    # Público: mayores de 55 y lenguas cooficiales
    pesos = [(m, m["publico"]) for m in marcas if m["publico"]["con_edad"] and None not in m["publico"]["edades"]]
    if pesos:
        n_ads = sum(p["con_edad"] for _, p in pesos)
        mayores = sum(p["edades"][5] * p["con_edad"] for _, p in pesos) / n_ads
        if mayores <= 50:
            salida.append({"titulo": "Los mayores de 55 quedan fuera", "cifra": f"{round(mayores)} %",
                           "detalle": "De los anuncios incluye a la gente de 55 a 64 años en su segmentación.",
                           "prueba": "Una campaña pensada para mayores de 55, con su propio mensaje, compite con muy poca gente."})
    if met["total_anuncios"] >= 40:
        cooficiales = sum(i["pct"] * m["activos"] for m in marcas for i in m["idiomas"]
                          if i["nombre"] in ("Catalán", "Gallego", "Euskera")) / 100
        if _pct(cooficiales, met["total_anuncios"]) <= 3:
            salida.append({"titulo": "Nadie habla en catalán, gallego o euskera",
                           "cifra": f"{_pct(cooficiales, met['total_anuncios'])} %",
                           "detalle": "De los anuncios está escrito en una lengua cooficial.",
                           "prueba": "Versionar los anuncios principales en catalán para Cataluña y Baleares y medir la diferencia."})

    # Formato: preguntas en el texto
    con_texto = sum(m["redaccion"]["con_texto"] for m in marcas)
    preguntas = sum(m["redaccion"]["pregunta"] * m["redaccion"]["con_texto"] for m in marcas) / 100
    if con_texto >= 15 and _pct(preguntas, con_texto) <= 8:
        salida.append({"titulo": "Nadie pregunta", "cifra": f"{_pct(preguntas, con_texto)} %",
                       "detalle": "De los mensajes abre o incluye una pregunta al lector.",
                       "prueba": "Abrir con una pregunta sobre el problema del cliente en lugar de con la oferta."})
    return salida[:4]


# ----------------------------------------------------------------------------- hallazgos
def _hallazgos(met: dict) -> list[dict]:
    """Los datos que merece la pena saber, cada uno con su cifra y lo que significa."""
    marcas = met["marcas"]
    con_alcance = met.get("alcance_total", 0) > 0
    salida = []

    def dato(titulo, cifra, detalle):
        salida.append({"titulo": titulo, "cifra": cifra, "detalle": detalle})

    sector = met.get("sector") or {}
    prod = sector.get("productos", {}).get("total", {})
    if prod and con_alcance:
        nombre, v = max(prod.items(), key=lambda x: x[1]["pct_alcance"])
        if v["pct_alcance"] >= 25:
            dato("Lo que más se anuncia", nombre,
                 f"Reúne el {v['pct_alcance']} % del alcance y el {v['pct']} % de los mensajes; lo anuncian "
                 f"{v['marcas']} de las {len(marcas)} marcas.")
    rinden = _formatos_que_rinden(met)
    if rinden and con_alcance:
        f = rinden[0]
        dato("El formato que más alcance trae", f["nombre"],
             f"Es el {f['pct']} % de los mensajes pero reúne el {f['pct_alcance']} % del alcance.")

    # Quién empuja ahora (alcance de lo lanzado en el último mes)
    if con_alcance and met.get("alcance_30d") and len(marcas) >= 2:
        empuja = max(marcas, key=lambda m: m["cuota_alcance_30d"])
        if empuja is not marcas[0] and empuja["cuota_alcance_30d"] >= empuja["cuota_alcance"] + 8:
            dato("Quién gana terreno", empuja["nombre"],
                 f"Del alcance de lo lanzado en los últimos 30 días, el {empuja['cuota_alcance_30d']} % es suyo, "
                 f"frente al {empuja['cuota_alcance']} % del acumulado. {marcas[0]['nombre']} lidera por lo que ya tenía en marcha.")
    # Lanzamientos
    if met["nuevos"]:
        lanzadora = max(marcas, key=lambda m: m["nuevos"])
        if met.get("historial"):
            antes, ahora = met["nuevos_anterior"], met.get("lanzados_semana") or met["nuevos"]
            cambio = ahora - antes
            comparado = "lo mismo que" if not cambio else f"{abs(cambio)} {'más' if cambio > 0 else 'menos'} que"
            detalle = f"Son {comparado} la semana anterior ({antes}). Quien más lanza es {lanzadora['nombre']}, con {lanzadora['nuevos']}."
            dato("Anuncios lanzados esta semana", str(ahora), detalle)
        else:
            dato("Anuncios lanzados esta semana", str(met["nuevos"]),
                 f"Quien más lanza es {lanzadora['nombre']}, con {lanzadora['nuevos']} "
                 f"({_pct(lanzadora['nuevos'], met['nuevos'])} % de los nuevos).")
    # El argumento que más rinde
    rinde = [x for x in met.get("por_argumento", []) if x["marcas"] >= 2 and x["mensajes"] >= 4]
    if rinde and rinde[0]["indice"] >= 1.4:
        r = rinde[0]
        veces = str(r["indice"]).replace(".", ",")
        dato("El argumento que más alcance trae", r["argumento"],
             f"Los mensajes que lo usan llegan a {veces} veces más personas al día que la media "
             f"({r['mensajes']} mensajes de {r['marcas']} marcas). Correlación, no garantía.")
    else:
        total_mensajes = sum(m["n_mensajes"] for m in marcas)
        args = Counter()
        for m in marcas:
            args.update(m["argumentos"])
        if total_mensajes and args and args.most_common(1)[0][1]:
            arg, n = args.most_common(1)[0]
            dato("La promesa más repetida" if met["categorias"]["fuente"] == "ia" else "El argumento más repetido", arg,
                 f"{met['categorias']['argumentos'].get(arg, '').rstrip('.')}. Aparece en {_pct(n, total_mensajes)} de cada 100 mensajes.")
    # Precio frente a marca
    pos = [m for m in marcas if m.get("con_oferta") is not None and m["n_mensajes"] >= 3]
    if len(pos) >= 2:
        alta, baja = max(pos, key=lambda m: m["con_oferta"]), min(pos, key=lambda m: m["con_oferta"])
        if alta["con_oferta"] - baja["con_oferta"] >= 30:
            dato("Dos maneras de vender", f"{alta['con_oferta']} % / {baja['con_oferta']} %",
                 f"{alta['nombre']} pone una oferta en el {alta['con_oferta']} % de sus mensajes; "
                 f"{baja['nombre']}, solo en el {baja['con_oferta']} %: vende marca, no precio.")
    # Oferta compartida (solo si de verdad se repite)
    usan = Counter(o for m in marcas for o in {o["texto"] for o in m["ofertas"] if o["tipo"] != "Precio"})
    if usan:
        oferta, n = usan.most_common(1)[0]
        if n >= 3 or (n >= 2 and 2 * n >= len(marcas)):
            dato("La oferta más compartida", oferta, f"La usan {n} de las {len(marcas)} marcas: ya no diferencia a nadie.")
    # Prueba y descarta
    probadoras = [m for m in marcas if (m.get("historial") or {}).get("apagados_rapido") is not None]
    if probadoras:
        m = max(probadoras, key=lambda x: x["historial"]["apagados_rapido"])
        if m["historial"]["apagados_rapido"] >= 30:
            dato("Quién prueba más", f"{m['historial']['apagados_rapido']} %",
                 f"Es la parte de los anuncios de {m['nombre']} que se apagó en menos de una semana: prueba muchas "
                 "versiones y deja vivas las que funcionan.")
    # Duración
    record = max((m for m in marcas if m["max_dias"] is not None), key=lambda m: m["max_dias"], default=None)
    if record and met["mediana_dias"] is not None:
        dato("Cuánto aguanta un anuncio", f"{met['mediana_dias']} días",
             f"La mitad lleva más de ese tiempo. El récord es de {record['nombre']}: {record['max_dias']} días.")
    # Concentración (con mensajes suficientes)
    concentradas = [m for m in marcas if m.get("concentracion") is not None and m["alcance"]]
    if concentradas:
        m = max(concentradas, key=lambda x: x["concentracion"])
        if m["concentracion"] >= 60:
            dato("Quién se la juega a pocas piezas", f"{m['concentracion']} %",
                 f"Del alcance de {m['nombre']} sale de 3 de sus {m['n_mensajes']} mensajes. Merece la pena leerlos.")
    return salida[:6]


# ----------------------------------------------------------------------------- resumen y recomendaciones
def _resumen(met: dict, huecos: list[dict]) -> list[dict]:
    """Lo esencial en 30 segundos: quién manda, quién se mueve, cómo se vende y qué mirar."""
    marcas = met["marcas"]
    n = len(marcas)
    con_alcance = met.get("alcance_total", 0) > 0
    salida = []

    def punto(titulo, texto):
        salida.append({"titulo": titulo, "texto": texto})

    lider = marcas[0]
    if n >= 2 and con_alcance:
        seg = marcas[1]
        if lider["cuota_alcance"] >= 40:
            punto(f"{lider['nombre']} domina la atención",
                  f"Se lleva el {lider['cuota_alcance']} % del alcance de las {n} marcas analizadas; "
                  f"la siguiente, {seg['nombre']}, el {seg['cuota_alcance']} %.")
        elif lider["cuota_alcance"] - seg["cuota_alcance"] <= 8:
            punto(f"Duelo entre {lider['nombre']} y {seg['nombre']}",
                  f"Tienen el {lider['cuota_alcance']} % y el {seg['cuota_alcance']} % del alcance. Nadie domina.")
        else:
            punto(f"{lider['nombre']} lidera, sin dominar",
                  f"Tiene el {lider['cuota_alcance']} % del alcance, por delante de {seg['nombre']} ({seg['cuota_alcance']} %).")
    elif n >= 2:
        publica = max(marcas, key=lambda m: m["activos"])
        punto(f"{publica['nombre']} es quien más publica", f"Tiene el {publica['cuota']} % de los anuncios activos.")

    if n >= 2 and con_alcance and met.get("alcance_30d"):
        empuja = max(marcas, key=lambda m: m["cuota_alcance_30d"])
        if empuja is not lider and empuja["cuota_alcance_30d"] >= empuja["cuota_alcance"] + 8:
            punto(f"{empuja['nombre']} gana terreno",
                  f"De lo lanzado en el último mes, el {empuja['cuota_alcance_30d']} % del alcance es suyo: "
                  f"está invirtiendo ahora más que nadie.")
    if len(salida) < 2 and met["nuevos"]:
        lanzadora = max(marcas, key=lambda m: m["nuevos"])
        if lanzadora["nuevos"] >= 3:
            punto(f"{lanzadora['nombre']} es quien más se mueve",
                  f"Ha lanzado {lanzadora['nuevos']} de los {met['nuevos']} anuncios nuevos de la última semana.")

    co = met.get("con_oferta")
    if co is not None:
        args = Counter()
        for m in marcas:
            args.update(m["argumentos"])
        arg = args.most_common(1)[0][0] if args and args.most_common(1)[0][1] else None
        modo = ("Se compite con ofertas" if co >= 50 else "Se compite con marca, no con precio" if co <= 20
                else "Mitad marca, mitad oferta")
        extra = f" El argumento más usado es {arg.lower()}." if arg else ""
        punto(modo, f"El {co} % de los mensajes lleva una promesa concreta (precio, descuento, regalo o condición).{extra}")

    top = (met.get("top_mensajes") or {}).get("alcance") or []
    if top and con_alcance:
        t = top[0]
        punto("La pieza que hay que mirar",
              f"La más vista es de {t['marca']}: «{_frase(t["titulo"] if len(t["titulo"]) > 25 or not t["texto"] else t["texto"]).rstrip(".")}». "
              f"Ha llegado a {_personas(t['alcance'])} en {_plural(t['dias'] or 0, 'día', 'días')}.")
    if huecos:
        punto("Dónde hay hueco", f"{huecos[0]['titulo']}. {huecos[0]['prueba']}")
    return salida[:5]


def _recomendaciones(met: dict, huecos: list[dict]) -> list[dict]:
    """Qué haría alguien que compite aquí. Cada una sale de un dato del informe."""
    marcas = met["marcas"]
    salida = []

    def rec(titulo, texto):
        salida.append({"titulo": titulo, "texto": texto})

    empuje = (met.get("top_mensajes") or {}).get("empuje") or []
    if empuje and empuje[0]["alcance_dia"]:
        t = empuje[0]
        rec("Estudia lo que está funcionando este mes",
            f"«{_frase(t["titulo"] if len(t["titulo"]) > 25 or not t["texto"] else t["texto"]).rstrip(".")}», de {t['marca']}, "
            f"es lo lanzado en los últimos 30 días que más gente alcanza cada día (unas {_personas(t['alcance_dia'])}). "
            "Mira qué promete y cómo lo dice antes de preparar tu próxima campaña.")

    rinde = [x for x in met.get("por_argumento", []) if x["mensajes"] >= 3]
    co = met.get("con_oferta")
    if co is not None and co >= 50:
        mejor = next((x for x in rinde if x["argumento"] != "Precio" and x["indice"] >= 1.1), None)
        alternativa = f" Los mensajes con {mejor['argumento'].lower()} alcanzan más gente al día que la media." if mejor else ""
        rec("Diferénciate fuera del precio",
            f"El {co} % de los mensajes del mercado compite con ofertas: otro descuento se pierde entre los demás.{alternativa}")
    elif co is not None and co <= 25:
        rec("Prueba una promesa concreta",
            f"Solo el {co} % de los mensajes lleva una oferta. Un precio claro, una prueba gratis o un envío gratis "
            "destacarían en un mercado que habla sobre todo de marca.")
    elif rinde and rinde[0]["indice"] >= 1.3:
        r = rinde[0]
        rec(f"Apóyate en {r['argumento'].lower()}",
            f"Los mensajes que lo usan alcanzan {str(r['indice']).replace('.', ',')} veces más personas al día que la media. "
            "Es una correlación, no una garantía: pruébalo frente a tu mensaje actual.")

    semanas = (sum(sum(m["historial"]["semanas"]) for m in marcas) if met.get("historial")
               else sum(sum(m["semanas"]) for m in marcas))
    por_semana = semanas / 12 / max(len(marcas), 1)
    if marcas and met["mediana_dias"] is not None:
        apagan = [m["historial"]["apagados_rapido"] for m in marcas
                  if (m.get("historial") or {}).get("apagados_rapido") is not None]
        extra = f" y apaga en menos de una semana el {round(sum(apagan) / len(apagan))} % de lo que lanza" if apagan else ""
        rec("Usa su ritmo como referencia",
            f"La marca media lanza unos {max(1, round(por_semana))} anuncios a la semana{extra}; la mitad de los anuncios "
            f"activos lleva más de {met['mediana_dias']} días. Renueva al menos a ese ritmo para no quedarte atrás.")
    if huecos:
        rec("Ocupa el hueco más claro", f"{huecos[0]['titulo']}. {huecos[0]['prueba']}")
    return salida[:5]


def _por_reglas(sol: Solicitud, met: dict) -> dict:
    marcas = met["marcas"]
    con_alcance = met.get("alcance_total", 0) > 0
    por_marca = {}
    for m in marcas:
        p = _perfil(m, con_alcance)
        top = [a for a, n in Counter(m["argumentos"]).most_common(3) if n]
        por_marca[m["page_id"]] = {
            "angulos": top,
            "ofertas": [o["texto"] for o in m["ofertas"][:4]],
            "tono": "",
            "conclusion": " ".join(x for x in (p["estrategia_texto"], p["aprender"]) if x),
            **p,
        }
    cabecera = titulares.portada(met, f"{sol.industria}|{sol.id}|{met['fecha_ref']}")
    huecos = _huecos(met)
    resumen = _resumen(met, huecos)
    return _sin_partir({
        "fuente": "reglas", "titular": cabecera["titular"], "subtitulo": cabecera["subtitulo"],
        "portada": cabecera, "resumen": resumen, "hallazgos": _hallazgos(met), "huecos": huecos,
        "recomendaciones": _recomendaciones(met, huecos),
        "tendencias": [{"titulo": r["titulo"], "detalle": r["texto"]} for r in resumen[:3]],
        "marcas": por_marca})


def _sin_partir(valor):
    """«42 %» no se parte en dos líneas: espacio de no separación en todos los textos."""
    if isinstance(valor, str):
        return valor.replace(" %", " %")
    if isinstance(valor, list):
        return [_sin_partir(v) for v in valor]
    if isinstance(valor, dict):
        # los textos de los anuncios se dejan tal cual
        return {k: v if k in ("cita", "url") else _sin_partir(v) for k, v in valor.items()}
    return valor


# ----------------------------------------------------------------------------- Claude
_TEXTO = {"type": "string"}
_PUNTOS = {"type": "array", "items": {
    "type": "object", "properties": {"titulo": _TEXTO, "texto": _TEXTO},
    "required": ["titulo", "texto"], "additionalProperties": False}}
_TITULOS = ("intro", "atencion", "ritmo", "sector", "mensajes", "publico", "conclusiones")
ESQUEMA = {
    "type": "object",
    "properties": {
        "titular": _TEXTO,
        "subtitulo": _TEXTO,
        "resumen": _PUNTOS,
        "recomendaciones": _PUNTOS,
        "titulos": {"type": "object", "properties": {k: _TEXTO for k in _TITULOS},
                    "required": list(_TITULOS), "additionalProperties": False},
        "carta": _TEXTO,
        "marcas": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "page_id": _TEXTO,
                "angulos": {"type": "array", "items": _TEXTO},
                "tono": _TEXTO,
                "estrategia_texto": _TEXTO,
                "posicionamiento_texto": _TEXTO,
                "aprender": _TEXTO,
                "conclusion": _TEXTO,
            },
            "required": ["page_id", "angulos", "tono", "estrategia_texto", "posicionamiento_texto", "aprender", "conclusion"],
            "additionalProperties": False}},
    },
    "required": ["titular", "subtitulo", "resumen", "recomendaciones", "titulos", "carta", "marcas"],
    "additionalProperties": False,
}

SISTEMA = """Eres analista sénior de publicidad digital. Escribes informes de competencia para personas que no saben usar la Biblioteca de anuncios de Meta: dueños de negocio y responsables de marketing que quieren saber qué hace su competencia y qué deberían hacer ellos.

Recibes métricas YA calculadas, un borrador escrito con reglas y los textos de los anuncios. Tu trabajo es leer los textos y convertir los datos en conclusiones claras y útiles.

Reglas de contenido:
- Usa SOLO cifras que aparezcan en los datos, escritas igual (porcentajes enteros, días, número de anuncios). No calcules cifras nuevas, no redondees de otra manera, no estimes gasto. Un texto con una cifra que no esté en los datos se descarta.
- Cada afirmación debe poder comprobarse en los textos o las métricas. Si algo no se puede saber, no lo digas.
- Habla siempre de "las marcas analizadas", nunca de "todo el sector".
- "alcance" es la suma de personas a las que ha llegado cada anuncio desde que empezó (repite personas, no es gasto). Para presencia usa el alcance; "alcance_dia" indica quién empuja ahora.
- Lee los textos: identifica la propuesta de valor de cada marca, sus promesas, su formato (creadores, testimonios, catálogo, destinos, producto) y su tono. Eso es lo que más valor aporta y lo que las reglas no saben hacer.

Reglas de estilo:
- Español de España, frases cortas, concretas y sin jerga. Nada de "en un panorama", "cabe destacar", "sinergias", "estrategia omnicanal".
- Escribe para alguien que decide: qué pasa, por qué importa, qué haría yo.

Campos:
- "titular": la historia más llamativa, en menos de 10 palabras, con nombre de marca si procede. Puede ser afirmación, contraste o pregunta.
- "subtitulo": una o dos frases con el dato que lo respalda.
- "resumen": de 3 a 5 puntos (título de pocas palabras + una o dos frases). Quién manda, quién se mueve, cómo se vende en este mercado, qué pieza mirar y dónde hay hueco.
- "recomendaciones": de 3 a 5 acciones concretas para alguien que compite aquí, cada una apoyada en un dato o en un texto de los anuncios.
- Por marca: "estrategia_texto" (cómo invierte, una frase con dato), "posicionamiento_texto" (qué vende y cómo lo dice, apoyado en sus textos), "aprender" (qué copiar o evitar de ella, una frase), "conclusion" (dos frases para su ficha), "angulos" (1 a 3, elegidos entre las propuestas de "categorias.argumentos"), "tono" (dos o tres palabras).
- "titulos": el título de cada apartado del informe, escrito para ESTE sector y ESTOS datos. "intro" (la introducción), "atencion" (quién se lleva el alcance), "ritmo" (quién lanza anuncios ahora), "sector" (qué se vende y cómo se cuenta), "mensajes" (qué mensajes llegan más lejos), "publico" (a quién llegan), "conclusiones". Cada uno de 3 a 9 palabras, que diga lo que se descubre en ese apartado (no la pregunta genérica) y con el vocabulario del sector. Varía la forma: afirmación, contraste, nombre de marca, una imagen concreta. Nunca dos títulos con la misma estructura. Si no hay datos para un apartado, deja "".
- "carta": la nota personal que abre el email con el informe, de 2 a 4 frases, de tú, cálida y concreta: qué se ha analizado y lo más interesante que se ha encontrado en este sector. Sin saludo ni firma (los pone el email) y sin frases hechas de marketing.
- Incluye todas las marcas recibidas, con su page_id."""


def _datos_para_claude(sol: Solicitud, met: dict, base: dict) -> dict:
    def msj(g):
        return {"titulo": g["titulo"][:150], "texto": g["texto"][:500], "alcance": g["alcance"],
                "alcance_dia": g["alcance_dia"], "dias": g["dias"], "copias": g["copias"],
                "ofertas": [o[1] for o in g["ofertas"]], "argumentos": g["argumentos"]}

    marcas = []
    for m in met["marcas"]:
        con_texto = [g for g in m["mensajes"] if not g.get("sin_texto")]
        elegidos = con_texto[:15] + [g for g in sorted(con_texto, key=lambda g: -(g["dias"] or 0))[:5] if g not in con_texto[:15]]
        p = base["marcas"][m["page_id"]]
        marcas.append({
            "page_id": m["page_id"], "nombre": m["nombre"], "anuncios_activos": m["activos"],
            "cuota_anuncios_pct": m["cuota"], "alcance": m["alcance"], "cuota_alcance_pct": m["cuota_alcance"],
            "cuota_alcance_ultimo_mes_pct": m["cuota_alcance_30d"], "nuevos_7_dias": m["nuevos"],
            "mediana_dias_activo": m["mediana_dias"], "max_dias_activo": m["max_dias"], "mensajes_distintos": m["n_mensajes"],
            "mensajes_con_oferta_pct": m["con_oferta"], "anuncios_sin_texto_pct": m["sin_texto"],
            "argumentos_mensajes": {a: n for a, n in m["argumentos"].items() if n},
            "ofertas": [{"oferta": o["texto"], "mensajes": o["mensajes"]} for o in m["ofertas"][:8]],
            "historial_12_semanas": m.get("historial"), "plataformas": m["plataformas"],
            "borrador": {k: p.get(k) for k in ("estrategia", "estrategia_texto", "posicionamiento", "posicionamiento_texto",
                                                "distintivo_texto", "publico", "destino", "aprender")},
            "mensajes": [msj(g) for g in elegidos],
        })
    return {
        "sector": sol.industria, "pais": sol.nombre_pais, "fecha": met["fecha_ref"],
        "totales": {k: met.get(k) for k in ("total_anuncios", "n_marcas", "alcance_total", "nuevos", "nuevos_anterior",
                                             "mediana_dias", "con_oferta", "plataformas", "historial")},
        "rendimiento_por_argumento": met.get("por_argumento"),
        "categorias": met.get("categorias"),
        "mapa_del_sector": met.get("sector"),
        "borrador": {k: base[k] for k in ("titular", "subtitulo", "resumen", "hallazgos", "huecos", "recomendaciones")},
        "marcas": marcas,
    }


_RE_CIFRA = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?")


def _valor(cifra: str) -> float:
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", cifra):
        cifra = cifra.replace(".", "")
    return float(cifra.replace(",", "."))


def _cifras_permitidas(datos) -> set[float]:
    """Todas las cifras que aparecen en los datos, también en millones y miles redondeados."""
    permitidas = {float(i) for i in range(13)}
    for c in _RE_CIFRA.findall(json.dumps(datos, ensure_ascii=False)):
        v = _valor(c) if "," in c or re.fullmatch(r"\d{1,3}(?:\.\d{3})+", c) else float(c)
        permitidas.add(v)
        if v >= 10_000:
            permitidas |= {round(v / 1e6, 1), float(round(v / 1e6)), float(round(v / 1000)), float(round(v, -3))}
    return permitidas


def _comprobado(texto: str, permitidas: set[float]) -> bool:
    return all(_valor(c) in permitidas for c in _RE_CIFRA.findall(texto or ""))


def _por_claude(sol: Solicitud, met: dict, base: dict) -> dict:
    import anthropic

    datos = _datos_para_claude(sol, met, base)
    client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model=MODELO,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # si el modelo rechaza la petición, la API la reintenta en otro modelo
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": ESQUEMA}},
        system=SISTEMA,
        messages=[{"role": "user", "content": "Datos del informe (JSON):\n" + json.dumps(datos, ensure_ascii=False)}],
    )
    if resp.stop_reason != "end_turn":
        raise RuntimeError(f"Respuesta incompleta de Claude (stop_reason={resp.stop_reason})")
    salida = json.loads("".join(b.text for b in resp.content if b.type == "text"))
    salida["_permitidas"] = _cifras_permitidas(datos)
    salida["_nombres"] = list(met["categorias"]["argumentos"])
    return salida


def _fusionar(base: dict, ia: dict) -> dict:
    """Las cifras, el diseño y los huecos los pone el código; de Claude solo entra texto comprobado."""
    permitidas = ia.pop("_permitidas")
    nombres = ia.pop("_nombres")
    descartes = 0

    def vale(*textos):
        nonlocal descartes
        ok = all(_comprobado(t, permitidas) for t in textos)
        descartes += not ok
        return ok

    salida = dict(base)
    salida["fuente"] = "claude"
    if vale(ia["titular"], ia["subtitulo"]):
        salida["titular"], salida["subtitulo"] = ia["titular"], ia["subtitulo"]
        salida["portada"] = base["portada"] | {"titular": ia["titular"], "subtitulo": ia["subtitulo"]}
    for clave in ("resumen", "recomendaciones"):
        puntos = [p for p in ia[clave] if vale(p["titulo"], p["texto"])]
        if len(puntos) >= 3:
            salida[clave] = puntos[:5]
    salida["tendencias"] = [{"titulo": r["titulo"], "detalle": r["texto"]} for r in salida["resumen"][:3]]
    salida["titulos"] = {k: " ".join(v.split())[:80] for k, v in ia.get("titulos", {}).items() if v and vale(v)}
    if ia.get("carta") and vale(ia["carta"]):
        salida["carta"] = ia["carta"]
    marcas = {pid: dict(a) for pid, a in base["marcas"].items()}
    for m in ia["marcas"]:
        actual = marcas.get(m["page_id"])
        if actual is None:
            continue
        actual["angulos"] = [a for a in m["angulos"] if a in nombres][:3] or actual["angulos"]
        actual["tono"] = m["tono"]
        for campo in ("estrategia_texto", "posicionamiento_texto", "aprender", "conclusion"):
            if m[campo] and vale(m[campo]):
                actual[campo] = m[campo]
    salida["marcas"] = marcas
    if descartes:
        print(f"[analisis] {descartes} textos de Claude descartados por cifras que no están en los datos", file=sys.stderr)
    return _sin_partir(salida)


def analizar(sol: Solicitud, met: dict, usar_ia: bool | None = None) -> dict:
    """Devuelve titular, resumen, hallazgos, huecos, recomendaciones y el perfil de cada marca."""
    base = None
    try:
        from . import experto
        base = experto.analizar(sol, met) or None
    except Exception as e:  # un fallo del motor experto no deja al cliente sin informe
        import traceback
        print(f"[analisis] motor experto no disponible ({type(e).__name__}: {e}). Uso reglas básicas.", file=sys.stderr)
        traceback.print_exc()
    base = base or _por_reglas(sol, met)
    if usar_ia is None:
        usar_ia = bool(os.environ.get("ANTHROPIC_API_KEY"))
    if not usar_ia or not met["marcas"]:
        return base
    try:
        ia = _por_claude(sol, met, base)
        return _fusionar(base, ia)
    except Exception as e:  # sin conexión, sin saldo, rechazo… el informe sale igual, con reglas
        print(f"[analisis] Claude no disponible ({type(e).__name__}: {e}). Uso reglas.", file=sys.stderr)
        return base
