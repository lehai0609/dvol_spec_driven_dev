from __future__ import annotations

from math import sqrt
from typing import Dict, Iterable, List, Tuple


def rmse(y_true: Iterable[float], y_pred: Iterable[float]) -> float:
    diffs = [(a - b) ** 2 for a, b in zip(y_true, y_pred)]
    return sqrt(sum(diffs) / len(diffs)) if diffs else 0.0


def mae(y_true: Iterable[float], y_pred: Iterable[float]) -> float:
    diffs = [abs(a - b) for a, b in zip(y_true, y_pred)]
    return sum(diffs) / len(diffs) if diffs else 0.0


def sharpe(returns: Iterable[float], risk_free: float = 0.0) -> float:
    rets = list(returns)
    if not rets:
        return 0.0
    mean = sum(rets) / len(rets)
    var = sum((x - mean) ** 2 for x in rets) / len(rets)
    std = var ** 0.5
    return (mean - risk_free) / std if std > 0 else 0.0


def sortino(returns: Iterable[float], target: float = 0.0) -> float:
    rets = list(returns)
    if not rets:
        return 0.0
    mean = sum(rets) / len(rets)
    downside = [min(0.0, r - target) for r in rets]
    if not downside:
        return 0.0
    dd_var = sum(d * d for d in downside) / len(downside)
    dd = dd_var ** 0.5
    return (mean - target) / dd if dd > 0 else 0.0


def max_drawdown(returns: Iterable[float]) -> float:
    """
    Compute max drawdown of cumulative P&L series.
    Returns the minimum drawdown (negative number, e.g., -0.12 for -12%).
    """
    eq = 0.0
    peak = 0.0
    max_dd = 0.0
    for r in returns:
        eq += r
        peak = max(peak, eq)
        dd = eq - peak
        if dd < max_dd:
            max_dd = dd
    return max_dd


def turnover(positions: Iterable[float]) -> float:
    pos = list(positions)
    if len(pos) < 2:
        return 0.0
    return sum(abs(pos[i] - pos[i - 1]) for i in range(1, len(pos)))


def _ranks(xs: List[float]) -> List[float]:
    # Simple average ranks for ties
    indexed = sorted((x, i) for i, x in enumerate(xs))
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and indexed[j + 1][0] == indexed[i][0]:
            j += 1
        avg_rank = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[indexed[k][1]] = avg_rank
        i = j + 1
    return ranks


def spearman(y_true: Iterable[float], y_pred: Iterable[float]) -> float:
    a = list(y_true)
    b = list(y_pred)
    if not a or len(a) != len(b):
        return 0.0
    ra = _ranks(a)
    rb = _ranks(b)
    n = len(a)
    mean_a = sum(ra) / n
    mean_b = sum(rb) / n
    cov = sum((ra[i] - mean_a) * (rb[i] - mean_b) for i in range(n)) / n
    var_a = sum((r - mean_a) ** 2 for r in ra) / n
    var_b = sum((r - mean_b) ** 2 for r in rb) / n
    denom = (var_a * var_b) ** 0.5
    return cov / denom if denom > 0 else 0.0


def hit_rate(y_true: Iterable[float], y_pred: Iterable[float]) -> float:
    pairs = list(zip(y_true, y_pred))
    if not pairs:
        return 0.0
    hits = 0
    for yt, yp in pairs:
        sign_t = 0 if yt == 0 else (1 if yt > 0 else -1)
        sign_p = 0 if yp == 0 else (1 if yp > 0 else -1)
        hits += 1 if sign_t == sign_p else 0
    return hits / len(pairs)


def forecast_metrics(y_true: Iterable[float], y_pred: Iterable[float]) -> Dict[str, float]:
    yt = list(y_true)
    yp = list(y_pred)
    return {
        "rmse": rmse(yt, yp),
        "mae": mae(yt, yp),
        "spearman": spearman(yt, yp),
        "hit_rate": hit_rate(yt, yp),
    }


def backtest_summary(returns: Iterable[float]) -> Dict[str, float]:
    rets = list(returns)
    return {
        "avg_return": sum(rets) / len(rets) if rets else 0.0,
        "sharpe": sharpe(rets),
        "sortino": sortino(rets),
        "max_drawdown": max_drawdown(rets),
        "total_return": sum(rets),
        "n_trades": float(len(rets)),
    }
