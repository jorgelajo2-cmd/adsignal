"""
Pruebas del motor con una API de Meta simulada. No usan red ni credenciales.

    python -m unittest discover -s tests
"""
import contextlib
import csv
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from motor import analisis, lectura, marcas, meta_api, metricas, paginas, procesar, relevancia, sectores, titulares
from motor.correo import CorreoPrueba
from motor.hoja import COLUMNAS, HojaCSV
from motor.meta_api import ErrorMeta, ErrorMetaGlobal, parecido
from motor.seguridad import FugaDeSecreto, comprobar_publicable, ocultar
from motor.solicitud import Solicitud

TOKEN = "EAAtokenDePrueba123456"
EMAIL = "persona@ejemplo.com"


def anuncio(pid, nombre, i, texto="Tu gimnasio desde 19 €"):
    return {
        "id": f"{pid}{i:04d}", "page_id": pid, "page_name": nombre,
        "ad_delivery_start_time": "2026-11-01", "ad_creative_bodies": [texto],
        "publisher_platforms": ["facebook"],
        # Así devuelve Meta el enlace: con el token dentro
        "ad_snapshot_url": f"https://www.facebook.com/ads/archive/render_ad/?id={pid}{i:04d}&access_token={TOKEN}",
    }


class MetaSimulada:
    """Sustituye a meta_api._pedir. Pagina de 2 en 2."""

    def __init__(self, paginas: dict):
        self.paginas = paginas  # page_id -> (nombre, número de anuncios)

    def __call__(self, url):
        from urllib.parse import parse_qs, urlparse
        q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        if "search_page_ids" in q:
            ids = json.loads(q["search_page_ids"])
        else:
            ids = list(self.paginas)
        todos = [anuncio(p, self.paginas[p][0], i) for p in ids if p in self.paginas for i in range(self.paginas[p][1])]
        desde = int(q.get("after", 0))
        datos = {"data": todos[desde:desde + 2]}
        if desde + 2 < len(todos):
            sin_after = url.split("&after=")[0]
            datos["paging"] = {"next": f"{sin_after}&after={desde + 2}"}
        return datos


