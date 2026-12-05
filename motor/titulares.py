"""
La portada del informe: qué es lo más llamativo de ESTE mercado y cómo contarlo.

No hay una plantilla de titular. Se evalúan varias historias posibles (alguien domina, hay un
duelo, quien más publica no es quien más llega, una marca se lanza, una oferta se contagia…),
cada una con una puntuación según lo marcada que esté en los datos. Se elige entre las más
fuertes y cada historia tiene varias formas de contarse y su propio diseño de portada.
La elección depende del informe: el mismo informe sale siempre igual.

Toda cifra es de las marcas analizadas, nunca «del sector»: se dice en el texto.
"""
from __future__ import annotations

import hashlib
from collections import Counter


# diseño de portada que dibuja cada historia
DISENOS = {"dominio": "cifra", "duelo": "duelo", "volumen": "duelo", "ofensiva": "cifra", "oferta": "lista",
           "argumento": "cifra", "longevo": "cita", "reparto": "barra", "solo": "cifra"}


def _pct(parte: float, total: float) -> int:
    return round(100 * parte / total) if total else 0


def _de_cada_diez(pct: int) -> int:
    return max(1, min(9, round(pct / 10)))


def _candidatas(met: dict) -> list[dict]:
    marcas = met["marcas"]
    n = len(marcas)
    con_alcance = met.get("alcance_total", 0) > 0
    base = f"entre las {n} marcas analizadas"
    lider = marcas[0]
    salida: list[dict] = []

    def historia(tipo, puntos, titulares, subtitulos, **extra):
        salida.append({"tipo": tipo, "puntos": puntos, "titulares": titulares, "subtitulos": subtitulos, **extra})

    if n == 1:
        historia("solo", 1.0,
                 [f"{lider['nombre']} tiene {lider['activos']} anuncios en marcha"],
                 [f"Es la única marca analizada. {lider['nuevos']} de ellos empezaron en los últimos 7 días."],
                 marcas=[lider["page_id"]], cifra={"valor": str(lider["activos"]), "nota": "anuncios activos"})
        return salida

    segunda = marcas[1]
    publica = max(marcas, key=lambda m: m["activos"])
    if con_alcance:
        c1, c2 = lider["cuota_alcance"], segunda["cuota_alcance"]
        if c1 >= 40:
            historia("dominio", min((c1 - 30) / 25, 1.4),  # con tope: que no tape siempre a las demás
                     [f"{lider['nombre']} juega en otra liga",
                      f"{lider['nombre']} se queda con {_de_cada_diez(c1)} de cada 10 personas alcanzadas",
                      f"{lider['nombre']} ocupa casi todo el espacio" if c1 >= 65 else f"{lider['nombre']} marca la distancia"],
                     [f"Acumula el {c1} % del alcance {base}. La siguiente, {segunda['nombre']}, se queda en el {c2} %."],
                     marcas=[lider["page_id"], segunda["page_id"]],
                     cifra={"valor": f"{c1} %", "nota": f"del alcance es de {lider['nombre']}", "parte": c1})
        if c1 - c2 <= 10 and c1 + c2 >= 45:
            historia("duelo", 0.7 + (10 - (c1 - c2)) / 20 + (c1 + c2 - 45) / 100,
                     [f"{lider['nombre']} y {segunda['nombre']}, cara a cara",
                      f"Dos marcas se disputan la atención: {lider['nombre']} y {segunda['nombre']}",
                      (f"Solo {c1 - c2} puntos separan a {lider['nombre']} de {segunda['nombre']}" if c1 - c2 > 1 else
                       f"Casi empate entre {lider['nombre']} y {segunda['nombre']}")],
                     [f"Juntas suman el {c1 + c2} % del alcance {base}."],
                     marcas=[lider["page_id"], segunda["page_id"]],
                     duelo=[{"id": m["page_id"], "valor": f"{m['cuota_alcance']} %", "nota": "del alcance",
                             "parte": m["cuota_alcance"]} for m in (lider, segunda)])
        brecha = (publica["cuota"] - publica["cuota_alcance"]) + (lider["cuota_alcance"] - lider["cuota"])
        if publica is not lider and brecha >= 20:
            # es la historia más frecuente: solo gana de calle cuando el contraste es enorme
            historia("volumen", 0.35 + brecha / 110,
                     ["Publicar más no es llegar más lejos",
                      f"{publica['nombre']} publica más, {lider['nombre']} llega más",
                      f"El volumen engaña: {publica['nombre']} no es quien más llega"],
                     [f"{publica['nombre']} firma el {publica['cuota']} % de los anuncios, pero reúne el "
                      f"{publica['cuota_alcance']} % del alcance. {lider['nombre']}, con el {lider['cuota']} % de los "
                      f"anuncios, llega al {lider['cuota_alcance']} %. Datos {base}."],
                     marcas=[publica["page_id"], lider["page_id"]],
                     duelo=[{"id": publica["page_id"], "valor": str(publica["activos"]), "nota": "anuncios activos",
                             "parte": publica["cuota"]},
                            {"id": lider["page_id"], "valor": f"{lider['cuota_alcance']} %", "nota": "del alcance",
                             "parte": lider["cuota_alcance"]}])
        if c1 < 30 and n >= 4:
            historia("reparto", 0.8 + (30 - c1) / 40,
                     ["Un mercado sin dueño", "La atención está muy repartida",
                      f"Nadie pasa del {c1} %"],
                     [f"{lider['nombre']} es quien más llega, con el {c1} % del alcance {base}."],
                     marcas=[m["page_id"] for m in marcas])

    lanzadora = max(marcas, key=lambda m: m["nuevos"])
    peso = _pct(lanzadora["nuevos"], met["nuevos"])
    sube = lanzadora["ritmo"]["semana"] > lanzadora["ritmo"]["anterior"]
    if sube and lanzadora["nuevos"] >= 8 and (peso >= 40 or _pct(lanzadora["nuevos"], lanzadora["activos"]) >= 50):
        historia("ofensiva", 0.4 + peso / 90 + min(lanzadora["nuevos"], 60) / 150,
                 [f"{lanzadora['nombre']} pisa el acelerador",
                  f"{lanzadora['nuevos']} anuncios en una semana: {lanzadora['nombre']} va a por todas",
                  f"Algo está preparando {lanzadora['nombre']}"],
                 [f"Ha lanzado {lanzadora['nuevos']} de los {met['nuevos']} anuncios nuevos de los últimos 7 días "
                  f"{base}."],
                 marcas=[lanzadora["page_id"]],
                 cifra={"valor": f"+{lanzadora['nuevos']}", "nota": "anuncios nuevos en 7 días",
                        "serie": lanzadora["semanas"]})

    ofertas = Counter(o for m in marcas for o in {o["texto"] for o in m["ofertas"]})
    if ofertas:
        oferta, usan = ofertas.most_common(1)[0]
        if usan >= 3 and 2 * usan >= n:
            historia("oferta", 0.2 + usan / n,
                     [f"«{oferta}»: la oferta que todos quieren usar" if usan == n else f"La batalla del «{oferta}»",
                      f"{usan} de {n} marcas prometen lo mismo: «{oferta}»",
                      f"«{oferta}» ya no diferencia a nadie"],
                     [f"La repiten {usan} de las {n} marcas analizadas. Competir con ella es entrar en una promesa muy vista."],
                     marcas=[m["page_id"] for m in marcas if any(o["texto"] == oferta for o in m["ofertas"])],
                     oferta=oferta)

    mensajes = sum(m["n_mensajes"] for m in marcas)
    args = Counter()
    for m in marcas:
        args.update(m["argumentos"])
    if mensajes and args and args.most_common(1)[0][1]:
        arg, veces = args.most_common(1)[0]
        parte = _pct(veces, mensajes)
        if parte >= 35:
            historia("argumento", 0.1 + parte / 75,
                     [f"Aquí se compite por {arg.lower()}",
                      f"{_de_cada_diez(parte)} de cada 10 mensajes tiran de {arg.lower()}",
                      f"El sector habla el mismo idioma: {arg.lower()}"],
                     [f"El {parte} % de los mensajes {base} usa este argumento: {met['categorias']['argumentos'].get(arg, arg).lower().rstrip('.')}."],
                     marcas=[m["page_id"] for m in marcas if m["argumentos"].get(arg)],
                     cifra={"valor": f"{parte} %", "nota": f"de los mensajes habla de {arg.lower()}", "parte": parte})

    record = max((m for m in marcas if m.get("mas_longevo") and m["mas_longevo"].get("texto")),
                 key=lambda m: m["mas_longevo"]["dias"], default=None)
    if record and record["mas_longevo"]["dias"] >= 90:
        dias = record["mas_longevo"]["dias"]
        historia("longevo", 0.3 + min(dias, 365) / 260,
                 [f"El anuncio que {record['nombre']} no quiere apagar",
                  f"{dias} días en marcha: algo le funciona a {record['nombre']}",
                  f"La pieza de {record['nombre']} que resiste a todas las demás"],
                 [f"Lleva {dias} días activo, el que más {base}. Lo que se mantiene tanto suele estar dando resultado."],
                 marcas=[record["page_id"]],
                 cita={"texto": record["mas_longevo"]["texto"], "dias": dias, "url": record["mas_longevo"].get("url", "")})

    if not salida:
        if con_alcance:
            historia("dominio", 0.1, [f"{lider['nombre']} es quien llega a más gente"],
                     [f"Tiene el {lider['cuota_alcance']} % del alcance {base}."], marcas=[lider["page_id"]],
                     cifra={"valor": f"{lider['cuota_alcance']} %", "nota": f"del alcance es de {lider['nombre']}",
                            "parte": lider["cuota_alcance"]})
        else:
            historia("dominio", 0.1, [f"{publica['nombre']} es quien más anuncios publica"],
                     [f"Tiene el {publica['cuota']} % de los anuncios {base}."], marcas=[publica["page_id"]],
                     cifra={"valor": f"{publica['cuota']} %", "nota": f"de los anuncios es de {publica['nombre']}",
                            "parte": publica["cuota"]})
    return salida


def portada(met: dict, semilla: str) -> dict:
    if not met["marcas"]:
        return {"tipo": "solo", "diseno": "cifra", "titular": "No hemos encontrado anuncios activos.",
                "subtitulo": "", "marcas": []}
    candidatas = sorted(_candidatas(met), key=lambda c: -c["puntos"])
    # entre las historias de peso parecido, la elige el propio informe
    fuertes = [c for c in candidatas if c["puntos"] >= 0.65 * candidatas[0]["puntos"]][:4]
    dado = hashlib.sha256(semilla.encode()).digest()
    elegida = dict(fuertes[dado[0] % len(fuertes)])
    titulares, subtitulos = elegida.pop("titulares"), elegida.pop("subtitulos")
    elegida.pop("puntos")
    return elegida | {"diseno": DISENOS[elegida["tipo"]], "titular": titulares[dado[1] % len(titulares)],
                      "subtitulo": subtitulos[dado[2] % len(subtitulos)]}
