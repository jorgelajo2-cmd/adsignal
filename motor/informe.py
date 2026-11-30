"""Rellena la plantilla HTML con las métricas y el análisis."""
from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from . import lectura, metricas
from .seguridad import comprobar_publicable
from .solicitud import Solicitud

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
# La plantilla incrusta informe.css e informe.js: cada informe es un archivo autónomo
_RAIZ = Path(__file__).parent
_env = Environment(loader=FileSystemLoader([_RAIZ / "plantillas", _RAIZ.parent / "web"]),
                   autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)


def datos_interactivos(met: dict, an: dict) -> dict:
    """Lo que necesitan los gráficos del informe."""
    marcas = []
    for m in met["marcas"]:
        marcas.append({
            "id": m["page_id"], "nombre": m["nombre"], "activos": m["activos"], "alcance": m["alcance"],
            "nuevos": m["nuevos"], "mediana": m["mediana_dias"], "maximo": m["max_dias"], "semanas": m["semanas"],
            "tramos": m["tramos"], "plataformas": m["plataformas"], "argumentos": m["argumentos"],
            "ofertas": m["ofertas"], "nMensajes": m["n_mensajes"], "mensajes": m["mensajes"],
            "conclusion": an["marcas"].get(m["page_id"], {}).get("conclusion", ""),
        })
    return {
        "fecha": met["fecha_ref"],
        "argumentos": {nombre: significado for nombre, (significado, _) in lectura.ARGUMENTOS.items()},
        "tiposOferta": list(lectura.TIPOS_OFERTA),
        "tramos": [nombre for nombre, _, _ in metricas.TRAMOS],
        "marcas": marcas,
    }


def _json_en_html(datos: dict) -> Markup:
    # Dentro de <script>: escapando «<», ningún texto de un anuncio puede cerrar la etiqueta
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    return Markup(texto.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def generar(sol: Solicitud, met: dict, an: dict, ejemplo: bool, carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    f = sol.fecha
    html = _env.get_template("informe.html").render(
        sol=sol, met=met, an=an, ejemplo=ejemplo, pdf_nombre=f"{sol.nombre_archivo}.pdf",
        datos_json=_json_en_html(datos_interactivos(met, an)),
        fecha_larga=f"{f.day} de {MESES[f.month - 1]} de {f.year}",
    )
    destino = carpeta / f"{sol.nombre_archivo}.html"
    # Guardamos también los datos: sirven para depurar, para el dashboard y para componer el email
    # Sin el email: este archivo se publica junto al informe
    solicitud = {k: v for k, v in sol.__dict__.items() if k != "email"} | {"fecha": f.isoformat()}
    datos = {"solicitud": solicitud, "ejemplo": ejemplo, "metricas": met, "analisis": an}
    texto_json = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    comprobar_publicable(html)
    comprobar_publicable(texto_json)
    destino.write_text(html, encoding="utf-8")
    (carpeta / f"{sol.nombre_archivo}.json").write_text(texto_json, encoding="utf-8")
    return destino
