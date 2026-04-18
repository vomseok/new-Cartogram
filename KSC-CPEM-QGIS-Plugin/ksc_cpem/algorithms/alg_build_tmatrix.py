"""
alg_build_tmatrix.py — Travel Time Matrix 구축 알고리즘

입력 모드:
  (A) CSV pass-through : 이미 계산된 OD CSV 를 그대로 검증해서 되돌려준다.
                         (단위 kfor consistency 점검)
  (B) Line layer 기반   : QGIS network analysis(QgsGraphBuilder + Dijkstra)
                         로 지역 centroid 간 OD 행렬을 계산.
"""
from __future__ import annotations
import os
import numpy as np

from qgis.PyQt.QtCore import QCoreApplication
from qgis.core import (
    QgsProcessingAlgorithm, QgsProcessingParameterVectorLayer,
    QgsProcessingParameterField, QgsProcessingParameterFile,
    QgsProcessingParameterFileDestination, QgsProcessingParameterEnum,
    QgsProcessingParameterNumber, QgsProcessingException,
    QgsPointXY, QgsFeatureRequest,
)
from ._common import (layer_to_arrays, read_matrix_csv, write_matrix_csv,
                      align_matrix_to_names, log)


def tr(t): return QCoreApplication.translate("KSCCPEM", t)


