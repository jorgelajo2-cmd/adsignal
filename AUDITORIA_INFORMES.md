# Auditoría de los informes de AdSignal

Fecha: 3 de diciembre de 2026 · Rama: `feat/calidad-datos-y-visualizacion`

## 1. Qué se ha revisado

- Los 18 informes publicados en `web/informes/`. Solo **uno usa datos reales y el formato actual**: viajes, del 1 de diciembre. Los demás son datos de ejemplo o versiones antiguas del motor (gimnasios 30-nov, running, vino, perfumes y supermercados).
- Todo el procesamiento: recogida (`meta_api.py`), métricas (`metricas.py`, `perfil.py`), lectura de textos (`lectura.py`), interpretación (`analisis.py`, `titulares.py`) y presentación (`informe.html`, `informe.js`).

**Conclusión general:** la parte visual está bien resuelta. El problema está en la capa de análisis: el informe enseña **datos**, pero casi nunca dice **qué significan ni qué hacer con ellos**. Además, varios datos de base salen mal o engañan.

## 2. Problemas encontrados

### A. Calidad del dato

| # | Problema | Ejemplo real (viajes) | Impacto |
|---|---|---|---|
| A1 | **La taxonomía de argumentos solo servía para gimnasios.** Las palabras clave eran «matrícula», «resultados», «tus objetivos»… | Halcón Viajes y Waynabox: **0 argumentos** detectados. «Si ya has confiado en nosotros» no contaba como confianza, ni «nos encargamos de todo, sin estrés» como comodidad. | Las secciones de mensajes y huecos quedaban vacías o eran falsas en cualquier sector que no fuera fitness. |
| A2 | **Sesgo de supervivencia en el ritmo.** Solo se descargan anuncios activos, así que las semanas antiguas siempre parecen tener menos lanzamientos. | «66 anuncios esta semana, 19 más que la anterior»: la comparación salía siempre al alza. | El dato de «quién acelera» era estructuralmente engañoso. |
| A3 | **El alcance acumulado premia la antigüedad.** `eu_total_reach` se suma desde el primer día: un anuncio de hace 8 meses siempre «gana». | El titular de viajes destacaba una pieza de Civitatis de 249 días. | No se distinguía quién invierte **ahora** de quién acumula campañas antiguas. |
| A4 | **Público = segmentación configurada, no audiencia real.** No se pedía el desglose real por edad y sexo que Meta publica para los anuncios servidos en la UE. | Casi todas las marcas salían con «18-65+, todos los géneros»: no aporta nada. | La sección de público apenas decía nada. |
| A5 | **Mensajes duplicados.** Dos textos que solo cambiaban en un emoji o en un espacio contaban como mensajes distintos. | — | Más mensajes de los reales y porcentajes inflados. |
| A6 | **Indicadores sin mínimo de muestra.** «Concentración» con 5 mensajes. | «98 % del alcance de Halcón sale de 3 mensajes» (tenía 5). | Hallazgos llamativos pero vacíos. |
| A7 | **Ofertas de sectores no fitness sin detectar**: cancelación gratis, pago a plazos, precio garantizado, códigos de descuento, Navidad… | Civitatis, Halcón y Waynabox: 0 ofertas. | La sección de ofertas solo servía a unos pocos sectores. |

### B. Calidad del análisis

| # | Problema | Ejemplo real |
|---|---|---|
| B1 | **No hay análisis de competencia.** Cada marca tenía una frase genérica que se repetía en casi todas. | «Mantiene lo que tiene: la mitad de sus anuncios lleva X días o más» aparecía en 6 de 8 marcas. |
| B2 | **No hay resumen ni conclusiones.** Quien no sabe leer gráficos no se lleva nada. | — |
| B3 | **No hay comparativa directa entre marcas** en una sola vista. | — |
| B4 | **Los «huecos» eran ruido.** | «El domingo está tranquilo» (es el día en que los equipos no lanzan, no una oportunidad), «Messenger está casi vacío», «Nadie habla de resultados» en viajes. |
| B5 | **Hallazgos triviales.** | «La oferta más compartida: Black Friday, la usan 2 de 6». |
| B6 | **Titulares vagos.** | «La pieza que ha resistido a todas las demás» (sin decir de quién). |
| B7 | **No hay recomendaciones** de qué hacer. | — |
| B8 | **La IA no se está usando.** Todos los informes reales dicen `fuente: reglas`: o el secreto `ANTHROPIC_API_KEY` no está configurado en GitHub, o la llamada falla. Además, la IA recibía poco contexto y no podía redactar ni el resumen ni los huecos. | — |

## 3. Mejoras ya hechas

### Datos
- **Taxonomía multisector** (`lectura.py`): se han ampliado los 8 argumentos con vocabulario de viajes, banca, retail, alimentación y servicios. También hay dos nuevos: **Inspiración** (experiencias, emoción) y **Testimonio** (clientes o creadores en primera persona: «publi», «en mi caso…»). Por fin se detecta el contenido de creadores que usa eDreams.
- **Ofertas nuevas:** cancelación gratis, pago a plazos, precio garantizado, código de descuento, cashback, sin compromiso, sin cuota, Navidad, San Valentín, Vuelta al cole, Día de la Madre/Padre…
- **Historial de 12 semanas sin sesgo** (`meta_api.py`): una segunda consulta ligera por marca (`ad_active_status=ALL`) trae también los anuncios ya apagados. De ahí salen los lanzamientos reales por semana, el **% de anuncios que se apagan en menos de 7 días** (cuánto testea cada marca) y la vida media. Si Meta no lo da, el informe sale igual y avisa en «Cómo leer las cifras».
- **Audiencia real** (`perfil.entrega`): se pide `age_country_gender_reach_breakdown` y se calcula a qué edades y sexos llegó de verdad cada marca.
- **Adónde lleva el clic** (`perfil.destinos`): web propia (con dominio), app o WhatsApp/Messenger.
- **Alcance del último mes y alcance por día** de cada mensaje: separan quién empuja ahora de quién acumula.
- **Ángulo distintivo:** el argumento que una marca usa mucho más que el resto (por ejemplo, «comodidad: 29 % frente al 4 %»).
- **Rendimiento por argumento:** qué argumentos acompañan a los mensajes que más gente alcanzan al día (presentado como correlación, no como garantía).
- Mensajes casi idénticos agrupados, mínimos de muestra en concentración y anuncios sin texto (vídeo o catálogo) identificados aparte.

