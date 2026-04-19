"""
overlay_routes.py — T⁰ + 새 노선 → T¹ CLI (Floyd-Warshall 오버레이)

가설 노선(계획 중인 KTX/고속도로 등)을 기존 T⁰ 위에 얹어 T¹ 를 생성.
각 OD(i,j)에 대해 최적 경로(기존 도로 조합 혹은 새 노선 경유)를 자동 선택.

사용 예:
  # 라인 스펙 CSV 형식: from_name, to_name, speed_kmh (대권거리 기반 소요시간 자동)
  python overlay_routes.py --t0 T0.csv --routes new_routes.csv \\
                           --coords cities.csv --output T1.csv

  # 또는 라인 스펙이 직접 소요시간인 경우:
  # from_name, to_name, time_min
  python overlay_routes.py --t0 T0.csv --routes new_routes.csv --output T1.csv

new_routes.csv 예시:
  from_name,to_name,speed_kmh
  Seoul,Busan,220       ← 신규 KTX (유효속도 220 km/h)
  Chuncheon,Gangneung,160
"""
from __future__ import annotations
import argparse
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from src.route_overlay import apply_new_routes  # noqa


def read_matrix(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    labels = [r[0] for r in rows[1:]]
    M = np.array([[float(v) for v in r[1:]] for r in rows[1:]], dtype=float)
    return labels, M


def write_matrix(path, labels, M):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([""] + list(labels))
        for i, n in enumerate(labels):
            w.writerow([n] + [f"{x:.4f}" for x in M[i]])


def haversine_km(lon1, lat1, lon2, lat2):
    from math import radians, sin, cos, asin, sqrt
    R = 6371.0088
    lon1r, lat1r, lon2r, lat2r = map(radians, (lon1, lat1, lon2, lat2))
    a = sin((lat2r-lat1r)/2)**2 + cos(lat1r)*cos(lat2r)*sin((lon2r-lon1r)/2)**2
    return 2 * R * asin(sqrt(a))


def parse_new_routes(path, name_to_lonlat):
    """new routes CSV → [(i_idx, j_idx, time_min), ...]. index 는 라벨 매핑."""
    edges = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = [h.strip() for h in reader.fieldnames]
        has_time = "time_min" in fields
        has_speed = "speed_kmh" in fields
        if not has_time and not has_speed:
            sys.exit("[ERROR] routes CSV 에 time_min 또는 speed_kmh 필드 필요")
        for row in reader:
            u, v = row["from_name"].strip(), row["to_name"].strip()
            if has_time:
                t = float(row["time_min"])
            else:
                if u not in name_to_lonlat or v not in name_to_lonlat:
                    print(f"[WARN] {u} or {v} 좌표 없음 — 스킵"); continue
                d_km = haversine_km(*name_to_lonlat[u], *name_to_lonlat[v])
                sp = float(row["speed_kmh"])
                t = d_km / max(sp, 1.0) * 60.0  # 분
            edges.append((u, v, t))
    return edges


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--t0", required=True, help="기존 T⁰ CSV")
    ap.add_argument("--routes", required=True, help="새 노선 CSV")
    ap.add_argument("--coords", default=None,
                    help="도시 좌표 CSV (speed_kmh 모드일 때 필요)")
    ap.add_argument("--output", "-o", required=True, help="출력 T¹ CSV")
    args = ap.parse_args()

    labels, T0 = read_matrix(args.t0)
    T0 = np.where(T0 < 0, np.inf, T0)

    name_to_lonlat = {}
    if args.coords:
        with open(args.coords, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                name_to_lonlat[row["name"]] = (float(row["lon"]), float(row["lat"]))

    new_edges_named = parse_new_routes(args.routes, name_to_lonlat)
    name_idx = {n: i for i, n in enumerate(labels)}
    new_edges = []
    for u, v, t in new_edges_named:
        if u not in name_idx or v not in name_idx:
            print(f"[WARN] {u} or {v} not in T0 labels — skip"); continue
        new_edges.append((name_idx[u], name_idx[v], t))
    print(f"[INFO] T⁰ N={len(labels)}, 새 노선 {len(new_edges)} edges")

    T1 = apply_new_routes(T0, new_edges)
    T1_out = np.where(~np.isfinite(T1), -1.0, T1)
    write_matrix(args.output, labels, T1_out)

    valid = T1[np.isfinite(T1) & (T1 > 0)]
    if valid.size:
        mean0 = T0[np.isfinite(T0) & (T0 > 0)].mean()
        print(f"[DONE] T⁰ 평균 {mean0:.2f} → T¹ 평균 {valid.mean():.2f} min "
              f"(압축률 {1 - valid.mean()/mean0:+.3f})")
        print(f"       저장: {args.output}")


if __name__ == "__main__":
    main()
