"""
validate.py — 모델 검증 배터리

정책판정 모델이 갖춰야 할 여섯 가지 검증 조건을 형식적으로 테스트한다.

  V1 Null policy    : T¹ = T⁰ 이면 SCI = 0, ΔENLI=0, DEI=0.
  V2 Uniform speed  : T¹ = c·T⁰ (c<1) 이면 SCI = 1-c.
  V3 Monotonicity   : 속도 전반 향상 → SCI 단조증가.
  V4 Robustness     : OD 행렬 무작위 결손 10%에서 SCI 변동 σ < 3%.
  V5 Decomposability: SCI_total = SCI_network + SCI_pop + interaction (id)
  V6 Bound check    : 모든 지표가 정의구간에 속한다.

본 배터리는 프로토타입 동작 확인 및 논문 서술의 "검증체계" 장에 근거를 제공.
"""

from __future__ import annotations
import numpy as np
from . import indices as ix


def v1_null_policy(T0, p0, tol: float = 1e-9) -> dict:
    s = ix.sci(T0, p0, T0, p0)
    ok = abs(s) < tol
    return {"name": "V1 null policy", "pass": bool(ok), "sci": float(s)}


def v2_uniform_speedup(T0, p0, c: float = 0.7, tol: float = 1e-6) -> dict:
    T1 = c * T0
    s = ix.sci(T0, p0, T1, p0)
    expected = 1.0 - c
    ok = abs(s - expected) < tol
    return {"name": "V2 uniform speed (c=%.2f)" % c, "pass": bool(ok),
            "sci": float(s), "expected": expected}


def v3_monotonicity(T0, p0, cs=(0.9, 0.8, 0.7, 0.6, 0.5)) -> dict:
    vals = [ix.sci(T0, p0, c * T0, p0) for c in cs]
    ok = all(vals[i] <= vals[i+1] for i in range(len(vals)-1))
    return {"name": "V3 monotonicity", "pass": bool(ok), "sci_series": vals}


def v4_robustness(T0, p0, T1, p1, frac: float = 0.10, n_trials: int = 100,
                  seed: int = 0) -> dict:
    """
    OD쌍 무작위 결손(대칭 유지) 후 SCI 추정의 표준편차 측정.
    """
    rng = np.random.default_rng(seed)
    n = len(p0)
    base_sci = ix.sci(T0, p0, T1, p1)
    results = []
    for _ in range(n_trials):
        mask = rng.random((n, n)) < frac
        mask = mask | mask.T
        np.fill_diagonal(mask, False)
        T0m = T0.copy()
        T1m = T1.copy()
        # 결손을 평균으로 채움 (imputation by row mean)
        for i in range(n):
            rm = ~mask[i]
            if rm.sum() == 0:
                continue
            T0m[i, mask[i]] = T0[i, rm].mean()
            T1m[i, mask[i]] = T1[i, rm].mean()
        T0m = 0.5 * (T0m + T0m.T)
        T1m = 0.5 * (T1m + T1m.T)
        results.append(ix.sci(T0m, p0, T1m, p1))
    results = np.array(results)
    return {"name": "V4 robustness (frac=%.2f)" % frac,
            "pass": bool(results.std() < 0.03),
            "base_sci": float(base_sci),
            "mean": float(results.mean()),
            "std": float(results.std()),
            "trials": int(n_trials)}


def v5_decomposability(T0, p0, T1, p1) -> dict:
    d = ix.sci_decompose(T0, p0, T1, p1)
    recomposed = d["network"] + d["population"] + d["interaction"]
    ok = abs(recomposed - d["total"]) < 1e-9
    return {"name": "V5 decomposability", "pass": bool(ok), **d}


def v6_bounds(T0, T1, p0, p1, area) -> dict:
    s = ix.sci(T0, p0, T1, p1)
    e0 = ix.enli(p0, area); e1 = ix.enli(p1, area)
    d = ix.dei(T0, p0, T1, p1)
    ok = (-1 <= s <= 1) and (0 <= e0 <= 1) and (0 <= e1 <= 1) and (-1 <= d <= 1)
    return {"name": "V6 bounds", "pass": bool(ok),
            "SCI": s, "ENLI0": e0, "ENLI1": e1, "DEI": d}


def run_all(T0, p0, T1, p1, area) -> list[dict]:
    return [
        v1_null_policy(T0, p0),
        v2_uniform_speedup(T0, p0, c=0.7),
        v3_monotonicity(T0, p0),
        v4_robustness(T0, p0, T1, p1, frac=0.10),
        v5_decomposability(T0, p0, T1, p1),
        v6_bounds(T0, T1, p0, p1, area),
    ]