### Análisis (`analisis.py`, reescrito)
- **En 30 segundos:** de 3 a 5 conclusiones en lenguaje llano (quién manda, quién gana terreno, cómo se vende en este mercado, qué pieza mirar, dónde hay hueco).
- **Perfil competitivo de cada marca:** cómo invierte (*En plena campaña · Prueba y descarta · Pocas piezas, mucho alcance · Mucho volumen, poco alcance · Siempre activa · Presencia mínima*), qué vende (*precio / marca / mixto*, con su %), en qué se diferencia, su pieza clave, a quién llega, adónde lleva y **qué aprender de ella**.
- **Hallazgos con umbrales:** «Quién gana terreno», «El argumento que más alcance trae», «Dos maneras de vender», «Quién prueba más»… Se han quitado los triviales.
- **Huecos con evidencia:** argumentos poco usados ordenados por cuánto rinden cuando alguien los usa, nadie deja probar gratis, mayores de 55 fuera de la segmentación, nadie usa lenguas cooficiales, nadie hace preguntas. Se han eliminado «el domingo» y «Messenger».
- **Qué haríamos nosotros:** recomendaciones accionables, cada una apoyada en un dato.
- **IA mejorada y vigilada:** recibe métricas, borrador, perfiles y hasta 20 textos por marca con su alcance. Reescribe resumen, perfiles y recomendaciones. **Cada texto se comprueba: si contiene una cifra que no está en los datos, se descarta** y se queda el de las reglas.

### Informe
- Secciones nuevas: **En 30 segundos**, **Cara a cara** (tabla comparativa de todas las marcas), **Qué haríamos nosotros** y fichas de marca con el perfil completo. Funcionan también en el PDF.
- La nota de método indica si la comparación entre semanas incluye los anuncios apagados o no.

Comprobado: los 56 tests pasan y un informe de ejemplo se genera completo (HTML + PDF).

## 3 bis. Cambio de enfoque: cada sector, su propio mapa

Las categorías fijas (argumentos, ofertas) no sirven: cada sector compite con su propio lenguaje. Ahora (`motor/sector_ia.py`):

1. **Claude lee todos los mensajes del informe** (hasta 80 por marca) y construye el mapa de ESE sector: qué se anuncia (productos), qué se promete (propuestas), con qué mecánica comercial (ganchos) y cómo se cuenta (formatos). Escribe también 2-4 frases sobre cómo se compite en ese mercado.
2. **Clasifica cada mensaje** en ese mapa, más la etapa de compra (descubrimiento, consideración, conversión).
3. **El código calcula todas las cifras** a partir de esas etiquetas: % de mensajes y de alcance por marca y en total, ángulo distintivo, rendimiento por propuesta y ofertas. Si la clasificación vuelve incompleta (menos del 80 % de los mensajes), se descarta.
4. Todo lo posterior (hallazgos, huecos, perfiles de marca, titulares, gráficos y la segunda llamada a Claude, que ahora recibe el mapa del sector) usa esas categorías. Hallazgos nuevos: «Lo que más se anuncia» y «El formato que más alcance trae». Hueco nuevo: un formato que casi nadie usa pero que concentra mucho alcance.
5. Sección nueva en el informe: **«Cómo se compite en {sector}»**, con matrices de marcas por productos, formatos y etapas, y la definición de cada categoría.

Las reglas de `lectura.py` quedan solo como respaldo cuando no hay IA.

## 4. Pendiente y recomendado

1. **Configurar `ANTHROPIC_API_KEY` en GitHub** (Settings → Secrets → Actions) y revisar el registro de la próxima ejecución. Es la mejora con más impacto: la IA lee los textos y explica la propuesta de valor de cada marca, algo que las reglas no pueden hacer.
2. **Probar con datos reales de Meta** con el token vigente: confirmar que la consulta del historial (`ad_active_status=ALL` + `ad_delivery_date_min`) y el campo `age_country_gender_reach_breakdown` responden como se espera. Ambos tienen plan B: si fallan, el informe sale como antes.
3. **Panel de edades en la web:** usar la audiencia real cuando exista. Ahora mismo el dato está en las fichas y en el resumen, pero el gráfico sigue mostrando la segmentación.
4. **Tests nuevos** para historial, audiencia real, ángulo distintivo, huecos y comprobación de cifras de la IA.
5. **Email:** sustituir las «tendencias» por los puntos de «En 30 segundos» (ya se rellenan con ellos).
6. **Guardar los anuncios en bruto** de cada informe (fuera de `web/`) para poder regenerar informes antiguos cuando mejore el motor, sin volver a llamar a Meta.
7. Volver a generar los informes publicados de ejemplo para que la web muestre el formato nuevo.