class ConEntorno(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        entorno = mock.patch.dict(os.environ, {"META_TOKEN": TOKEN}, clear=False)
        entorno.start()
        self.addCleanup(entorno.stop)
        sin_memoria = mock.patch.object(paginas, "RUTA", self.tmp / "paginas.json")
        sin_memoria.start()
        self.addCleanup(sin_memoria.stop)
        for nombre in ("ANTHROPIC_API_KEY", "GITHUB_OUTPUT"):
            os.environ.pop(nombre, None)
        sin_pdf = mock.patch("motor.pdf.generar_pdf", side_effect=RuntimeError("sin navegador en las pruebas"))
        sin_pdf.start()
        self.addCleanup(sin_pdf.stop)

    def meta(self, paginas):
        p = mock.patch.object(meta_api, "_pedir", MetaSimulada(paginas))
        p.start()
        self.addCleanup(p.stop)


class Seguridad(ConEntorno):
    def test_el_recolector_quita_el_token_de_los_enlaces(self):
        self.meta({"111111": ("Basic-Fit", 5)})
        anuncios, quedan = meta_api.anuncios_de_pagina("111111", "ES")
        self.assertEqual(len(anuncios), 5)
        self.assertFalse(quedan)
        self.assertNotIn(TOKEN, json.dumps(anuncios))
        self.assertEqual(anuncios[0]["ad_snapshot_url"], "https://www.facebook.com/ads/library/?id=1111110000")

    def test_no_se_publica_nada_con_el_token(self):
        for malo in ("https://x.com/?access_token=abc", f"texto {TOKEN}"):
            with self.assertRaises(FugaDeSecreto):
                comprobar_publicable(malo)
        comprobar_publicable("https://www.facebook.com/ads/library/?id=1")

    def test_ocultar_emails_y_claves(self):
        limpio = ocultar(f"Fallo con «{EMAIL}» en ?access_token=zzz&x=1 y {TOKEN}")
        for secreto in (EMAIL, "zzz", TOKEN):
            self.assertNotIn(secreto, limpio)


class Busqueda(ConEntorno):
    def test_parecido(self):
        self.assertEqual(parecido("Basic Fit", "Basic-Fit"), 2)
        self.assertEqual(parecido("basicfit", "Basic-Fit España"), 1)
        self.assertEqual(parecido("Línea Directa", "Linea Directa Aseguradora"), 1)
        self.assertEqual(parecido("Nike", "Nikesha Beauty"), 0)
        self.assertEqual(parecido("Zara", "Gimnasio Central"), 0)

    def test_no_adivina_una_marca_que_no_existe(self):
        self.meta({"222222": ("Gimnasio Central", 3)})
        self.assertIsNone(meta_api.resolver_marca("McFit", "ES"))

    def test_prefiere_el_nombre_exacto(self):
        self.meta({"1000001": ("Zara Home", 9), "1000002": ("ZARA", 2)})
        self.assertEqual(meta_api.resolver_marca("Zara", "ES"), ("1000002", "ZARA"))

    def test_acepta_numero_o_url_de_pagina(self):
        self.assertEqual(meta_api.id_de_pagina("123456789"), "123456789")
        self.assertEqual(meta_api.id_de_pagina("https://www.facebook.com/ads/library/?view_all_page_id=987654321"), "987654321")
        self.assertIsNone(meta_api.id_de_pagina("McFit"))

    def test_avisa_de_marcas_no_encontradas_y_de_recortes(self):
        self.meta({"111111": ("Basic-Fit", 7)})
        sol = Solicitud("gimnasios", "ES", ["Basic-Fit", "Inventada"])
        r = meta_api.recolectar(sol, max_por_marca=4, log=lambda m: None)
        self.assertEqual(len(r.anuncios), 4)
        self.assertTrue(any("Inventada" in a for a in r.avisos))
        self.assertTrue(any("más de 4" in a for a in r.avisos))

    def test_un_anuncio_hallado_por_dos_busquedas_cuenta_una_vez(self):
        self.meta({"111111": ("Basic-Fit", 3)})
        paginas, _, terminos, en_catalogo = meta_api.anunciantes_de_sector("gimnasio", "ES")
        self.assertEqual((len(terminos), en_catalogo), (2, True))
        self.assertEqual(paginas, [("111111", "Basic-Fit", 3)])

    def test_sector_fuera_del_catalogo_se_avisa(self):
        self.meta({"111111": ("Tienda", 2)})
        r = meta_api.recolectar(Solicitud("cometas artesanales"), log=lambda m: None)
        self.assertTrue(any("no está en nuestro catálogo" in a for a in r.avisos))

    def test_solo_espana(self):
        self.assertEqual(Solicitud("vino", "").nombre_pais, "España")
        with self.assertRaises(ValueError):
            Solicitud("vino", "FR")


class Catalogo(unittest.TestCase):
    def test_es_amplio_y_cada_sector_tiene_de_una_a_tres_busquedas(self):
        self.assertGreaterEqual(len(sectores.SECTORES), 150)
        self.assertEqual(len(sectores.SECTORES), sum(len(g) for g in sectores.CATALOGO.values()), "sector repetido")
        for nombre, terminos in sectores.SECTORES.items():
            self.assertTrue(1 <= len(terminos) <= 3, nombre)
            self.assertLessEqual(len(nombre), 60)

    def test_cada_nombre_lleva_a_su_propio_sector(self):
        for nombre in sectores.SECTORES:
            self.assertEqual(sectores.buscar_sector(nombre), nombre)

    def test_entiende_singular_plural_mayusculas_y_sinonimos(self):
        casos = {"gimnasio": "Gimnasios", "HOTEL": "Hoteles", "viaje": "Viajes", "dentista": "Clínicas dentales",
                 "seguro de coche": "Seguros de coche", "cosmetica": "Cosmética"}
        for escrito, sector in casos.items():
            self.assertEqual(sectores.buscar_sector(escrito), sector, escrito)
        self.assertEqual(sectores.terminos_de_busqueda("cometas artesanales"), (["cometas artesanales"], False))

    def test_la_lista_de_la_web_esta_al_dia(self):
        self.assertEqual(sectores.RUTA_WEB.read_text(encoding="utf-8").replace("\r\n", "\n"), sectores.contenido_web(),
                         "Ejecuta: python -m motor.sectores")


class Ruido(ConEntorno):
    """Casos tomados de búsquedas reales en España."""

    def ad(self, pagina, texto, i=0, **extra):
        return {"id": f"{pagina}{i}", "page_id": pagina, "page_name": pagina, "ad_creative_bodies": [texto]} | extra

    def elegidas(self, anuncios, sector):
        terminos, _ = sectores.terminos_de_busqueda(sector)
        return [n for _, n, _ in relevancia.ordenar_anunciantes(anuncios, sector, terminos)]

    def test_descarta_apps_de_series_y_tiendas_con_nombre_generado(self):
        historia = "El día de su boda, Adrian dejó a Elias. " * 8 + "Se conocieron en el gym."
        ads = [self.ad("Joyreels-playet-26", "Sabía que estaba mal. En el gimnasio..."),
               self.ad("Mitgcherm-store", "Recupera tu sonrisa sin pisar el gimnasio"),
               self.ad("Isaac Foster", historia),
               self.ad("Gymtone", "Un año en el gym y sigues igual")]
        self.assertEqual(self.elegidas(ads, "Gimnasios"), ["Gymtone"])

    def test_primero_quien_nombra_el_sector(self):
        ads = [self.ad("Ofertas Varias", "Jamón y vino tinto", i) for i in range(3)]
        ads.append(self.ad("Vinos de La Mancha", "El vino tinto tempranillo"))
        self.assertEqual(self.elegidas(ads, "Vino"), ["Vinos de La Mancha", "Ofertas Varias"])

    def test_una_pagina_que_solo_menciona_el_sector_de_pasada_no_entra(self):
        ads = [self.ad("Revista", "Noticias de hoy", i) for i in range(3)] + [self.ad("Revista", "Abre un gimnasio", 9)]
        self.assertEqual(self.elegidas(ads, "Gimnasios"), [])

    def test_pagina_oficial_de_una_marca_conocida(self):
        oficial = meta_api.es_pagina_oficial
        self.assertTrue(oficial("Altafit", "ALTAFIT GIMNASIOS", "Gimnasios"))
        self.assertTrue(oficial("Banco Santander", "Banco Santander España", "Bancos"))
        self.assertTrue(oficial("Línea Directa", "Línea Directa Aseguradora", "Seguros de coche"))
        self.assertFalse(oficial("Flex", "Flex Fitness Studio", "Colchones"))
        self.assertFalse(oficial("Mango", "Frutas Mango Tropical", "Moda"))
        # «Man» está dentro de «Mango», pero es otra página: si se quiere, va en la lista
        self.assertFalse(oficial("Mango", "MANGO Man", "Moda"))
        self.assertTrue(oficial("VivaGym", "vivagym.es", "Gimnasios"))

    def test_con_marcas_conocidas_no_se_busca_por_palabras(self):
        paginas = {f"10000{i}": (n, 2) for i, n in enumerate(("Basic-Fit", "Altafit", "VivaGym", "Joyreels-playet-1"))}
        self.meta(paginas)
        with mock.patch.object(meta_api, "anunciantes_de_sector") as buscar:
            r = meta_api.recolectar(Solicitud("gimnasios"), log=lambda m: None)
        buscar.assert_not_called()
        self.assertEqual({a["page_name"] for a in r.anuncios}, {"Basic-Fit", "Altafit", "VivaGym"})
        self.assertTrue(any("líderes del sector" in a for a in r.avisos))

    def test_las_marcas_conocidas_son_de_sectores_que_existen(self):
        self.assertEqual(set(marcas.CONOCIDAS) - set(sectores.SECTORES), set())


class ErroresDeMeta(ConEntorno):
    def error(self, codigo, mensaje, estado=400):
        cuerpo = io.BytesIO(json.dumps({"error": {"code": codigo, "message": mensaje}}).encode())
        return urllib.error.HTTPError("https://graph.facebook.com", estado, "x", {}, cuerpo)

    def test_token_caducado_afecta_a_todas(self):
        with mock.patch("urllib.request.urlopen", side_effect=self.error(190, f"Token {TOKEN} expired")):
            with self.assertRaises(ErrorMetaGlobal) as c:
                meta_api._pedir("https://graph.facebook.com/x")
        self.assertNotIn(TOKEN, str(c.exception))

    def test_pide_menos_datos_si_meta_lo_exige(self):
        respuesta = io.BytesIO(b'{"data": []}')
        efectos = [self.error(1, "Please reduce the amount of data you're asking for", 500), contextlib.nullcontext(respuesta)]
        with mock.patch("urllib.request.urlopen", side_effect=efectos) as abrir:
            self.assertEqual(meta_api._pedir("https://graph.facebook.com/x?limit=100"), {"data": []})
        self.assertIn("limit=50", abrir.call_args_list[1].args[0])

    def test_un_error_inesperado_no_muestra_la_url(self):
        with mock.patch("urllib.request.urlopen", side_effect=ValueError(f"mala url ?access_token={TOKEN}")):
            with self.assertRaises(ErrorMeta) as c:
                meta_api._pedir("https://graph.facebook.com/x")
        self.assertNotIn(TOKEN, str(c.exception))


class Metricas(unittest.TestCase):
    def test_quita_huecos_de_catalogo(self):
        from datetime import date
        m = metricas.calcular([anuncio("1", "A", 1, "Compra {{product.name}} hoy")], date(2026, 11, 27))
        self.assertEqual(m["marcas"][0]["textos"][0]["texto"], "Compra hoy")


class Carrusel(unittest.TestCase):
    def test_el_texto_repetido_en_cada_tarjeta_cuenta_una_vez(self):
        from datetime import date
        ad = anuncio("1", "A", 1) | {"ad_creative_bodies": ["Nuevo gym en Utrera", "Nuevo gym en Utrera"]}
        m = metricas.calcular([ad], date(2026, 11, 27))
        self.assertEqual(m["marcas"][0]["textos"][0]["texto"], "Nuevo gym en Utrera")


class Precision(unittest.TestCase):
    def informe(self, ads):
        from datetime import date
        met = metricas.calcular(ads, date(2026, 11, 27))
        return analisis.analizar(Solicitud("Gimnasios", "ES"), met, usar_ia=False)

    def test_encuentra_ofertas_en_texto_y_titular_sin_duplicarlas(self):
        ad = anuncio("1", "A", 1, "Black Friday: empieza por solo 1 euro y llévate una mochila") | {
            "ad_creative_link_titles": ["Empieza por solo 1€*"]}
        ofertas = self.informe([ad])["marcas"]["1"]["ofertas"]
        self.assertEqual(sorted(ofertas), ["1 €", "Black Friday", "Mochila de regalo"])

    def test_la_cuota_no_se_presenta_como_de_todo_el_sector(self):
        an = self.informe([anuncio("1", "A", 1), anuncio("1", "A", 2), anuncio("2", "B", 1)])
        self.assertRegex(an["titular"] + " " + an["subtitulo"], r"marcas analizadas")

    def test_manda_quien_llega_a_mas_gente_no_quien_mas_publica(self):
        muchos = [anuncio("1", "Muchos", i) | {"eu_total_reach": 100} for i in range(5)]
        pocos = [anuncio("2", "Lejos", 9) | {"eu_total_reach": 9000}]
        an = self.informe(muchos + pocos)
        self.assertIn("Lejos", an["titular"] + an["subtitulo"])
        self.assertNotIn("Muchos juega", an["titular"])
        self.assertIn("poco recorrido", an["marcas"]["1"]["conclusion"])


class Lectura(unittest.TestCase):
    def ofertas(self, texto):
        return [o for _, o in lectura.ofertas(texto)]

    def test_las_ofertas_salen_completas_y_siempre_igual(self):
        casos = {
            "Matrícula GRATIS y sin permanencia": ["Matrícula gratis", "Sin permanencia"],
            "8 semanas totalmente gratis": ["8 semanas gratis"],
            "Desde solo 19,90€/mes": ["Desde 19,90 €/mes"],
            "Este finde -25% y 2x1": ["−25 %", "2x1"],
            "Hasta un 40 % de descuento": ["Hasta −40 %"],
            "Ahorra 50 € al reservar": ["50 € de ahorro o regalo"],
        }
        for texto, esperado in casos.items():
            self.assertEqual(sorted(self.ofertas(texto)), sorted(esperado), texto)

    def test_no_inventa_ofertas(self):
        for texto in ("100% natural", "Tenemos horas de sobra para ti", "Los menores de 16 años acceden con un adulto"):
            self.assertEqual(self.ofertas(texto), [], texto)

    def test_de_varios_precios_desde_se_queda_con_el_menor(self):
        self.assertEqual(self.ofertas("Vuelos desde €12.00, desde €6.00 y desde €21.00"), ["Desde 6 €"])
        self.assertEqual(self.ofertas("Alicante desde 327€, Oporto desde 145€"), ["Desde 145 €"])

    def test_un_precio_de_pasada_no_es_una_oferta(self):
        from datetime import date
        met = metricas.calcular([anuncio("1", "A", 1, "Comer dentro de una cueva con menú por 20€"),
                                 anuncio("1", "A", 2, "Reserva por 10€"), anuncio("1", "A", 3, "Hoy, reserva por 10€")],
                                date(2026, 11, 27))
        self.assertEqual([o["texto"] for o in met["marcas"][0]["ofertas"]], ["10 €"])

    def test_las_expresiones_y_las_zonas_se_leen_en_espanol(self):
        from motor import perfil
        mensajes = [{"titulo": "", "texto": "Black Friday en tu agencia"}]
        self.assertIn("Black Friday", [p["palabra"] for p in perfil.palabras(mensajes, "Marca")])
        zonas = perfil.lugares([{"target_locations": [{"name": "Balearic Islands"}]}])["zonas"]
        self.assertEqual(zonas[0]["nombre"], "Islas Baleares")

    def test_las_palabras_se_leen_enteras(self):
        self.assertNotIn("Comodidad", lectura.argumentos("Una manzana apetecible"))
        self.assertIn("Comodidad", lectura.argumentos("Reserva desde la app"))

    def test_aparta_las_ofertas_de_empleo(self):
        from datetime import date
        ads = [anuncio("1", "A", 1), anuncio("1", "A", 2, "¿Eres Personal Trainer? Únete a nuestro equipo")]
        m = metricas.calcular(ads, date(2026, 11, 27))
        self.assertEqual((m["total_anuncios"], m["empleo_apartados"]), (1, 1))
        self.assertEqual(metricas.calcular(ads, date(2026, 11, 27), apartar_empleo=False)["total_anuncios"], 2)

    def test_agrupa_las_copias_de_un_mismo_mensaje(self):
        from datetime import date
        ads = [anuncio("1", "A", i) | {"eu_total_reach": 10 * i} for i in (1, 2, 3)]
        g = metricas.calcular(ads, date(2026, 11, 27))["marcas"][0]["mensajes"]
        self.assertEqual((len(g), g[0]["copias"], g[0]["alcance"]), (1, 3, 60))
        self.assertIn("id=10003&", g[0]["url"])  # enlaza la copia que más lejos ha llegado


class Informe(ConEntorno):
    def test_el_texto_de_un_anuncio_no_puede_inyectar_codigo(self):
        from datetime import date

        from motor import informe
        malo = "</script><img src=x onerror=alert(1)>"
        sol = Solicitud("Gimnasios")
        sol.fecha = date(2026, 11, 27)
        limpio = {"ad_snapshot_url": meta_api.enlace_publico("1")}  # como lo entrega el recolector
        met = metricas.calcular([anuncio("1", malo, 1, malo) | limpio], sol.fecha)
        html = informe.generar(sol, met, analisis.analizar(sol, met, False), False, self.tmp).read_text(encoding="utf-8")
        self.assertNotIn("<img src=x", html)
        self.assertEqual(html.count("<script"), 1)  # solo el script propio del informe
        self.assertNotIn("</script><img", html)


class Portada(unittest.TestCase):
    def met(self, reparto):
        """reparto: {marca: (anuncios, alcance por anuncio, días activo)}"""
        from datetime import date, timedelta
        ads = []
        for i, (nombre, (n, alcance, dias)) in enumerate(reparto.items()):
            for j in range(n):
                ads.append(anuncio(str(i + 1), nombre, j, f"Anuncio {j} de {nombre}") | {
                    "eu_total_reach": alcance,
                    "ad_delivery_start_time": (date(2026, 11, 27) - timedelta(days=dias)).isoformat()})
        return metricas.calcular(ads, date(2026, 11, 27))

    def test_cada_mercado_cuenta_su_historia(self):
        casos = {
            "dominio": {"A": (5, 9000, 20), "B": (5, 300, 20), "C": (5, 200, 20)},
            "duelo": {"A": (5, 1000, 20), "B": (5, 950, 20), "C": (2, 100, 20)},
            "ofensiva": {"A": (20, 100, 2), "B": (20, 105, 40), "C": (20, 103, 40), "D": (20, 101, 40)},
        }
        for tipo, reparto in casos.items():
            vistos = {titulares.portada(self.met(reparto), f"s{i}")["tipo"] for i in range(40)}
            self.assertIn(tipo, vistos, f"{tipo}: {vistos}")

    def test_el_mismo_informe_sale_igual_y_distintos_informes_varian(self):
        met = self.met({"A": (6, 5000, 100), "B": (12, 100, 2), "C": (3, 100, 30)})
        self.assertEqual(titulares.portada(met, "x"), titulares.portada(met, "x"))
        self.assertGreater(len({titulares.portada(met, f"informe-{i}")["titular"] for i in range(30)}), 3)

    def test_el_porcentaje_no_se_parte_en_dos_lineas(self):
        an = analisis.analizar(Solicitud("Gimnasios"), self.met({"A": (5, 9000, 20), "B": (5, 300, 20)}), False)
        self.assertNotIn(" %", an["titular"] + an["subtitulo"])

    def test_sin_alcance_no_habla_de_alcance(self):
        met = self.met({"A": (6, 0, 10), "B": (3, 0, 10)})
        for i in range(10):
            p = titulares.portada(met, str(i))
            self.assertNotIn("alcance", p["titular"] + p["subtitulo"])


class Perfil(unittest.TestCase):
    def test_publico_lugares_y_ritmo(self):
        from datetime import date
        ad = anuncio("1", "A", 1) | {
            "target_ages": ["25", "44"], "target_gender": "Women", "languages": ["es", "ca"],
            "target_locations": [{"name": "Málaga, España", "type": "CITY", "excluded": False},
                                 {"name": "Madrid, Spain", "type": "CITY", "excluded": True}]}
        m = metricas.calcular([ad], date(2026, 11, 27))["marcas"][0]
        self.assertEqual(m["publico"]["edades"], [0, 0, 100, 100, 0, 0, 0])
        self.assertEqual(m["publico"]["genero"], {"todos": 0, "mujeres": 100, "hombres": 0})
        self.assertEqual(m["lugares"]["zonas"], [{"nombre": "Málaga", "anuncios": 1}])
        self.assertEqual(sum(m["ritmo"]["dias_semana"]), 1)
        self.assertEqual([i["nombre"] for i in m["idiomas"]], ["Castellano", "Catalán"])

    def test_sin_datos_de_publico_no_inventa(self):
        from datetime import date
        m = metricas.calcular([anuncio("1", "A", 1)], date(2026, 11, 27))["marcas"][0]
        self.assertEqual((m["publico"]["genero"], m["publico"]["edades"][0], m["lugares"]["con_dato"]), (None, None, 0))


class Marcas(ConEntorno):
    def test_una_marca_ya_localizada_no_depende_de_la_busqueda(self):
        paginas.recordar("Basic-Fit", "555555", "Basic-Fit")
        self.meta({"555555": ("Basic-Fit", 3)})
        with mock.patch.object(meta_api, "buscar_anunciantes") as buscar:
            self.assertEqual(meta_api.resolver_marca("basic fit", "ES"), ("555555", "Basic-Fit"))
        buscar.assert_not_called()

    def test_compara_hasta_ocho_marcas_y_apunta_sus_paginas(self):
        nombres = marcas.CONOCIDAS["Bancos"]
        self.meta({f"{700000 + i}": (n, 1) for i, n in enumerate(nombres)})
        r = meta_api.recolectar(Solicitud("bancos"), log=lambda m: None)
        self.assertEqual(len({a["page_id"] for a in r.anuncios}), 8)
        self.assertEqual(len(paginas.cargar()), 8)

    def test_dice_que_lideres_se_han_comprobado_sin_encontrar_nada(self):
        paginas.recordar("McFit", "999999", "McFit")
        self.meta({"111111": ("Basic-Fit", 2), "222222": ("VivaGym", 2), "333333": ("Altafit", 2)})
        r = meta_api.recolectar(Solicitud("gimnasios"), log=lambda m: None)
        self.assertIn("McFit", r.sin_anuncios)
        self.assertIn("Synergym", r.no_localizadas)


class Flujo(ConEntorno):
    def cola(self, **campos):
        fila = dict.fromkeys(COLUMNAS, "") | {
            "id": "abc123def456", "email": EMAIL, "industria": "Gimnasios", "pais": "ES",
            "consentimiento": "si", "estado": "pendiente"} | campos
        ruta = self.tmp / "cola.csv"
        with ruta.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNAS)
            w.writeheader()
            w.writerow(fila)
        self.hoja = HojaCSV(ruta)
        self.correo = CorreoPrueba(self.tmp / "emails")
        self.carpeta = self.tmp / "informes"

    def fila(self):
        return self.hoja._leer()[0]

    def emails(self):
        return list((self.tmp / "emails").glob("*.html"))

    def generar(self):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            problemas = procesar.generar(self.hoja, self.correo, "meta", self.carpeta, "https://web.test")
        return problemas, salida.getvalue()

    def enviar(self, publicado=True):
        with contextlib.redirect_stdout(io.StringIO()):
            return procesar.enviar(self.hoja, self.correo, self.carpeta, "https://web.test", lambda url: publicado)

    def test_primero_se_genera_y_solo_se_envia_cuando_esta_publicado(self):
        self.meta({"111111": ("Basic-Fit", 5), "222222": ("McFit", 3)})
        self.cola(marcas="Basic-Fit, McFit")
        problemas, registro = self.generar()
        self.assertEqual((problemas, self.fila()["estado"], self.emails()), (0, "generado", []))
        self.assertNotIn(EMAIL, registro)

        for archivo in self.carpeta.iterdir():
            contenido = archivo.read_text(encoding="utf-8")
            self.assertNotIn(TOKEN, contenido, archivo.name)
            self.assertNotIn(EMAIL, contenido, archivo.name)

        self.assertEqual(self.enviar(publicado=False), 1)
        self.assertEqual((self.fila()["estado"], self.emails()), ("generado", []))

        self.assertEqual(self.enviar(), 0)
        self.assertEqual(self.fila()["estado"], "enviado")
        self.assertIn(self.fila()["informe"], self.emails()[0].read_text(encoding="utf-8"))

    def test_si_falta_el_archivo_se_vuelve_a_generar(self):
        self.cola(estado="generado", informe="https://web.test/informes/no-existe.html")
        self.enviar()
        self.assertEqual(self.fila()["estado"], "pendiente")

    def test_token_caducado_deja_la_solicitud_pendiente(self):
        self.cola()
        with mock.patch.object(meta_api, "_pedir", side_effect=ErrorMetaGlobal("token caducado")):
            problemas, _ = self.generar()
        self.assertEqual((problemas, self.fila()["estado"], self.emails()), (1, "pendiente", []))

    def test_un_bloqueo_de_meta_solo_avisa_una_vez_al_dia(self):
        self.cola()
        with mock.patch.object(meta_api, "_pedir", side_effect=ErrorMetaGlobal("API access blocked")):
            avisos = [self.generar()[0] for _ in range(3)]
            self.assertEqual((avisos, self.fila()["estado"]), ([1, 0, 0], "pendiente"))
            # Al día siguiente, si sigue fallando, se recuerda
            self.hoja.actualizar(self.hoja.filas("pendiente")[0], error="2000-01-01: API access blocked")
            self.assertEqual(self.generar()[0], 1)

    def test_al_recuperarse_meta_se_entrega_y_se_borra_el_error(self):
        self.meta({"111111": ("Basic-Fit", 2)})
        self.cola(marcas="Basic-Fit", error="2000-01-01: API access blocked")
        self.generar()
        self.assertEqual((self.enviar(), self.fila()["estado"], self.fila()["error"]), (0, "enviado", ""))

    def test_un_informe_sin_publicar_solo_avisa_una_vez(self):
        self.meta({"111111": ("Basic-Fit", 2)})
        self.cola(marcas="Basic-Fit")
        self.generar()
        self.assertEqual([self.enviar(publicado=False) for _ in range(3)], [1, 0, 0])
        self.assertEqual(self.enviar(), 0)
        self.assertEqual(self.fila()["estado"], "enviado")

    def test_sin_anuncios_se_avisa_por_email(self):
        self.meta({})
        self.cola(marcas="Inventada")
        problemas, _ = self.generar()
        self.assertEqual((problemas, self.fila()["estado"]), (0, "sin_resultados"))
        self.assertIn("Inventada", self.emails()[0].read_text(encoding="utf-8"))

    def test_retoma_una_fila_a_medias(self):
        self.meta({"111111": ("Basic-Fit", 2)})
        self.cola(estado="procesando", marcas="Basic-Fit")
        self.generar()
        self.assertEqual(self.fila()["estado"], "generado")

    def test_email_no_valido_no_sale_en_el_registro(self):
        self.cola(email="mal@escrito")
        problemas, registro = self.generar()
        self.assertEqual((problemas, self.fila()["estado"]), (1, "error"))
        self.assertNotIn("mal@escrito", registro)


