"""
alg_combine_modes.py — 다중모드(T_driving, T_transit, T_pedestrian ...) 결합

결합 방식 2종:
  (1) min-of-modes : 각 OD에 대해 최단 모드 (이용자 합리적 선택 가정)
  (2) weighted avg : mode-share 가중평균 (실제 관측된 분담률 반영)

입력: 2~4개의 OD CSV (알고리즘 6 산출) + (선택) 가중치 문자열
출력: 결합 T CSV
"""
from __future__ import annotations
import numpy as np
import os

from qgis.PyQt.QtCore import QCoreApplication
from qgis.core import (
    QgsProcessingAlgorithm, QgsProcessingParameterFile,
    QgsProcessingParameterFileDestination, QgsProcessingParameterEnum,
    QgsProcessingParameterString, QgsProcessingException,
)

from ._common import read_matrix_csv, write_matrix_csv


def tr(t): return QCoreApplication.translate("KSCCPEM", t)


class CombineModesAlgorithm(QgsProcessingAlgorithm):
    MODE1 = "MODE1"; MODE2 = "MODE2"; MODE3 = "MODE3"; MODE4 = "MODE4"
    METHOD = "METHOD"
    WEIGHTS = "WEIGHTS"
    OUTPUT = "OUTPUT"

    METHOD_OPTS = ["min-of-modes (최단모드 선택)", "weighted average (가중평균)"]

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFile(
            self.MODE1, tr("모드 1 OD CSV"),
            behavior=QgsProcessingParameterFile.File, fileFilter="CSV (*.csv)"))
        self.addParameter(QgsProcessingParameterFile(
            self.MODE2, tr("모드 2 OD CSV"),
            behavior=QgsProcessingParameterFile.File, fileFilter="CSV (*.csv)"))
        self.addParameter(QgsProcessingParameterFile(
            self.MODE3, tr("모드 3 OD CSV (선택)"),
            behavior=QgsProcessingParameterFile.File, fileFilter="CSV (*.csv)",
            optional=True))
        self.addParameter(QgsProcessingParameterFile(
            self.MODE4, tr("모드 4 OD CSV (선택)"),
            behavior=QgsProcessingParameterFile.File, fileFilter="CSV (*.csv)",
            optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            self.METHOD, tr("결합 방식"),
            options=self.METHOD_OPTS, defaultValue=0))
        self.addParameter(QgsProcessingParameterString(
            self.WEIGHTS, tr("가중치 (쉼표구분, weighted avg 선택시)"),
            defaultValue="0.5,0.3,0.2", optional=True))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.OUTPUT, tr("결합 OD CSV 출력"), fileFilter="CSV (*.csv)"))

    def processAlgorithm(self, parameters, context, feedback):
        paths = []
        for key in [self.MODE1, self.MODE2, self.MODE3, self.MODE4]:
            p = self.parameterAsString(parameters, key, context)
            if p and os.path.exists(p):
                paths.append(p)
        if len(paths) < 2:
            raise QgsProcessingException(tr("최소 2개 모드 CSV가 필요합니다."))

        # Load + align
        ref_labels, T_list = None, []
        for p in paths:
            labels, M = read_matrix_csv(p)
            if ref_labels is None:
                ref_labels = labels
            if labels != ref_labels:
                raise QgsProcessingException(
                    f"라벨 불일치: {os.path.basename(p)} 의 지역명이 첫 모드와 다릅니다.")
            # -1 (우리가 fetch에서 NaN 대체한 sentinel) → nan
            M = np.where(M < 0, np.nan, M)
            T_list.append(M)
        feedback.pushInfo(f"{len(T_list)}개 모드 로드 완료 (N={len(ref_labels)})")

        method = self.parameterAsEnum(parameters, self.METHOD, context)
        if method == 0:
            # min ignoring nan
            stack = np.stack(T_list, axis=0)
            T_out = np.nanmin(stack, axis=0)
            feedback.pushInfo("결합 방식: min-of-modes")
        else:
            w_str = self.parameterAsString(parameters, self.WEIGHTS, context)
            try:
                weights = [float(x.strip()) for x in w_str.split(",") if x.strip()]
            except Exception:
                raise QgsProcessingException("가중치 파싱 실패. '0.5,0.3,0.2' 형식으로 입력.")
            if len(weights) != len(T_list):
                raise QgsProcessingException(
                    f"가중치 개수({len(weights)}) != 모드 개수({len(T_list)})")
            s = sum(weights)
            if s <= 0:
                raise QgsProcessingException("가중치 합이 0 이하입니다.")
            weights = [w / s for w in weights]
            T_out = np.zeros_like(T_list[0])
            mask_valid = np.ones_like(T_list[0], dtype=bool)
            for T, w in zip(T_list, weights):
                # nan 을 평균에서 제외하기 위해 mask 사용
                m = ~np.isnan(T)
                T_out = T_out + np.where(m, T * w, 0.0)
                mask_valid = mask_valid & m
            T_out = np.where(mask_valid, T_out, np.nan)
            feedback.pushInfo(f"결합 방식: weighted avg  w={weights}")

        # 대각·음수 방어
        np.fill_diagonal(T_out, 0.0)
        T_out = np.where(np.isnan(T_out), -1.0, T_out)

        out = self.parameterAsFileOutput(parameters, self.OUTPUT, context)
        write_matrix_csv(out, ref_labels, T_out)
        valid = T_out[T_out > 0]
        feedback.pushInfo(f"결합 완료: mean={valid.mean():.2f} min → {out}")
        return {self.OUTPUT: out}

    def name(self):        return "combine_modes"
    def displayName(self): return tr("8) 모드 결합 T (min-of-modes / 가중평균)")
    def group(self):       return tr("KSC-CPEM")
    def groupId(self):     return "ksc_cpem"
    def createInstance(self): return CombineModesAlgorithm()
    def shortHelpString(self):
        return tr("여러 이동수단(자동차·대중교통·도보 등)에 대해 알고리즘 6으로 각각 "
                  "수집한 OD CSV 들을 결합하여 복합이용 T 행렬을 만듭니다.\n\n"
                  "• min-of-modes: 각 OD에서 최단 모드 선택 (합리적 이용자 가정)\n"
                  "• weighted avg: 관측된 mode share(예: 자동차 0.6, 대중교통 0.3, 기타 0.1)로 가중평균")
