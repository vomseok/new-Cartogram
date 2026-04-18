"""
alg_overlay_routes.py — 새 노선(가설) 오버레이 → T¹ 생성

두 가지 입력 모드:
  - LINE  : 라인 레이어(from_name, to_name, speed / 선택: time_min)
  - TABLE : CSV (from_name, to_name, time_min 또는 speed_kmh)

Floyd-Warshall 로 T⁰ + 새 간선 최단경로 행렬을 갱신한다.
"""
from __future__ import annotations
import os, csv
import numpy as np

from qgis.PyQt.QtCore import QCoreApplication
from qgis.core import (
    QgsProcessingAlgorithm, QgsProcessingParameterVectorLayer,
    QgsProcessingParameterField, QgsProcessingParameterFile,
    QgsProcessingParameterFileDestination, QgsProcessingParameterEnum,
    QgsProcessingException,
)

from ._common import (layer_to_arrays, read_matrix_csv, write_matrix_csv,
                      align_matrix_to_names)
from ..core import route_overlay as RO


def tr(t): return QCoreApplication.translate("KSCCPEM", t)


class OverlayRoutesAlgorithm(QgsProcessingAlgorithm):
    REGIONS    = "REGIONS"
    NAME_FIELD = "NAME_FIELD"
    T0_CSV     = "T0_CSV"
    MODE       = "MODE"
    NEW_LINES  = "NEW_LINES"
    FROM_FIELD = "FROM_FIELD"
    TO_FIELD   = "TO_FIELD"
    SPEED_FIELD= "SPEED_FIELD"
    TIME_FIELD = "TIME_FIELD"
    NEW_TABLE  = "NEW_TABLE"
    OUT_CSV    = "OUT_CSV"

    MODE_OPTIONS = ["Line layer (from_name/to_name/speed)", "Table CSV"]

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterVectorLayer(
            self.REGIONS, tr("지역 레이어 (T⁰ 컬럼순서 정합용)"), [0, 2]))
        self.addParameter(QgsProcessingParameterField(
            self.NAME_FIELD, tr("지역명 필드"), parentLayerParameterName=self.REGIONS))
        self.addParameter(QgsProcessingParameterFile(
            self.T0_CSV, tr("기준 T⁰ OD CSV"),
            behavior=QgsProcessingParameterFile.File, fileFilter="CSV (*.csv)"))
        self.addParameter(QgsProcessingParameterEnum(
            self.MODE, tr("새 노선 입력 모드"),
            options=self.MODE_OPTIONS, defaultValue=0))

        # Line 모드
        self.addParameter(QgsProcessingParameterVectorLayer(
            self.NEW_LINES, tr("새 노선 라인 레이어 (MODE=Line)"),
            [1], optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.FROM_FIELD, tr("from 지역명 필드"),
            parentLayerParameterName=self.NEW_LINES, optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.TO_FIELD, tr("to 지역명 필드"),
            parentLayerParameterName=self.NEW_LINES, optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.SPEED_FIELD, tr("속도 km/h 필드 (time 없을 때)"),
            parentLayerParameterName=self.NEW_LINES, type=1, optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.TIME_FIELD, tr("직접 시간 필드 min (우선 적용)"),
            parentLayerParameterName=self.NEW_LINES, type=1, optional=True))

        # Table 모드
        self.addParameter(QgsProcessingParameterFile(
            self.NEW_TABLE, tr("새 노선 CSV (MODE=Table)"),
            behavior=QgsProcessingParameterFile.File,
            fileFilter="CSV (*.csv)", optional=True))

        self.addParameter(QgsProcessingParameterFileDestination(
            self.OUT_CSV, tr("출력 T¹ CSV"), fileFilter="CSV (*.csv)"))

    # ------------------------------------------------------------
    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsVectorLayer(parameters, self.REGIONS, context)
        nf    = self.parameterAsString(parameters, self.NAME_FIELD, context)
        t0    = self.parameterAsString(parameters, self.T0_CSV, context)
        mode  = self.parameterAsEnum(parameters, self.MODE, context)
        out   = self.parameterAsFileOutput(parameters, self.OUT_CSV, context)

        names, lon, lat, _p, _a = layer_to_arrays(layer, nf, nf)
        name_to_idx = {n: i for i, n in enumerate(names)}
        name_to_lonlat = {n: (float(lon[i]), float(lat[i])) for i, n in enumerate(names)}

        labels, M = read_matrix_csv(t0)
        T0 = align_matrix_to_names(labels, M, names)

        if mode == 0:
            new_layer = self.parameterAsVectorLayer(parameters, self.NEW_LINES, context)
            if new_layer is None:
                raise QgsProcessingException(tr("Line 모드는 라인 레이어가 필요합니다."))
            from_f = self.parameterAsString(parameters, self.FROM_FIELD, context) or "from_name"
            to_f   = self.parameterAsString(parameters, self.TO_FIELD, context) or "to_name"
            sp_f   = self.parameterAsString(parameters, self.SPEED_FIELD, context) or "speed"
            tm_f   = self.parameterAsString(parameters, self.TIME_FIELD, context) or None

            edges = RO.edges_from_lines(
                new_layer.getFeatures(), name_to_idx, name_to_lonlat,
                from_field=from_f, to_field=to_f,
                speed_field=sp_f, time_field=tm_f)
            feedback.pushInfo(f"새 노선 간선 {len(edges)}개 적용")
        else:
            csv_path = self.parameterAsString(parameters, self.NEW_TABLE, context)
            if not csv_path or not os.path.exists(csv_path):
                raise QgsProcessingException(tr("Table 모드는 CSV가 필요합니다."))
            with open(csv_path, "r", encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            edges = RO.edges_from_table(rows, name_to_idx, name_to_lonlat)
            feedback.pushInfo(f"새 노선 간선 {len(edges)}개 적용 (table)")

        T1 = RO.apply_new_routes(T0, edges)
        write_matrix_csv(out, names, T1)

        reduction = 1 - T1.sum() / T0.sum()
        feedback.pushInfo(f"평균 OD 시간 단축률 = {reduction*100:.2f}%")
        return {self.OUT_CSV: out}

    # ------------------------------------------------------------
    def name(self):        return "overlay_routes"
    def displayName(self): return tr("7) 새 노선(가설) 오버레이 → T¹ 생성")
    def group(self):       return tr("KSC-CPEM")
    def groupId(self):     return "ksc_cpem"
    def createInstance(self): return OverlayRoutesAlgorithm()
    def shortHelpString(self):
        return tr(
            "기준 T⁰에 '새 노선' (계획 중인 KTX·고속도로 등 가설 교통망) 을 오버레이하여 T¹을 생성합니다.\n"
            "Floyd-Warshall 로 모든 OD쌍에 대해 새 노선을 거친 더 빠른 경로를 자동 반영합니다.\n"
            "\n"
            "Line 모드 필드: from_name, to_name, speed (km/h). 선택적으로 time_min 직접 지정.\n"
            "Table 모드 CSV 컬럼: from_name, to_name, time_min 또는 speed_kmh.")
