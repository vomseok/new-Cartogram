"""
alg_run_all.py — End-to-end 정책효과 평가 (종합 실행)

단일 진입점. 내부적으로 2,3,4 알고리즘을 순차 호출한다. T 행렬은 이미 계산
되어 있다고 가정한다(알고리즘 1 결과). 출력은:
  - summary.json
  - regional_indices.csv
  - validation.csv
  - 카토그램 레이어 Before / After (Point+Buffer 기본, 옵션으로 polygon)
"""
from __future__ import annotations
import os, json, numpy as np
from qgis.PyQt.QtCore import QCoreApplication
import processing
from qgis.core import (
    QgsProcessingAlgorithm, QgsProcessingParameterVectorLayer,
    QgsProcessingParameterField, QgsProcessingParameterFile,
    QgsProcessingParameterFolderDestination, QgsProcessingParameterEnum,
    QgsProcessingParameterNumber, QgsProcessingException,
)


def tr(t): return QCoreApplication.translate("KSCCPEM", t)


class FullAssessmentAlgorithm(QgsProcessingAlgorithm):
    REGIONS = "REGIONS"; NAME_FIELD = "NAME_FIELD"
    POP0_FIELD = "POP0_FIELD"; POP1_FIELD = "POP1_FIELD"
    AREA_FIELD = "AREA_FIELD"
    T0_CSV = "T0_CSV"; T1_CSV = "T1_CSV"
    CARTO_MODE = "CARTO_MODE"
    W_T = "W_T"; W_P = "W_P"; W_E = "W_E"; BETA = "BETA"
    OUT_DIR = "OUT_DIR"

    MODE_OPTIONS = ["Point + Buffer", "Polygon deformation"]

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
        self.addParameter(QgsProcessingParameterEnum(
            self.CARTO_MODE, tr("카토그램 모드"), self.MODE_OPTIONS, defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            self.W_T, tr("ω_t"), type=1, defaultValue=0.4))
        self.addParameter(QgsProcessingParameterNumber(
            self.W_P, tr("ω_p"), type=1, defaultValue=0.4))
        self.addParameter(QgsProcessingParameterNumber(
            self.W_E, tr("ω_e"), type=1, defaultValue=0.2))
        self.addParameter(QgsProcessingParameterNumber(
            self.BETA, tr("Hansen β"), type=1, defaultValue=0.02))
        self.addParameter(QgsProcessingParameterFolderDestination(
            self.OUT_DIR, tr("출력 폴더")))

    # ------------------------------------------------------------
    def processAlgorithm(self, parameters, context, feedback):
        out_dir = self.parameterAsString(parameters, self.OUT_DIR, context)
        os.makedirs(out_dir, exist_ok=True)
        feedback.pushInfo(f"출력 폴더: {out_dir}")

        common = {
            "REGIONS":   parameters[self.REGIONS],
            "NAME_FIELD": self.parameterAsString(parameters, self.NAME_FIELD, context),
            "POP0_FIELD": self.parameterAsString(parameters, self.POP0_FIELD, context),
            "POP1_FIELD": self.parameterAsString(parameters, self.POP1_FIELD, context),
            "AREA_FIELD": self.parameterAsString(parameters, self.AREA_FIELD, context),
            "T0_CSV":    self.parameterAsString(parameters, self.T0_CSV, context),
            "T1_CSV":    self.parameterAsString(parameters, self.T1_CSV, context),
        }

        # 1) 지표
        idx_params = {
            **{k: common[k] for k in ["REGIONS","NAME_FIELD","POP0_FIELD","POP1_FIELD","AREA_FIELD","T0_CSV","T1_CSV"]},
            "W_T": self.parameterAsDouble(parameters, self.W_T, context),
            "W_P": self.parameterAsDouble(parameters, self.W_P, context),
            "W_E": self.parameterAsDouble(parameters, self.W_E, context),
            "BETA": self.parameterAsDouble(parameters, self.BETA, context),
            "SUMMARY_OUT":  os.path.join(out_dir, "summary.json"),
            "REGIONAL_OUT": os.path.join(out_dir, "regional_indices.csv"),
        }
        feedback.pushInfo("▶ (1/3) 지표 산출")
        processing.run("ksc_cpem:compute_indices", idx_params,
                       context=context, feedback=feedback)

        # 2) 카토그램 Before / After
        carto_mode = self.parameterAsEnum(parameters, self.CARTO_MODE, context)
        for scen_idx, scen_tag in [(0, "before"), (1, "after")]:
            feedback.pushInfo(f"▶ (2/3) 카토그램 {scen_tag}")
            pop_field = common["POP0_FIELD"] if scen_idx == 0 else common["POP1_FIELD"]
            processing.run("ksc_cpem:cartogram", {
                "REGIONS": common["REGIONS"],
                "NAME_FIELD": common["NAME_FIELD"],
                "POP_FIELD":  pop_field,
                "T0_CSV": common["T0_CSV"], "T1_CSV": common["T1_CSV"],
                "SCENARIO": scen_idx, "MODE": carto_mode,
                "OUT_LAYER": os.path.join(out_dir, f"cartogram_{scen_tag}.gpkg"),
            }, context=context, feedback=feedback)

        # 3) 검증
        feedback.pushInfo("▶ (3/3) 검증 배터리")
        processing.run("ksc_cpem:validate", {
            **{k: common[k] for k in ["REGIONS","NAME_FIELD","POP0_FIELD","POP1_FIELD","AREA_FIELD","T0_CSV","T1_CSV"]},
            "OUT_CSV": os.path.join(out_dir, "validation.csv"),
        }, context=context, feedback=feedback)

        feedback.pushInfo("✓ 종합 실행 완료")
        return {self.OUT_DIR: out_dir}

    # ------------------------------------------------------------
    def name(self):        return "full_assessment"
    def displayName(self): return tr("5) 종합: 전체 정책효과 평가 (Full Assessment)")
    def group(self):       return tr("KSC-CPEM")
    def groupId(self):     return "ksc_cpem"
    def createInstance(self): return FullAssessmentAlgorithm()
    def shortHelpString(self):
        return tr("한 번에 지표·카토그램·검증을 모두 실행합니다. "
                  "T 행렬은 이미 준비되어 있어야 합니다(알고리즘 1 결과).")
