"""
Lo que sabe un analista de paid media de cada TIPO DE NEGOCIO.

Un gimnasio, una tienda de moda online y un banco no se anuncian igual: persiguen objetivos
distintos (un contacto, una venta, una contratación), tienen temporadas distintas y compiten con
promesas distintas. Este archivo es la tabla con ese conocimiento. Todo es editable:

  objetivo        qué persigue normalmente la publicidad de este negocio
  destino         adónde suele llevar el anuncio (web, conversación, app, tienda)
  vida_ref        días que suele durar un anuncio activo en este tipo de negocio (mediana)
  lanza_ref       anuncios nuevos por marca y semana que se consideran un ritmo normal
  cpm             horquilla de coste por mil impresiones en Meta en España (€). Referencia de mercado
                  para ESTIMAR la inversión; no es un dato de Meta. Ajústala si tienes mejores datos.
  frecuencia      veces que la misma persona ve un anuncio en un mes (horquilla)
  temporadas      mes → motivo de temporada alta
  productos       qué se anuncia (nombre → expresión sobre el texto en minúsculas y sin acentos)
  propuestas      con qué se compite (nombre → (qué cuenta como tal, expresión))
  regulado        afirmaciones delicadas en este sector (expresión, aviso), o None

Las expresiones se aplican al texto normalizado con lectura.normalizar (minúsculas, sin acentos).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..lectura import normalizar
from ..sectores import CATALOGO


@dataclass(frozen=True)
class Modelo:
    clave: str
    nombre: str
    objetivo: str
    destino: str
    vida_ref: int
    lanza_ref: float
    cpm: tuple[float, float]
    frecuencia: tuple[float, float]
    temporadas: dict[int, str]
    productos: dict[str, str]
    propuestas: dict[str, tuple[str, str]]
    regulado: tuple[str, str] | None = None
    # sectores de otras categorías que funcionan como este modelo
    incluye: tuple[str, ...] = field(default_factory=tuple)

    def compilado(self) -> "Compilado":
        return _compilar(self)


# Promesas que existen en cualquier mercado: se añaden a las del modelo
PROPUESTAS_COMUNES: dict[str, tuple[str, str]] = {
    "Urgencia": ("Mete prisa con un plazo o con plazas limitadas",
                 r"\b(ultim[oa]s? (dias?|horas?|plazas?|unidades)|solo (hoy|esta semana|hasta)|hasta el \d|plazas limitadas|"
                 r"tiempo limitado|no te lo pierdas|se acaba|date prisa|quedan pocas|termina (hoy|manana|el))\b"),
    "Prueba social": ("Cita a otros clientes, cifras de usuarios u opiniones",
                      r"\b(miles de|mas de \d[\d.]* (clientes|personas|usuarios|socios|alumnos|pacientes|familias|viajeros)|"
                      r"ya confian|opiniones|resenas|valorad[oa]s?|estrellas|\d[,.]\d ?/ ?5|recomendad[oa]s? por)\b"),
    "Novedad": ("Presenta algo nuevo: lanzamiento, apertura o colección",
                r"\b(nuev[oa]s?|novedad(es)?|estren[a-z]*|lanzamiento|apertura|abrimos|ya disponible|recien llegad[oa]s?|presentamos)\b"),
}

# Cómo está contado el anuncio. Vale para cualquier sector; se elige el primero que encaja.
FORMATOS: dict[str, tuple[str, str]] = {
    "Creador o testimonio": ("Habla un cliente o un creador en primera persona",
                             r"(\bpubli\b|#ad\b|#publi|\ben mi caso\b|\bos (enseno|cuento|dejo|traigo)\b|\bmi experiencia\b|"
                             r"\blo he probado\b|\bme encanta\b|\bnos encanto\b|\btestimonio|\basi lo cuenta|\bfui (a|con)\b|\bllevo \d+ (meses|anos|semanas)\b)"),
    "Consejo útil": ("Enseña algo: consejos, trucos, guías o preguntas frecuentes",
                     r"\b(consejos?|trucos?|claves para|guia|aprende|sabias que|te explicamos|como (elegir|saber|conseguir|evitar)|"
                     r"pasos para|errores (que|al)|lo que (debes|tienes que) saber)\b"),
    "Demostración": ("Muestra cómo funciona el producto o el servicio",
                     r"\b(asi funciona|mira como|paso a paso|en (este )?video|descubre como|te ensenamos|antes y despues|en accion|resultado real)\b"),
    "Lanzamiento": ("Anuncia una novedad, una apertura o una colección",
                    r"\b(nueva coleccion|ya disponible|lanzamiento|abrimos|nueva apertura|presentamos|estrenamos|llega (el|la|a))\b"),
    "Inspiración": ("Hace soñar con una experiencia, un momento o un estilo de vida",
                    r"\b(suenos?|vive|vivir|experiencias?|inolvidables?|escapadas?|aventuras?|disfruta[a-z]*|emocion[a-z]*|"
                    r"magia|momentos?|imagina|rincones|paisajes?|recuerdos?|estilo de vida)\b"),
    "Catálogo y precio": ("Producto o servicio con su precio u oferta, sin más historia", r"(€|\beuros?\b|\d ?%|\bdesde\b|\bgratis\b)"),
    "Marca": ("Habla de la marca, sus valores o su trayectoria", r""),
}


MODELOS: list[Modelo] = [
    Modelo(
        "suscripcion_local", "Suscripción local", "conseguir altas en un centro cercano", "web o conversación",
        vida_ref=45, lanza_ref=2.0, cpm=(2.5, 6.0), frecuencia=(1.8, 3.2),
        temporadas={1: "propósitos de año nuevo", 9: "vuelta a la rutina", 6: "operación verano"},
        productos={
            "Cuota mensual": r"\b(cuota|tarifa|plan) (mensual|al mes)|\/mes\b|al mes\b",
            "Clases dirigidas": r"\b(clases? (dirigidas?|colectivas?|grupales?)|spinning|zumba|body ?pump|hiit|ciclo indoor)\b",
            "Entrenamiento personal": r"\b(entrenador(es)? personal(es)?|entrenamiento personal(izado)?|personal trainer)\b",
            "Pilates y yoga": r"\b(pilates|yoga|reformer|barre)\b",
            "Sala de musculación": r"\b(musculacion|sala de (pesas|fitness)|peso libre|maquinas)\b",
            "Piscina y spa": r"\b(piscina|spa|sauna|wellness|zona de agua)\b",
            "Pádel y deportes": r"\b(padel|tenis|pistas?|torneo)\b",
            "Box y funcional": r"\b(crossfit|box|funcional|wod|hyrox)\b",
            "Nutrición": r"\b(nutricion(ista)?|dieta|plan nutricional)\b",
        },
        propuestas={
            "Sin permanencia": ("Sin permanencia, sin matrícula o sin compromiso", r"\bsin (permanencia|matricula|compromiso|cuota de alta)\b"),
            "Precio bajo": ("Cuota baja o precio por debajo del mercado", r"\b(low cost|barat[oa]|precio (bajo|increible|imbatible)|desde \d+[.,]?\d* ?€)\b"),
            "Prueba gratis": ("Deja probar sin pagar", r"\b(prueba gratis|clase de prueba|dia de prueba|primera clase gratis|pruebalo gratis|semana gratis)\b"),
            "Resultados": ("Promete un cambio físico o una mejora", r"\b(resultados?|ponte en forma|pierde peso|tonifica|transforma|tu mejor version|objetivos?)\b"),
            "Comunidad": ("Ambiente, grupo y pertenencia", r"\b(comunidad|ambiente|tribu|familia|equipo|unete|entrena con)\b"),
            "Instalaciones": ("Centros, equipamiento o horarios", r"\b(instalaciones|centros?|equipamiento|maquinas|abierto|horarios?|24 ?h|24 horas)\b"),
            "Atención personal": ("Seguimiento cercano, grupos reducidos o profesionales", r"\b(personalizad[oa]|grupos? reducidos?|seguimiento|profesionales|a tu medida)\b"),
        },
        incluye=("Peluquerías", "Barberías", "Uñas", "Academias de idiomas", "Autoescuelas", "Clases particulares"),
    ),
    Modelo(
        "ecommerce_moda", "Tienda online de moda y belleza", "vender online con catálogo", "web (catálogo)",
        vida_ref=18, lanza_ref=6.0, cpm=(3.0, 7.0), frecuencia=(2.0, 3.5),
        temporadas={1: "rebajas de enero", 7: "rebajas de verano", 11: "Black Friday", 12: "regalos de Navidad", 3: "nueva temporada", 9: "nueva temporada"},
        productos={
            "Vestidos y mujer": r"\b(vestidos?|faldas?|blusas?|moda mujer|para ella)\b",
            "Hombre": r"\b(moda hombre|para el|camisas?|chaquetas? de hombre|trajes?)\b",
            "Calzado": r"\b(zapatos?|zapatillas?|sneakers?|botas?|botines|sandalias?|calzado)\b",
            "Abrigos y punto": r"\b(abrigos?|chaquetas?|cazadoras?|jerseis?|punto|plumiferos?|parkas?)\b",
            "Básicos": r"\b(basicos?|camisetas?|vaqueros|jeans|sudaderas?|leggings)\b",
            "Accesorios": r"\b(bolsos?|accesorios|cinturones|gafas de sol|relojes?|carteras?)\b",
            "Joyería": r"\b(joyas?|joyeria|anillos?|pendientes|collares?|pulseras?|oro|plata)\b",
            "Cosmética": r"\b(serum|crema|cosmetica|skincare|maquillaje|labial|base de maquillaje|rimel|mascarilla|retinol|hialuronico|spf)\b",
            "Perfumes": r"\b(perfumes?|fragancias?|colonias?|eau de)\b",
            "Cabello": r"\b(champu|cabello|pelo|acondicionador|mascarilla capilar|tinte)\b",
            "Lencería y baño": r"\b(lenceria|sujetador(es)?|bikinis?|banadores?|ropa interior|pijamas?)\b",
        },
        propuestas={
            "Envío gratis": ("Envío o devoluciones gratis", r"\b(envios? gratis|envio gratuito|devoluciones? gratis|devolucion gratuita)\b"),
            "Rebajas y descuentos": ("Precio rebajado o porcentaje de descuento", r"\b(rebajas?|descuentos?|sale|outlet|\d{1,2} ?% (de )?dto|-\d{1,2} ?%|hasta (un )?-?\d{1,2} ?%)\b"),
            "Tendencia": ("Lo que se lleva esta temporada", r"\b(tendencias?|lo que se lleva|must ?have|imprescindibles?|look|temporada|coleccion)\b"),
            "Calidad y materiales": ("Tejidos, ingredientes o fabricación", r"\b(algodon|lino|lana|cuero|piel|seda|materiales|tejidos?|ingredientes?|fabricad[oa]|hecho a mano|artesan[a-z]*|calidad)\b"),
            "Sostenibilidad": ("Producción responsable o materiales reciclados", r"\b(sostenibles?|reciclad[oa]s?|organic[oa]s?|eco|responsable|vegan[oa]s?|cruelty free|km 0)\b"),
            "Resultados visibles": ("Promete un efecto en la piel, el pelo o la figura", r"\b(resultados?|piel (luminosa|perfecta)|antiarrugas|hidratacion|efecto|sin imperfecciones|en \d+ dias)\b"),
            "Exclusividad": ("Edición limitada, colaboración o acceso anticipado", r"\b(edicion limitada|exclusiv[oa]s?|coleccion capsula|colaboracion|acceso anticipado|solo para (socios|miembros))\b"),
            "Regalo": ("Ideas de regalo o regalo con la compra", r"\b(regalos?|regala|ideas? para regalar|gift)\b"),
        },
        regulado=(r"\b(cura|elimina (las )?arrugas|clinicamente (probado|demostrado)|100 ?% (natural|eficaz))\b",
                  "Afirmaciones de eficacia («clínicamente probado», «elimina arrugas»): en cosmética deben poder demostrarse."),
    ),
    Modelo(
        "retail_consumo", "Gran consumo y retail", "ventas en tienda y online", "web o tienda",
        vida_ref=21, lanza_ref=5.0, cpm=(2.5, 6.0), frecuencia=(2.0, 4.0),
        temporadas={12: "Navidad", 11: "Black Friday", 9: "vuelta al cole", 7: "verano", 4: "Semana Santa"},
        productos={
            "Frescos": r"\b(frescos?|fruta|verdura|carne|pescado|del dia)\b",
            "Comida a domicilio": r"\b(a domicilio|delivery|pedido|te lo llevamos|glovo|just eat|uber eats)\b",
            "Menú y restaurante": r"\b(menus?|restaurante|reserva (tu )?mesa|carta|brunch|cena|comida)\b",
            "Bebidas": r"\b(vinos?|cervezas?|refrescos?|bebidas?|cafe|zumos?)\b",
            "Saludable": r"\b(saludable|healthy|sin azucar|bio|ecologic[oa]|proteina|sin gluten|vegano)\b",
            "Gourmet": r"\b(gourmet|delicatessen|iberic[oa]|jamon|queso|aceite)\b",
            "Electrónica": r"\b(moviles?|smartphones?|portatil(es)?|televisor(es)?|tv|tablet|auriculares|consola)\b",
            "Mascotas": r"\b(perros?|gatos?|mascotas?|pienso)\b",
            "Juguetes y bebé": r"\b(juguetes?|bebes?|carritos?|panales)\b",
        },
        propuestas={
            "Precio bajo": ("Precio, ahorro u ofertas de la semana", r"\b(precio|ahorr[a-z]*|ofertas?|barat[oa]|chollos?|2x1|3x2|promocion)\b"),
            "Calidad y origen": ("Producto de calidad, origen o elaboración", r"\b(calidad|origen|de aqui|nacional|elaborad[oa]|receta|tradicion(al)?|artesan[a-z]*)\b"),
            "Comodidad": ("Rapidez, entrega o compra fácil", r"\b(rapid[oa]|en \d+ (min|minutos|horas)|a domicilio|facil|comod[oa]|online|app|recogida)\b"),
            "Placer": ("Sabor, disfrute o capricho", r"\b(sabor|deliciosos?|disfruta|capricho|irresistible|placer|antojo)\b"),
            "Salud": ("Bienestar, nutrición o ingredientes sanos", r"\b(saludable|salud|nutri[a-z]*|natural|sin azucar|proteina|vitaminas?)\b"),
            "Envío gratis": ("Envío o entrega gratis", r"\b(envios? gratis|entrega gratis|sin gastos de envio)\b"),
        },
    ),
    Modelo(
        "banca_finanzas", "Banca y finanzas", "conseguir clientes y contrataciones", "web o app",
        vida_ref=40, lanza_ref=2.5, cpm=(4.5, 11.0), frecuencia=(1.6, 3.0),
        temporadas={1: "cuesta de enero", 4: "campaña de la renta", 9: "vuelta al cole", 12: "aguinaldo y fin de año"},
        productos={
            "Cuenta": r"\b(cuenta (online|nomina|corriente|remunerada|sin comisiones)?|abre tu cuenta)\b",
            "Tarjeta": r"\b(tarjetas?|debito|credito|visa|mastercard)\b",
            "Hipoteca": r"\b(hipotecas?|euribor|vivienda)\b",
            "Préstamo": r"\b(prestamos?|credito rapido|financiacion|financia|minicredito)\b",
            "Inversión": r"\b(invertir|inversion|fondos?|indexad[oa]s?|bolsa|acciones|etf|cartera)\b",
            "Ahorro": r"\b(ahorro|depositos?|remunerad[oa]|intereses?|tae|tin)\b",
            "Cripto": r"\b(cripto[a-z]*|bitcoin|ethereum|blockchain)\b",
            "Pagos": r"\b(bizum|pagos?|transferencias?|enviar dinero|paga con)\b",
            "Seguros y pensiones": r"\b(pension(es)?|plan de pensiones|jubilacion|seguro)\b",
        },
        propuestas={
            "Sin comisiones": ("Sin comisiones, sin condiciones o gratis", r"\b(sin comisiones|0 ?€ de comision|sin condiciones|gratis|sin cuota)\b"),
            "Rentabilidad": ("Intereses, TAE o rentabilidad", r"\b(tae|tin|rentabilidad|intereses?|remunerad[oa]|gana(r)? (un|hasta)|\d[,.]?\d* ?% (tae|anual))\b"),
            "Bonificación": ("Dinero o regalo por hacerse cliente", r"\b(te (damos|regalamos)|bonificacion|bono|\d+ ?€ (de regalo|por|al)|cashback|recompensa)\b"),
            "Seguridad": ("Garantía, regulación o protección del dinero", r"\b(segur[oa]|seguridad|proteg[a-z]*|garantia|fondo de garantia|regulad[oa]|banco de espana|cnmv)\b"),
            "Todo desde el móvil": ("Operar desde la app, rápido y sin papeles", r"\b(app|desde el movil|100 ?% online|en minutos|sin papeles|digital|en \d+ minutos)\b"),
            "Asesoramiento": ("Expertos, gestor o acompañamiento", r"\b(asesor[a-z]*|experto|gestor personal|te ayudamos|te acompanamos|sin letra pequena)\b"),
            "Aprobación rápida": ("Respuesta inmediata o dinero al momento", r"\b(respuesta (inmediata|en)|al instante|en 24 ?h|dinero (hoy|ya|al momento)|aprobacion)\b"),
        },
        regulado=(r"\b(rentabilidad garantizada|sin riesgo|dinero facil|hazte rico|ganancias aseguradas)\b",
                  "Promesas de rentabilidad sin riesgo: en productos financieros hay que informar del riesgo y de la TAE."),
        incluye=("Gestorías y asesorías",),
    ),
    Modelo(
        "seguros", "Seguros", "conseguir presupuestos y pólizas", "web (comparador o presupuesto)",
        vida_ref=50, lanza_ref=2.0, cpm=(4.5, 10.0), frecuencia=(1.6, 2.8),
        temporadas={1: "renovaciones de enero", 6: "vacaciones en coche", 9: "vuelta a la rutina"},
        productos={
            "Coche": r"\b(coches?|auto|vehiculo|a todo riesgo|terceros|carnet)\b",
            "Moto": r"\b(motos?|scooter)\b",
            "Hogar": r"\b(hogar|casa|vivienda|alquiler)\b",
            "Salud": r"\b(salud|medico|dental|especialistas?|sin copagos?|cuadro medico)\b",
            "Vida": r"\b(seguro de vida|vida|fallecimiento|invalidez)\b",
            "Decesos": r"\b(decesos|funeral|sepelio)\b",
            "Mascotas": r"\b(mascotas?|perros?|gatos?)\b",
            "Viaje": r"\b(viajes?|asistencia en viaje|cancelacion)\b",
        },
        propuestas={
            "Precio": ("Precio bajo, ahorro o descuento", r"\b(precio|ahorr[a-z]*|baratos?|desde \d+|descuento|al mes|\/mes)\b"),
            "Cobertura": ("Qué cubre: asistencia, coberturas, sin carencias", r"\b(cobertur[a-z]*|cubre|asistencia|sin carencias|sin copagos|todo riesgo|incluid[oa])\b"),
            "Rapidez": ("Presupuesto o contratación en minutos", r"\b(en (\d+ )?minutos|al momento|online|rapid[oa]|en un clic|calcula tu precio)\b"),
            "Atención": ("Trato humano, peritos, atención 24 h", r"\b(atencion|24 ?h|24 horas|te atendemos|personas|cercan[oa]|gestor)\b"),
            "Confianza": ("Años, clientes, opiniones o solvencia", r"\b(anos|confianza|confian|clientes|valorad[oa]|opiniones|lider(es)?|solvencia)\b"),
            "Regalo por contratar": ("Regalo, mes gratis o cheque al contratar", r"\b(te regalamos|regalo|mes(es)? gratis|cheque|tarjeta regalo)\b"),
        },
    ),
    Modelo(
        "viajes_ocio", "Viajes y ocio", "vender reservas y entradas", "web (reserva)",
        vida_ref=25, lanza_ref=5.0, cpm=(2.5, 6.5), frecuencia=(1.8, 3.2),
        temporadas={1: "planificación del verano", 3: "Semana Santa", 6: "vacaciones de verano", 10: "puentes de otoño", 12: "Navidad"},
        productos={
            "Vuelos": r"\b(vuelos?|billetes? de avion|volar|aerolinea|ida y vuelta)\b",
            "Hoteles": r"\b(hotel(es)?|alojamiento|noches?|habitacion|resort|apartamentos?)\b",
            "Vuelo + hotel": r"\b(vuelo \+ hotel|vuelo y hotel|paquetes?|todo incluido)\b",
            "Cruceros": r"\b(cruceros?|naviera|a bordo)\b",
            "Escapadas": r"\b(escapadas?|fin de semana|puente|rural|casa rural)\b",
            "Circuitos": r"\b(circuitos?|tour|ruta|viajes? organizad[oa]s?|grupo)\b",
            "Entradas y eventos": r"\b(entradas?|conciertos?|festival|espectaculos?|teatro|musical|evento)\b",
            "Parques": r"\b(parques? (de atracciones|tematicos?|acuaticos?)|atracciones)\b",
        },
        propuestas={
            "Precio desde": ("Precio de partida del viaje o la entrada", r"\b(desde \d+|por persona|precio cerrado|mejor precio|ofertas?|chollos?|barat[oa]s?)\b"),
            "Destino soñado": ("Hace soñar con el lugar", r"\b(paraiso|playas?|islas?|destino|descubre|rincones|paisajes?|caribe|sol)\b"),
            "Experiencias": ("Vivir algo único o inolvidable", r"\b(experiencias?|inolvidables?|unic[oa]s?|vive|aventura|recuerdos?)\b"),
            "Flexibilidad": ("Cancelación gratis o cambios sin coste", r"\b(cancelacion gratu?i?t?a?|cancela gratis|sin gastos de cancelacion|flexible|cambios? gratis)\b"),
            "Todo organizado": ("Sin preocuparse: todo incluido o asesoramiento", r"\b(todo incluido|nos encargamos|sin preocupaciones|organizad[oa]|asesor|agencia)\b"),
            "Familia": ("Planes pensados para ir con niños", r"\b(familia|ninos|ninas|peques|en familia|infantil)\b"),
            "Pago a plazos": ("Financiar el viaje", r"\b(a plazos|financia|paga en \d+|sin intereses)\b"),
        },
        incluye=("Libros",),
    ),
    Modelo(
        "salud_privada", "Salud privada y clínicas", "conseguir citas y primeras visitas", "conversación o formulario",
        vida_ref=55, lanza_ref=1.5, cpm=(3.0, 7.5), frecuencia=(1.8, 3.2),
        temporadas={1: "propósitos de año nuevo", 9: "vuelta a la rutina", 5: "preparar el verano"},
        productos={
            "Implantes": r"\b(implantes?( dentales?)?|protesis)\b",
            "Ortodoncia": r"\b(ortodoncia|alineadores?|brackets|invisalign)\b",
            "Estética dental": r"\b(blanqueamiento|carillas|sonrisa)\b",
            "Medicina estética": r"\b(botox|hialuronico|rellenos?|rinomodelacion|neuromoduladores|peeling|mesoterapia)\b",
            "Láser": r"\b(laser|depilacion)\b",
            "Capilar": r"\b(capilar|injerto|alopecia|caida del (pelo|cabello))\b",
            "Visión": r"\b(gafas|graduad[oa]s?|lentillas|vista|ocular|miopia|cataratas)\b",
            "Audición": r"\b(audifonos?|audicion|oir|auditiv[oa])\b",
            "Fisioterapia": r"\b(fisio[a-z]*|dolor de espalda|lesion(es)?|rehabilitacion)\b",
            "Salud mental": r"\b(psicolog[a-z]*|ansiedad|terapia|bienestar emocional)\b",
            "Nutrición": r"\b(nutricion(ista)?|dieta|adelgazar|perder peso)\b",
            "Cuidado de mayores": r"\b(mayores|residencia|cuidado a domicilio|dependencia|cuidador)\b",
        },
        propuestas={
            "Primera visita gratis": ("Diagnóstico, valoración o consulta sin coste", r"\b(primera (visita|consulta)|diagnostico|valoracion|estudio|revision)( gratu?i?t?a?| sin coste)?\b"),
            "Financiación": ("Pagar a plazos o sin intereses", r"\b(financiacion|financia|a plazos|sin intereses|cuotas? de|al mes|\/mes)\b"),
            "Resultados": ("El cambio que se consigue: antes y después", r"\b(resultados?|antes y despues|naturales?|sonrisa|recupera|sin dolor|nueva vida)\b"),
            "Profesionales": ("Especialistas, doctores, experiencia", r"\b(doctor(es)?|dra?\.|especialistas?|experiencia|profesionales|equipo medico|cirujan[oa]s?)\b"),
            "Tecnología": ("Equipos, técnicas o tratamientos avanzados", r"\b(tecnologia|ultima generacion|avanzad[oa]|innovador[a]?|3d|escaner|digital)\b"),
            "Cercanía": ("Clínica cerca, cita rápida, trato humano", r"\b(cerca de ti|en tu ciudad|clinicas? en|pide (tu )?cita|cita (hoy|rapida)|trato|cercan[oa])\b"),
            "Garantía": ("Garantía del tratamiento o seguimiento", r"\b(garantia|garantizad[oa]|de por vida|seguimiento)\b"),
        },
        regulado=(r"\b(sin riesgos?|100 ?% (seguro|eficaz|garantizado)|resultados garantizados|cura(cion)? definitiva|milagro)\b",
                  "Promesas de resultado garantizado o «sin riesgo»: en publicidad sanitaria no están permitidas."),
        incluye=("Farmacia y parafarmacia", "Suplementos y vitaminas", "Veterinarios", "Nutrición deportiva"),
    ),
    Modelo(
        "formacion", "Formación", "conseguir matrículas y solicitudes de información", "formulario",
        vida_ref=40, lanza_ref=2.5, cpm=(2.5, 6.5), frecuencia=(1.8, 3.2),
        temporadas={1: "propósitos de año nuevo", 6: "matrícula de septiembre", 9: "inicio de curso", 7: "cursos de verano"},
        productos={
            "Grados y FP": r"\b(grados?|fp|formacion profesional|ciclos? (formativos?|de grado))\b",
            "Másteres": r"\b(master(es)?|postgrado|mba)\b",
            "Oposiciones": r"\b(oposicion(es)?|opositar|plazas? (publicas|convocadas)|temario)\b",
            "Idiomas": r"\b(ingles|idiomas?|frances|aleman|b1|b2|c1|cambridge)\b",
            "Tecnología": r"\b(programacion|data|datos|python|ciberseguridad|inteligencia artificial|ia\b|desarrollo web|bootcamp)\b",
            "Marketing y negocio": r"\b(marketing|negocio|ventas|empresa|emprend[a-z]*|recursos humanos)\b",
            "Infantil": r"\b(ninos|colegio|escuela infantil|campamento|refuerzo)\b",
        },
        propuestas={
            "Empleabilidad": ("Salidas laborales, prácticas o trabajo al terminar", r"\b(empleo|trabajo|salidas?|practicas|empleabilidad|empresas|contratad[oa]s?|bolsa de empleo|sueldo)\b"),
            "Online y flexible": ("Estudiar a tu ritmo, desde casa", r"\b(online|a tu ritmo|desde casa|flexible|compatible con|en remoto|a distancia)\b"),
            "Titulación oficial": ("Título oficial, acreditado o reconocido", r"\b(titulo oficial|titulacion|oficial|acreditad[oa]|homologad[oa]|certificad[oa]|universidad)\b"),
            "Becas y precio": ("Becas, descuentos o financiación", r"\b(becas?|descuento|financiacion|a plazos|precio|matricula gratis)\b"),
            "Profesores expertos": ("Docentes del sector, tutores o mentores", r"\b(profesores?|docentes?|expertos?|mentor(es)?|tutor(es)?|profesionales en activo)\b"),
            "Éxito de alumnos": ("Aprobados, alumnos que lo consiguieron", r"\b(aprobad[oa]s?|alumn[oa]s? (que|ya)|exito|plazas conseguidas|casos de exito)\b"),
        },
    ),
    Modelo(
        "automocion", "Automoción", "conseguir pruebas, presupuestos y visitas al concesionario", "formulario o web",
        vida_ref=35, lanza_ref=3.0, cpm=(3.0, 7.5), frecuencia=(1.8, 3.0),
        temporadas={1: "rebajas de enero", 6: "vacaciones en coche", 9: "vuelta a la rutina", 12: "cierre de año"},
        productos={
            "Coche nuevo": r"\b(nuevo (modelo|coche)|0 ?km|estrena|nuevo [a-z]+ (hibrido|electrico))\b",
            "Segunda mano": r"\b(segunda mano|ocasion|seminuevos?|km 0|certificad[oa]s?)\b",
            "Eléctrico e híbrido": r"\b(electrico|hibrido|enchufable|phev|autonomia|etiqueta (eco|cero))\b",
            "Renting": r"\b(renting|cuota (fija|todo incluido)|leasing|suscripcion)\b",
            "Alquiler": r"\b(alquiler|alquila|rent a car)\b",
            "Motos": r"\b(motos?|scooter)\b",
            "Taller y neumáticos": r"\b(taller|revision|itv|neumaticos?|cambio de aceite|mantenimiento)\b",
            "Carnet": r"\b(autoescuela|carnet|permiso de conducir)\b",
        },
        propuestas={
            "Cuota mensual": ("Precio por mes o financiación", r"\b(\/mes|al mes|cuota|financiacion|financia|entrada)\b"),
            "Precio y descuento": ("Precio cerrado, descuento o plan de ayudas", r"\b(descuento|precio|ahorra|plan moves|ayudas?|rebaja|oferta)\b"),
            "Tecnología": ("Equipamiento, conectividad o seguridad", r"\b(tecnologia|conectad[oa]|pantalla|asistentes?|seguridad|equipamiento)\b"),
            "Garantía": ("Años de garantía o revisiones incluidas", r"\b(garantia|anos de garantia|mantenimiento incluido|revisiones incluidas)\b"),
            "Prueba": ("Probarlo o pedir cita", r"\b(prueba(lo)?|test drive|pide (tu )?cita|ven a (verlo|probarlo)|reserva)\b"),
            "Sostenibilidad": ("Cero emisiones, ahorro de combustible", r"\b(cero emisiones|sostenible|ahorro de combustible|etiqueta cero|eco)\b"),
        },
    ),
    Modelo(
        "hogar", "Hogar, reformas y energía", "conseguir presupuestos y ventas de alto valor", "formulario o web",
        vida_ref=45, lanza_ref=2.5, cpm=(2.5, 6.5), frecuencia=(1.8, 3.0),
        temporadas={1: "rebajas de enero", 3: "reformas de primavera", 6: "climatización de verano", 10: "calefacción", 11: "Black Friday"},
        productos={
            "Muebles": r"\b(muebles?|sofas?|mesas?|sillas?|armarios?|estanterias?)\b",
            "Colchones": r"\b(colchon(es)?|almohadas?|descanso|canape)\b",
            "Cocinas y baños": r"\b(cocinas?|banos?|plato de ducha|encimera)\b",
            "Reformas": r"\b(reformas?|obras?|integral|presupuesto de reforma)\b",
            "Ventanas": r"\b(ventanas?|cerramientos?|aislamiento|pvc|aluminio)\b",
            "Electrodomésticos": r"\b(electrodomesticos?|lavadora|frigorifico|horno|lavavajillas|aspirador|robot)\b",
            "Climatización": r"\b(aire acondicionado|climatizacion|calefaccion|caldera|aerotermia|bomba de calor)\b",
            "Placas solares": r"\b(placas solares|fotovoltaic[oa]|autoconsumo|paneles solares)\b",
            "Luz y gas": r"\b(luz|gas|tarifa|factura|kwh|comercializadora)\b",
            "Alarmas": r"\b(alarmas?|seguridad|okupas?|camaras?)\b",
            "Mudanzas y jardín": r"\b(mudanzas?|jardin|piscinas?|cesped)\b",
        },
        propuestas={
            "Ahorro": ("Ahorrar en la factura o en el precio", r"\b(ahorr[a-z]*|factura|reduce|menos (gasto|consumo)|eficiencia)\b"),
            "Financiación": ("Pagar a plazos o sin intereses", r"\b(financiacion|financia|a plazos|sin intereses|al mes|\/mes|cuota)\b"),
            "Presupuesto gratis": ("Visita, estudio o presupuesto sin coste", r"\b(presupuesto (gratis|sin compromiso)|visita (gratu?i?t?a?|tecnica)|estudio gratu?i?t?o?|sin compromiso)\b"),
            "Diseño": ("Estilo, diseño o inspiración para la casa", r"\b(diseno|estilo|ideas|inspiracion|tendencia|decora[a-z]*|ambiente)\b"),
            "Calidad y garantía": ("Materiales, fabricación o años de garantía", r"\b(calidad|garantia|anos|fabricacion|materiales|duradero|profesionales)\b"),
            "Instalación incluida": ("Montaje, instalación o entrega incluidos", r"\b(instalacion (incluida|gratis)|montaje|entrega (gratis|incluida)|llave en mano|nos encargamos)\b"),
            "Ayudas y subvenciones": ("Ayudas públicas o fondos", r"\b(subvencion(es)?|ayudas?|next generation|deduccion|bonificacion)\b"),
        },
        incluye=("Inmobiliarias", "Obra nueva", "Alquiler", "Inversión inmobiliaria", "Trasteros"),
    ),
    Modelo(
        "digital", "Apps y servicios digitales", "conseguir descargas, registros y suscripciones", "app o registro",
        vida_ref=28, lanza_ref=5.0, cpm=(3.0, 8.0), frecuencia=(1.8, 3.5),
        temporadas={1: "propósitos de año nuevo", 9: "vuelta a la rutina", 11: "Black Friday"},
        productos={
            "Fibra y móvil": r"\b(fibra|movil|gb|megas|tarifa|internet|5g|roaming)\b",
            "Streaming": r"\b(series|peliculas|streaming|plataforma|estreno|temporada)\b",
            "Software": r"\b(software|crm|erp|facturacion|gestion|programa|saas|herramienta)\b",
            "IA": r"\b(inteligencia artificial|ia\b|chatbot|automatiza[a-z]*)\b",
            "Seguridad digital": r"\b(vpn|antivirus|ciberseguridad|contrasenas?|privacidad)\b",
            "Webs y dominios": r"\b(dominios?|hosting|alojamiento|pagina web|tienda online)\b",
            "Juegos": r"\b(juegos?|gaming|consola|jugar|videojuegos?)\b",
            "Citas": r"\b(citas?|pareja|conocer gente|match|solteros?)\b",
            "Dispositivos": r"\b(moviles?|portatil|smartphone|reacondicionad[oa]s?|iphone|samsung)\b",
        },
        propuestas={
            "Prueba gratis": ("Probar sin pagar o primer mes gratis", r"\b(gratis|prueba gratu?i?t?a?|primer mes|sin coste|free|pruebalo)\b"),
            "Precio": ("Precio por mes o ahorro", r"\b(\/mes|al mes|precio|ahorr[a-z]*|euros?|€|descuento)\b"),
            "Facilidad": ("Sencillo, rápido, en un clic", r"\b(facil|sencill[oa]|en (un|1) clic|en minutos|rapid[oa]|automatic[oa]|sin complicaciones)\b"),
            "Productividad": ("Ahorrar tiempo o trabajar mejor", r"\b(ahorra tiempo|productividad|horas|eficien[a-z]*|automatiza|organiza|gestiona)\b"),
            "Sin permanencia": ("Cancelar cuando quieras", r"\b(sin permanencia|cancela cuando quieras|sin compromiso)\b"),
            "Velocidad y calidad": ("Más velocidad, cobertura o calidad", r"\b(velocidad|cobertura|maxima|calidad|4k|rendimiento|potente)\b"),
            "Seguridad": ("Privacidad y protección de datos", r"\b(segur[oa]|privacidad|protege|cifrad[oa]|datos)\b"),
        },
        incluye=("Electrónica", "Móviles reacondicionados", "Informática"),
    ),
    Modelo(
        "servicios_b2b", "Servicios profesionales", "conseguir contactos cualificados", "formulario o conversación",
        vida_ref=50, lanza_ref=1.5, cpm=(3.5, 9.0), frecuencia=(1.6, 2.8),
        temporadas={1: "planificación del año", 9: "vuelta al trabajo"},
        productos={
            "Asesoría legal": r"\b(abogad[oa]s?|legal|despacho|herencias?|divorcio|accidente|reclama[a-z]*)\b",
            "Marketing y web": r"\b(marketing|seo|redes sociales|publicidad|agencia|web|clientes)\b",
            "Envíos": r"\b(envios?|paqueteria|mensajeria|transporte|logistica)\b",
            "Franquicias": r"\b(franquicias?|abre tu (negocio|tienda)|inversion inicial|emprende)\b",
            "Empleo": r"\b(empleo|trabaja|vacantes?|ofertas? de trabajo|contratamos)\b",
            "Causas": r"\b(dona[a-z]*|ayuda|socio|causa|ninos|emergencia|apadrina)\b",
            "Imprenta": r"\b(imprenta|tarjetas|flyers?|lonas|impresion)\b",
            "Mascotas y familia": r"\b(mascotas?|perros?|gatos?|bodas?|flores|funeraria)\b",
        },
        propuestas={
            "Primera consulta gratis": ("Consulta, estudio o diagnóstico sin coste", r"\b(consulta gratu?i?t?a?|primera consulta|estudio gratu?i?t?o?|sin compromiso|valoracion gratu?i?t?a?)\b"),
            "Experiencia": ("Años, casos o especialización", r"\b(anos de experiencia|expertos?|especialistas?|casos|trayectoria|profesionales)\b"),
            "Resultados": ("Lo que se consigue: casos ganados, clientes, ventas", r"\b(resultados?|ganad[oa]s?|conseguimos|recupera|mas (clientes|ventas)|exito)\b"),
            "Sin coste si no ganas": ("Solo se paga si hay resultado", r"\b(solo (pagas|cobramos) si|sin coste|no cobramos)\b"),
            "Rapidez": ("Respuesta o servicio rápido", r"\b(rapid[oa]|en 24 ?h|urgente|hoy mismo|inmediat[oa])\b"),
            "Impacto": ("La diferencia que marca una ayuda o una decisión", r"\b(cambia (una|su) vida|tu ayuda|marca la diferencia|juntos|impacto)\b"),
        },
    ),
]

_POR_CLAVE = {m.clave: m for m in MODELOS}

# categoría del catálogo → modelo por defecto
_CATEGORIA = {
    "Deporte y fitness": "suscripcion_local", "Salud": "salud_privada", "Belleza": "ecommerce_moda", "Moda": "ecommerce_moda",
    "Comida y bebida": "retail_consumo", "Hogar": "hogar", "Energía": "hogar",
    "Tecnología y telecomunicaciones": "digital", "Banca y finanzas": "banca_finanzas", "Seguros": "seguros",
    "Inmobiliario": "hogar", "Motor": "automocion", "Educación": "formacion", "Viajes y ocio": "viajes_ocio",
    "Familia y mascotas": "retail_consumo", "Servicios y empresa": "servicios_b2b",
}
# excepciones dentro de una categoría
_SECTOR = {
    "Tiendas de deporte": "ecommerce_moda", "Bicicletas": "retail_consumo", "Running": "ecommerce_moda",
    "Ropa deportiva": "ecommerce_moda", "Coworking y oficinas": "servicios_b2b", "Funerarias": "servicios_b2b",
    "Bodas": "servicios_b2b", "Veterinarios": "salud_privada",
}
for _m in MODELOS:
    for _s in _m.incluye:
        _SECTOR.setdefault(_s, _m.clave)


def modelo_de(sector: str) -> Modelo:
    """El modelo de negocio de un sector del catálogo (o el más parecido si es un texto libre)."""
    n = normalizar(sector).strip()
    for categoria, sectores in CATALOGO.items():
        for nombre in sectores:
            if normalizar(nombre) == n:
                return _POR_CLAVE[_SECTOR.get(nombre) or _CATEGORIA[categoria]]
    # texto libre: el modelo cuyo léxico de productos encaja con el nombre
    for m in MODELOS:
        if any(re.search(p, n) for p in m.productos.values()):
            return m
    return _POR_CLAVE["retail_consumo"]


# ----------------------------------------------------------------------------- compilado
@dataclass
class Compilado:
    modelo: Modelo
    productos: dict[str, re.Pattern]
    propuestas: dict[str, re.Pattern]
    definiciones: dict[str, str]
    formatos: dict[str, re.Pattern | None]
    regulado: re.Pattern | None


_CACHE: dict[str, Compilado] = {}


def _compilar(m: Modelo) -> Compilado:
    if m.clave not in _CACHE:
        propuestas = {**m.propuestas, **PROPUESTAS_COMUNES}
        _CACHE[m.clave] = Compilado(
            modelo=m,
            productos={k: re.compile(v) for k, v in m.productos.items()},
            propuestas={k: re.compile(v) for k, (_, v) in propuestas.items()},
            definiciones={k: d for k, (d, _) in propuestas.items()},
            formatos={k: (re.compile(v) if v else None) for k, (_, v) in FORMATOS.items()},
            regulado=re.compile(m.regulado[0]) if m.regulado else None,
        )
    return _CACHE[m.clave]
