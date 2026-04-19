"""
combine_modes.py — 다중 모드 OD 행렬 결합 CLI (복합이용)

사용 예:
  # 최단모드 선택 (합리적 이용자)
  python combine_modes.py T_car.csv T_transit.csv T_walk.csv \\
                          --method min --output T_multimodal.csv

  # mode-share 가중평균 (예: 자동차 60% / 대중교통 30% / 도보 10%)
  python combine_modes.py T_car.csv T_transit.csv T_walk.csv \\
                          --method weighted --weights 0.6,0.3,0.1 \\
                          --output T_multimodal.csv
"""
from __future__ import annotations
import argparse
import csv
import sys

import numpy as np


def read_matrix_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    labels = [r[0] for r in rows[1:]]
    M = np.array([[float(v) for v in r[1:]] for r in rows[1:]], dtype=float)
    return labels, M


def write_matrix_csv(path, labels, M):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([""] + list(labels))
        for i, n in enumerate(labels):
            w.writerow([n] + [f"{x:.4f}" for x in M[i]])


def main():
    ap = argparse.ArgumentParser(description="다중 모드 OD 결합 (복합이용)")
    ap.add_argument("matrices", nargs="+",
                    help="모드별 OD CSV 파일 2~4개")
    ap.add_argument("--method", choices=["min", "weighted"], default="min",
                    help="결합 방식 (min-of-modes 또는 weighted average)")
    ap.add_argument("--weights", default=None,
                    help="쉼표 구분 가중치 (예: 0.6,0.3,0.1). "
                         "weighted 모드에서만 사용")
    ap.add_argument("--output", "-o", required=True, help="출력 OD CSV")
    args = ap.parse_args()

    if len(args.matrices) < 2:
        sys.exit("[ERROR] 최소 2개 모드 CSV 필요")

    ref_labels, stack = None, []
    for p in args.matrices:
        labels, M = read_matrix_csv(p)
        if ref_labels is None:
            ref_labels = labels
        elif labels != ref_labels:
            sys.exit(f"[ERROR] 라벨 불일치: {p}")
        M = np.where(M < 0, np.nan, M)
        stack.append(M)
    stack = np.stack(stack, axis=0)
    print(f"[INFO] {stack.shape[0]}개 모드 / N={len(ref_labels)}")

    if args.method == "min":
        T = np.nanmin(stack, axis=0)
        print("[INFO] 결합방식: min-of-modes")
    else:
        if not args.weights:
            sys.exit("[ERROR] --method weighted 는 --weights 필요")
        ws = [float(x) for x in args.weights.split(",")]
        if len(ws) != stack.shape[0]:
            sys.exit(f"[ERROR] 가중치 개수({len(ws)}) != 모드 개수({stack.shape[0]})")
        ws = np.array(ws) / sum(ws)
        mask = ~np.isnan(stack)
        T = np.where(
            mask.all(axis=0),
            np.nansum(stack * ws[:, None, None], axis=0),
            np.nan,
        )
        print(f"[INFO] 결합방식: weighted avg w={[round(float(w), 4) for w in ws]}")

    np.fill_diagonal(T, 0.0)
    T_out = np.where(np.isnan(T), -1.0, T)
    write_matrix_csv(args.output, ref_labels, T_out)
    valid = T[T > 0]
    if valid.size:
        print(f"[DONE] 저장: {args.output}  (평균 {valid.mean():.2f} min)")


if __name__ == "__main__":
    main()
