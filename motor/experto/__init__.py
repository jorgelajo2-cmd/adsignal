"""
El MOTOR EXPERTO: análisis de ad intelligence sin depender de una IA de pago.

  modelos.py       lo que sabe un analista de cada tipo de negocio (objetivo, temporadas, léxico, costes)
  senales.py       lo que se lee en cada mensaje: embudo, gancho, catálogo dinámico, tests A/B…
  taxonomia.py     el mapa propio de cada sector (qué se anuncia, qué se promete, cómo se cuenta)
  inversion.py     horquilla de inversión estimada por marca
  estadistica.py   intervalos y remuestreo para no afirmar lo que los datos no sostienen
  diagnosticos.py  el razonamiento: ~30 diagnósticos de paid media, cada uno con su umbral
  relato.py        de los hallazgos al informe: tesis, conclusiones, huecos, recomendaciones, fichas

Uso: pipeline.py llama a taxonomia.enriquecer() tras calcular las métricas, y analisis.analizar()
usa analizar() de aquí como base (la IA, si la hay, solo reescribe textos por encima).
"""
from __future__ import annotations

from . import diagnosticos, inversion, relato, senales


def analizar(sol, met: dict) -> dict:
    from ..analisis import _perfil, _sin_partir  # aquí para no crear un import circular

    if not met.get("marcas"):
        return {}
    if "senales" not in met:
        senales.leer(met)
    if "inversion" not in met:
        met["inversion"] = inversion.estimar(met, sol.industria)
    con_alcance = met.get("alcance_total", 0) > 0
    base_marcas = {}
    for m in met["marcas"]:
        p = _perfil(m, con_alcance)
        top = [a for a, n in sorted(m["argumentos"].items(), key=lambda x: -x[1])[:3] if n]
        base_marcas[m["page_id"]] = {"angulos": top, "ofertas": [o["texto"] for o in m["ofertas"][:4]], "tono": "",
                                     "conclusion": " ".join(x for x in (p["estrategia_texto"], p["aprender"]) if x), **p}
    hallazgos = diagnosticos.diagnosticar(sol, met, met["inversion"])
    salida = relato.construir(sol, met, hallazgos, base_marcas, met["inversion"])
    if not salida["portada"]["tipo"]:
        # con tan pocos datos que ningún diagnóstico pasa su umbral, la portada clásica (por reglas) es más útil
        from ..analisis import _por_reglas
        reglas = _por_reglas(sol, met)
        for k in ("titular", "subtitulo", "portada"):
            if reglas.get(k):
                salida[k] = reglas[k]
    return _sin_partir(salida)
