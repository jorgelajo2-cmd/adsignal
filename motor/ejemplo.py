"""
Anuncios de EJEMPLO con el mismo formato que devuelve la API de Meta.
Sirven para probar todo el motor sin token. Las marcas son inventadas y el
informe lo indica siempre ("datos de ejemplo").
"""
from __future__ import annotations

import random
from datetime import date, timedelta

from .solicitud import Solicitud, slug

MARCAS_FICTICIAS = ["Nova", "Prisma", "Vértice", "Lumen", "Atlas", "Alba", "Kora", "Brío"]

PLANTILLAS = [
    # (ángulo implícito, texto)  — sirven para cualquier sector
    ("Precio", "{P} desde {precio}. Sin permanencia y sin letra pequeña."),
    ("Precio", "{desc} en {p} solo esta semana. Aprovecha antes de que acabe."),
    ("Urgencia", "Últimos días: {oferta}. Después vuelve al precio normal."),
    ("Comunidad", "Más de {n} personas ya confían en nosotros. Únete a la comunidad {marca}."),
    ("Resultados", "Resultados que se notan desde el primer mes. Así lo cuentan nuestros clientes."),
    ("Calidad", "Calidad que se nota y dura años. Así trabajamos en {marca}."),
    ("Conveniencia", "Todo desde la app, cuando quieras y donde quieras. Empieza en 2 minutos."),
    ("Novedad", "Nuevo en {marca}: descubre lo último en {p}."),
    ("Confianza", "Garantía total: si no te convence, te devolvemos el dinero."),
    ("Local", "Ya estamos en tu ciudad. Ven a conocernos y {oferta}."),
    ("Precio", "Black Friday en {marca}: {oferta} y {desc} hasta el domingo."),
    ("Gratis", "Matrícula gratis este mes. Empieza hoy en {marca} sin pagar de más."),
]
OFERTAS = ["el primer mes gratis", "un 20 % de descuento", "envío gratis", "una clase de prueba gratis", "llévate una mochila"]
PRECIOS = ["9,99 €", "19 €", "29,90 €", "4,99 €/mes", "49 €"]
DESCUENTOS = ["-20 %", "-30 %", "2x1", "-15 %"]
PLATAFORMAS = [["facebook", "instagram"], ["instagram"], ["facebook", "instagram", "audience_network"],
               ["facebook", "instagram", "messenger"], ["instagram", "threads"]]
CIUDADES = ["Madrid", "Barcelona", "Valencia", "Sevilla", "Málaga", "Zaragoza", "Bilbao", "Murcia", "Alicante", "A Coruña"]
CIERRES = ["", " Te esperamos.", " Reserva en la web.", " Plazas limitadas.", " Pide información sin compromiso."]


def anuncios_de_ejemplo(sol: Solicitud, hoy: date | None = None) -> list[dict]:
    hoy = hoy or sol.fecha
    rnd = random.Random(slug(sol.industria) + sol.pais)  # mismo sector = mismos datos
    producto = sol.industria.lower()
    marcas = sol.marcas or rnd.sample(MARCAS_FICTICIAS, 8)
    anuncios = []
    for i, marca in enumerate(marcas):
        page_id = str(100000 + i)
        n = rnd.randint(8, 60)
        estilo = rnd.sample(PLANTILLAS, 5)  # cada marca tiene 5 «argumentos» favoritos
        plataformas = rnd.choice(PLATAFORMAS)
        tamano = rnd.choice([0.2, 1, 1, 3, 12])  # hay marcas que invierten mucho más que otras
        edades = rnd.choice([["18", "65+"], ["25", "54"], ["18", "34"], ["30", "65+"]])
        genero = rnd.choice(["All", "All", "All", "Women", "Men"])
        zonas = rnd.sample(CIUDADES, rnd.randint(2, 6))
        # Unos cuantos mensajes que se repiten en varias copias, como en la realidad
        mensajes = []
        for _ in range(max(3, n // 3)):
            _, plantilla = rnd.choice(estilo)
            texto = plantilla.format(
                p=producto, P=sol.industria.capitalize(), marca=marca, precio=rnd.choice(PRECIOS), desc=rnd.choice(DESCUENTOS),
                oferta=rnd.choice(OFERTAS), n=rnd.choice(["10.000", "50.000", "200.000"]),
            ) + rnd.choice(CIERRES)
            mensajes.append((texto, int(rnd.triangular(0, 150, 6))))
        for j in range(n):
            texto, base = rnd.choice(mensajes)
            dias = max(0, base - rnd.choice([0, 0, 0, 1, 7]))
            inicio = hoy - timedelta(days=dias)
            anuncios.append({
                "id": f"{page_id}{j:04d}",
                "page_id": page_id,
                "page_name": marca,
                "ad_creation_time": inicio.isoformat(),
                "ad_delivery_start_time": inicio.isoformat(),
                "ad_creative_bodies": [texto],
                "ad_creative_link_titles": [f"{marca} · {sol.industria}"],
                "publisher_platforms": plataformas if rnd.random() > 0.2 else rnd.choice(PLATAFORMAS),
                "languages": ["ca"] if rnd.random() < 0.08 else ["es"],
                "eu_total_reach": int(rnd.choice([1200, 5400, 18000, 64000, 230000]) * tamano),
                "target_ages": edades if rnd.random() > 0.2 else ["18", "65+"],
                "target_gender": genero if rnd.random() > 0.2 else "All",
                "target_locations": [{"name": "Spain", "type": "countries", "excluded": False}] if rnd.random() < 0.25 else
                                    [{"name": f"{rnd.choice(zonas)}, España", "type": "CITY", "excluded": False}],
                "ad_snapshot_url": f"https://www.facebook.com/ads/library/?id={page_id}{j:04d}",
                "_ejemplo": True,
            })
    return anuncios
