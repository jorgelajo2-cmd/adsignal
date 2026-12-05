"""
Anuncios de EJEMPLO con el mismo formato que devuelve la API de Meta.
Sirven para probar todo el motor sin token y para los informes de muestra de la web. Las marcas
son inventadas y el informe lo indica siempre ("datos de ejemplo").

Cada tipo de negocio tiene sus propios productos, promesas, ofertas, público, destino del clic y
forma de invertir; y cada marca, una personalidad (en plena ofensiva, laboratorio de pruebas,
campaña de fondo, escala sus ganadores…). Así los ejemplos de dos sectores no se parecen.
"""
from __future__ import annotations

import random
from datetime import date, timedelta

from .experto.modelos import modelo_de
from .solicitud import Solicitud, slug

MARCAS = {
    "suscripcion_local": ["Pulso", "Brío", "Atlas", "Kora", "Ritmo", "Vértice", "Alba", "Núcleo"],
    "ecommerce_moda": ["Olea", "Marea", "Tilo", "Brisa", "Aura", "Nácar", "Linde", "Vela"],
    "retail_consumo": ["Cesta Sol", "Granel", "Huerta Viva", "Pando", "Dúo", "Trigal", "Faro", "Mercalia"],
    "banca_finanzas": ["Ágorabank", "Nubanca", "Clarafin", "Fidex", "Anclamás", "Primalia", "Orbefin", "Valdia"],
    "seguros": ["Segurana", "Cubra", "Amparia", "Escudo Azul", "Tranquis", "Pólizas Faro", "Asegura+", "Cobertia"],
    "viajes_ocio": ["Brujulea", "Viajalia", "Horizonia", "Marymás", "Escapadia", "Trotaria", "Velamar", "Senda Viva"],
    "salud_privada": ["Sonrisalud", "Clínicas Aria", "Medivox", "Vitaclin", "Clarivis", "Oralis", "Nuvamed", "Dermia"],
    "formacion": ["Aula Norte", "Campus Faro", "Formalia", "Escuela Prisma", "Aprendia", "Instituto Vela", "Mentora", "Saberia"],
    "automocion": ["Motoria", "Ruedas Norte", "Kilómetro Cero", "Volta Cars", "Tracción", "Carril", "Garaje Sur", "Autolia"],
    "hogar": ["Casalia", "Hogarea", "Muebla", "Descanso Pro", "Climatia", "Ventanova", "Luzmás", "Reformia"],
    "digital": ["Fibrix", "Appsy", "Nubio", "Clicko", "Redia", "Streamo", "Bytia", "Pixelia"],
    "servicios_b2b": ["Lex Norte", "Abogalia", "Envía Ya", "Franquia", "Impresa", "Causa Común", "Marketeo", "Gestia"],
}

