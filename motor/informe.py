"""Rellena la plantilla HTML con las métricas y el análisis."""
from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from . import lectura, metricas, perfil
from .seguridad import comprobar_publicable
from .solicitud import Solicitud
from .texto import palabras

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
# La plantilla incrusta informe.css e informe.js: cada informe es un archivo autónomo
_RAIZ = Path(__file__).parent
_env = Environment(loader=FileSystemLoader([_RAIZ / "plantillas", _RAIZ.parent / "web"]),
                   autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)


def corto(n: int) -> str:
    """1234567 → «1,2 M»; 45600 → «46 mil»."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".replace(".0", "").replace(".", ",") + " M"
    if n >= 10_000:
        return f"{round(n / 1000)} mil"
    return f"{n:,}".replace(",", ".")


_env.filters["corto"] = corto


def _raiz(palabra: str) -> str:
    return palabra.removesuffix("s").removesuffix("e") if len(palabra) > 3 else palabra


def datos_interactivos(met: dict, an: dict, sector: str = "") -> dict:
    """Lo que necesitan los gráficos del informe."""
    # el nombre del sector se repite en todos los anuncios: no dice nada de ninguna marca
    del_sector = {_raiz(p) for p in palabras(sector)}
    marcas = []
    for m in met["marcas"]:
        marcas.append({
            "id": m["page_id"], "nombre": m["nombre"], "activos": m["activos"], "alcance": m["alcance"],
            "nuevos": m["nuevos"], "mediana": m["mediana_dias"], "maximo": m["max_dias"], "semanas": m["semanas"], "serie": m["serie_30d"],
            "tramos": m["tramos"], "plataformas": m["plataformas"], "argumentos": m["argumentos"],
            "ofertas": m["ofertas"], "nMensajes": m["n_mensajes"], "mensajes": m["mensajes"],
            "conclusion": an["marcas"].get(m["page_id"], {}).get("conclusion", ""),
            "porAnuncio": m["alcance_por_anuncio"], "concentracion": m["concentracion"], "ritmo": m["ritmo"],
            "publico": m["publico"], "lugares": m["lugares"], "idiomas": m["idiomas"], "redaccion": m["redaccion"],
            "palabras": [p for p in m["palabras"] if _raiz("".join(palabras(p["palabra"]))) not in del_sector],
        })
    return {
        "fecha": met["fecha_ref"],
        "argumentos": {nombre: significado for nombre, (significado, _) in lectura.ARGUMENTOS.items()},
        "tiposOferta": list(lectura.TIPOS_OFERTA),
        "tramos": [nombre for nombre, _, _ in metricas.TRAMOS],
        "tramosEdad": [nombre for nombre, _, _ in perfil.TRAMOS_EDAD],
        "dias": list(perfil.DIAS),
        "portada": an["portada"],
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
        datos_json=_json_en_html(datos_interactivos(met, an, sol.industria)),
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
