"""
EMAIL y CRM con Brevo.

- enviar():   manda el email con el enlace al informe (API transaccional de Brevo).
- contacto(): crea o actualiza el contacto en Brevo con su sector, país y campaña de origen.

Variables:
  BREVO_API_KEY     clave de API de Brevo (SMTP & API → API keys)
  REMITENTE_EMAIL   email verificado en Brevo desde el que se envía
  REMITENTE_NOMBRE  opcional, por defecto "AdSignal"
  BREVO_LISTA_ID    opcional, número de la lista donde guardar los contactos

CorreoPrueba hace lo mismo pero guarda cada email como .html en una carpeta (no envía nada).
"""
from __future__ import annotations

import hashlib
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

_env = Environment(loader=FileSystemLoader(Path(__file__).parent / "plantillas"), autoescape=select_autoescape(["html"]))
API = "https://api.brevo.com/v3"


def _elige(sol, clave: str, opciones: list[str]) -> str:
    """Variante fija para cada sector y fecha: el mismo informe dice siempre lo mismo, informes distintos no."""
    h = hashlib.md5(f"{sol.industria.lower()}|{sol.fecha}|{clave}".encode()).hexdigest()
    return opciones[int(h, 16) % len(opciones)]


def carta(sol, met: dict, an: dict) -> list[str]:
    """La nota personal que abre el email. La de Claude si la hay; si no, una hecha con los datos."""
    if an.get("carta"):
        frases = [p.strip() for p in an["carta"].split("\n") if p.strip()]
        return frases or [an["carta"]]
    sector = sol.industria.lower()
    n, anuncios = met.get("n_marcas", 0), met.get("total_anuncios", 0)
    marcas = met.get("marcas") or []
    abre = _elige(sol, "abre", [
        f"Ya tienes el informe que pediste sobre {sector}.",
        f"Aquí va tu informe de {sector}, recién sacado de la Biblioteca de anuncios de Meta.",
        f"He terminado de revisar la publicidad de {sector} y te dejo aquí lo que he encontrado.",
        f"Te paso el informe de {sector} que pediste.",
    ])
    alcance = _elige(sol, "alcance", [
        f"He mirado {anuncios} anuncios activos de {n} marcas y los he resumido en lo que de verdad importa.",
        f"Son {anuncios} anuncios de {n} marcas, leídos uno a uno y reducidos a unas pocas ideas claras.",
        f"Detrás hay {anuncios} anuncios de {n} marcas; arriba del todo tienes la conclusión, por si vas con prisa.",
    ])
    p1 = f"{abre} {alcance}"
    if marcas and met.get("alcance_total") and marcas[0].get("cuota_alcance"):
        lider, cuota = marcas[0]["nombre"], marcas[0]["cuota_alcance"]
        p2 = _elige(sol, "dato", [
            f"Lo que más me ha llamado la atención: {lider} se lleva el {cuota} % del alcance. {an.get('subtitulo', '')}",
            f"Si solo te quedas con una cosa, que sea esta: {an.get('titular', '')}. {an.get('subtitulo', '')}",
            f"Un adelanto: {lider} concentra el {cuota} % de la atención del sector, y el informe explica cómo lo consigue.",
        ])
    else:
        p2 = f"Un adelanto: {an.get('titular', '')}. {an.get('subtitulo', '')}"
    cierre = _elige(sol, "cierre", [
        "Si algo no te encaja o quieres que mire otras marcas, responde a este correo y lo vemos.",
        "Cualquier duda, contesta a este email: lo leo yo.",
        "Si quieres el mismo análisis para otro sector o con tus competidores concretos, solo tienes que responder.",
    ])
    return [p1, " ".join(p2.split()), cierre]


def componer(sol, met: dict, an: dict, url: str, ejemplo: bool, pdf_url: str | None = None, base_url: str = "") -> tuple[str, str]:
    from .informe import MESES
    f = sol.fecha
    asunto = _elige(sol, "asunto", [
        f"Tu informe de {sol.industria.lower()}",
        f"Lo que anuncia el sector {sol.industria.lower()}",
        f"Ya está: {sol.industria.lower()}, anuncio a anuncio",
    ])
    html = _env.get_template("email.html").render(
        sol=sol, met=met, an=an, url=url, ejemplo=ejemplo, pdf_url=pdf_url, carta=carta(sol, met, an),
        base_url=base_url.rstrip("/"), fecha_larga=f"{f.day} de {MESES[f.month - 1]} de {f.year}",
    )
    return asunto, html


def componer_sin_resultados(sol, avisos: list[str], base_url: str = "") -> tuple[str, str]:
    asunto = f"No hemos encontrado anuncios de {sol.industria.lower()}"
    html = _env.get_template("sin_resultados.html").render(sol=sol, avisos=avisos, base_url=base_url.rstrip("/"))
    return asunto, html


class CorreoBrevo:
    def __init__(self):
        # .strip(): al pegar un secreto es fácil que se cuele un salto de línea invisible
        self.clave = (os.environ.get("BREVO_API_KEY") or "").strip()
        self.remitente = (os.environ.get("REMITENTE_EMAIL") or "").strip()
        if not self.clave or not self.remitente:
            raise RuntimeError("Faltan BREVO_API_KEY o REMITENTE_EMAIL.")
        self.nombre = (os.environ.get("REMITENTE_NOMBRE") or "AdSignal").strip()
        self.lista = (os.environ.get("BREVO_LISTA_ID") or "").strip()

    def _post(self, ruta: str, cuerpo: dict) -> dict:
        req = urllib.request.Request(
            API + ruta, data=json.dumps(cuerpo).encode(), method="POST",
            headers={"api-key": self.clave, "content-type": "application/json", "accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                texto = r.read().decode() or "{}"
                return json.loads(texto)
        except urllib.error.HTTPError as e:
            # La respuesta de Brevo explica el error y no contiene la clave
            raise RuntimeError(f"Brevo {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from None
        except (ValueError, urllib.error.URLError) as e:
            # Errores de cabeceras o de red: su mensaje puede incluir la clave → solo el tipo
            raise RuntimeError(f"No se pudo conectar con Brevo ({type(e).__name__}). Revisa BREVO_API_KEY.") from None

    def enviar(self, para: str, asunto: str, html: str):
        self._post("/smtp/email", {
            "sender": {"name": self.nombre, "email": self.remitente},
            "to": [{"email": para}],
            "subject": asunto,
            "htmlContent": html,
            "tags": ["informe"],
        })

    def contacto(self, email: str, atributos: dict):
        cuerpo = {"email": email, "attributes": atributos, "updateEnabled": True}
        if self.lista:
            cuerpo["listIds"] = [int(self.lista)]
        self._post("/contacts", cuerpo)


class CorreoPrueba:
    def __init__(self, carpeta: str | Path = "salida_emails"):
        self.carpeta = Path(carpeta)
        self.carpeta.mkdir(parents=True, exist_ok=True)

    def enviar(self, para: str, asunto: str, html: str):
        nombre = para.replace("@", "_at_").replace(".", "_")
        (self.carpeta / f"{nombre}.html").write_text(f"<!-- Para: {para} | Asunto: {asunto} -->\n{html}", encoding="utf-8")

    def contacto(self, email: str, atributos: dict):
        with (self.carpeta / "contactos.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"email": email, **atributos}, ensure_ascii=False) + "\n")
