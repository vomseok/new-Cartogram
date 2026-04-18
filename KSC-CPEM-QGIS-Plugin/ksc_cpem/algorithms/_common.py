"""
_common.py — 알고리즘 공통 유틸 (입력검증, T 행렬 IO, layer→numpy 변환 등)
"""
from __future__ import annotations
import os
import csv
import numpy as np
from typing import Iterable

from qgis.core import (
    QgsVectorLayer, QgsFeature, QgsField, QgsFields, QgsPointXY,
    QgsGeometry, QgsWkbTypes, QgsProcessingException, QgsMessageLog, Qgis,
)
from qgis.PyQt.QtCore import QVariant


# -------------------------------------------------------------
# CSV ↔ ndarray
# -------------------------------------------------------------
def read_matrix_csv(path: str) -> tuple[list[str], np.ndarray]:
    """첫 행/열에 라벨이 있는 N×N CSV 를 읽어서 (labels, M) 반환."""
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = list(csv.reader(f))
    header = reader[0][1:]
    labels, rows = [], []
    for r in reader[1:]:
        labels.append(r[0])
        rows.append([float(v) for v in r[1:]])
    M = np.array(rows, dtype=float)
    if header != labels:
        # header/label mismatch → strict 모드에서는 에러, 여기서는 첫 라벨을 우선
        pass
    if M.shape[0] != M.shape[1]:
        raise QgsProcessingException(
            f"OD matrix not square: {M.shape}. file={path}")
    return labels, M


def write_matrix_csv(path: str, labels: Iterable[str], M: np.ndarray):
    labels = list(labels)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow([""] + labels)
        for i, name in enumerate(labels):
            w.writerow([name] + [f"{x:.6f}" for x in M[i]])


# -------------------------------------------------------------
# Layer → arrays
# -------------------------------------------------------------
def layer_to_arrays(layer: QgsVectorLayer,
                    name_field: str,
                    pop_field: str,
                    area_field: str | None = None) -> tuple[list[str], np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    레이어에서 (names, lon, lat, pop, area) 추출.
    area_field 가 None 이면 geometry.area() 사용.
    """
    names, xs, ys, pops, areas = [], [], [], [], []
    for f in layer.getFeatures():
        names.append(str(f[name_field]))
        geom = f.geometry()
        c = geom.centroid().asPoint()
        xs.append(c.x()); ys.append(c.y())
        pops.append(float(f[pop_field]))
        if area_field:
            areas.append(float(f[area_field]))
        else:
            areas.append(geom.area())
    return (names,
            np.array(xs), np.array(ys),
            np.array(pops, dtype=float),
            np.array(areas, dtype=float))


# -------------------------------------------------------------
# OD CSV labels 와 layer features 매칭 (순서 보장)
# -------------------------------------------------------------
def align_matrix_to_names(labels_csv: list[str],
                          M: np.ndarray,
                          target_names: list[str]) -> np.ndarray:
    """
    CSV의 라벨 순서를 target_names 순서로 재배열한 행렬 반환.
    누락된 라벨이 있으면 ProcessingException.
    """
    if labels_csv == target_names:
        return M
    idx = []
    for n in target_names:
        if n not in labels_csv:
            raise QgsProcessingException(
                f"Region '{n}' not found in OD matrix labels.")
        idx.append(labels_csv.index(n))
    idx_arr = np.array(idx)
    return M[np.ix_(idx_arr, idx_arr)]


# -------------------------------------------------------------
# 로깅
# -------------------------------------------------------------
def log(msg: str, level=Qgis.Info):
    QgsMessageLog.logMessage(msg, "KSC-CPEM", level)
