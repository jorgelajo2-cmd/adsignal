"""
Memoria de los números de página de las marcas (paginas.json).

La API solo busca palabras dentro de los anuncios: una marca cuyos textos no la nombran
(«Únete al club que te sienta bien») puede no salir en la búsqueda un día y desaparecer del
informe. Con su número de página guardado se piden sus anuncios directamente, siempre.

Cada marca que se encuentra se apunta aquí, y el flujo de GitHub guarda el archivo.
Son datos públicos. Si una marca quedó mal identificada, corrige o borra su línea.
"""
from __future__ import annotations

import json
from pathlib import Path

from .texto import palabras

RUTA = Path(__file__).parent / "paginas.json"


def clave(marca: str) -> str:
    return "".join(palabras(marca))


def cargar() -> dict[str, tuple[str, str]]:
    """{clave de la marca: (page_id, nombre de la página)}. Un archivo roto no detiene el informe."""
    try:
        datos = json.loads(RUTA.read_text(encoding="utf-8"))
        return {clave(m): (str(v[0]), str(v[1])) for m, v in datos.items()}
    except (OSError, ValueError, TypeError, IndexError, AttributeError):
        return {}


def recordar(marca: str, page_id: str, nombre: str):
    try:
        datos = json.loads(RUTA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        datos = {}
    if any(clave(m) == clave(marca) for m in datos):
        return
    datos[marca] = [page_id, nombre]
    texto = ",\n".join(f"  {json.dumps(m, ensure_ascii=False)}: {json.dumps(datos[m], ensure_ascii=False)}"
                       for m in sorted(datos, key=str.casefold))
    try:
        RUTA.write_text("{\n" + texto + "\n}\n", encoding="utf-8", newline="\n")
    except OSError:
        pass  # sin permiso de escritura: se volverá a buscar la próxima vez
