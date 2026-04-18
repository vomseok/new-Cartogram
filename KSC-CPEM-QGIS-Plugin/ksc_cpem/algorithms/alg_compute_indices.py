"""
alg_compute_indices.py — SCI / ENLI / FLC / DEI / IPEI 산출

입력:
  - 지역 레이어 (name, pop0, pop1, area)
  - T⁰ CSV, T¹ CSV  (알고리즘 1 산출물과 호환)
출력:
  - summary JSON (모든 스칼라 지표)
  - 지역별 CSV  (SCIᵢ, Hansen A⁰ᵢ/A¹ᵢ)
"""
from __future__ import annotations
import os, json
import numpy as np

from qgis.PyQt.QtCore import QCoreApplication
from qgis.core import (
    QgsProcessingAlgorithm, QgsProcessingParameterVectorLayer,
    QgsProcessingParameterField, QgsProcessingParameterFile,
    QgsProcessingParameterFileDestination, QgsProcessingParameterNumber,
    QgsProcessingException,
)

from ._common import layer_to_arrays, read_matrix_csv, align_matrix_to_names
from ..core import indices as IX


def tr(t): return QCoreApplication.translate("KSCCPEM", t)


class ComputeIndicesAlgorithm(QgsProcessingAlgorithm):
    REGIONS     = "REGIONS"
    NAME_FIELD  = "NAME_FIELD"
    POP0_FIELD  = "POP0_FIELD"
    POP1_FIELD  = "POP1_FIELD"
    AREA_FIELD  = "AREA_FIELD"
    T0_CSV      = "T0_CSV"
    T1_CSV      = "T1_CSV"
    W_T         = "W_T"
    W_P         = "W_P"
    W_E         = "W_E"
    BETA        = "BETA"
    SUMMARY_OUT = "SUMMARY_OUT"
    REGIONAL_OUT= "REGIONAL_OUT"

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterVectorLayer(
            self.REGIONS, tr("지역 레이어"), [0, 2]))
        self.addParameter(QgsProcessingParameterField(
            self.NAME_FIELD, tr("지역명 필드"), parentLayerParameterName=self.REGIONS))
        self.addParameter(QgsProcessingParameterField(
            self.POP0_FIELD, tr("정책 전 인구 필드 (p⁰)"),
            parentLayerParameterName=self.REGIONS, type=1))
        self.addParameter(QgsProcessingParameterField(
            self.POP1_FIELD, tr("정책 후 인구 필드 (p¹) (동일해도 됨)"),
            parentLayerParameterName=self.REGIONS, type=1))
        self.addParameter(QgsProcessingParameterField(
            self.AREA_FIELD, tr("면적 필드 (km² 또는 layer단위)"),
            parentLayerParameterName=self.REGIONS, type=1, optional=True))
        self.addParameter(QgsProcessingParameterFile(
            self.T0_CSV, tr("T⁰ OD CSV (정책 전)"),
            behavior=QgsProcessingParameterFile.File, fileFilter="CSV (*.csv)"))
        self.addParameter(QgsProcessingParameterFile(
            self.T1_CSV, tr("T¹ OD CSV (정책 후)"),
            behavior=QgsProcessingParameterFile.File, fileFilter="CSV (*.csv)"))
        self.addParameter(QgsProcessingParameterNumber(
            self.W_T, tr("IPEI 가중치 ω_t (SCI)"), type=1,
            defaultValue=0.4, minValue=0.0, maxValue=1.0))
        self.addParameter(QgsProcessingParameterNumber(
            self.W_P, tr("IPEI 가중치 ω_p (ΔENLI)"), type=1,
            defaultValue=0.4, minValue=0.0, maxValue=1.0))
        self.addParameter(QgsProcessingParameterNumber(
            self.W_E, tr("IPEI 가중치 ω_e (DEI)"), type=1,
            defaultValue=0.2, minValue=0.0, maxValue=1.0))
        self.addParameter(QgsProcessingParameterNumber(
            self.BETA, tr("Hansen β (시간 감쇠계수, /min)"), type=1,
            defaultValue=0.02, minValue=0.0, maxValue=1.0))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.SUMMARY_OUT, tr("출력 요약 JSON"),
            fileFilter="JSON (*.json)"))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.REGIONAL_OUT, tr("출력 지역별 CSV"),
            fileFilter="CSV (*.csv)"))

    # ------------------------------------------------------------
    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsVectorLayer(parameters, self.REGIONS, context)
        nf = self.parameterAsString(parameters, self.NAME_FIELD, context)
        pf0 = self.parameterAsString(parameters, self.POP0_FIELD, context)
        pf1 = self.parameterAsString(parameters, self.POP1_FIELD, context)
        af  = self.parameterAsString(parameters, self.AREA_FIELD, context) or None

        t0_path = self.parameterAsString(parameters, self.T0_CSV, context)
        t1_path = self.parameterAsString(parameters, self.T1_CSV, context)
        w_t = self.parameterAsDouble(parameters, self.W_T, context)
        w_p = self.parameterAsDouble(parameters, self.W_P, context)
        w_e = self.parameterAsDouble(parameters, self.W_E, context)
        beta = self.parameterAsDouble(parameters, self.BETA, context)

        s = w_t + w_p + w_e
        if abs(s - 1.0) > 1e-6:
            if s <= 0:
                raise QgsProcessingException(tr("가중치 합이 0입니다."))
            w_t, w_p, w_e = w_t/s, w_p/s, w_e/s
            feedback.pushInfo(f"가중치 자동 정규화 → ({w_t:.3f},{w_p:.3f},{w_e:.3f})")

        # 레이어에서 데이터 추출
        names, lon, lat, _dummy_pop, geom_areas = layer_to_arrays(layer, nf, pf0, af)
        # pop0, pop1 을 추가로 읽어야 함
        p0 = []; p1 = []; areas = []
        for f in layer.getFeatures():
            p0.append(float(f[pf0]))
            p1.append(float(f[pf1]))
            if af:
                areas.append(float(f[af]))
            else:
                areas.append(f.geometry().area())
        p0 = np.array(p0); p1 = np.array(p1); area = np.array(areas)

        labels0, M0 = read_matrix_csv(t0_path)
        labels1, M1 = read_matrix_csv(t1_path)
        T0 = align_matrix_to_names(labels0, M0, names)
        T1 = align_matrix_to_names(labels1, M1, names)

        # 지표 계산
        sci_val = IX.sci(T0, p0, T1, p1)
        enli0   = IX.enli(p0, area);  enli1 = IX.enli(p1, area)
        flc0, flc1 = 1-enli0, 1-enli1
        dei_val = IX.dei(T0, p0, T1, p1, beta=beta)
        ipei    = IX.ipei(T0, p0, T1, p1, area, weights=(w_t, w_p, w_e), beta=beta)
        decomp  = IX.sci_decompose(T0, p0, T1, p1)
        reg_sci = IX.regional_compression(T0, T1, p0, p1)
        A0 = IX.accessibility(T0, p0, beta=beta)
        A1 = IX.accessibility(T1, p1, beta=beta)

        summary = {
            "V_before_min": IX.travel_volume(T0, p0),
            "V_after_min":  IX.travel_volume(T1, p1),
            "SCI":   sci_val,
            "ENLI_before": enli0, "ENLI_after": enli1, "dENLI": enli1-enli0,
            "FLC_before": flc0,   "FLC_after": flc1,
            "DEI":   dei_val,
            "IPEI":  ipei.IPEI,   "IPEI_weights": [w_t, w_p, w_e],
            "SCI_decomposition": decomp,
            "beta":  beta,
        }
        sum_path = self.parameterAsFileOutput(parameters, self.SUMMARY_OUT, context)
        with open(sum_path, "w", encoding="utf-8") as f:
            json.dump({k: (float(v) if hasattr(v, "dtype") else v)
                       for k, v in summary.items()},
                      f, indent=2, ensure_ascii=False, default=float)

        reg_path = self.parameterAsFileOutput(parameters, self.REGIONAL_OUT, context)
        with open(reg_path, "w", encoding="utf-8") as f:
            f.write("name,SCI_i,A0,A1,density0,density1\n")
            for i, n in enumerate(names):
                f.write(f"{n},{reg_sci[i]:.6f},{A0[i]:.6f},{A1[i]:.6f},"
                        f"{p0[i]/area[i]:.6f},{p1[i]/area[i]:.6f}\n")

        feedback.pushInfo(f"SCI={sci_val:+.4f}  ΔENLI={enli1-enli0:+.4f}  "
                          f"DEI={dei_val:+.4f}  IPEI={ipei.IPEI:+.4f}")
        return {self.SUMMARY_OUT: sum_path, self.REGIONAL_OUT: reg_path}

    # ------------------------------------------------------------
    def name(self):        return "compute_indices"
    def displayName(self): return tr("2) 정책효과 지표 (SCI·ENLI·DEI·IPEI) 산출")
    def group(self):       return tr("KSC-CPEM")
    def groupId(self):     return "ksc_cpem"
    def createInstance(self): return ComputeIndicesAlgorithm()
    def shortHelpString(self):
        return tr("정책 전·후의 T 행렬과 지역별 인구·면적으로 4대 지표를 계산합니다. "
                  "출력은 요약 JSON 과 지역별 CSV입니다.")
