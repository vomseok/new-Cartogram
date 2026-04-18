"""
test_core.py — QGIS 외부에서 core 모듈 단위 테스트

이 테스트는 plain Python (numpy 만 필요) 으로 돌아간다.
QGIS 의 PyQt 의존성을 회피하기 위해 ksc_cpem.core 만 import 한다.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
PKG  = os.path.dirname(HERE)
sys.path.insert(0, PKG)

import numpy as np
from ksc_cpem.core import indices as IX
from ksc_cpem.core import standardize as ST
from ksc_cpem.core import validate as V
from ksc_cpem.core import cartogram as CT


def make_toy_scenario():
    """
    6 도시 합성 시나리오:
      - 일렬 배치
      - After: T 가 절반으로 단축
      - Pop  : 1번 도시로 50% 집중 시나리오
    """
    n = 6
    coords = np.array([(i, 0) for i in range(n)], dtype=float)
    D = np.linalg.norm(coords[:,None,:] - coords[None,:,:], axis=2)
    T0 = D * 60.0  # 한 칸 = 60분
    T1 = T0 * 0.5
    p0 = np.array([100.]*n)
    p1 = p0.copy(); p1[0] = 250; p1[1:] = (p0.sum() - 250) / (n-1)
    area = np.array([10.0]*n)
    return T0, T1, p0, p1, area


def test_sci_uniform():
    T0, T1, p0, _, _ = make_toy_scenario()
    s = IX.sci(T0, p0, T1, p0)
    assert abs(s - 0.5) < 1e-9
    print("test_sci_uniform PASS  SCI =", s)


def test_validate_battery():
    T0, T1, p0, p1, area = make_toy_scenario()
    results = V.run_all(T0, p0, T1, p1, area)
    for r in results:
        assert r["pass"], f"FAILED {r['name']}"
        print(f"  V {r['name']:30s} PASS")


def test_decomposability():
    T0, T1, p0, p1, _ = make_toy_scenario()
    d = IX.sci_decompose(T0, p0, T1, p1)
    assert abs(d["network"] + d["population"] + d["interaction"] - d["total"]) < 1e-9
    print("test_decomposability PASS")


def test_enli_bounds():
    _, _, p0, p1, area = make_toy_scenario()
    e0 = IX.enli(p0, area); e1 = IX.enli(p1, area)
    assert 0 <= e0 <= 1 and 0 <= e1 <= 1
    assert e1 < e0  # 인구 집중 → ENLI 감소
    print(f"test_enli_bounds PASS  ENLI {e0:.3f} → {e1:.3f}")


def test_cartogram_polygon():
    # 4 사각형
    polys = [[(0,0),(2,0),(2,2),(0,2)],
             [(2,0),(4,0),(4,2),(2,2)],
             [(0,2),(2,2),(2,4),(0,4)],
             [(2,2),(4,2),(4,4),(2,4)]]
    target = np.array([1.0, 4.0, 1.0, 1.0])  # 두 번째가 4배 커져야 함
    out = CT.dougenik_cartogram(polys, target, max_iter=15, tol=0.05)
    # 면적 비교
    from math import fabs
    def area(p):
        x = [pt[0] for pt in p]; y = [pt[1] for pt in p]
        return 0.5*abs(sum(x[i]*y[(i+1)%len(p)] - x[(i+1)%len(p)]*y[i] for i in range(len(p))))
    a = [area(p) for p in out]
    ratio_max = max(a) / min(a)
    print(f"test_cartogram_polygon  area_ratio_max/min = {ratio_max:.2f}")
    assert ratio_max > 1.5  # at least some deformation


def test_bae_size_ratio():
    T0, T1, _, _, _ = make_toy_scenario()
    emb = ST.base_anchored_embedding(T0, T1)
    # uniform 50% 단축이면 size_ratio ≈ 0.5
    assert 0.45 < emb["size_ratio"] < 0.55
    print(f"test_bae_size_ratio PASS  ratio={emb['size_ratio']:.3f}")


if __name__ == "__main__":
    test_sci_uniform()
    test_decomposability()
    test_enli_bounds()
    test_bae_size_ratio()
    test_cartogram_polygon()
    test_validate_battery()
    print("\nAll core tests passed.")