# Contenido de cada tipo de negocio: productos, promesas, ofertas, cómo llama a sus clientes,
# frases de temporada, público (peso por tramo de edad 13-17…65+ y % de mujeres) y destino del clic.
PERFILES = {
    "suscripcion_local": dict(
        productos=["clases dirigidas", "entrenamiento personal", "pilates reformer", "sala de musculación", "piscina y spa", "hyrox"],
        beneficios=["sin permanencia y sin matrícula", "en un ambiente donde te sientes parte del equipo", "con resultados que se notan desde el primer mes",
                    "abierto 24 horas", "con grupos reducidos y seguimiento personalizado", "a un precio que no encontrarás en tu barrio"],
        ofertas=["primer mes gratis", "matrícula gratis", "clase de prueba gratis", "cuota desde 24,90 €/mes", "−30 % en la cuota", "semana gratis"],
        clientes="socios", temporada=["Operación verano", "Año nuevo, tú nuevo", "Vuelta a la rutina"],
        edades=[0, 22, 34, 22, 12, 7, 3], mujeres=56, local=True, destinos=["web", "web", "whatsapp"], dinamico=False),
    "ecommerce_moda": dict(
        productos=["vestidos", "zapatillas", "abrigos", "nueva colección de punto", "sérum con retinol", "bolsos de piel", "perfumes"],
        beneficios=["con envío gratis y devoluciones gratis", "en algodón orgánico", "que son tendencia esta temporada", "hecho a mano en España",
                    "con resultados visibles en 14 días", "en edición limitada"],
        ofertas=["−20 % en toda la web", "envío gratis", "2x1 en básicos", "hasta −50 %", "regalo con tu compra", "desde 19,99 €"],
        clientes="clientas", temporada=["Black Friday", "Rebajas", "Ideas para regalar en Navidad"],
        edades=[2, 24, 33, 21, 12, 6, 2], mujeres=74, local=False, destinos=["web"], dinamico=True),
    "retail_consumo": dict(
        productos=["fruta y verdura de temporada", "menú del día", "vinos de la tierra", "comida a domicilio", "productos ibéricos", "café de especialidad"],
        beneficios=["con el mejor precio de la semana", "de origen nacional", "en tu casa en 30 minutos", "con todo el sabor de siempre",
                    "sin azúcares añadidos", "elaborado con receta tradicional"],
        ofertas=["2x1 este fin de semana", "envío gratis desde 30 €", "−25 % en tu primer pedido", "desde 2,99 €", "3x2 en toda la sección"],
        clientes="clientes", temporada=["Especial Navidad", "Black Friday", "Vuelta al cole"],
        edades=[1, 14, 24, 24, 18, 12, 7], mujeres=58, local=False, destinos=["web", "web", "app"], dinamico=False),
    "banca_finanzas": dict(
        productos=["cuenta online sin comisiones", "tarjeta de débito", "hipoteca fija", "préstamo personal", "fondos indexados", "cuenta remunerada"],
        beneficios=["sin comisiones ni condiciones", "con un 2,5 % TAE el primer año", "100 % desde el móvil en 5 minutos",
                    "con la seguridad del Fondo de Garantía de Depósitos", "con un gestor personal que te asesora", "con respuesta en 24 h"],
        ofertas=["te damos 100 € por abrir tu cuenta", "sin comisiones", "2,5 % TAE", "bonificación de 50 €", "cashback del 3 %"],
        clientes="clientes", temporada=["Campaña de la renta", "Cuesta de enero", "Aguinaldo de Navidad"],
        edades=[0, 14, 30, 26, 17, 9, 4], mujeres=44, local=False, destinos=["web", "app", "app"], dinamico=False),
    "seguros": dict(
        productos=["seguro de coche a todo riesgo", "seguro de hogar", "seguro de salud sin copagos", "seguro de vida", "seguro de mascotas"],
        beneficios=["con asistencia en carretera 24 horas", "sin carencias", "y calcula tu precio en 2 minutos", "con más de 1.000.000 de clientes que confían",
                    "con atención de personas, no de robots", "con todas las coberturas incluidas"],
        ofertas=["desde 15 €/mes", "2 meses gratis", "−20 % el primer año", "te regalamos una tarjeta de 50 €"],
        clientes="asegurados", temporada=["Vacaciones en coche", "Renueva en enero", "Vuelta a la rutina"],
        edades=[0, 8, 22, 26, 22, 14, 8], mujeres=47, local=False, destinos=["web"], dinamico=False),
    "viajes_ocio": dict(
        productos=["vuelo + hotel", "cruceros por el Mediterráneo", "escapadas de fin de semana", "circuitos por Japón", "hoteles todo incluido", "entradas para el festival"],
        beneficios=["con cancelación gratuita", "en el paraíso que estabas imaginando", "para vivir experiencias inolvidables", "con todo organizado para ti",
                    "pensado para ir en familia", "y paga en 3 plazos sin intereses"],
        ofertas=["desde 299 € por persona", "−40 % en hoteles", "niños gratis", "desde 49 €", "cancelación gratis"],
        clientes="viajeros", temporada=["Reserva ya tu verano", "Puente de diciembre", "Semana Santa"],
        edades=[1, 16, 28, 23, 16, 10, 6], mujeres=55, local=False, destinos=["web"], dinamico=True),
    "salud_privada": dict(
        productos=["implantes dentales", "ortodoncia invisible", "blanqueamiento", "depilación láser", "tratamiento capilar", "medicina estética"],
        beneficios=["con primera visita y diagnóstico gratis", "financiado hasta en 24 meses sin intereses", "con resultados naturales",
                    "con doctores especialistas con 20 años de experiencia", "con tecnología 3D de última generación", "en tu clínica cerca de ti"],
        ofertas=["primera visita gratis", "diagnóstico gratis", "financiación sin intereses", "desde 39 €/mes", "−30 % este mes"],
        clientes="pacientes", temporada=["Prepara tu sonrisa para el verano", "Empieza el año cuidándote", "Vuelta a la rutina"],
        edades=[0, 6, 20, 26, 22, 16, 10], mujeres=63, local=True, destinos=["whatsapp", "web", "whatsapp"], dinamico=False),
    "formacion": dict(
        productos=["máster en marketing digital", "FP de grado superior", "oposiciones a policía", "curso de inglés B2", "bootcamp de programación", "grado online"],
        beneficios=["con prácticas en empresas y bolsa de empleo", "100 % online y a tu ritmo", "con titulación oficial", "con profesores en activo del sector",
                    "con el 92 % de aprobados", "compatible con tu trabajo"],
        ofertas=["beca del 40 %", "matrícula gratis", "paga a plazos sin intereses", "desde 99 €/mes", "−30 % si te matriculas este mes"],
        clientes="alumnos", temporada=["Matrícula abierta para septiembre", "Empieza el año formándote", "Cursos de verano"],
        edades=[3, 34, 32, 16, 9, 4, 2], mujeres=52, local=False, destinos=["web"], dinamico=False),
    "automocion": dict(
        productos=["SUV híbrido", "coches de segunda mano certificados", "renting todo incluido", "eléctrico con etiqueta cero", "neumáticos", "revisión en el taller"],
        beneficios=["con 3 años de garantía", "con la última tecnología de seguridad", "con mantenimiento incluido", "con 400 km de autonomía",
                    "con el Plan Moves", "con entrega inmediata"],
        ofertas=["desde 199 €/mes", "−3.000 € de descuento", "entrada 0 €", "prueba sin compromiso", "revisión gratis"],
        clientes="conductores", temporada=["Vacaciones en coche", "Cierre de año", "Rebajas de enero"],
        edades=[0, 8, 22, 26, 22, 14, 8], mujeres=34, local=True, destinos=["web", "web", "whatsapp"], dinamico=True),
    "hogar": dict(
        productos=["sofás", "colchones", "cocinas a medida", "reforma integral", "placas solares", "aire acondicionado"],
        beneficios=["y ahorra hasta un 60 % en tu factura", "financiado sin intereses", "con presupuesto gratis y sin compromiso", "con diseño a tu medida",
                    "con 10 años de garantía", "con instalación incluida"],
        ofertas=["financiación 0 %", "presupuesto gratis", "−40 % en exposición", "instalación gratis", "desde 29 €/mes"],
        clientes="familias", temporada=["Black Friday", "Prepara tu casa para el invierno", "Rebajas de enero"],
        edades=[0, 6, 20, 26, 24, 15, 9], mujeres=55, local=True, destinos=["web", "web", "whatsapp"], dinamico=False),
    "digital": dict(
        productos=["fibra de 1 Gb + móvil", "app de gestión", "VPN", "software de facturación", "plataforma de series", "móviles reacondicionados"],
        beneficios=["sin permanencia, cancela cuando quieras", "fácil y en un clic", "que te ahorra 5 horas a la semana", "con la máxima velocidad",
                    "con tus datos protegidos", "a un precio que no vas a creer"],
        ofertas=["primer mes gratis", "prueba gratis 30 días", "desde 9,99 €/mes", "−50 % el primer año", "gratis para siempre en el plan básico"],
        clientes="usuarios", temporada=["Black Friday", "Vuelta a la rutina", "Año nuevo"],
        edades=[2, 22, 32, 22, 12, 7, 3], mujeres=45, local=False, destinos=["app", "web", "app"], dinamico=False),
    "servicios_b2b": dict(
        productos=["abogados de accidentes", "agencia de marketing", "envíos urgentes", "franquicias", "imprenta online", "apadrinamiento"],
        beneficios=["con primera consulta gratis", "con 25 años de experiencia", "y solo pagas si ganas", "con respuesta en 24 h",
                    "con resultados medibles", "porque tu ayuda cambia una vida"],
        ofertas=["consulta gratis", "sin coste si no ganamos", "estudio gratuito", "desde 4,90 €"],
        clientes="clientes", temporada=["Planifica tu año", "Navidad solidaria", "Vuelta al trabajo"],
        edades=[0, 10, 24, 25, 19, 13, 9], mujeres=50, local=True, destinos=["web", "whatsapp"], dinamico=False),
}

