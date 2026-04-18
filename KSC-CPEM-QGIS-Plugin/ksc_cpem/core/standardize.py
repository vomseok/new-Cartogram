"""
standardize.py — Before/After 직접비교를 가능하게 하는 표준화 절차

원 논문의 카토그램(Rubber Sheet)은 매 시나리오마다 '총 표시면적'을 원래의
지리적 면적에 재정규화하기 때문에, 시나리오간 '압축의 절대량'이 시각적으로
지워진다. 즉 서로 다른 시나리오의 카토그램을 겹쳐놓고 비교할 수 없다는
구조적 한계가 있다.

본 모델에서는 다음 두 층에서 표준화를 수행한다:

  (A) 지표층 표준화
      SCI·DEI·IPEI 는 모두 '비율'형 지표로, 시나리오간 스케일·단위에 불변.
      ENLI는 Gini 기반으로 원천적으로 [0,1] 정규화됨.

  (B) 시각화층 표준화 (Base-anchored Embedding, BAE)
      카토그램 시각화시 모든 시나리오의 MDS 임베딩을 Before(T⁰) 임베딩에
      Procrustes 정합으로 맞춘 뒤 '총 면적'을 V⁰ = V(T⁰, p⁰)에 비례시킨다.
      ⇒ After 카토그램의 "크기 자체"가 압축의 크기가 된다.

이렇게 하면 원 논문의 한계(시각과 지표 모두 상대적 → 비교불가)를 제거하고,
저자가 요구한 "표준화된 상황에서의 판정" 기준을 충족한다.
"""

from __future__ import annotations
import numpy as np


# --------------------------------------------------------------------
# 1) MDS 임베딩 (classical MDS)
# --------------------------------------------------------------------
def classical_mds(D: np.ndarray, dim: int = 2) -> np.ndarray:
    """
    D: NxN 거리(비음, 대칭). 반환: Nxdim 좌표.
    """
    n = len(D)
    D2 = D ** 2
    J = np.eye(n) - np.ones((n, n)) / n
    B = -0.5 * J @ D2 @ J
    w, V = np.linalg.eigh(B)
    idx = np.argsort(w)[::-1][:dim]
    L = np.maximum(w[idx], 0.0)
    X = V[:, idx] * np.sqrt(L)
    return X


# --------------------------------------------------------------------
# 2) Procrustes 정합 (scale-free + optional scaling)
# --------------------------------------------------------------------
def procrustes(X_ref: np.ndarray, X_mov: np.ndarray,
               scaling: bool = False) -> tuple[np.ndarray, float]:
    """
    X_ref에 X_mov를 best orthogonal (+reflection) 정렬. scaling 옵션은
    base-anchored에서는 꺼두고(=False), 절대 크기 비교를 유지한다.
    """
    Xr = X_ref - X_ref.mean(axis=0)
    Xm = X_mov - X_mov.mean(axis=0)
    U, S, Vt = np.linalg.svd(Xm.T @ Xr)
    R = U @ Vt
    if scaling:
        s = S.sum() / (Xm * Xm).sum()
        Xm_new = s * Xm @ R
    else:
        s = 1.0
        Xm_new = Xm @ R
    Xm_new = Xm_new + X_ref.mean(axis=0)
    return Xm_new, s


# --------------------------------------------------------------------
# 3) Base-anchored Embedding
#
# 핵심 아이디어:
#   - Base(T⁰): classical MDS → X⁰. 총 시간-공간 크기는 ||X⁰||² ∝ V⁰.
#   - Target(T¹): classical MDS → X¹. Procrustes(scale=False)로 X⁰에 정렬.
#   - 단, X¹의 전반적 스케일은 ||X¹||/||X⁰|| = √(V¹/V⁰) 와 정합되어야 한다.
#     classical MDS는 eigenvalue로 자동적으로 이 관계를 유지하지만, 수치적
#     안정화를 위해 target embedding을 V ratio에 맞게 보정 스케일링한다.
# --------------------------------------------------------------------
def base_anchored_embedding(T0: np.ndarray, T1: np.ndarray,
                            dim: int = 2, normalize: str = "V") -> dict:
    """
    Returns {'X0': Nx2, 'X1': Nx2, 'V0': float, 'V1': float, 'size_ratio': r}
    r = L1 size ratio = sum(||X1_i||) / sum(||X0_i||) ≈ √(V1/V0)
    """
    X0 = classical_mds(T0, dim=dim)
    X1_raw = classical_mds(T1, dim=dim)
    X1, _ = procrustes(X0, X1_raw, scaling=False)
    V0 = (T0 ** 2).mean()
    V1 = (T1 ** 2).mean()
    # target size 보정
    scale_target = np.sqrt(V1 / V0)
    cur_scale = np.linalg.norm(X1 - X1.mean(axis=0)) / \
                max(np.linalg.norm(X0 - X0.mean(axis=0)), 1e-9)
    X1 = X0.mean(axis=0) + (X1 - X1.mean(axis=0)) * (scale_target / cur_scale)
    return {"X0": X0, "X1": X1, "V0": float(V0), "V1": float(V1),
            "size_ratio": float(scale_target)}


# --------------------------------------------------------------------
# 4) Area standardization for ENLI visualization
#    인구 카토그램 비교 시 총 면적이 아닌 "한 단위 면적당 기본 인구밀도"를
#    기준으로 before/after를 정렬.
# --------------------------------------------------------------------
def population_cartogram_areas(pop: np.ndarray, area_base: np.ndarray,
                               anchor_total: float | None = None) -> np.ndarray:
    """
    가용국토 카토그램용 각 지역 면적.
      a_i = (p_i / P) * anchor_total
    anchor_total 미지정 시 base-scenario 총면적 그대로.
    """
    p = np.asarray(pop, dtype=float)
    if anchor_total is None:
        anchor_total = float(np.asarray(area_base, dtype=float).sum())
    return (p / p.sum()) * anchor_total
