"""
run_analysis.py — KSC-CPEM end-to-end 실행 드라이버

수행단계:
  1) Before/After 시나리오 데이터 로드
  2) 시간거리 OD 행렬 T⁰, T¹ 구축
  3) 4대 지표 SCI·ENLI·FLC·IPEI·DEI 산출
  4) Base-anchored 카토그램 임베딩
  5) 8개 그림(figures/) 생성
  6) 6개 검증 배터리 실행
  7) summary.csv / validation.csv 저장
"""

from __future__ import annotations
import os, json, sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from src import data as D
from src import travel_time as TT
from src import indices as IX
from src import standardize as ST
from src import validate as V
from src import visualize as VZ

OUT = HERE
FIG = os.path.join(HERE, "figures")
os.makedirs(FIG, exist_ok=True)


def main():
    # ------------------------------------------------------------
    # 1. 데이터 & T 행렬
    # ------------------------------------------------------------
    df0, E0 = D.get_scenario("before")
    df1, E1 = D.get_scenario("after")
    names = df0["name"].tolist()
    area  = df0["area_km2"].to_numpy()

    T0 = TT.travel_time_matrix(df0, E0)
    T1 = TT.travel_time_matrix(df1, E1)
    p0 = df0["pop_thousand"].to_numpy()
    p1 = df1["pop_thousand"].to_numpy()

    # ------------------------------------------------------------
    # 2. 지표
    # ------------------------------------------------------------
    sci_val   = IX.sci(T0, p0, T1, p1)
    enli0     = IX.enli(p0, area)
    enli1     = IX.enli(p1, area)
    d_enli    = enli1 - enli0
    flc0, flc1 = 1 - enli0, 1 - enli1
    dei_val   = IX.dei(T0, p0, T1, p1)
    ipei_res  = IX.ipei(T0, p0, T1, p1, area, weights=(0.4, 0.4, 0.2))
    decomp    = IX.sci_decompose(T0, p0, T1, p1)

    regional_sci = IX.regional_compression(T0, T1, p0, p1)

    summary = {
        "V_before_min": IX.travel_volume(T0, p0),
        "V_after_min":  IX.travel_volume(T1, p1),
        "SCI": sci_val,
        "ENLI_before": enli0,
        "ENLI_after":  enli1,
        "dENLI":       d_enli,
        "FLC_before":  flc0,
        "FLC_after":   flc1,
        "DEI":         dei_val,
        "IPEI":        ipei_res.IPEI,
        "IPEI_weights": list(ipei_res.weights),
        "SCI_decomposition": decomp,
    }
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({k: (v if not isinstance(v, np.floating) else float(v))
                   for k, v in summary.items()}, f, indent=2, ensure_ascii=False, default=float)

    pd.DataFrame({"city": names, "SCI_i": regional_sci,
                  "A0": IX.accessibility(T0, p0),
                  "A1": IX.accessibility(T1, p1)}
                 ).to_csv(os.path.join(OUT, "regional_indices.csv"), index=False)

    # ------------------------------------------------------------
    # 3. Base-anchored 카토그램
    # ------------------------------------------------------------
    emb = ST.base_anchored_embedding(T0, T1, dim=2)
    X0, X1 = emb["X0"], emb["X1"]

    # ------------------------------------------------------------
    # 4. 그림
    # ------------------------------------------------------------
    try:
        import koreanize_matplotlib  # noqa
    except Exception:
        import matplotlib.font_manager as fm
        for cand in ["Noto Sans CJK KR", "NanumGothic", "AppleGothic",
                     "Malgun Gothic", "DejaVu Sans"]:
            try:
                fm.findfont(cand, fallback_to_default=False)
                import matplotlib as mpl
                mpl.rcParams["font.family"] = cand
                break
            except Exception:
                continue
    import matplotlib as mpl
    mpl.rcParams["axes.unicode_minus"] = False

    VZ.plot_geographic_map(df0, E0, os.path.join(FIG, "fig1_geographic.png"))

    # before/after 동일 한계 박스로
    all_x = np.concatenate([X0[:,0], X1[:,0]])
    all_y = np.concatenate([X0[:,1], X1[:,1]])
    pad = 1.0
    lim = ((all_x.min()-pad, all_x.max()+pad),
           (all_y.min()-pad, all_y.max()+pad))

    full_span = max(lim[0][1]-lim[0][0], lim[1][1]-lim[1][0])
    VZ.plot_cartogram(X0, p0, names,
                      f"Before (T⁰) 시간거리 카토그램\nV⁰={summary['V_before_min']:.1f} min",
                      os.path.join(FIG, "fig2_cartogram_before.png"),
                      color="#4477AA", lim=lim, axis_span=full_span)
    VZ.plot_cartogram(X1, p1, names,
                      f"After (T¹) 시간거리 카토그램 (base-anchored)\nV¹={summary['V_after_min']:.1f} min",
                      os.path.join(FIG, "fig3_cartogram_after.png"),
                      color="#EE6677", lim=lim, axis_span=full_span)
    VZ.plot_overlay(X0, X1, names, os.path.join(FIG, "fig4_overlay.png"))
    VZ.plot_regional_sci(X0, regional_sci, names,
                         os.path.join(FIG, "fig5_regional_sci.png"))

    d0 = p0 / area; d1 = p1 / area
    VZ.plot_lorenz(d0, area, label=f"Before (ENLI={enli0:.3f})",
                   path=os.path.join(FIG, "fig6_lorenz.png"),
                   comparisons={f"After (ENLI={enli1:.3f})": (d1, area)})

    VZ.plot_sensitivity(T0, p0, os.path.join(FIG, "fig7_sensitivity.png"))
    VZ.plot_dashboard({"SCI": sci_val, "dENLI": d_enli,
                       "DEI": dei_val, "IPEI": ipei_res.IPEI},
                      os.path.join(FIG, "fig8_dashboard.png"))

    # ------------------------------------------------------------
    # 5. 검증 배터리
    # ------------------------------------------------------------
    results = V.run_all(T0, p0, T1, p1, area)
    val_df = pd.DataFrame([{
        "test": r["name"], "pass": r["pass"], **{k: v for k, v in r.items()
                                                  if k not in ("name", "pass")}
    } for r in results])
    val_df.to_csv(os.path.join(OUT, "validation.csv"), index=False)

    # ------------------------------------------------------------
    # 6. 출력 요약
    # ------------------------------------------------------------
    print("================  KSC-CPEM  RESULTS  ================")
    print(f"V(T⁰, p⁰) = {summary['V_before_min']:7.2f} min")
    print(f"V(T¹, p¹) = {summary['V_after_min']:7.2f} min")
    print(f"SCI       = {sci_val:+.4f}")
    print(f"ENLI      :  before={enli0:.4f}  after={enli1:.4f}  Δ={d_enli:+.4f}")
    print(f"FLC       :  before={flc0:.4f}   after={flc1:.4f}")
    print(f"DEI       = {dei_val:+.4f}")
    print(f"IPEI      = {ipei_res.IPEI:+.4f}  (ω={ipei_res.weights})")
    print("----- SCI 분해 -----")
    for k, v in decomp.items():
        if isinstance(v, float):
            print(f"  {k:12s}: {v:+.4f}")
    print("----- 검증 배터리 -----")
    for r in results:
        print(f"  [{'OK ' if r['pass'] else 'FAIL'}] {r['name']}")
    print("Figures →", FIG)
    print("JSON    →", os.path.join(OUT, "summary.json"))


if __name__ == "__main__":
    main()