class BuildTMatrixAlgorithm(QgsProcessingAlgorithm):
    # 파라미터 키
    REGIONS       = "REGIONS"
    NAME_FIELD    = "NAME_FIELD"
    MODE          = "MODE"
    CSV_INPUT     = "CSV_INPUT"
    NETWORK_LAYER = "NETWORK_LAYER"
    SPEED_FIELD   = "SPEED_FIELD"
    DEFAULT_SPEED = "DEFAULT_SPEED"
    DETOUR        = "DETOUR"
    OUTPUT_CSV    = "OUTPUT_CSV"

    MODE_OPTIONS = ["CSV pass-through", "Line layer (Dijkstra)"]

    # ------------------------------------------------------------
    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterVectorLayer(
            self.REGIONS, tr("지역 레이어 (Point/Polygon)"), [0, 2]))
        self.addParameter(QgsProcessingParameterField(
            self.NAME_FIELD, tr("지역명 필드"), parentLayerParameterName=self.REGIONS))
        self.addParameter(QgsProcessingParameterEnum(
            self.MODE, tr("T 행렬 생성 방식"),
            options=self.MODE_OPTIONS, defaultValue=0))
        self.addParameter(QgsProcessingParameterFile(
            self.CSV_INPUT, tr("OD 시간행렬 CSV (MODE=CSV)"),
            behavior=QgsProcessingParameterFile.File,
            fileFilter="CSV (*.csv)", optional=True))
        self.addParameter(QgsProcessingParameterVectorLayer(
            self.NETWORK_LAYER, tr("도로/네트워크 라인 레이어 (MODE=Line layer)"),
            [1], optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.SPEED_FIELD, tr("속도 필드 km/h (Line layer)"),
            parentLayerParameterName=self.NETWORK_LAYER, optional=True))
        self.addParameter(QgsProcessingParameterNumber(
            self.DEFAULT_SPEED, tr("기본 속도 km/h (속도필드 없을 때)"),
            defaultValue=60.0, minValue=1.0))
        self.addParameter(QgsProcessingParameterNumber(
            self.DETOUR, tr("우회계수 (direct→real driving)"),
            defaultValue=1.25, minValue=1.0, maxValue=2.0))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.OUTPUT_CSV, tr("출력 OD CSV"), fileFilter="CSV (*.csv)"))

    # ------------------------------------------------------------
    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsVectorLayer(parameters, self.REGIONS, context)
        name_field = self.parameterAsString(parameters, self.NAME_FIELD, context)
        mode       = self.parameterAsEnum(parameters, self.MODE, context)
        out_path   = self.parameterAsFileOutput(parameters, self.OUTPUT_CSV, context)

        names, lon, lat, _pop, _area = layer_to_arrays(layer, name_field, name_field)

        if mode == 0:  # CSV pass-through
            csv_path = self.parameterAsString(parameters, self.CSV_INPUT, context)
            if not csv_path or not os.path.exists(csv_path):
                raise QgsProcessingException(tr("CSV 입력이 필요합니다."))
            labels, M = read_matrix_csv(csv_path)
            M_aligned = align_matrix_to_names(labels, M, names)
            write_matrix_csv(out_path, names, M_aligned)
            feedback.pushInfo(f"CSV re-aligned ({len(names)}x{len(names)}) → {out_path}")
            return {self.OUTPUT_CSV: out_path}

        # MODE=1 : Dijkstra on line layer
        network = self.parameterAsVectorLayer(parameters, self.NETWORK_LAYER, context)
        if network is None:
            raise QgsProcessingException(tr("Line layer 모드에는 네트워크 레이어가 필요합니다."))
        speed_field = self.parameterAsString(parameters, self.SPEED_FIELD, context)
        default_speed = self.parameterAsDouble(parameters, self.DEFAULT_SPEED, context)
        detour        = self.parameterAsDouble(parameters, self.DETOUR, context)

        M = self._compute_network_matrix(
            network, speed_field, default_speed, detour,
            names, lon, lat, feedback)
        write_matrix_csv(out_path, names, M)
        return {self.OUTPUT_CSV: out_path}

    # ------------------------------------------------------------
    def _compute_network_matrix(self, network, speed_field, default_speed,
                                detour, names, lon, lat, feedback):
        """
        QGIS Graph API 로 OD 최단시간 계산.
        - 모든 지역 centroid 에 가장 가까운 네트워크 절점을 tie point 로 추가
        - 엣지 가중치 = 길이(m) * detour / (speed_km_h * 1000 / 60)  [분]
        """
        from qgis.analysis import (
            QgsGraphBuilder, QgsVectorLayerDirector, QgsNetworkDistanceStrategy,
            QgsGraphAnalyzer, QgsNetworkStrategy,
        )
        from qgis.core import QgsUnitTypes

        # 커스텀 strategy: 길이/속도 → 분
        class SpeedStrategy(QgsNetworkStrategy):
            def __init__(self, speed_field, default_speed, detour):
                super().__init__()
                self.sf = speed_field; self.dv = default_speed; self.detour = detour
            def requiredAttributes(self):
                return [network.fields().lookupField(self.sf)] if self.sf else []
            def cost(self, distance, feature):
                if self.sf and feature.fields().lookupField(self.sf) >= 0:
                    sp = float(feature[self.sf]) if feature[self.sf] not in (None, "") else self.dv
                else:
                    sp = self.dv
                sp = max(sp, 1.0)
                # distance in layer units; assume meters (check CRS is projected!)
                return distance * self.detour / (sp * 1000.0 / 60.0)

        crs = network.crs()
        director = QgsVectorLayerDirector(
            network, -1, "", "", "", QgsVectorLayerDirector.DirectionBoth)
        strategy = SpeedStrategy(speed_field, default_speed, detour)
        director.addStrategy(strategy)

        builder = QgsGraphBuilder(crs)
        # tie points = region centroids
        tie_in  = [QgsPointXY(lon[i], lat[i]) for i in range(len(names))]
        tie_out = director.makeGraph(builder, tie_in)
        graph = builder.graph()

        N = len(names)
        M = np.zeros((N, N))
        for i in range(N):
            feedback.setProgress(int(100 * i / N))
            if feedback.isCanceled():
                break
            src_vtx = graph.findVertex(tie_out[i])
            if src_vtx < 0:
                feedback.pushWarning(f"Region {names[i]} is disconnected from network")
                M[i, :] = np.inf
                continue
            tree, cost = QgsGraphAnalyzer.dijkstra(graph, src_vtx, 0)
            for j in range(N):
                tgt_vtx = graph.findVertex(tie_out[j])
                if tgt_vtx < 0 or tree[tgt_vtx] == -1 and i != j:
                    M[i, j] = np.inf
                else:
                    M[i, j] = cost[tgt_vtx] if tgt_vtx != src_vtx else 0.0
        np.fill_diagonal(M, 0.0)
        # 대칭화
        M = 0.5 * (M + M.T)
        return M

    # ------------------------------------------------------------
    def name(self):        return "build_tmatrix"
    def displayName(self): return tr("1) 시간거리 OD 행렬 구축")
    def group(self):       return tr("KSC-CPEM")
    def groupId(self):     return "ksc_cpem"
    def createInstance(self): return BuildTMatrixAlgorithm()
    def shortHelpString(self):
        return tr(
            "지역 레이어로부터 OD 시간행렬(CSV)을 생성합니다.\n"
            "- CSV 모드: 이미 있는 OD CSV를 로드·검증·재정렬만 수행.\n"
            "- Line layer 모드: 네트워크 라인을 Dijkstra로 탐색, 속도필드(km/h)를 분으로 환산.\n"
            "주의: Line layer 모드에서는 CRS가 미터 단위(Projected)여야 정확한 거리가 계산됩니다.")