if __name__ == "__main__":
    unittest.main()


class VariedadDeTextos(unittest.TestCase):
    def relato(self, industria):
        from datetime import date

        from motor import sintesis
        from motor.ejemplo import anuncios_de_ejemplo
        sol = Solicitud.desde_texto(industria)
        sol.fecha = date(2026, 12, 1)
        met = metricas.calcular(anuncios_de_ejemplo(sol), sol.fecha)
        return sintesis.construir(sol, met, analisis.analizar(sol, met, False), "1 de diciembre de 2026")

    def test_el_mismo_informe_dice_siempre_lo_mismo(self):
        a, b = self.relato("Gimnasios"), self.relato("Gimnasios")
        self.assertEqual([c["titulo"] for c in a["capitulos"]], [c["titulo"] for c in b["capitulos"]])

    def test_sectores_distintos_no_repiten_los_mismos_titulos(self):
        sectores = ("Gimnasios", "Moda", "Seguros de coche", "Bancos", "Perfumes", "Viajes")
        titulos = [[c["titulo"] for c in self.relato(s)["capitulos"]] for s in sectores]
        # ningún título puede salir igual en la mitad o más de los informes
        from collections import Counter
        cuenta = Counter(t for lista in titulos for t in set(lista))
        self.assertLess(max(cuenta.values()), len(sectores) / 2, cuenta.most_common(3))


