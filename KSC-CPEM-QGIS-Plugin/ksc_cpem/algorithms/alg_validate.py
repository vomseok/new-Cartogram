"""
alg_validate.py — V1~V6 검증 배터리 실행
"""
from __future__ import annotations
import csv
import numpy as np

from qgis.PyQt.QtCore import QCoreApplication
from qgis.core import (
    QgsProcessingAlgorithm, QgsProcessingParameterVectorLayer,
    QgsProcessingParameterField, QgsProcessingParameterFile,
    QgsProcessingParameterFileDestination, QgsProcessingException,
)

from ._common import layer_to_arrays, read_matrix_csv, align_matrix_to_names
from ..core import validate as V


def tr(t): return QCoreApplication.translate("KSCCPEM", t)


class ValidateAlgorithm(QgsProcessingAlgorithm):
    REGIONS = "REGIONS"; NAME_FIELD = "NAME_FIELD"
    POP0_FIELD = "POP0_FIELD"; POP1_FIELD = "POP1_FIELD"; AREA_FIELD = "AREA_FIELD"
    T0_CSV = "T0_CSV"; T1_CSV = "T1_CSV"; OUT_CSV = "OUT_CSV"

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterVectorLayer(
            self.REGIONS, tr("지역 레이어"), [0, 2]))
        self.addParameter(QgsProcessingParameterField(
            self.NAME_FIELD, tr("지역명 필드"), parentLayerParameterName=self.REGIONS))
        self.addParameter(QgsProcessingParameterField(
            self.POP0_FIELD, tr("p⁰ 필드"), parentLayerParameterName=self.REGIONS, type=1))
        self.addParameter(QgsProcessingParameterField(
            self.POP1_FIELD, tr("p¹ 필드"), parentLayerParameterName=self.REGIONS, type=1))
        self.addParameter(QgsProcessingParameterField(
            self.AREA_FIELD, tr("면적 필드 (선택)"),
            parentLayerParameterName=self.REGIONS, type=1, optional=True))
        self.addParameter(QgsProcessingParameterFile(
            self.T0_CSV, tr("T⁰ OD CSV"),
            behavior=QgsProcessingParameterFile.File, fileFilter="CSV (*.csv)"))
        self.addParameter(QgsProcessingParameterFile(
            self.T1_CSV, tr("T¹ OD CSV"),
            behavior=QgsProcessingParameterFile.File, fileFilter="CSV (*.csv)"))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.OUT_CSV, tr("검증결과 CSV"), fileFilter="CSV (*.csv)"))

    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsVectorLayer(parameters, self.REGIONS, context)
        nf  = self.parameterAsString(parameters, self.NAME_FIELD,  context)
        pf0 = self.parameterAsString(parameters, self.POP0_FIELD, context)
        pf1 = self.parameterAsString(parameters, self.POP1_FIELD, context)
        af  = self.parameterAsString(parameters, self.AREA_FIELD, context) or None
        t0p = self.parameterAsString(parameters, self.T0_CSV, context)
        t1p = self.parameterAsString(parameters, self.T1_CSV, context)

        names, lon, lat, _x, _y = layer_to_arrays(layer, nf, pf0, af)
        p0, p1, area = [], [], []
        for f in layer.getFeatures():
            p0.append(float(f[pf0])); p1.append(float(f[pf1]))
            area.append(float(f[af]) if af else f.geometry().area())
        p0 = np.array(p0); p1 = np.array(p1); area = np.array(area)

        labels0, M0 = read_matrix_csv(t0p)
        labels1, M1 = read_matrix_csv(t1p)
        T0 = align_matrix_to_names(labels0, M0, names)
        T1 = align_matrix_to_names(labels1, M1, names)

        results = V.run_all(T0, p0, T1, p1, area)
        out = self.parameterAsFileOutput(parameters, self.OUT_CSV, context)
        with open(out, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["test", "pass", "details"])
            for r in results:
                details = "; ".join(f"{k}={v}" for k, v in r.items()
                                    if k not in ("name", "pass"))
                w.writerow([r["name"], r["pass"], details])
                feedback.pushInfo(f"[{'OK ' if r['pass'] else 'FAIL'}] {r['name']}")
        return {self.OUT_CSV: out}

    def name(self):        return "validate"
    def displayName(self): return tr("4) 검증 배터리 (V1~V6)")
    def group(self):       return tr("KSC-CPEM")
    def groupId(self):     return "ksc_cpem"
    def createInstance(self): return ValidateAlgorithm()
    def shortHelpString(self):
        return tr("모델의 형식적 정합성을 6개 자동 검증으로 확인합니다.")
