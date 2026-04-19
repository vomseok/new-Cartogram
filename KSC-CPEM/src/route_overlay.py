"""
route_overlay.py — 새 노선(가설) 적용으로 T¹ 산출

원리:
  - 기존 OD 시간행렬 T⁰ 를 완전그래프 (모든 노드쌍 직접 간선) 로 본다.
  - 새 노선 e = (u, v, time_uv) 가 추가되면 그 간선 가중치 = min(T⁰[u,v], time_uv)
  - 모든 노드 쌍의 최단경로를 Floyd-Warshall (O(N³)) 로 갱신:
        T[i,j] := min(T[i,j], T[i,k] + T[k,j])
  - 결과 T¹은 새 노선을 거쳐 더 빨라진 모든 우회 경로를 자동 반영.

이 모델의 가정:
  - 새 노선의 두 끝점은 reference 지역명 (regions의 name 필드와 일치) 으로 식별.
  - 노선 내부 통과시간은 from→to 직선거리/평균속도 로 산출. 다중 정차역은
    여러 from-to 간선으로 분해해서 입력하면 자동 합산된다.
"""
from __future__ import annotations
import numpy as np
from math import radians, sin, cos, asin, sqrt
from typing import Iterable

EARTH_R_KM = 6371.0088


def _haversine(lon1, lat1, lon2, lat2) -> float:
    a, b, c, d = map(radians, (lon1, lat1, lon2, lat2))
    h = sin((c - a) / 2) ** 2 + cos(a) * cos(c) * sin((d - b) / 2) ** 2
    return 2 * EARTH_R_KM * asin(sqrt(h))


def edges_from_lines(features: Iterable,
                     name_to_idx: dict,
                     name_to_lonlat: dict,
                     from_field: str = "from_name",
                     to_field:   str = "to_name",
                     speed_field: str = "speed",
                     time_field:  str | None = None,
                     detour: float = 1.0) -> list[tuple[int, int, float]]:
    """
    QGIS feature iterator → [(i, j, time_min), ...]
    time_field 가 있으면 그 값을 우선 사용, 아니면 great-circle / speed.
    """
    edges = []
    for f in features:
        u = str(f[from_field]); v = str(f[to_field])
        if u not in name_to_idx or v not in name_to_idx:
            continue
        i, j = name_to_idx[u], name_to_idx[v]
        if time_field and time_field in f.fields().names() and f[time_field] not in (None, ""):
            t = float(f[time_field])
        else:
            sp = float(f[speed_field]) if (speed_field and f[speed_field] not in (None, "")) else 60.0
            lon_i, lat_i = name_to_lonlat[u]
            lon_j, lat_j = name_to_lonlat[v]
            d_km = _haversine(lon_i, lat_i, lon_j, lat_j) * detour
            t = d_km / max(sp, 1.0) * 60.0
        edges.append((i, j, t))
    return edges


def edges_from_table(rows: Iterable[dict],
                     name_to_idx: dict,
                     name_to_lonlat: dict | None = None) -> list[tuple[int, int, float]]:
    """
    CSV-style dict rows → edges
    필드: from_name, to_name, time_min (선택) 또는 distance_km + speed_kmh
    """
    edges = []
    for r in rows:
        u, v = str(r["from_name"]), str(r["to_name"])
        if u not in name_to_idx or v not in name_to_idx:
            continue
        i, j = name_to_idx[u], name_to_idx[v]
        if "time_min" in r and r["time_min"] not in (None, ""):
            t = float(r["time_min"])
        elif name_to_lonlat is not None and "speed_kmh" in r:
            sp = float(r["speed_kmh"])
            lon_i, lat_i = name_to_lonlat[u]
            lon_j, lat_j = name_to_lonlat[v]
            d_km = _haversine(lon_i, lat_i, lon_j, lat_j)
            t = d_km / max(sp, 1.0) * 60.0
        else:
            continue
        edges.append((i, j, t))
    return edges


def apply_new_routes(T0: np.ndarray,
                     new_edges: list[tuple[int, int, float]]) -> np.ndarray:
    """
    Floyd-Warshall 기반 새 노선 오버레이.
    - T0 : (N, N) 기존 시간행렬 (분)
    - new_edges : [(i, j, time_min), ...]   대칭 적용
    """
    T = T0.astype(float).copy()
    N = T.shape[0]
    # 새 간선 적용 (min)
    for i, j, t in new_edges:
        if t < T[i, j]:
            T[i, j] = t
            T[j, i] = t

    # Floyd-Warshall (벡터화)
    for k in range(N):
        T = np.minimum(T, T[:, k:k+1] + T[k:k+1, :])
    return T
