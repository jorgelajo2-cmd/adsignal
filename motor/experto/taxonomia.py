"""
El mapa del sector SIN IA: qué se anuncia, qué se promete, con qué mecánica y cómo se cuenta.

1. Parte del léxico del modelo de negocio (modelos.py): un banco compite con «sin comisiones» y
   «rentabilidad»; un gimnasio, con «sin permanencia» y «clases dirigidas».
2. Descubre lo que el léxico no conoce: las expresiones que se repiten en los anuncios de este
   sector, en varias marcas, y que no son palabras de relleno. Si un sector habla mucho de
   «vuelo + hotel» o de «cuenta remunerada», aparece aunque nadie lo haya escrito en la tabla.
3. Etiqueta cada mensaje y entrega el resultado con el mismo formato que la lectura con IA
   (sector_ia.aplicar), así que gráficos, cifras y textos funcionan igual.
"""
from __future__ import annotations

import re
from collections import Counter

from .. import sector_ia
from ..lectura import normalizar, ofertas
from ..perfil import LLAMADAS, _VACIAS
from . import senales
from .diagnosticos import _TEMPORADA
from .modelos import FORMATOS, modelo_de

# Palabras de marketing que aparecen en cualquier anuncio: nunca son una categoría del sector
_GENERICAS = set("""
oferta ofertas precio precios descuento descuentos promocion gratis gratuito gratuita nuevo nueva nuevos nuevas
mejor mejores ahora hoy aqui solo todo todos toda todas mas menos calidad unico unica exclusivo especial
descubre consigue aprovecha reserva compra pide contrata llama ven entra visita disfruta empieza elige llevate
clientes cliente personas gente vida tiempo forma manera parte mundo casa semana semanas meses anos dias euros
esta este estos estas cada siempre nunca nada algo puedes quieres tienes hacer tener estar ser haz hazlo
link enlace click perfil web online pagina info informacion haz clic aqui ahora mismo plazas ultimos ultimas
""".split())
_RELLENO = set("""
compromiso limitadas limitados permanencia matricula ciudad zona barrio conocer viene llega llegan nuestro nuestra
contigo vosotros ellos nadie alguien cualquier momento cosas cosa razones motivo motivos primer primera segundo
lunes martes miercoles jueves viernes sabado domingo minutos horas pocos pocas muchos muchas mismo misma otros
""".split())
_TOKEN = re.compile(r"[a-zñ0-9+]+")
MAX_PRODUCTOS, MAX_PROPUESTAS, MAX_FORMATOS = 8, 9, 6


def _gancho_de(ofertas: list[list[str]]) -> tuple[str, str]:
    """La mecánica comercial del mensaje, con nombres que entiende cualquiera."""
    if not ofertas:
        return "", ""
    tipo, etiqueta = ofertas[0]
    if tipo == "Precio":
        nombre = "Cuota mensual" if "/mes" in etiqueta else "Precio desde" if etiqueta.startswith("Desde") else "Precio visible"
    else:
        nombre = {"Gratis o regalo": "Gratis o regalo", "Descuento": "Descuento", "Condiciones": "Condiciones ventajosas",
                  "Campaña": "Campaña de calendario"}.get(tipo, tipo)
    return nombre, etiqueta


def _tokens(texto: str) -> list[str]:
    return [t for t in _TOKEN.findall(normalizar(texto))]


def _descubrir(textos: list[tuple[str, str]], marcas_nombres: set[str], cubiertos: list[re.Pattern], maximo: int) -> dict[str, str]:
    """Expresiones de 1–2 palabras repetidas en varios mensajes y marcas que el léxico no cubre."""
    df, marcas_de = Counter(), {}
    for marca, texto in textos:
        toks = _tokens(texto)
        vistos = set()
        for i, t in enumerate(toks):
            for ng in (t, " ".join(toks[i:i + 2]) if i + 1 < len(toks) else None):
                if not ng:
                    continue
                partes = ng.split()
                if any(p in _VACIAS or p in _GENERICAS or p in LLAMADAS or p in marcas_nombres or p.isdigit() or len(p) < 4
                       for p in partes):
                    continue
                vistos.add(ng)
        for ng in vistos:
            df[ng] += 1
            marcas_de.setdefault(ng, set()).add(marca)
    n = len(textos) or 1
    candidatos = []
    for ng, c in df.items():
        if c < 3 or len(marcas_de[ng]) < 2 or c > .6 * n:
            continue
        if any(p.search(ng) for p in cubiertos) or _TEMPORADA.search(ng) or ofertas(ng):
            continue
        # los productos son sustantivos: fuera verbos («estamos», «entrenar») y adjetivos de relleno
        if any(p.endswith(("mos", "ar", "er", "ir", "ado", "ada", "ados", "adas", "ido", "ida")) or p in _RELLENO
               for p in ng.split()):
            continue
        # las expresiones de dos palabras dicen más; las muy comunes, menos
        candidatos.append((c * (1.6 if " " in ng else 1.0), ng))
    candidatos.sort(reverse=True)
    elegidos: dict[str, str] = {}
    for _, ng in candidatos:
        # no repetir una palabra ya contenida en una expresión elegida
        if any(ng in e or e in ng for e in elegidos.values()):
            continue
        elegidos[ng[:1].upper() + ng[1:]] = ng
        if len(elegidos) >= maximo:
            break
    return {nombre: r"\b" + re.escape(ng) + r"\b" for nombre, ng in elegidos.items()}


