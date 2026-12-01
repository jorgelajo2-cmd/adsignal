# AdSignal

**Informes automáticos de los anuncios de tu competencia.** Eliges entre 150 sectores en la web y recibes por email un informe interactivo con lo que anuncian hasta 8 marcas líderes de ese mercado en España en Meta: a cuánta gente llegan, qué lanzan, qué argumentos y ofertas usan y qué anuncios mantienen activos más tiempo.

🔗 **Web:** https://jorgelajo2-cmd.github.io/adsignal

---

## Cómo funciona

```
Landing ──► Make (webhook) ──► Google Sheets "Solicitudes"  ← cola de trabajo (estado: pendiente)
                                        │
            GitHub Actions (lo lanza Make; programado como respaldo)
                                        │  1. generar: API de la Biblioteca de anuncios de Meta
                                        │              métricas (código, siempre exactas)
                                        │              análisis de textos (Claude o reglas)
                                        │              informe HTML + PDF, contacto en Brevo (CRM)
                                        │  2. publicar: GitHub Pages (web e informes)
                                        │  3. enviar:   email con el enlace, ya publicado
                                        ▼
            estado: enviado · sin_resultados · error
```

## Seguridad y fiabilidad

- Meta incluye el token en el enlace de cada anuncio: se sustituye por el enlace público al recoger los datos, y nada que lo contenga llega a guardarse.
- Los registros de GitHub Actions son públicos: no muestran emails ni claves.
- Si el token caduca o Meta limita las peticiones, las solicitudes siguen pendientes y se reintentan.
- Una marca que no se encuentra se indica en el informe; nunca se sustituye por otra parecida.

| Pieza | Herramienta | Qué demuestra |
|---|---|---|
| Captación | Landing propia + UTMs + evento `generate_lead` | Funnel y medición |
| Integración | Make (webhook → Google Sheets) | Automatización no-code, mapeo de datos |
| Cola de trabajo | Google Sheets con `id` y `estado` | Diseño de procesos robustos (sin duplicados, trazabilidad de errores) |
| Datos | API de la Biblioteca de anuncios de Meta | Trabajo con APIs, paginación, límites |
| Análisis | Python + Claude | Métricas de paid media, IA con salida estructurada |
| CRM y email | Brevo (atributos, listas, email transaccional) | Segmentación y automatización de email |
| Orquestación | GitHub Actions + Pages | Despliegue y ejecución programada |

## Métricas del informe

- **Alcance**: suma de las personas de la UE a las que ha llegado cada anuncio (dato de Meta; repite personas y no es gasto)
- **Anuncios activos** y cuota de cada marca entre las analizadas
- **Lanzamientos** por semana, de los anuncios que siguen activos
- **Días activo**: un anuncio que dura semanas suele ser uno que funciona
- **Mensajes**: textos distintos; las copias de un mismo texto se agrupan
- **Argumentos y ofertas**: detectados por palabras, con etiquetas completas («Matrícula gratis», «Desde 19,90 €/mes»)
- **Plataformas**: Facebook, Instagram, Messenger, Audience Network, Threads

Los anuncios de ofertas de empleo se apartan. Los números se calculan con código. La IA solo redacta y tiene prohibido inventar cifras.

## El informe

- **Portada propia de cada mercado**: el motor puntúa varias historias (una marca domina, hay un duelo, quien más publica no es quien más llega, alguien acelera, una oferta se repite, un anuncio resiste…) y cada una tiene su titular y su diseño.
- **Lo esencial** en cifras, y secciones de presencia, ritmo, mensajes, ofertas, público (edad, género, zonas, idiomas, plataformas) y huecos por probar.
- Cada gráfico explica cómo leerse y añade una frase con **lo que dice**, que cambia al filtrar por marca.
- Paneles ampliables con vista de tabla, anuncios detrás de cada dato, buscador y ficha por marca. El PDF reproduce la misma composición.

El público es la segmentación que la marca configura en sus anuncios, no quién los ve.

## Estructura

```
web/                 Landing, privacidad e informes publicados
motor/               Motor de informes
  solicitud.py       Validación de la petición (sector y marcas; solo España)
  meta_api.py        Recolector de la API de Meta
  sectores.py        Catálogo de sectores y sus búsquedas (genera web/sectores.js)
  marcas.py          Marcas líderes de cada sector, por orden
  paginas.json       Números de página ya localizados (los guarda el flujo)
  lectura.py         Argumentos, ofertas y ofertas de empleo en los textos
  perfil.py          Público, ritmo, redacción y palabras de cada marca
  titulares.py       La historia de portada de cada informe
  relevancia.py      Descarta el ruido al buscar por palabras
  seguridad.py       Evita que claves o emails acaben en sitios públicos
  metricas.py        Cálculo de métricas
  analisis.py        Interpretación con Claude o reglas
  informe.py         Generación del HTML
  hoja.py            Cola de trabajo en Google Sheets
  correo.py          Brevo: email y contactos
  procesar.py        Procesador de solicitudes pendientes
.github/workflows/   Ejecución programada y publicación
```

## Uso local

```bash
pip install -r requirements.txt
python -m motor --industria "gimnasios"                    # un informe con datos de ejemplo
python -m motor.sectores                                   # tras editar el catálogo, actualiza la lista de la web
python -m motor.procesar --prueba                          # procesa una cola CSV sin enviar emails
python probar_api.py "Basic-Fit" "McFit"                   # prueba la API real (pide el token sin mostrarlo)
python -m unittest discover -s tests                       # pruebas, sin red ni credenciales
```

## Limitaciones

- Solo analiza España. La API de Meta ofrece todos los anuncios en la UE y Reino Unido; centrarse en un país permite afinar los sectores.
- La API no sabe de sectores ni busca páginas por nombre. Cada sector tiene una lista editorial de marcas líderes; si menos de 3 tienen anuncios, se completa buscando palabras y quedándose con los anunciantes de más alcance. Una marca que no se localiza se indica en el informe: apunta su número de página en `motor/paginas.json`.
- Sin token de Meta, el sistema funciona con datos de ejemplo, y así se indica en cada informe.

---

Proyecto de marketing digital: captación, CRM, automatización y análisis de paid media.
