"""
cartogram.py — KSC-CPEM 다각형·점 카토그램 생성

두 가지 모드:
  (A) 'point_buffer' : MDS 임베딩 좌표 + 인구 비례 버퍼 반경
  (B) 'polygon'      : Dougenik 외(1985) Rubber Sheet 방식으로 실제 다각형 변형

모두 base-anchored embedding 과 호환되며, 원 좌표계(지리) 혹은
BAE 좌표계(시간-공간) 둘 다 입력으로 받을 수 있다.
"""
from __future__ import annotations
import numpy as np
import math


# -------------------------------------------------------------
# (A) Point + Buffer 카토그램
# -------------------------------------------------------------
def point_buffer_radii(pop: np.ndarray, area_scale: float) -> np.ndarray:
    """
    각 지역을 '인구에 비례하는 반경' 원으로 표현.
      a_i = (pop_i / sum(pop)) * total_area
      r_i = sqrt(a_i / pi)
    total_area 는 area_scale (target 총면적 ≒ 원본지역 총면적 유지).
    """
    pop = np.asarray(pop, dtype=float)
    total = pop.sum()
    a_i   = pop / total * area_scale
    return np.sqrt(a_i / math.pi)


# -------------------------------------------------------------
# (B) Dougenik Rubber-Sheet 다각형 카토그램
# -------------------------------------------------------------
# 알고리즘 요약 (Dougenik, Chrisman & Niemeyer, 1985)
#   input : N개의 폴리곤(centroid cᵢ, 현재 면적 Aᵢ), 목표면적 Âᵢ
#   반복  : 각 폴리곤의 모든 vertex v 에 대해 다른 폴리곤들이 주는 "힘" 합산
#             fᵢ(v) = (r̄ᵢ/dᵢ) * (Âᵢ - Aᵢ) 방향으로 방사상 pull/push
#           (dᵢ 는 v와 centroid cᵢ 사이 거리)
#   수렴  : 면적 오차가 tol 이하가 될 때까지 반복 (기본 max_iter=30)
# -------------------------------------------------------------
def dougenik_cartogram(polygons: list[list[tuple[float, float]]],
                       target_values: np.ndarray,
                       max_iter: int = 30,
                       tol: float = 0.02) -> list[list[tuple[float, float]]]:
    """
    Vectorized Dougenik-Chrisman-Niemeyer rubber sheet cartogram.

    polygons      : list of list of (x,y). 각 원소는 단일 폴리곤 외곽선.
    target_values : N-array. 목표 면적 대리변수(인구 등).
    max_iter, tol : 수렴기준.
    반환 : 변형된 폴리곤 list. 총면적은 보존.

    큰 N(>200) 에서도 numpy broadcasting 으로 동작한다.
    복잡도: O(iter × M × N)  where M = 총 vertex 수, N = 폴리곤 수.
    """
    N = len(polygons)
    tv = np.asarray(target_values, dtype=float)
    target_sum_ratio = tv / tv.sum()

    # 모든 vertex 를 (M,2) 로 합치고, 각 vertex 가 어느 폴리곤 소속인지 기록
    offsets = [0]
    for p in polygons:
        offsets.append(offsets[-1] + len(p))
    M = offsets[-1]
    V = np.concatenate([np.array(p, dtype=float) for p in polygons], axis=0)  # (M, 2)

    def _poly_arrays(V):
        """각 polygon의 (centroid, area) 벡터. (N,2), (N,)."""
        cents = np.zeros((N, 2)); areas = np.zeros(N)
        for i in range(N):
            s, e = offsets[i], offsets[i+1]
            pv = V[s:e]
            cents[i] = pv.mean(axis=0)
            x, y = pv[:, 0], pv[:, 1]
            areas[i] = 0.5 * abs(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))
        return cents, areas

    cents, areas = _poly_arrays(V)
    total_area = areas.sum()
    target_areas = target_sum_ratio * total_area

    # damping schedule: 초기엔 강하게, 후반엔 약하게
    for it in range(max_iter):
        cents, areas = _poly_arrays(V)
        radii    = np.sqrt(np.maximum(areas, 1e-9) / math.pi)         # (N,)
        target_r = np.sqrt(np.maximum(target_areas, 1e-9) / math.pi)  # (N,)
        # mass = (target_r - r) / r  → 양수 = 확장, 음수 = 수축
        force_amp = (target_r - radii)                                 # (N,) 절대 변위 단위

        # 벡터화 힘 계산: V(M,2) vs cents(N,2) → diff(M,N,2)
        diff = V[:, None, :] - cents[None, :, :]
        dist = np.linalg.norm(diff, axis=2) + 1e-9                     # (M,N)
        inside = dist < radii[None, :]
        # Dougenik:
        #   inside  : 변위 = (target_r - r) * (d/r) * unit_vec  → linear pull
        #   outside : 변위 = (target_r - r) * (r/d) * unit_vec
        unit = diff / dist[..., None]                                  # (M,N,2)
        amp = np.where(
            inside,
            force_amp[None, :] * (dist / radii[None, :]),
            force_amp[None, :] * (radii[None, :] / dist),
        )                                                              # (M,N)
        disp = (unit * amp[:, :, None]).sum(axis=1)                    # (M,2)
        # damping: 초기 0.5 → 후반 0.2
        damp = 0.5 - 0.3 * (it / max(max_iter - 1, 1))
        V = V + disp * damp

        _, new_areas = _poly_arrays(V)
        err = np.sqrt(np.mean(((new_areas - target_areas) / target_areas) ** 2))
        if err < tol:
            break

    # 총면적 재정규화
    _, achieved_areas = _poly_arrays(V)
    scale = math.sqrt(total_area / max(achieved_areas.sum(), 1e-9))
    if 0.5 < scale < 2.0:
        mean_c = V.mean(axis=0)
        V = mean_c + (V - mean_c) * scale

    # 다시 list-of-list 로 변환
    out = []
    for i in range(N):
        s, e = offsets[i], offsets[i+1]
        out.append([(float(x), float(y)) for x, y in V[s:e]])
    return out


# -------------------------------------------------------------
# 편의: centroid-only 변환 (빠른 점 카토그램)
# -------------------------------------------------------------
def centroid_dougenik(centroids: np.ndarray,
                      target_values: np.ndarray,
                      max_iter: int = 30) -> np.ndarray:
    """
    각 centroid 만 Dougenik pull 을 받도록 단순화한 버전.
    폴리곤이 없는(점 레이어) 입력 케이스에 사용.
    """
    N = len(centroids)
    pts = centroids.astype(float).copy()
    tv = np.asarray(target_values, dtype=float)
    target = tv / tv.sum()

    # 대리 "총면적" 은 점 사이 평균 거리의 자승
    span = np.ptp(pts, axis=0).max()
    total_area = span * span
    target_areas = target * total_area
    target_r = np.sqrt(target_areas / math.pi)

    for it in range(max_iter):
        disp = np.zeros_like(pts)
        for i in range(N):
            for j in range(N):
                if i == j:
                    continue
                dv = pts[i] - pts[j]
                d = np.linalg.norm(dv) + 1e-9
                factor = (target_r[j] - d) / d * 0.3
                if factor > 0:
                    disp[i] += dv * factor / N
        pts = pts + disp

    return pts