PLANTILLAS = [
    # (tipo, texto). {prod} producto, {Prod} capitalizado, {ben} beneficio, {of} oferta, {cli} clientes, {tem} temporada
    ("oferta", "{Prod} {ben}. {Of} solo esta semana."),
    ("oferta", "{Of} en {prod}. {Ben}."),
    ("pregunta", "¿Buscas {prod}? En {marca}, {ben}. Pide información."),
    ("social", "Más de {n} {cli} ya confían en {marca}. {Prod} {ben}."),
    ("demo", "Así funciona {prod} en {marca}, paso a paso: {ben}."),
    ("consejo", "3 consejos para elegir {prod} sin equivocarte. Te explicamos qué mirar antes de decidir."),
    ("creador", "Lo he probado y me encanta: {prod} de {marca}. {Ben}. #publi"),
    ("urgencia", "Últimos días: {of} en {prod}. Después vuelve al precio normal."),
    ("novedad", "Nuevo en {marca}: {prod} {ben}."),
    ("marca", "{marca}, desde 1998 contigo. Somos especialistas en {prod}: {ben}."),
    ("inspiracion", "Imagina {prod} {ben}. Vive el momento con {marca}."),
    ("temporada", "{tem}: {of} en {prod}. Reserva antes de que se acabe."),
]
DINAMICAS = ["{{product.name}} por solo {{product.price}}. {Of}.", "{{product.brand}}: {{product.name}}. {Ben}."]