def _como_se_compite(sector: str, prod: Counter, prop: Counter, gan: Counter, form: Counter, modelo) -> str:
    frases = []
    if prod:
        p = [k.lower() for k, _ in prod.most_common(2)]
        frases.append(f"En {sector} se anuncia sobre todo {p[0]}" + (f" y {p[1]}" if len(p) > 1 else "") + ".")
    if prop:
        a = [k.lower() for k, _ in prop.most_common(2)]
        frases.append(f"Las marcas compiten con {a[0]}" + (f" y {a[1]}" if len(a) > 1 else "") + ".")
    if gan:
        frases.append(f"La mecánica comercial más repetida es {gan.most_common(1)[0][0].lower()}.")
    if form:
        frases.append(f"Lo más habitual es contarlo como {form.most_common(1)[0][0].lower()}.")
    frases.append(f"Es un negocio de tipo «{modelo.nombre.lower()}»: la publicidad busca sobre todo {modelo.objetivo}.")
    return " ".join(frases)


def enriquecer(met: dict, sector: str, log=print) -> bool:
    """Construye el mapa del sector y etiqueta cada mensaje. Devuelve False si no hay material suficiente."""
    senales.leer(met)
    modelo = modelo_de(sector)
    comp = modelo.compilado()
    filas, por_id = sector_ia._entrada(sector, met)
    if len(filas) < 5:
        return False
    marca_de = {f["id"]: f["marca"] for f in filas}
    textos = {mid: normalizar(f"{g['titulo']}\n{g['texto']}") for mid, g in por_id.items()}
    nombres_marca = {t for m in met["marcas"] for t in _tokens(m["nombre"])}

    productos = dict(comp.productos)
    sin_producto = [mid for mid, t in textos.items() if not any(r.search(t) for r in productos.values())]
    if len(sin_producto) > .4 * len(textos):
        nuevos = _descubrir([(marca_de[mid], textos[mid]) for mid in sin_producto], nombres_marca,
                            list(productos.values()) + list(comp.propuestas.values()), 4)
        productos.update({k: re.compile(v) for k, v in nuevos.items()})

    etiquetas, cuenta = {}, {"producto": Counter(), "propuesta": Counter(), "gancho": Counter(), "formato": Counter()}
    for mid, g in por_id.items():
        t = textos[mid]
        prods = [k for k, r in productos.items() if r.search(t)]
        props = [k for k, r in comp.propuestas.items() if r.search(t)]
        gancho, oferta = _gancho_de(g.get("ofertas") or [])
        formato = next((k for k, r in comp.formatos.items() if r is not None and r.search(t)), "Marca")
        if formato == "Catálogo y precio" and not (g.get("ofertas") or re.search(r"(€|\d ?%)", t)):
            formato = "Marca"
        etiquetas[mid] = {"id": mid, "producto": prods[0] if prods else "", "propuestas": props[:2],
                          "gancho": gancho, "oferta": oferta, "formato": formato,
                          "etapa": g.get("senales", {}).get("etapa") or senales.etapa(g)}
        cuenta["producto"].update(prods[:1])
        cuenta["propuesta"].update(props[:2])
        cuenta["gancho"].update([gancho] if gancho else [])
        cuenta["formato"][formato] += 1

    def lista(contador: Counter, maximo: int, definir) -> list[dict]:
        return [{"nombre": k, "descripcion": definir(k)} for k, n in contador.most_common(maximo) if n >= 2]

    res = {
        "como_se_compite": _como_se_compite(sector.lower(), cuenta["producto"], cuenta["propuesta"], cuenta["gancho"],
                                            cuenta["formato"], modelo),
        "productos": lista(cuenta["producto"], MAX_PRODUCTOS, lambda k: f"Mensajes que anuncian {k.lower()}."),
        "propuestas": lista(cuenta["propuesta"], MAX_PROPUESTAS, lambda k: comp.definiciones.get(k, "")),
        "ganchos": lista(cuenta["gancho"], 7, lambda k: f"Mensajes con una oferta del tipo «{k.lower()}»."),
        "formatos": lista(cuenta["formato"], MAX_FORMATOS, lambda k: FORMATOS.get(k, ("",))[0]),
        "mensajes": list(etiquetas.values()),
    }
    ok = sector_ia.aplicar(met, res, por_id)
    if ok:
        met["categorias"]["fuente"] = "experto"
        met["categorias"]["modelo"] = modelo.clave
        met["categorias"]["modelo_nombre"] = modelo.nombre
        log(f"  mapa del sector: {len(res['productos'])} productos, {len(res['propuestas'])} propuestas · modelo «{modelo.nombre}»")
    return ok
