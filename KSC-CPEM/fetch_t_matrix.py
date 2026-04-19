"""
fetch_t_matrix.py — T (OD 시간행렬) 자동 생성 CLI

QGIS 없이 순수 Python 스크립트로 OSRM / Kakao Mobility / TMAP 웹 라우팅 API를
호출하여 OD 시간행렬 CSV 를 자동 생성한다.

사용 예:
  # OSRM (키 불필요) — 자동차
  python fetch_t_matrix.py --input cities.csv --provider OSRM --mode driving \\
                           --output T_car.csv

  # Kakao Mobility (REST API Key 필요) — 자동차 + 실시간 교통
  python fetch_t_matrix.py --input cities.csv --provider Kakao --mode driving \\
                           --key <REST_KEY> --output T_car_kakao.csv

  # TMAP (APP KEY 필요) — 대중교통(환승/버스/지하철 포함)
  python fetch_t_matrix.py --input cities.csv --provider TMAP --mode transit \\
                           --key <APP_KEY> --output T_transit.csv

입력 CSV 필드: name, lon, lat  (3열 필수, 첫 줄 헤더)
출력 CSV     : N×N OD 시간행렬(분). 첫 행/열에 name 라벨.

환경변수로 키 지정 가능:
  KAKAO_REST_KEY, TMAP_APP_KEY
"""
from __future__ import annotations
import argparse
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from src import web_routing as WR  # noqa


def read_cities_csv(path: str):
    names, coords = [], []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        for row in r:
            names.append(row["name"])
            coords.append((float(row["lon"]), float(row["lat"])))
    return names, coords


def write_matrix_csv(path: str, labels, M):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([""] + list(labels))
        for i, n in enumerate(labels):
            w.writerow([n] + [f"{x:.4f}" for x in M[i]])


def progress_cb(done: int, total: int):
    pct = 100 * done / max(total, 1)
    sys.stderr.write(f"\r  진행 {done}/{total}  ({pct:5.1f}%)")
    sys.stderr.flush()
    if done >= total:
        sys.stderr.write("\n")


def main():
    ap = argparse.ArgumentParser(description="OD 시간행렬 자동 생성 CLI")
    ap.add_argument("--input", "-i", required=True,
                    help="입력 CSV (name, lon, lat)")
    ap.add_argument("--output", "-o", required=True, help="출력 OD CSV")
    ap.add_argument("--provider", "-p", choices=["OSRM", "Kakao", "TMAP"],
                    default="OSRM", help="라우팅 provider")
    ap.add_argument("--mode", "-m", default="driving",
                    choices=["driving", "pedestrian", "transit"],
                    help="이동수단 (OSRM은 driving만, TMAP은 3모드 모두)")
    ap.add_argument("--key", "-k", default=None,
                    help="API 키 (Kakao REST Key 또는 TMAP APP KEY). "
                         "미지정시 환경변수 KAKAO_REST_KEY / TMAP_APP_KEY 사용")
    ap.add_argument("--osrm-url", default=WR.DEFAULT_OSRM_URL,
                    help=f"OSRM 엔드포인트 (기본: {WR.DEFAULT_OSRM_URL})")
    args = ap.parse_args()

    # 키 결정
    key = args.key
    if args.provider == "Kakao" and not key:
        key = os.environ.get("KAKAO_REST_KEY")
    if args.provider == "TMAP" and not key:
        key = os.environ.get("TMAP_APP_KEY")

    if args.provider in ("Kakao", "TMAP") and not key:
        sys.exit(f"[ERROR] {args.provider} 는 API 키가 필요합니다. "
                 "--key 옵션 또는 환경변수 설정.")

    names, coords = read_cities_csv(args.input)
    print(f"[INFO] {len(names)}개 지점 로드 from {args.input}")
    print(f"[INFO] provider={args.provider}  mode={args.mode}")

    T = WR.fetch(args.provider, args.mode, coords,
                 key=key, base_url=args.osrm_url, progress_cb=progress_cb)

    # NaN → -1 sentinel (combine_modes 에서 다시 NaN 처리)
    T_out = np.where(np.isnan(T), -1.0, T)
    write_matrix_csv(args.output, names, T_out)

    valid = T[~np.isnan(T)]
    print(f"[DONE] 저장: {args.output}")
    print(f"       유효 OD {valid.size} / {T.size}")
    if valid.size:
        print(f"       평균 {valid.mean():.2f} min, 최소 {valid.min():.1f}, 최대 {valid.max():.1f}")


if __name__ == "__main__":
    main()