# personalidad → (nº de anuncios, nº de mensajes, días (mín, máx, moda), tamaño de inversión, % de nuevos)
PERSONALIDADES = {
    "ofensiva": (40, 14, (0, 40, 6), 5, .4),
    "laboratorio": (60, 30, (0, 30, 8), 3, .2),
    "fondo": (18, 5, (40, 220, 120), 4, .0),
    "escaladora": (14, 4, (10, 120, 50), 12, .1),
    "constante": (25, 9, (0, 90, 25), 2, .08),
    "pequena": (5, 3, (0, 60, 20), .4, .1),
}
TRAMOS = ["13-17", "18-24", "25-34", "35-44", "45-54", "55-64", "65+"]
CIUDADES = ["Madrid", "Barcelona", "Valencia", "Sevilla", "Málaga", "Zaragoza", "Bilbao", "Murcia", "Alicante", "A Coruña"]


def _cap(t: str) -> str:
    return t[:1].upper() + t[1:]


def _audiencia(rnd, perfil: dict, alcance: int) -> list[dict]:
    pesos = [max(0.0, w * rnd.uniform(.7, 1.3)) for w in perfil["edades"]]
    total = sum(pesos) or 1
    mujeres = min(.9, max(.1, perfil["mujeres"] / 100 + rnd.uniform(-.06, .06)))
    filas = []
    for tramo, w in zip(TRAMOS, pesos):
        n = alcance * w / total
        filas.append({"age_range": tramo, "female": int(n * mujeres), "male": int(n * (1 - mujeres)), "unknown": 0})
    return [{"country": "ES", "age_gender_breakdowns": filas}]


