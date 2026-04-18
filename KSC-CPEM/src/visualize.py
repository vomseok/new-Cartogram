"""
visualize.py — 카토그램·지표·검증 결과 시각화
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as _fm
from matplotlib.patches import Circle
from matplotlib.collections import LineCollection

from . import indices as ix


def _install_korean_font():
    import os, glob
    candidates = []
    try:
        import koreanize_matplotlib as _km
        candidates += glob.glob(os.path.join(os.path.dirname(_km.__file__),
                                             "fonts", "*.ttf"))
    except Exception:
        pass
    candidates += glob.glob("/usr/share/fonts/**/NotoSansCJK*.otf", recursive=True)
    candidates += glob.glob("/usr/share/fonts/**/NanumGothic*.ttf", recursive=True)
    families = []
    for path in candidates:
        try:
            _fm.fontManager.addfont(path)
            families.append(_fm.FontProperties(fname=path).get_name())
        except Exception:
            continue
    if families:
        matplotlib.rcParams["font.family"] = families + ["DejaVu Sans"]

_install_korean_font()
matplotlib.rcParams["axes.unicode_minus"] = False


def _norm_sizes(p, min_r=0.03, max_r=0.12):
    p = np.asarray(p, dtype=float)
    r = np.sqrt(p / p.max())
    return min_r + (max_r - min_r) * r


def plot_geographic_map(df: pd.DataFrame, edges, path: str):
    fig, ax = plt.subplots(figsize=(6.5, 7.5))
    lon = df["lon"].to_numpy(); lat = df["lat"].to_numpy()
    name_to_idx = {n: i for i, n in enumerate(df["name"])}
    lc = []
    for u, v, _ in edges:
        i, j = name_to_idx[u], name_to_idx[v]
        lc.append([(lon[i], lat[i]), (lon[j], lat[j])])
    ax.add_collection(LineCollection(lc, colors="#666", linewidths=0.8, alpha=0.6))
    r = _norm_sizes(df["pop_thousand"].to_numpy(), min_r=0.04, max_r=0.28)
    for i, row in df.iterrows():
        ax.add_patch(Circle((row["lon"], row["lat"]), r[i],
                            facecolor="#4477AA", edgecolor="black",
                            linewidth=0.5, alpha=0.85))
        ax.text(row["lon"], row["lat"] + r[i] + 0.04, row["name"],
                ha="center", va="bottom", fontsize=7)
    ax.set_xlim(125.5, 130.5); ax.set_ylim(33.0, 38.7)
    ax.set_aspect("equal"); ax.set_title("지리공간 도시·네트워크")
    ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
    fig.tight_layout(); fig.savefig(path, dpi=160); plt.close(fig)


def plot_cartogram(X, pop, names, title, path,
                   color="#EE6677", lim=None, axis_span=None):
    fig, ax = plt.subplots(figsize=(6.5, 7.5))
    X = np.asarray(X)
    span = axis_span if axis_span is not None else max(np.ptp(X[:,0]), np.ptp(X[:,1]))
    r = _norm_sizes(pop, min_r=span*0.015, max_r=span*0.06)
    for i in range(len(X)):
        ax.add_patch(Circle((X[i,0], X[i,1]), r[i], facecolor=color,
                            edgecolor="black", linewidth=0.6, alpha=0.82))
        ax.text(X[i,0], X[i,1] + r[i] + span*0.015, names[i],
                ha="center", va="bottom", fontsize=7)
    ax.set_aspect("equal"); ax.set_title(title)
    if lim is not None:
        ax.set_xlim(lim[0]); ax.set_ylim(lim[1])
    else:
        pad = r.max()*2
        ax.set_xlim(X[:,0].min()-pad, X[:,0].max()+pad)
        ax.set_ylim(X[:,1].min()-pad, X[:,1].max()+pad)
    ax.set_xlabel("time-space (min)"); ax.set_ylabel("time-space (min)")
    fig.tight_layout(); fig.savefig(path, dpi=160); plt.close(fig)


def plot_overlay(X0, X1, names, path):
    fig, ax = plt.subplots(figsize=(7, 7))
    X0 = np.asarray(X0); X1 = np.asarray(X1)
    for i in range(len(X0)):
        ax.plot([X0[i,0], X1[i,0]], [X0[i,1], X1[i,1]],
                color="#888", linewidth=0.7, alpha=0.8)
    ax.scatter(X0[:,0], X0[:,1], s=36, c="#4477AA",
               edgecolor="black", linewidth=0.4, label="Before")
    ax.scatter(X1[:,0], X1[:,1], s=36, c="#EE6677",
               edgecolor="black", linewidth=0.4, label="After")
    for i, n in enumerate(names):
        ax.text(X1[i,0], X1[i,1], n, fontsize=6.5, alpha=0.8)
    ax.set_aspect("equal")
    ax.set_title("Before/After 카토그램 Overlay (Base-anchored)")
    ax.set_xlabel("time-space"); ax.set_ylabel("time-space")
    ax.legend(loc="best")
    fig.tight_layout(); fig.savefig(path, dpi=160); plt.close(fig)


def plot_regional_sci(X0, regional_sci, names, path):
    fig, ax = plt.subplots(figsize=(7, 8))
    X0 = np.asarray(X0)
    span = max(np.ptp(X0[:,0]), np.ptp(X0[:,1]))
    radius = span * 0.025
    vmax = max(abs(regional_sci.min()), abs(regional_sci.max()))
    norm = plt.Normalize(vmin=-vmax, vmax=vmax)
    cmap = plt.get_cmap("RdYlGn")
    for i in range(len(X0)):
        c = cmap(norm(regional_sci[i]))
        ax.add_patch(Circle((X0[i,0], X0[i,1]), radius,
                            facecolor=c, edgecolor="black", linewidth=0.6))
        ax.text(X0[i,0], X0[i,1] + radius*1.6, names[i],
                ha="center", fontsize=7)
    ax.set_aspect("equal")
    ax.set_title("지역별 SCI (정책 후 인구가중 접근거리 감소율)")
    pad = radius*4
    ax.set_xlim(X0[:,0].min()-pad, X0[:,0].max()+pad)
    ax.set_ylim(X0[:,1].min()-pad, X0[:,1].max()+pad)
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm); sm.set_array([])
    fig.colorbar(sm, ax=ax, fraction=0.04).set_label("SCI_i")
    fig.tight_layout(); fig.savefig(path, dpi=160); plt.close(fig)


def plot_lorenz(density, area, label, path, comparisons=None):
    fig, ax = plt.subplots(figsize=(5.2, 5.2))
    def lorenz(d, a):
        order = np.argsort(d)
        d = d[order]; a = a[order]
        cum_a = np.cumsum(a) / a.sum()
        cum_d = np.cumsum(d*a) / (d*a).sum()
        return np.concatenate([[0], cum_a]), np.concatenate([[0], cum_d])
    xs, ys = lorenz(np.asarray(density), np.asarray(area))
    ax.plot(xs, ys, label=label, linewidth=2)
    if comparisons:
        for lbl, (d2, a2) in comparisons.items():
            xs2, ys2 = lorenz(np.asarray(d2), np.asarray(a2))
            ax.plot(xs2, ys2, label=lbl, linewidth=2)
    ax.plot([0,1],[0,1], "k--", linewidth=0.8, label="Equality")
    ax.set_xlabel("누적 면적 비율")
    ax.set_ylabel("누적 인구 비율")
    ax.set_title("인구밀도 Lorenz 곡선 (면적가중)")
    ax.legend(); ax.set_aspect("equal")
    fig.tight_layout(); fig.savefig(path, dpi=160); plt.close(fig)


def plot_sensitivity(T0, p0, path, cs=None):
    if cs is None:
        cs = np.linspace(0.3, 1.0, 20)
    vals = [ix.sci(T0, p0, c*T0, p0) for c in cs]
    fig, ax = plt.subplots(figsize=(5.5, 4))
    ax.plot(cs, vals, "o-", color="#4477AA", label="모델 SCI")
    ax.plot(cs, 1-cs, "k--", label="이론치 1-c")
    ax.set_xlabel("균일속도 factor c (T1 = c * T0)")
    ax.set_ylabel("SCI")
    ax.set_title("민감도: 균일속도 향상 시 SCI")
    ax.legend(); ax.grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(path, dpi=160); plt.close(fig)


def plot_dashboard(summary, path):
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    keys = ["SCI", "dENLI", "DEI", "IPEI"]
    vals = [summary["SCI"], summary["dENLI"], summary["DEI"], summary["IPEI"]]
    colors = ["#4477AA", "#CCBB44", "#EE6677", "#228833"]
    ax.bar(keys, vals, color=colors, edgecolor="black")
    for i, v in enumerate(vals):
        dy = 0.01 if v >= 0 else -0.03
        ax.text(i, v + dy, f"{v:+.3f}",
                ha="center", va="bottom" if v >= 0 else "top")
    ax.axhline(0, color="k", linewidth=0.8)
    ax.set_ylabel("지표값")
    ax.set_title("정책효과 종합 지표 (Before to After)")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout(); fig.savefig(path, dpi=160); plt.close(fig)
