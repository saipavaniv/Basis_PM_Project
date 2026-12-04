"""Statistics used as evidence. Small, exact, dependency-light (numpy + scipy) and unit-tested.

Every claim Basis makes ("X doubled since v8.12") is backed by one of these:

  wilson                 95% interval for a proportion (correct even for small counts)
  binomial_trend         growth rate of a share over time: logistic regression on counts, with
                         quasi-binomial over-dispersion correction (real weekly data is noisier than
                         a textbook binomial)
  mann_kendall/sens      distribution-free trend test + robust slope
  pelt_binomial          exact optimal change-point segmentation (PELT, Killick et al. 2012) with an
                         over-dispersion-aware binomial cost and a BIC-style penalty
  fisher_greater/less    exact tests for "this version has more of X than the ones before"
  prob_greater           Bayesian P(rate A > rate B) under Jeffreys priors
  bh_fdr                 Benjamini–Hochberg false-discovery control across many tests
  drag_bootstrap         multinomial bootstrap of rating drag (stars lost to an issue)
  ols_hc3                regression with heteroskedasticity-robust standard errors
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy import stats as sps

EPS = 1e-12


# --------------------------------------------------------------------------- proportions
def wilson(k: float, n: float, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(max(p * (1 - p) / n + z * z / (4 * n * n), 0.0)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def fisher_greater(k1: int, n1: int, k0: int, n0: int) -> float:
    """One-sided exact p-value for rate1 > rate0."""
    if n1 <= 0 or n0 <= 0:
        return 1.0
    return float(sps.fisher_exact([[k1, n1 - k1], [k0, n0 - k0]], alternative="greater")[1])


def fisher_less(k1: int, n1: int, k0: int, n0: int) -> float:
    if n1 <= 0 or n0 <= 0:
        return 1.0
    return float(sps.fisher_exact([[k1, n1 - k1], [k0, n0 - k0]], alternative="less")[1])


def prob_greater(k1: int, n1: int, k0: int, n0: int, draws: int = 20000, seed: int = 0) -> float:
    """Posterior P(p1 > p0) with Jeffreys Beta(½,½) priors (Monte Carlo, seeded → reproducible)."""
    rng = np.random.default_rng(seed)
    a = rng.beta(k1 + 0.5, n1 - k1 + 0.5, draws)
    b = rng.beta(k0 + 0.5, n0 - k0 + 0.5, draws)
    return float((a > b).mean())


def rate_ratio(k1: float, n1: float, k0: float, n0: float, z: float = 1.96) -> tuple[float, float, float]:
    """Ratio of two rates with a log-scale (Katz) interval; +0.5 continuity correction."""
    a, b = k1 + 0.5, k0 + 0.5
    r = (a / (n1 + 1)) / (b / (n0 + 1))
    se = math.sqrt(max(1 / a - 1 / (n1 + 1) + 1 / b - 1 / (n0 + 1), 0.0))
    return r, r * math.exp(-z * se), r * math.exp(z * se)


def bh_fdr(pvals) -> np.ndarray:
    """Benjamini–Hochberg adjusted p-values (q-values)."""
    p = np.asarray(pvals, dtype=float)
    if p.size == 0:
        return p
    order = np.argsort(p)
    ranked = p[order] * p.size / (np.arange(p.size) + 1)
    q = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty_like(q)
    out[order] = np.minimum(q, 1.0)
    return out


# --------------------------------------------------------------------------- trends
@dataclass
class Trend:
    slope: float          # change in log-odds per week
    se: float
    z: float
    p: float
    growth: float         # multiplicative change in the share per week (≈ odds ratio)
    growth_lo: float
    growth_hi: float
    dispersion: float
    weeks: int
    intercept: float = 0.0  # log-odds at the centre of the window

    def to_dict(self) -> dict:
        return {k: (round(v, 5) if isinstance(v, float) else v) for k, v in self.__dict__.items()}


FLAT = Trend(0.0, float("inf"), 0.0, 1.0, 1.0, 0.0, float("inf"), 1.0, 0)


def binomial_trend(k, n, max_iter: int = 50) -> Trend:
    """Logistic regression of k successes out of n on time (IRLS), quasi-binomial standard errors."""
    k = np.asarray(k, dtype=float)
    n = np.asarray(n, dtype=float)
    m = n > 0
    k, n = k[m], n[m]
    w_count = len(n)
    if w_count < 3 or k.sum() == 0 or k.sum() == n.sum():
        p0 = (k.sum() + 0.5) / (n.sum() + 1) if w_count else 0.5
        return Trend(**{**FLAT.__dict__, "weeks": int(w_count), "intercept": math.log(p0 / (1 - p0))})
    t = np.arange(len(n), dtype=float)
    t -= t.mean()
    X = np.column_stack([np.ones_like(t), t])
    p0 = (k.sum() + 0.5) / (n.sum() + 1)
    beta = np.array([math.log(p0 / (1 - p0)), 0.0])
    for _ in range(max_iter):
        eta = np.clip(X @ beta, -30, 30)
        mu = 1 / (1 + np.exp(-eta))
        w = n * mu * (1 - mu) + EPS
        zt = eta + (k - n * mu) / w
        xtw = X.T * w
        new = np.linalg.solve(xtw @ X + 1e-8 * np.eye(2), xtw @ zt)
        if np.max(np.abs(new - beta)) < 1e-9:
            beta = new
            break
        beta = new
    eta = np.clip(X @ beta, -30, 30)
    mu = 1 / (1 + np.exp(-eta))
    w = n * mu * (1 - mu) + EPS
    cov = np.linalg.inv((X.T * w) @ X + 1e-8 * np.eye(2))
    pearson = float(np.sum((k - n * mu) ** 2 / w))
    phi = max(1.0, pearson / max(1, len(n) - 2))
    se = math.sqrt(cov[1, 1] * phi)
    b = float(beta[1])
    z = b / se if se > 0 else 0.0
    p = float(2 * sps.norm.sf(abs(z)))
    return Trend(b, se, z, p, _exp(b), _exp(b - 1.96 * se), _exp(b + 1.96 * se), phi, int(w_count), float(beta[0]))


def _exp(x: float) -> float:
    return math.exp(max(-50.0, min(50.0, x)))


def mann_kendall(x) -> dict:
    """Mann–Kendall trend test with tie correction. Returns tau, z, two-sided p."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 4:
        return {"tau": 0.0, "z": 0.0, "p": 1.0, "n": n}
    s = 0.0
    for i in range(n - 1):
        s += np.sign(x[i + 1:] - x[i]).sum()
    _, counts = np.unique(x, return_counts=True)
    var = (n * (n - 1) * (2 * n + 5) - np.sum(counts * (counts - 1) * (2 * counts + 5))) / 18.0
    if var <= 0:
        return {"tau": 0.0, "z": 0.0, "p": 1.0, "n": n}
    z = (s - np.sign(s)) / math.sqrt(var)
    tau = s / (0.5 * n * (n - 1))
    return {"tau": round(float(tau), 4), "z": round(float(z), 4), "p": float(2 * sps.norm.sf(abs(z))), "n": n}


