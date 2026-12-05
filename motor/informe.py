"""Rellena la plantilla HTML con las métricas y el análisis."""
from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import sintesis
from .seguridad import comprobar_publicable
from .solicitud import Solicitud

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
# La plantilla incrusta informe.css: cada informe es un archivo autónomo, sin código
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


def generar(sol: Solicitud, met: dict, an: dict, ejemplo: bool, carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    f = sol.fecha
    fecha_larga = f"{f.day} de {MESES[f.month - 1]} de {f.year}"
    html = _env.get_template("informe.html").render(
        sol=sol, met=met, an=an, ejemplo=ejemplo, pdf_nombre=f"{sol.nombre_archivo}.pdf", fecha_larga=fecha_larga,
        relato=sintesis.construir(sol, met, an, fecha_larga),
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