class MotorExperto(unittest.TestCase):
    """El análisis sin IA de pago: específico de cada modelo de negocio y con cifras comprobables."""
    SECTORES = ("Gimnasios", "Moda", "Seguros de coche", "Bancos", "Viajes", "Clínicas dentales", "Academias de inglés", "Concesionarios")

    @classmethod
    def setUpClass(cls):
        from datetime import date

        from motor import sintesis
        from motor.ejemplo import anuncios_de_ejemplo
        from motor.experto import taxonomia
        cls.casos = {}
        for ind in cls.SECTORES:
            sol = Solicitud.desde_texto(ind)
            sol.fecha = date(2026, 12, 1)
            met = metricas.calcular(anuncios_de_ejemplo(sol), sol.fecha)
            taxonomia.enriquecer(met, ind, log=lambda m: None)
            an = analisis.analizar(sol, met, False)
            cls.casos[ind] = (sol, met, an, sintesis.construir(sol, met, an, "1 de diciembre de 2026"))

    def test_el_analisis_sale_del_motor_experto(self):
        for ind, (_, met, an, _) in self.casos.items():
            self.assertEqual(an["fuente"], "experto", ind)
            self.assertEqual(met["categorias"]["fuente"], "experto", ind)
            self.assertGreaterEqual(len(an["resumen"]), 3, ind)
            self.assertTrue(an["recomendaciones"], ind)
            self.assertTrue(an["carta"], ind)

    def test_las_tesis_cambian_entre_modelos_de_negocio(self):
        tipos = [an["portada"]["tipo"] for _, _, an, _ in self.casos.values()]
        self.assertGreaterEqual(len(set(tipos)), 3, tipos)
        titulares = [an["titular"] for _, _, an, _ in self.casos.values()]
        self.assertEqual(len(set(titulares)), len(titulares), titulares)

    def test_las_categorias_son_propias_de_cada_sector(self):
        productos = {ind: set(met["categorias"]["productos"]) for ind, (_, met, _, _) in self.casos.items()}
        self.assertNotEqual(productos["Bancos"], productos["Moda"])
        self.assertTrue(productos["Bancos"] & {"Cuenta", "Hipoteca", "Tarjeta"}, productos["Bancos"])

    def test_la_inversion_es_una_horquilla_creible(self):
        for ind, (_, met, an, rel) in self.casos.items():
            inv = an["inversion"]
            self.assertLess(inv["lo"], inv["hi"], ind)
            self.assertTrue(inv["texto"].startswith("entre "), inv["texto"])
            cap = next(c for c in rel["capitulos"] if c["id"] == "inversion")
            self.assertIn("estimación", cap["lectura"])
            self.assertAlmostEqual(sum(m["inversion"]["cuota"] for m in met["marcas"]), 100, delta=len(met["marcas"]))

    def test_los_capitulos_llevan_la_lectura_experta(self):
        for ind, (_, _, _, rel) in self.casos.items():
            self.assertTrue(any(c.get("experto") for c in rel["capitulos"]), ind)

    def test_sin_alcance_no_se_inventa_inversion(self):
        from motor.experto import inversion
        self.assertIsNone(inversion.estimar({"alcance_total": 0, "marcas": []}, "gimnasios"))

    def test_los_textos_no_dicen_cosas_imposibles(self):
        for ind, (_, _, an, _) in self.casos.items():
            todo = json.dumps(an, ensure_ascii=False)
            self.assertNotIn("solo el 0 %", todo, ind)
            self.assertNotIn("None", todo, ind)


