"""
indices.py — KSC-CPEM 표준 지표군

본 모듈은 네 가지 표준 정책효과 지표를 정의·계산한다.
모두 [0,1] 혹은 [-1,1] 영역으로 정규화되어 before/after 비교가 가능하다.

┌───────┬──────────────────────────────────────────┬───────────────┐
│ 약어  │ 명칭                                     │ 해석          │
├───────┼──────────────────────────────────────────┼───────────────┤
│ SCI   │ Spatial Compression Index                │ 교통 정책 효과│
│ ENLI  │ Effective National Land Index            │ 가용국토 수준 │
│ FLC   │ Functional Land Compression              │ = 1 - ENLI    │
│ IPEI  │ Integrated Policy Effect Index           │ 통합 정책효과 │
│ DEI   │ Distributional Equity Index              │ 형평성 변화   │
└───────┴──────────────────────────────────────────┴───────────────┘

수식 요약
────────
  V(T, p) = Σᵢ Σⱼ (pᵢ pⱼ / P²) Tᵢⱼ                (인구가중 평균 OD시간)
  A(T, p, i) = Σⱼ≠ᵢ pⱼ · exp(-β Tᵢⱼ) / Σⱼ pⱼ        (Hansen 접근도)

  SCI   = 1 - V(T¹,p¹) / V(T⁰,p⁰)
  ENLI  = 1 - G_d   (인구밀도의 면적가중 Gini; 0 균등 – 1 집중)
  FLC   = 1 - ENLI
  DEI   = G₀(A⁰) - G₁(A¹)   (+면 접근성 격차 축소)
  IPEI  = ω_t·SCI_pop + ω_p·(ENLI¹ - ENLI⁰) + ω_e·DEI

각 지표는 해석과 표준화 절차를 함께 제공한다 (standardize.py 참조).
"""

from __future__ import annotations
import numpy as np
from dataclasses import dataclass
from typing import Optional


# ----------------------------------------------------------------------
# 기본 입력 검사
# ----------------------------------------------------------------------
def _check(T: np.ndarray, p: np.ndarray):
    T = np.asarray(T, dtype=float)
    p = np.asarray(p, dtype=float)
    assert T.ndim == 2 and T.shape[0] == T.shape[1], "T must be N×N"
    assert p.ndim == 1 and p.shape[0] == T.shape[0], "p length must match"
    assert (T >= 0).all(), "T must be non-negative"
    assert (p >= 0).all(), "p must be non-negative"
    return T, p


# ----------------------------------------------------------------------
# 1. 인구가중 평균 OD시간 V   (시간-공간 부피)
# ----------------------------------------------------------------------
def travel_volume(T: np.ndarray, p: np.ndarray,
                  include_diag: bool = False) -> float:
    """
    V(T, p) = Σᵢⱼ (pᵢ pⱼ / P²) Tᵢⱼ

    인구가중 평균 OD 시간. "두 무작위 국민이 만나는 데 드는 기대 시간".
    """
    T, p = _check(T, p)
    W = np.outer(p, p)
    if not include_diag:
        np.fill_diagonal(W, 0.0)
    return float((W * T).sum() / W.sum())


# ----------------------------------------------------------------------
# 2. Spatial Compression Index (SCI)
# ----------------------------------------------------------------------
def sci(T0: np.ndarray, p0: np.ndarray,
        T1: np.ndarray, p1: Optional[np.ndarray] = None) -> float:
    """
    SCI = 1 - V(T¹,p¹) / V(T⁰,p⁰)
    값 > 0: 정책 이후 인구가중 시간-공간이 압축됨.
    """
    if p1 is None:
        p1 = p0
    v0 = travel_volume(T0, p0)
    v1 = travel_volume(T1, p1)
    return float(1.0 - v1 / v0)


def sci_decompose(T0, p0, T1, p1):
    """
    SCI 분해: 총 변화 = (네트워크 효과) + (인구재분포 효과) + (교호작용)
      V(T0,p0), V(T1,p0), V(T0,p1), V(T1,p1)
    """
    v00 = travel_volume(T0, p0)
    v10 = travel_volume(T1, p0)
    v01 = travel_volume(T0, p1)
    v11 = travel_volume(T1, p1)
    network_effect = (v00 - v10) / v00
    pop_effect     = (v00 - v01) / v00
    total          = (v00 - v11) / v00
    interaction    = total - network_effect - pop_effect
    return {"total": total,
            "network": network_effect,
            "population": pop_effect,
            "interaction": interaction,
            "V_base": v00, "V_T1p0": v10, "V_T0p1": v01, "V_after": v11}


# ----------------------------------------------------------------------
# 3. Hansen 접근도 & 권역 지표
# ----------------------------------------------------------------------
def accessibility(T: np.ndarray, p: np.ndarray, beta: float = 0.02) -> np.ndarray:
    """
    Hansen(impedance-weighted) 접근도.
      A_i = Σⱼ≠ᵢ pⱼ · exp(-β Tᵢⱼ) / Σⱼ pⱼ
    β(기본 0.02/min)는 통근권 100min→감쇠 약 13.5% 수준.
    """
    T, p = _check(T, p)
    n = len(p)
    P = p.sum()
    W = np.exp(-beta * T)
    np.fill_diagonal(W, 0.0)
    return (W @ p) / P


