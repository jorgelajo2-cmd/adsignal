"""
Los NÚMEROS del informe. Se calculan con código, nunca con IA, para que sean exactos
y se puedan comprobar.

Definiciones (aparecen también en el informe):
- Activo: el anuncio se está publicando en el país en la fecha del informe.
- Nuevo: empezó a publicarse en los últimos 7 días (hoy incluido).
- Días activo: días desde que empezó a publicarse hasta la fecha del informe.
  Si una marca mantiene un anuncio muchas semanas, suele ser porque le funciona.
- Cuota de anuncios: % de los anuncios activos del informe que son de esa marca.
- Alcance: suma de las personas de la UE a las que ha llegado cada anuncio desde que empezó
  (dato de Meta). Si alguien ve dos anuncios, cuenta dos veces. No es gasto.
- Mensaje: un texto distinto. Varios anuncios con el mismo texto son un solo mensaje.

Los anuncios que buscan personal no son publicidad para clientes: se apartan y se cuenta cuántos.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date
from statistics import median

from . import lectura, perfil

NOMBRES_PLATAFORMA = {
    "facebook": "Facebook", "instagram": "Instagram", "messenger": "Messenger",
    "audience_network": "Audience Network", "threads": "Threads", "whatsapp": "WhatsApp",
}
DIAS_NUEVO = 7
SEMANAS = 12
MAX_MENSAJES = 80  # por marca, en el explorador del informe
TRAMOS = (("Menos de 1 semana", 0, 6), ("1 a 4 semanas", 7, 29), ("1 a 3 meses", 30, 89), ("3 meses o más", 90, 10**6))
_RE_HUECO = re.compile(r"\{\{[^{}]*\}\}")


def _fecha(valor) -> date | None:
    if not valor:
        return None
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None


def _unir(valores, separador: str = " ") -> str:
    # Un carrusel repite el mismo texto en cada tarjeta: se cuenta una vez
    distintos = dict.fromkeys(v.strip() for v in valores or [] if v)
    # Los anuncios de catálogo traen huecos sin rellenar, como {{product.name}}
    texto = _RE_HUECO.sub("", separador.join(distintos))
    return re.sub(r"[ \t]{2,}", " ", texto).strip()


def _texto(ad: dict) -> str:
    return _unir(ad.get("ad_creative_bodies"))


def _titulo(ad: dict) -> str:
    return _unir(list(dict.fromkeys(ad.get("ad_creative_link_titles") or []))[:3], " · ")


def es_de_empleo(ad: dict) -> bool:
    return lectura.es_oferta_de_empleo(f"{_titulo(ad)}\n{_texto(ad)}")


def _pct(parte: float, total: float) -> int:
    return round(100 * parte / total) if total else 0


def _reparto(contador: Counter, total: int) -> list[dict]:
    return [
        {"nombre": NOMBRES_PLATAFORMA.get(k, k.replace("_", " ").title()), "pct": round(100 * v / total)}
        for k, v in contador.most_common()
    ] if total else []


def _clave(texto: str, titulo: str) -> str:
    """Dos textos que solo cambian en emojis, signos, mayúsculas o espacios son el mismo mensaje."""
    base = re.sub(r"https?://\S+", " ", lectura.normalizar(texto or titulo or ""))
    return " ".join(re.findall(r"[a-z0-9ñ]+", base))


def _mensajes(ads: list[dict], fecha_ref: date) -> list[dict]:
    """Agrupa los anuncios por texto: un mensaje con sus copias, alcance, plataformas y lectura."""
    grupos: dict[str, dict] = {}
    for ad in ads:
        texto, titulo = _texto(ad), _titulo(ad)
        clave = _clave(texto, titulo)
        inicio = _fecha(ad.get("ad_delivery_start_time"))
        dias = max((fecha_ref - inicio).days, 0) if inicio else None
        alcance = int(ad.get("eu_total_reach") or 0)
        g = grupos.setdefault(clave, {"texto": texto, "titulos": {}, "copias": 0, "alcance": 0, "dias": None,
                                      "dias_reciente": None, "plataformas": {}, "semanas": set(), "url": "",
                                      "_mejor": -1})
        g["copias"] += 1
        g["alcance"] += alcance
        if dias is not None and dias < 7 * SEMANAS:  # en qué semanas empezó alguna copia (11 = la actual)
            g["semanas"].add(SEMANAS - 1 - dias // 7)
        if titulo:
            g["titulos"][titulo] = None
        if dias is not None:
            g["dias"] = dias if g["dias"] is None else max(g["dias"], dias)
            g["dias_reciente"] = dias if g["dias_reciente"] is None else min(g["dias_reciente"], dias)
        for p in ad.get("publisher_platforms") or []:
            g["plataformas"][NOMBRES_PLATAFORMA.get(p, p.replace("_", " ").title())] = None
        if alcance > g["_mejor"]:  # se enlaza la copia que más lejos ha llegado
            g["_mejor"], g["url"] = alcance, ad.get("ad_snapshot_url", "")

    salida = []
    for g in grupos.values():
        titulo = " · ".join(list(g.pop("titulos"))[:3])
        g.pop("_mejor")
        completo = f"{titulo}\n{g['texto']}"
        salida.append({
            **g, "titulo": titulo, "plataformas": list(g["plataformas"]), "semanas": sorted(g["semanas"]),
            "sin_texto": not (g["texto"] or titulo),
            # alcance por día en marcha: separa lo que empuja ahora de lo que solo acumula antigüedad
            "alcance_dia": round(g["alcance"] / max(g["dias"] or 0, 1)),
            "nuevo": g["dias_reciente"] is not None and g["dias_reciente"] < DIAS_NUEVO,
            "argumentos": lectura.argumentos(completo),
            "ofertas": [list(o) for o in lectura.ofertas(completo)],
        })
    _quitar_menciones_de_precio(salida)
    salida.sort(key=lambda g: (-g["alcance"], -(g["dias"] or 0)))
    return salida


def _quitar_menciones_de_precio(mensajes: list[dict]) -> None:
    """«Comer con menú por 20 €» o «el vuelo sube 60 €» no son ofertas de la marca. Un importe
    suelto cuenta solo si la marca lo repite en otro mensaje o lo pone en el titular."""
    usos = Counter(etiqueta for g in mensajes for tipo, etiqueta in g["ofertas"] if lectura.precio_suelto(tipo, etiqueta))
    for g in mensajes:
        en_titular = {etiqueta for _, etiqueta in lectura.ofertas(g["titulo"])}
        g["ofertas"] = [[t, e] for t, e in g["ofertas"]
                        if not lectura.precio_suelto(t, e) or usos[e] >= 2 or e in en_titular]


def _recortar(mensajes: list[dict]) -> list[dict]:
    """Los de más alcance, sin perder los más duraderos ni los más recientes."""
    if len(mensajes) <= MAX_MENSAJES:
        return mensajes
    elegidos = mensajes[:MAX_MENSAJES - 20]
    resto = mensajes[MAX_MENSAJES - 20:]
    elegidos += sorted(resto, key=lambda g: -(g["dias"] or 0))[:10]
    resto = [g for g in resto if g not in elegidos]
    elegidos += sorted(resto, key=lambda g: g["dias_reciente"] if g["dias_reciente"] is not None else 10**6)[:10]
    return sorted(elegidos, key=lambda g: (-g["alcance"], -(g["dias"] or 0)))


def _historial(registros: list[dict], fecha_ref: date) -> dict | None:
    """
    Con TODOS los anuncios de las últimas 12 semanas (también los que ya se apagaron):
    lanzamientos reales por semana y cuántos se apagan enseguida. Sin esto, comparar semanas
    engaña: las antiguas solo conservan los anuncios que sobrevivieron.
    """
    if not registros:
        return None
    semanas, duraciones, rapidos, evaluables = [0] * SEMANAS, [], 0, 0
    for r in registros:
        inicio, fin = _fecha(r.get("inicio")), _fecha(r.get("fin"))
        if not inicio:
            continue
        d = (fecha_ref - inicio).days
        if 0 <= d < 7 * SEMANAS:
            semanas[SEMANAS - 1 - d // 7] += 1
        if fin and fin <= fecha_ref:
            duraciones.append(max((fin - inicio).days, 0))
        if 14 <= d < 7 * SEMANAS:  # ya ha tenido tiempo de demostrar si se queda
            evaluables += 1
            rapidos += bool(fin and (fin - inicio).days < 7)
    return {
        "semanas": semanas,
        "semana": semanas[-1],
        "anterior": semanas[-2],
        "lanzados_12s": sum(semanas),
        "apagados_rapido": _pct(rapidos, evaluables) if evaluables >= 5 else None,
        "vida_mediana_apagados": round(median(duraciones)) if len(duraciones) >= 5 else None,
    }


def _alcance_por_argumento(marcas: list[dict], nombres) -> list[dict]:
    """
    Qué argumentos acompañan a los mensajes que más gente alcanzan cada día. Es una correlación,
    no una prueba (influyen presupuesto y marca), pero orienta qué ángulos merece la pena probar.
    """
    mensajes = [g for m in marcas for g in m["mensajes"] if not g["sin_texto"] and g["alcance"]]
    if len(mensajes) < 12:
        return []
    media = sum(g["alcance_dia"] for g in mensajes) / len(mensajes)
    salida = []
    for a in nombres:
        con = [g for g in mensajes if a in g["argumentos"]]
        marcas_con = {m["page_id"] for m in marcas for g in m["mensajes"] if a in g["argumentos"]}
        if len(con) < 3 or not media:
            continue
        salida.append({"argumento": a, "mensajes": len(con), "marcas": len(marcas_con),
                       "indice": round(sum(g["alcance_dia"] for g in con) / len(con) / media, 2)})
    return sorted(salida, key=lambda x: -x["indice"])


def calcular(anuncios: list[dict], fecha_ref: date, apartar_empleo: bool = True,
             historial: dict[str, list[dict]] | None = None, pais: str = "ES") -> dict:
    de_empleo = [ad for ad in anuncios if apartar_empleo and es_de_empleo(ad)]
    if len(de_empleo) < len(anuncios):  # si todo son ofertas de empleo, no hay nada más que enseñar
        apartados = {id(ad) for ad in de_empleo}
        anuncios = [ad for ad in anuncios if id(ad) not in apartados]
    else:
        de_empleo = []

    por_marca: dict[str, list[dict]] = {}
    for ad in anuncios:
        por_marca.setdefault(ad.get("page_id") or ad.get("page_name", "?"), []).append(ad)

    total = len(anuncios)
    alcance_total = sum(int(ad.get("eu_total_reach") or 0) for ad in anuncios)
    todos_dias, plataformas_sector, marcas = [], Counter(), []

    for page_id, ads in por_marca.items():
        dias, plataformas, textos, titulos = [], Counter(), {}, {}
        mas_longevo = None
        for ad in ads:
            inicio = _fecha(ad.get("ad_delivery_start_time"))
            d = (fecha_ref - inicio).days if inicio else None
            if d is not None:
                d = max(d, 0)
                dias.append(d)
                if mas_longevo is None or d > mas_longevo["dias"]:
                    mas_longevo = {"dias": d, "texto": _texto(ad), "url": ad.get("ad_snapshot_url", ""), "id": ad.get("id")}
            for p in ad.get("publisher_platforms") or []:
                plataformas[p] += 1
            t = _texto(ad)
            if t:
                # Para el análisis guardamos cada texto distinto una vez, con su antigüedad máxima
                textos[t] = max(textos.get(t, 0), d or 0)
                # El titular va aparte: muchas ofertas solo aparecen ahí
                titulos.setdefault(t, {}).update(dict.fromkeys(x for x in ad.get("ad_creative_link_titles") or [] if x))
        plataformas_sector.update(plataformas)
        todos_dias.extend(dias)
        # Lanzamientos por día (índice 29 = hoy) y por semana (índice 11 = los últimos 7 días)
        serie, semanas = [0] * 30, [0] * SEMANAS
        for d in dias:
            if d < 30:
                serie[29 - d] += 1
            if d < 7 * SEMANAS:
                semanas[SEMANAS - 1 - d // 7] += 1
        edades = Counter(" - ".join(ad.get("target_ages") or []) for ad in ads if ad.get("target_ages"))
        generos = Counter(ad.get("target_gender") for ad in ads if ad.get("target_gender"))
        mensajes = _mensajes(ads, fecha_ref)
        alcance = sum(int(ad.get("eu_total_reach") or 0) for ad in ads)

        cuenta_ofertas: dict[tuple[str, str], int] = Counter(tuple(o) for g in mensajes for o in g["ofertas"])
        con_texto = [g for g in mensajes if not g["sin_texto"]]
        publico = perfil.publico(ads)
        publico["real"] = perfil.entrega(ads, pais)
        hist = _historial((historial or {}).get(page_id) or [], fecha_ref)
        marcas.append({
            "page_id": page_id,
            "nombre": ads[0].get("page_name") or page_id,
            "activos": len(ads),
            "cuota": _pct(len(ads), total),
            "alcance": alcance,
            "cuota_alcance": _pct(alcance, alcance_total),
            "nuevos": sum(1 for d in dias if d < DIAS_NUEVO),
            "mediana_dias": round(median(dias)) if dias else None,
            "max_dias": max(dias) if dias else None,
            "mas_longevo": mas_longevo,
            "plataformas": _reparto(plataformas, len(ads)),
            "creatividades": len(textos),
            "n_mensajes": len(mensajes),
            "alcance_ue": alcance,
            "edades": edades.most_common(1)[0][0] if edades else None,
            "genero": generos.most_common(1)[0][0] if generos else None,
            "textos": [{"texto": t, "titulo": _unir(list(titulos[t])[:5], " · "), "dias": d}
                       for t, d in sorted(textos.items(), key=lambda x: -x[1])][:40],
            "argumentos": {a: sum(a in g["argumentos"] for g in mensajes) for a in lectura.ARGUMENTOS},
            "ofertas": [{"tipo": t, "texto": o, "mensajes": n} for (t, o), n in
                        sorted(cuenta_ofertas.items(), key=lambda x: (-x[1], lectura.TIPOS_OFERTA.index(x[0][0])))],
            "tramos": [sum(1 for d in dias if lo <= d <= hi) for _, lo, hi in TRAMOS],
            "mensajes": _recortar(mensajes),
            "alcance_por_anuncio": round(alcance / len(ads)),
            # cuánto de su alcance depende de sus tres mensajes más vistos (con pocos mensajes no dice nada)
            "concentracion": _pct(sum(g["alcance"] for g in mensajes[:3]), alcance) if len(mensajes) >= 6 else None,
            # parte de sus mensajes con una promesa concreta: precio, descuento, regalo o condición
            "con_oferta": _pct(sum(1 for g in con_texto if g["ofertas"]), len(con_texto)) if con_texto else None,
            "sin_texto": _pct(sum(g["copias"] for g in mensajes if g["sin_texto"]), len(ads)),
            # alcance de lo lanzado en el último mes: quién empuja AHORA, no quién acumula
            "alcance_30d": sum(int(ad.get("eu_total_reach") or 0) for ad in ads
                               if (i := _fecha(ad.get("ad_delivery_start_time"))) and (fecha_ref - i).days < 30),
            "alcance_dia": sum(g["alcance_dia"] for g in mensajes),
            "historial": hist,
            "destinos": perfil.destinos(ads),
            "ritmo": perfil.ritmo(ads, fecha_ref),
            "publico": publico,
            "lugares": perfil.lugares(ads),
            "idiomas": perfil.idiomas(ads),
            "redaccion": perfil.redaccion(mensajes),
            "palabras": perfil.palabras(mensajes, ads[0].get("page_name") or ""),
            "serie_30d": serie,
            "semanas": semanas,
        })

    # Primero quien llega a más gente; si Meta no da alcance, quien más publica
    marcas.sort(key=lambda m: (-m["alcance"], -m["activos"]))
    alcance_30d = sum(m["alcance_30d"] for m in marcas)
    total_msj = sum(m["n_mensajes"] for m in marcas)
    for m in marcas:
        m["cuota_alcance_30d"] = _pct(m["alcance_30d"], alcance_30d)
        m["distintivo"] = _distintivo(m, marcas, total_msj)
    con_historial = bool(marcas) and all(m["historial"] for m in marcas)
    antiguedad = []
    for nombre, lo, hi in TRAMOS:
        n = sum(1 for d in todos_dias if lo <= d <= hi)
        antiguedad.append({"nombre": nombre, "n": n, "pct": _pct(n, len(todos_dias))})
    return {
        "antiguedad": antiguedad,
        "max_serie": max((max(m["serie_30d"]) for m in marcas), default=0),
        "fecha_ref": fecha_ref.isoformat(),
        # las categorías con las que se leen los mensajes: las fijas, o las del sector si las construye la IA
        "categorias": {"fuente": "reglas", "argumentos": {a: d for a, (d, _) in lectura.ARGUMENTOS.items()},
                       "tipos_oferta": list(lectura.TIPOS_OFERTA)},
        "total_anuncios": total,
        "alcance_total": alcance_total,
        "n_marcas": len(marcas),
        "nuevos": sum(m["nuevos"] for m in marcas),
        "mediana_dias": round(median(todos_dias)) if todos_dias else None,
        "plataformas": _reparto(plataformas_sector, total),
        "empleo_apartados": len(de_empleo),
        # con historial, la semana anterior incluye lo que ya se apagó; sin él, solo lo que sigue activo
        "historial": con_historial,
        "nuevos_anterior": sum((m["historial"] or {}).get("anterior", 0) if con_historial else m["ritmo"]["anterior"]
                               for m in marcas),
        "lanzados_semana": sum(m["historial"]["semana"] for m in marcas) if con_historial else None,
        "alcance_30d": alcance_30d,
        "por_argumento": _alcance_por_argumento(marcas, lectura.ARGUMENTOS),
        "con_oferta": _pct(sum(1 for m in marcas for g in m["mensajes"] if not g["sin_texto"] and g["ofertas"]),
                           sum(1 for m in marcas for g in m["mensajes"] if not g["sin_texto"])),
        "top_mensajes": _top_mensajes(marcas),
        "marcas": marcas,
    }


def _distintivo(m: dict, marcas: list[dict], total_msj: int) -> dict | None:
    """El argumento que esta marca usa mucho más que el resto: lo que la diferencia."""
    if m["n_mensajes"] < 3 or len(marcas) < 2:
        return None
    mejor = None
    for a, n in m["argumentos"].items():
        resto_n = sum(x["argumentos"].get(a, 0) for x in marcas if x is not m)
        resto_t = total_msj - m["n_mensajes"]
        propio, ajeno = _pct(n, m["n_mensajes"]), (100 * resto_n / resto_t if resto_t else 0)
        if n >= 2 and propio >= 25 and propio >= 1.5 * ajeno + 5:
            if mejor is None or propio - ajeno > mejor["propio"] - mejor["resto"]:
                mejor = {"argumento": a, "propio": propio, "resto": round(ajeno)}
    return mejor


def _top_mensajes(marcas: list[dict], n: int = 5) -> dict:
    """Las piezas del mercado que hay que mirar: las que más alcanzan, las que más empujan y las que más duran."""
    todos = [(m, g) for m in marcas for g in m["mensajes"] if not g["sin_texto"]]

    def ficha(m, g):
        return {"page_id": m["page_id"], "marca": m["nombre"], "titulo": g["titulo"], "texto": g["texto"][:600],
                "alcance": g["alcance"], "alcance_dia": g["alcance_dia"], "dias": g["dias"], "copias": g["copias"],
                "ofertas": [o[1] for o in g["ofertas"]], "argumentos": g["argumentos"], "url": g["url"]}
    return {
        "alcance": [ficha(*x) for x in sorted(todos, key=lambda x: -x[1]["alcance"])[:n]],
        "empuje": [ficha(*x) for x in sorted(todos, key=lambda x: -x[1]["alcance_dia"]) if (x[1]["dias"] or 0) <= 30][:n],
        "duracion": [ficha(*x) for x in sorted(todos, key=lambda x: -(x[1]["dias"] or 0))[:n]],
    }


def reagregar(met: dict) -> None:
    """Recalcula lo que depende de cómo se han leído los mensajes (tras la lectura del sector con IA)."""
    cat = met["categorias"]
    nombres, tipos = list(cat["argumentos"]), list(cat["tipos_oferta"])
    for m in met["marcas"]:
        leidos = [g for g in m["mensajes"] if g.get("leido", True) and not g["sin_texto"]]
        m["n_mensajes_total"] = m.get("n_mensajes_total", m["n_mensajes"])
        m["n_mensajes"] = len(leidos)
        m["argumentos"] = {a: sum(a in g["argumentos"] for g in leidos) for a in nombres}
        cuenta = Counter(tuple(o) for g in leidos for o in g["ofertas"])
        m["ofertas"] = [{"tipo": t, "texto": o, "mensajes": n} for (t, o), n in
                        sorted(cuenta.items(), key=lambda x: (-x[1], tipos.index(x[0][0]) if x[0][0] in tipos else 99))]
        m["con_oferta"] = _pct(sum(1 for g in leidos if g["ofertas"]), len(leidos)) if leidos else None
    total_msj = sum(m["n_mensajes"] for m in met["marcas"])
    for m in met["marcas"]:
        m["distintivo"] = _distintivo(m, met["marcas"], total_msj)
    leidos = [g for m in met["marcas"] for g in m["mensajes"] if g.get("leido", True) and not g["sin_texto"]]
    met["con_oferta"] = _pct(sum(1 for g in leidos if g["ofertas"]), len(leidos))
    met["por_argumento"] = _alcance_por_argumento(met["marcas"], nombres)
    met["top_mensajes"] = _top_mensajes(met["marcas"])
