"""
travel_time.py — 시간거리 OD 행렬 T 구축

원리:
  1) 도시의 (lon, lat)로부터 대권거리(Haversine) Dij 계산
  2) 네트워크 간선목록 E = {(u,v,v_km/h)}로부터 간선별 가중치
     w_uv = Dij(u,v) * detour / v_km/h   (detour=1.2, 도로굴곡 반영)
  3) 간선이 없는 OD쌍은 기본 고속도로 유효속도(base_speed_kmh)로 fallback
  4) Dijkstra로 최단 소요시간 T_ij 산출, T_ii = 도시내부 이동시간(25min 기본)

이 T 행렬이 모든 지표(SCI, ENLI, IPEI, DEI)의 공통 입력.
"""

from __future__ import annotations
import numpy as np
import pandas as pd
import heapq
from math import radians, sin, cos, asin, sqrt
from typing import Iterable, Tuple


EARTH_R_KM = 6371.0088
DEFAULT_DETOUR = 1.25            # 직선→실주행 굴곡계수
DEFAULT_FALLBACK_SPEED = 55.0    # 간선 미정의 OD의 주행 평균 km/h
DEFAULT_SELF_TIME_MIN = 25.0     # 도시내부 대기시간 (min)


def haversine_km(lon1, lat1, lon2, lat2) -> float:
    lon1r, lat1r, lon2r, lat2r = map(radians, (lon1, lat1, lon2, lat2))
    dlon = lon2r - lon1r
    dlat = lat2r - lat1r
    a = sin(dlat / 2) ** 2 + cos(lat1r) * cos(lat2r) * sin(dlon / 2) ** 2
    return 2 * EARTH_R_KM * asin(sqrt(a))


def distance_matrix_km(df: pd.DataFrame) -> np.ndarray:
    n = len(df)
    lon = df["lon"].to_numpy()
    lat = df["lat"].to_numpy()
    D = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            d = haversine_km(lon[i], lat[i], lon[j], lat[j])
            D[i, j] = D[j, i] = d
    return D


def build_edge_graph(df: pd.DataFrame,
                     edges: Iterable[Tuple[str, str, float]],
                     detour: float = DEFAULT_DETOUR) -> dict:
    """
    네트워크 간선을 (i,j) 인덱스 → weight(min) 딕셔너리로 변환.
    weight = D_ij * detour / v_km/h * 60
    """
    name_to_idx = {n: i for i, n in enumerate(df["name"])}
    lon = df["lon"].to_numpy()
    lat = df["lat"].to_numpy()

    graph: dict[int, list[tuple[int, float]]] = {i: [] for i in range(len(df))}
    for u, v, speed in edges:
        if u not in name_to_idx or v not in name_to_idx:
            continue
        i, j = name_to_idx[u], name_to_idx[v]
        d_km = haversine_km(lon[i], lat[i], lon[j], lat[j])
        w_min = d_km * detour / max(speed, 1.0) * 60.0
        graph[i].append((j, w_min))
        graph[j].append((i, w_min))
    return graph


def dijkstra(graph: dict, src: int, n: int) -> np.ndarray:
    """단일 출발지 최단 소요시간(min)."""
    dist = np.full(n, np.inf)
    dist[src] = 0.0
    pq = [(0.0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        for v, w in graph[u]:
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                heapq.heappush(pq, (nd, v))
    return dist


def travel_time_matrix(df: pd.DataFrame,
                       edges: Iterable[Tuple[str, str, float]],
                       *,
                       detour: float = DEFAULT_DETOUR,
                       fallback_speed: float = DEFAULT_FALLBACK_SPEED,
                       self_time_min: float = DEFAULT_SELF_TIME_MIN) -> np.ndarray:
    """
    T[i,j] = i→j 최단 소요시간(min).

    간선이 구축된 네트워크 그래프에서 Dijkstra를 돌린 뒤, 미연결 OD쌍은
    fallback_speed로 직선거리 기반 시간을 채워 일관된 완전그래프 T를 만든다.
    """
    n = len(df)
    graph = build_edge_graph(df, edges, detour=detour)
    D = distance_matrix_km(df)

    T = np.full((n, n), np.inf)
    for i in range(n):
        T[i] = dijkstra(graph, i, n)

    # fallback (직선 대권 + detour / fallback_speed)
    fb = D * detour / fallback_speed * 60.0
    T = np.minimum(T, fb)

    # self time
    np.fill_diagonal(T, self_time_min)
    # 대칭 보정
    T = 0.5 * (T + T.T)
    return T


# ------------------------------------------------------------------
# 편의: before/after 시나리오 T matrix 빌드 1-shot
# ------------------------------------------------------------------
def scenario_matrices(before_df: pd.DataFrame,
                      before_edges,
                      after_df: pd.DataFrame,
                      after_edges,
                      **kwargs) -> tuple[np.ndarray, np.ndarray]:
    T0 = travel_time_matrix(before_df, before_edges, **kwargs)
    T1 = travel_time_matrix(after_df, after_edges, **kwargs)
    return T0, T1
