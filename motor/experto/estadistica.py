"""
Estadística sencilla para no afirmar nada que los datos no sostienen.

Todo en Python puro y determinista (el bootstrap usa una semilla fija): el mismo informe da
siempre las mismas conclusiones.
"""
from __future__ import annotations

import math
import random
from statistics import median


def wilson(exitos: int, n: int, z: float = 1.64) -> tuple[float, float]:
    """Intervalo (90 %) para una proporción. Con pocos datos, el intervalo es ancho."""
    if n <= 0:
        return 0.0, 1.0
    p = exitos / n
    d = 1 + z * z / n
    centro = (p + z * z / (2 * n)) / d
    margen = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centro - margen), min(1.0, centro + margen)


def distintas(a: tuple[int, int], b: tuple[int, int]) -> bool:
    """¿Dos proporciones (éxitos, total) son claramente distintas? Sus intervalos no se tocan."""
    la, ha = wilson(*a)
    lb, hb = wilson(*b)
    return ha < lb or hb < la


def razon_bootstrap(con: list[float], todos: list[float], veces: int = 400, semilla: int = 7) -> tuple[float, float, float]:
    """Cuántas veces más rinde un grupo que el total (media/media), con intervalo del 80 %.
    Devuelve (razón, mínimo, máximo). Si el mínimo pasa de 1, la ventaja es consistente."""
    if len(con) < 3 or not todos:
        return 1.0, 0.0, math.inf
    base = sum(todos) / len(todos)
    if not base:
        return 1.0, 0.0, math.inf
    rnd = random.Random(semilla)
    razones = []
    for _ in range(veces):
        m = [rnd.choice(con) for _ in con]
        t = [rnd.choice(todos) for _ in todos]
        bt = sum(t) / len(t)
        if bt:
            razones.append((sum(m) / len(m)) / bt)
    razones.sort()
    if not razones:
        return 1.0, 0.0, math.inf
    return (sum(con) / len(con)) / base, razones[int(.1 * len(razones))], razones[int(.9 * len(razones)) - 1]


def hhi(cuotas_pct: list[float]) -> float:
    """Índice de concentración (0–10.000). Menos de 1.500: repartido; más de 2.500: concentrado."""
    return sum(c * c for c in cuotas_pct)


def gini(valores: list[float]) -> float:
    """Desigualdad (0 = todos igual, 1 = uno se lo lleva todo)."""
    v = sorted(x for x in valores if x >= 0)
    n, total = len(v), sum(v)
    if n < 2 or not total:
        return 0.0
    acumulado = sum((i + 1) * x for i, x in enumerate(v))
    return (2 * acumulado) / (n * total) - (n + 1) / n


def pendiente(serie: list[float]) -> tuple[float, float]:
    """Tendencia lineal: (pendiente por paso, cambio relativo del principio al final de la recta)."""
    n = len(serie)
    if n < 4:
        return 0.0, 0.0
    xs = range(n)
    mx, my = (n - 1) / 2, sum(serie) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, serie)) / sxx
    inicio, fin = my - b * mx, my + b * mx
    return b, ((fin - inicio) / inicio) if inicio > 0 else 0.0


def mediana(v: list[float]) -> float | None:
    return median(v) if v else None


def pct(parte: float, total: float) -> int:
    return round(100 * parte / total) if total else 0


def dos_cifras(x: float) -> float:
    """Redondea a dos cifras significativas: 12.345 → 12.000; 8.765 → 8.800."""
    if x <= 0:
        return 0
    e = math.floor(math.log10(x)) - 1
    return round(x / 10 ** e) * 10 ** e