class LecturaDelSectorConIA(unittest.TestCase):
    """La IA define las categorías del sector; el código calcula las cifras."""

    @staticmethod
    def _respuesta_simulada(sector, pais, filas):
        productos, formatos = ["Plan mensual", "Clases dirigidas", "Entrenador personal"], ["Catálogo y precio", "Creador", "Marca"]
        propuestas = ["Sin permanencia", "Ambiente de comunidad", "Resultados visibles", "Precio bajo"]
        return {
            "como_se_compite": "Se compite por precio y por comunidad.",
            "productos": [{"nombre": p, "descripcion": f"Anuncios de {p.lower()}."} for p in productos],
            "propuestas": [{"nombre": p, "descripcion": f"Promete {p.lower()}."} for p in propuestas],
            "ganchos": [{"nombre": "Precio desde", "descripcion": "Un precio de entrada."}],
            "formatos": [{"nombre": f, "descripcion": f"Contado como {f.lower()}."} for f in formatos],
            "mensajes": [{"id": f["id"], "producto": productos[i % 3], "propuestas": [propuestas[i % 4]],
                          "gancho": "Precio desde" if i % 2 else "", "oferta": "Desde 19 €" if i % 2 else "",
                          "formato": formatos[i % 3], "etapa": ["Descubrimiento", "Consideración", "Conversión"][i % 3]}
                         for i, f in enumerate(filas)],
        }

    def _generar(self, respuesta):
        from motor import pipeline, sector_ia
        sol = Solicitud.desde_texto("gimnasios")
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(sector_ia, "_llamar", side_effect=respuesta), \
                mock.patch.object(analisis, "_por_claude", side_effect=RuntimeError("sin IA")), \
                mock.patch("motor.pdf.generar_pdf", side_effect=RuntimeError("sin PDF")):
            r = pipeline.generar_informe(sol, "ejemplo", True, Path(tmp), log=lambda m: None)
            html = Path(r.archivo).read_text(encoding="utf-8")
            datos = json.loads(Path(r.archivo).with_suffix(".json").read_text(encoding="utf-8")) \
                if Path(r.archivo).with_suffix(".json").exists() else None
        return html, datos

    def test_las_categorias_del_sector_llegan_al_informe(self):
        html, _ = self._generar(self._respuesta_simulada)
        self.assertIn('id="sector"', html)
        self.assertIn("Se compite por precio y por comunidad.", html)
        self.assertIn("Entrenador personal", html)
        self.assertIn("Creador", html)  # un formato definido por la IA
        # las categorías genéricas de las reglas ya no aparecen como argumentos
        self.assertNotIn('"Confianza"', html)

    def test_si_la_ia_falla_sale_con_las_reglas(self):
        html, _ = self._generar(RuntimeError("sin conexión"))
        # sin IA, el motor experto construye el mapa del sector por su cuenta
        self.assertIn("Cómo se cuentan los anuncios", html)
        self.assertNotIn("Se compite por precio y por comunidad.", html)
        self.assertIn('id="mensajes"', html)

    def test_clasificacion_incompleta_se_descarta(self):
        from motor import sector_ia
        met = {"marcas": [{"page_id": "1", "nombre": "A", "mensajes": [
            {"titulo": "t", "texto": f"texto {i}", "alcance": 10, "dias": 3, "sin_texto": False} for i in range(10)]}]}
        filas, por_id = sector_ia._entrada("gimnasios", met)
        res = self._respuesta_simulada("gimnasios", "España", filas[:5])  # solo la mitad clasificada
        self.assertFalse(sector_ia.aplicar(met, res, por_id))
        self.assertNotIn("categorias", met)

    def test_mapa_suma_cien_por_dimension(self):
        from motor import ejemplo, sector_ia
        sol = Solicitud.desde_texto("gimnasios")
        met = metricas.calcular(ejemplo.anuncios_de_ejemplo(sol), sol.fecha)
        filas, por_id = sector_ia._entrada("gimnasios", met)
        self.assertTrue(sector_ia.aplicar(met, self._respuesta_simulada("gimnasios", "España", filas), por_id))
        for dim in ("productos", "formatos", "etapas"):
            total = sum(v["pct"] for v in met["sector"][dim]["total"].values())
            self.assertAlmostEqual(total, 100, delta=2)
        self.assertEqual(met["categorias"]["fuente"], "ia")
        self.assertTrue(all(set(m["argumentos"]) <= set(met["categorias"]["argumentos"]) for m in met["marcas"]))