def anuncios_de_ejemplo(sol: Solicitud, hoy: date | None = None) -> list[dict]:
    hoy = hoy or sol.fecha
    rnd = random.Random(slug(sol.industria) + sol.pais)  # mismo sector = mismos datos
    modelo = modelo_de(sol.industria)
    perfil = PERFILES[modelo.clave]
    marcas = sol.marcas or rnd.sample(MARCAS[modelo.clave], 8)
    reparto = rnd.choice([["ofensiva", "laboratorio", "fondo", "escaladora", "constante", "constante", "pequena", "pequena"],
                          ["fondo", "fondo", "escaladora", "constante", "constante", "constante", "pequena", "pequena"],
                          ["laboratorio", "laboratorio", "constante", "constante", "escaladora", "fondo", "pequena", "constante"],
                          ["escaladora", "fondo", "constante", "constante", "constante", "pequena", "pequena", "fondo"]])
    personalidades = rnd.sample(reparto, len(marcas)) \
        if len(marcas) <= 8 else [rnd.choice(list(PERSONALIDADES)) for _ in marcas]
    # cada sector está en un punto distinto de su temporada: unos la empujan, otros la ignoran
    peso_temporada = rnd.choice([0, 0, .05, .25, .45])
    anuncios = []
    for i, marca in enumerate(marcas):
        page_id = str(100000 + i)
        n_ads, n_msj, (dmin, dmax, dmoda), tamano, frac_nuevos = PERSONALIDADES[personalidades[i]]
        n_ads = max(3, int(n_ads * rnd.uniform(.6, 1.4)))
        favoritos = rnd.sample(perfil["beneficios"], 3)  # su forma de vender
        productos = rnd.sample(perfil["productos"], min(3, len(perfil["productos"])))
        tipos = rnd.sample([p for p in PLANTILLAS if p[0] != "temporada"], 6)
        dinamica = perfil["dinamico"] and rnd.random() < .45
        local = perfil["local"] and rnd.random() < .75
        zonas = rnd.sample(CIUDADES, rnd.randint(1, 4))
        destino = rnd.choice(perfil["destinos"])
        dominio = slug(marca).replace("-", "") + ".es"
        ab = rnd.random() < .35  # prueba varios titulares para el mismo texto
        mensajes = []
        for k in range(max(2, int(n_msj * rnd.uniform(.7, 1.3)))):
            if dinamica and k % 3 == 0:
                plantilla = rnd.choice(DINAMICAS)
            elif rnd.random() < peso_temporada:
                plantilla = PLANTILLAS[-1][1]
            else:
                plantilla = rnd.choice(tipos)[1]
            of, ben, prod = rnd.choice(perfil["ofertas"]), rnd.choice(favoritos), rnd.choice(productos)
            texto = (plantilla.replace("{Prod}", _cap(prod)).replace("{prod}", prod).replace("{Ben}", _cap(ben)).replace("{ben}", ben)
                     .replace("{Of}", _cap(of)).replace("{of}", of).replace("{marca}", marca).replace("{cli}", perfil["clientes"])
                     .replace("{cli_lower}", "especialistas").replace("{tem}", rnd.choice(perfil["temporada"]))
                     .replace("{n}", rnd.choice(["10.000", "50.000", "200.000"])))
            # los primeros mensajes de una escaladora concentran casi todo su alcance
            peso = (12 if k < 2 else 1) if personalidades[i] == "escaladora" else rnd.choice([1, 1, 2, 4])
            mensajes.append((texto, int(rnd.triangular(dmin, dmax, dmoda)), peso))
        titulares = [f"{marca} · {_cap(p)}" for p in productos]
        for j in range(n_ads):
            texto, base, peso = rnd.choices(mensajes, weights=[m[2] for m in mensajes])[0]
            dias = rnd.randint(0, 6) if rnd.random() < frac_nuevos else max(0, base - rnd.choice([0, 0, 1, 3, 9]))
            inicio = hoy - timedelta(days=dias)
            alcance = int(rnd.choice([900, 2500, 6000, 15000, 40000]) * tamano * peso ** .5 * (min(dias, 60) + 8) / 30)
            enlace = {"web": dominio, "app": "play.google.com", "whatsapp": "wa.me"}[destino if rnd.random() > .15 else "web"]
            anuncios.append({
                "id": f"{page_id}{j:04d}",
                "page_id": page_id,
                "page_name": marca,
                "ad_creation_time": inicio.isoformat(),
                "ad_delivery_start_time": inicio.isoformat(),
                "ad_creative_bodies": [texto],
                "ad_creative_link_titles": rnd.sample(titulares, 2) if ab and len(titulares) > 1 else [titulares[0]],
                "ad_creative_link_captions": [enlace],
                "publisher_platforms": rnd.choice([["facebook", "instagram"], ["instagram"], ["facebook", "instagram", "messenger"]]),
                "languages": ["ca"] if rnd.random() < 0.03 else ["es"],
                "eu_total_reach": alcance,
                "age_country_gender_reach_breakdown": _audiencia(rnd, perfil, alcance),
                "target_ages": ["18", "65+"] if rnd.random() < .5 else rnd.choice([["25", "54"], ["18", "44"], ["30", "65+"]]),
                "target_gender": "All",
                "target_locations": ([{"name": f"{rnd.choice(zonas)}, España", "type": "CITY", "excluded": False}] if local else
                                     [{"name": "Spain", "type": "countries", "excluded": False}]),
                "ad_snapshot_url": f"https://www.facebook.com/ads/library/?id={page_id}{j:04d}",
                "_ejemplo": True,
            })
    return anuncios