# ----------------------------------------------------------------------
# 4. 인구밀도 Gini → ENLI / FLC
# ----------------------------------------------------------------------
def weighted_gini(values: np.ndarray, weights: np.ndarray) -> float:
    """
    Lorenz 곡선 기반 Gini (weights=면적으로 가중 시 면적-가중 Gini).

    G = Σᵢ Σⱼ wᵢwⱼ|xᵢ - xⱼ| / (2 μ Σ w²)
    또는 정렬 후 누적 Lorenz에서 수치적으로 1 - 2·AUC.
    """
    values = np.asarray(values, dtype=float)
    weights = np.asarray(weights, dtype=float)
    order = np.argsort(values)
    v = values[order]
    w = weights[order]
    cw = np.cumsum(w)
    cv = np.cumsum(v * w)
    # Lorenz AUC
    Lx = cw / cw[-1]
    Ly = cv / cv[-1]
    # 사다리꼴
    Lx = np.concatenate([[0.0], Lx])
    Ly = np.concatenate([[0.0], Ly])
    auc = float(np.sum(0.5 * (Ly[:-1] + Ly[1:]) * np.diff(Lx)))  # 버전중립 사다리꼴
    return float(1.0 - 2.0 * auc)


def enli(p: np.ndarray, area: np.ndarray) -> float:
    """
    ENLI = 1 - G_d (면적가중 인구밀도 Gini)
      d_i = p_i / area_i
      weights = area_i
    균등 분포 시 1, 완전 집중 시 0에 가까움.
    """
    p = np.asarray(p, dtype=float)
    area = np.asarray(area, dtype=float)
    density = p / np.maximum(area, 1e-9)
    G = weighted_gini(density, area)
    return float(1.0 - G)


def flc(p: np.ndarray, area: np.ndarray) -> float:
    """FLC = 1 - ENLI. 가용국토 축소(집중) 정도 [0,1]."""
    return float(1.0 - enli(p, area))


# ----------------------------------------------------------------------
# 5. Distributional Equity Index (DEI)
# ----------------------------------------------------------------------
def dei(T0, p0, T1, p1, area_weight: Optional[np.ndarray] = None,
        beta: float = 0.02) -> float:
    """
    DEI = Gini(A⁰) - Gini(A¹)   (인구-가중 접근성 불평등 축소)
    + 값이면 접근성 불평등이 정책 후 축소되었음을 의미.
    """
    A0 = accessibility(T0, p0, beta=beta)
    A1 = accessibility(T1, p1, beta=beta)
    w0 = p0
    w1 = p1
    return float(weighted_gini(A0, w0) - weighted_gini(A1, w1))


# ----------------------------------------------------------------------
# 6. Integrated Policy Effect Index (IPEI)
# ----------------------------------------------------------------------
@dataclass
class IPEIResult:
    IPEI: float
    SCI: float
    dENLI: float
    DEI: float
    weights: tuple[float, float, float]


def ipei(T0, p0, T1, p1, area,
         weights: tuple[float, float, float] = (0.4, 0.4, 0.2),
         beta: float = 0.02) -> IPEIResult:
    """
    IPEI = ω_t · SCI + ω_p · ΔENLI + ω_e · DEI
      ω_t + ω_p + ω_e = 1
    - SCI: 공간압축
    - ΔENLI = ENLI¹ - ENLI⁰ : 가용국토 개선 (+면 개선, -면 악화)
    - DEI : 형평성 개선 (+면 개선)
    모두 동방향으로 '+면 정책유익'이 되도록 부호 정렬됨.
    """
    assert abs(sum(weights) - 1.0) < 1e-6, "weights must sum to 1"
    s = sci(T0, p0, T1, p1)
    de = enli(p1, area) - enli(p0, area)
    d = dei(T0, p0, T1, p1, beta=beta)
    w_t, w_p, w_e = weights
    val = w_t * s + w_p * de + w_e * d
    return IPEIResult(IPEI=float(val), SCI=s, dENLI=de, DEI=d, weights=weights)


# ----------------------------------------------------------------------
# 7. 지역별 세부 지표 (공간 패턴 해석용)
# ----------------------------------------------------------------------
def regional_compression(T0, T1, p0, p1=None) -> np.ndarray:
    """
    region-wise SCI:
      SCIᵢ = 1 - Σⱼ pⱼ Tᵢⱼ¹ / Σⱼ pⱼ Tᵢⱼ⁰   (인구가중 평균 접근거리 감소율)
    """
    if p1 is None:
        p1 = p0
    num0 = (T0 * p0[None, :]).sum(axis=1) / p0.sum()
    num1 = (T1 * p1[None, :]).sum(axis=1) / p1.sum()
    return 1.0 - num1 / num0