def sens_slope(x, alpha: float = 0.05) -> tuple[float, float, float]:
    """Theil–Sen slope (median of pairwise slopes) per step, with its rank-based confidence interval."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 3:
        return (0.0, 0.0, 0.0)
    i, j = np.triu_indices(n, 1)
    slopes = np.sort((x[j] - x[i]) / (j - i))
    med = float(np.median(slopes))
    var = n * (n - 1) * (2 * n + 5) / 18.0
    c = sps.norm.ppf(1 - alpha / 2) * math.sqrt(var)
    m1 = int(max(0, math.floor((len(slopes) - c) / 2)))
    m2 = int(min(len(slopes) - 1, math.ceil((len(slopes) + c) / 2)))
    return med, float(slopes[m1]), float(slopes[m2])


# --------------------------------------------------------------------------- change points
def _xlogy(x, y):
    return np.where(x > 0, x * np.log(np.maximum(y, EPS)), 0.0)


def _seg_cost(K: float, N: float) -> float:
    """-2 × max log-likelihood of one binomial segment (up to a data constant)."""
    if N <= 0:
        return 0.0
    p = K / N
    return float(-2 * (_xlogy(K, p) + _xlogy(N - K, 1 - p)))


def dispersion(k, n, window: int = 5) -> float:
    """Over-dispersion factor φ: Pearson χ² around a rolling local rate, per degree of freedom (≥1)."""
    k = np.asarray(k, dtype=float)
    n = np.asarray(n, dtype=float)
    if len(n) < 6:
        return 1.0
    kk = np.convolve(k, np.ones(window), "same")
    nn = np.convolve(n, np.ones(window), "same")
    p = np.clip((kk + 0.5) / (nn + 1), 1e-6, 1 - 1e-6)
    m = n > 0
    chi = np.sum((k[m] - n[m] * p[m]) ** 2 / (n[m] * p[m] * (1 - p[m])))
    return float(max(1.0, chi / max(1, m.sum() - len(n) / window)))


def pelt_binomial(k, n, penalty_scale: float = 1.0, min_size: int = 3, phi: float | None = None) -> list[dict]:
    """Optimal change points of a binomial rate series (PELT with pruning, O(n) typical).

    Cost is divided by the over-dispersion φ so ordinary week-to-week noise doesn't look like change.
    Each change point is returned with before/after rates, the ratio, and a likelihood-ratio p-value."""
    k = np.asarray(k, dtype=float)
    n = np.asarray(n, dtype=float)
    T = len(k)
    if T < 2 * min_size or n.sum() == 0:
        return []
    phi = phi or dispersion(k, n)
    ck = np.concatenate([[0.0], np.cumsum(k)])
    cn = np.concatenate([[0.0], np.cumsum(n)])

    def cost(s: int, e: int) -> float:
        return _seg_cost(ck[e] - ck[s], cn[e] - cn[s]) / phi

    beta = penalty_scale * 2 * math.log(max(T, 3))       # BIC: one rate + one location per extra segment
    F = np.full(T + 1, np.inf)
    F[0] = -beta
    last = np.zeros(T + 1, dtype=int)
    candidates = [0]
    for t in range(min_size, T + 1):
        best, arg = np.inf, 0
        vals = {}
        for s in candidates:
            if t - s < min_size:
                continue
            v = F[s] + cost(s, t) + beta
            vals[s] = v
            if v < best:
                best, arg = v, s
        F[t], last[t] = best, arg
        candidates = [s for s in candidates if s not in vals or vals[s] - beta <= F[t]] + [t - min_size + 1]
    cps, t = [], T
    while t > 0:
        s = int(last[t])
        if s > 0:
            cps.append(s)
        t = s
    cps = sorted(set(cps))
    out = []
    bounds = [0] + cps + [T]
    for i, cp in enumerate(cps):
        a, b, c = bounds[i], cp, bounds[i + 2]
        K1, N1 = ck[b] - ck[a], cn[b] - cn[a]
        K2, N2 = ck[c] - ck[b], cn[c] - cn[b]
        lr = (_seg_cost(K1 + K2, N1 + N2) - _seg_cost(K1, N1) - _seg_cost(K2, N2)) / phi
        p_before = K1 / N1 if N1 else 0.0
        p_after = K2 / N2 if N2 else 0.0
        out.append({"index": int(cp), "before": round(p_before, 5), "after": round(p_after, 5),
                    "ratio": round((p_after + 1e-4) / (p_before + 1e-4), 3),
                    "direction": "up" if p_after > p_before else "down",
                    "p_value": float(sps.chi2.sf(max(lr, 0.0), 1)), "dispersion": round(phi, 3),
                    "before_ci": wilson(K1, N1), "after_ci": wilson(K2, N2)})
    return out


# --------------------------------------------------------------------------- impact
def drag_bootstrap(issue_hist, rest_hist, B: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    """Stars the average rating loses because of an issue, with a 95% bootstrap interval.

    drag = (n_issue / N) × (mean_rest − mean_issue). Interpretation: if the issue's reviewers had rated
    like everyone else, the average would be higher by `drag` (an upper bound on what fixing it buys).
    The bootstrap resamples all N reviews jointly as one multinomial over (issue?, stars) cells."""
    hi = np.asarray(issue_hist, dtype=float)
    hr = np.asarray(rest_hist, dtype=float)
    N = hi.sum() + hr.sum()
    stars = np.arange(1, 6)

    def drag(a, b):
        na, nb = a.sum(-1), b.sum(-1)
        with np.errstate(invalid="ignore", divide="ignore"):
            ma = (a * stars).sum(-1) / na
            mb = (b * stars).sum(-1) / nb
        return np.nan_to_num(na / (na + nb) * (mb - ma))

    point = float(drag(hi, hr))
    if N == 0 or hi.sum() == 0:
        return point, 0.0, 0.0
    rng = np.random.default_rng(seed)
    probs = np.concatenate([hi, hr]) / N
    sims = rng.multinomial(int(N), probs, size=B)
    d = drag(sims[:, :5], sims[:, 5:])
    return point, float(np.quantile(d, 0.025)), float(np.quantile(d, 0.975))


def ols_hc3(y, X) -> tuple[np.ndarray, np.ndarray]:
    """OLS coefficients with HC3 robust standard errors."""
    y = np.asarray(y, dtype=float)
    X = np.asarray(X, dtype=float)
    xtx_inv = np.linalg.pinv(X.T @ X)
    beta = xtx_inv @ X.T @ y
    resid = y - X @ beta
    h = np.einsum("ij,jk,ik->i", X, xtx_inv, X)
    omega = (resid / np.clip(1 - h, 1e-6, None)) ** 2
    cov = xtx_inv @ (X.T * omega) @ X @ xtx_inv
    return beta, np.sqrt(np.clip(np.diag(cov), 0, None))


# --------------------------------------------------------------------------- ranking metrics
def spearman(a, b) -> float:
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if len(a) < 3 or np.std(a) == 0 or np.std(b) == 0:
        return float("nan")
    return float(sps.spearmanr(a, b).statistic)


def average_precision(y, score) -> float:
    y = np.asarray(y, dtype=int)
    if y.sum() == 0:
        return float("nan")
    order = np.argsort(-np.asarray(score, dtype=float), kind="stable")
    ys = y[order]
    hits = np.cumsum(ys)
    prec = hits / (np.arange(len(ys)) + 1)
    return float((prec * ys).sum() / ys.sum())


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-max(-50, min(50, x))))
