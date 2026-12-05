"""
Cuánto puede estar invirtiendo cada marca en Meta: una ESTIMACIÓN, nunca un dato.

Meta no publica el gasto de los anuncios comerciales, pero sí a cuántas personas ha llegado cada
uno. Con eso:

  alcance del último mes  = alcance de cada mensaje × (días en marcha dentro de los últimos 30 / días en marcha)
  impresiones             = alcance del mes × frecuencia típica del modelo de negocio
  inversión               = impresiones / 1000 × CPM de referencia del sector (horquilla mín–máx)

Se redondea a dos cifras y se da siempre como horquilla. Sirve para comparar marcas entre sí
(la proporción es mucho más fiable que la cifra absoluta) y para saber el orden de magnitud.
"""
from __future__ import annotations

from .estadistica import dos_cifras, pct
from .modelos import modelo_de

VENTANA = 30


def _alcance_mes(m: dict) -> float:
    total = 0.0
    for g in m["mensajes"]:
        dias = max(g.get("dias") or 0, 1)
        total += g["alcance"] * min(dias, VENTANA) / dias
    # los mensajes recortados (_recortar) no están: se escala al alcance total de la marca
    visto = sum(g["alcance"] for g in m["mensajes"])
    return total * (m["alcance"] / visto) if visto else 0.0


def euros(x: float) -> str:
    """12.000 → «12 mil €»; 1.300.000 → «1,3 millones de €»; 800 → «800 €»."""
    x = dos_cifras(x)
    if x >= 1_000_000:
        v = f"{x / 1_000_000:.1f}".rstrip("0").rstrip(".").replace(".", ",")
        return f"{v} millones de €"
    if x >= 1000:
        v = f"{x / 1000:.1f}".rstrip("0").rstrip(".").replace(".", ",")
        return f"{v} mil €"
    return f"{int(x)} €"


def horquilla(lo: float, hi: float) -> str:
    """«entre 8 y 15 mil €» (misma unidad) o «entre 800 € y 1,5 mil €»."""
    a, b = euros(lo), euros(hi)
    ua, ub = a.split(" ", 1)[1], b.split(" ", 1)[1]
    if ua == ub:
        return f"entre {a.split(' ', 1)[0]} y {b}"
    return f"entre {a} y {b}"


def corta(lo: float, hi: float) -> str:
    """Para gráficos: «8–15 mil €»."""
    a, b = euros(lo), euros(hi)
    ua, ub = a.split(" ", 1)[1], b.split(" ", 1)[1]
    return f"{a.split(' ', 1)[0]}–{b}" if ua == ub else f"{a}–{b}"


def estimar(met: dict, sector: str) -> dict | None:
    """Añade m["inversion"] a cada marca y devuelve el resumen del sector. None si Meta no da alcance."""
    if not met.get("alcance_total"):
        return None
    modelo = modelo_de(sector)
    f = sum(modelo.frecuencia) / 2
    cpm_lo, cpm_hi = modelo.cpm
    filas = []
    for m in met["marcas"]:
        alcance = _alcance_mes(m)
        imp = alcance * f
        lo, hi = imp / 1000 * cpm_lo, imp / 1000 * cpm_hi
        m["inversion"] = {"alcance_mes": round(alcance), "lo": dos_cifras(lo), "hi": dos_cifras(hi), "medio": (lo + hi) / 2}
        filas.append(m)
    total_medio = sum(m["inversion"]["medio"] for m in filas)
    for m in filas:
        m["inversion"]["cuota"] = pct(m["inversion"]["medio"], total_medio)
    lo = sum(m["inversion"]["lo"] for m in filas)
    hi = sum(m["inversion"]["hi"] for m in filas)
    return {"lo": dos_cifras(lo), "hi": dos_cifras(hi), "cpm": modelo.cpm, "frecuencia": round(f, 1),
            "modelo": modelo.nombre, "texto": horquilla(lo, hi)}
