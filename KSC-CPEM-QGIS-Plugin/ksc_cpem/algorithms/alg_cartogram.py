"""
alg_cartogram.py — Base-anchored 카토그램 레이어 생성

모드:
  0) Point + Buffer  : 지역별 centroid 를 MDS(T)로 임베딩하고 인구 비례 반경 원으로 출력
  1) Polygon deform  : Dougenik 러버시트로 실제 다각형을 변형 (Polygon 입력 필수)

공통:
  - Base-anchored: T⁰로 MDS → T¹ 임베딩을 Procrustes+scale(√V¹/V⁰) 정합
  - 출력 피처에 원본 이름·인구·면적 + SCIᵢ 속성 부여
"""
from __future__ import annotations
import numpy as np
import math

from qgis.PyQt.QtCore import QCoreApplication, QVariant
from qgis.core import (
    QgsProcessingAlgorithm, QgsProcessingParameterVectorLayer,
    QgsProcessingParameterField, QgsProcessingParameterFile,
    QgsProcessingParameterFeatureSink, QgsProcessingParameterEnum,
    QgsProcessingParameterNumber, QgsProcessingException,
    QgsFields, QgsField, QgsFeature, QgsGeometry, QgsPointXY,
    QgsWkbTypes, QgsFeatureSink, QgsProject,
)

from ._common import layer_to_arrays, read_matrix_csv, align_matrix_to_names
from ..core import indices as IX
from ..core import standardize as ST
from ..core import cartogram as CT


def tr(t): return QCoreApplication.translate("KSCCPEM", t)


class CartogramAlgorithm(QgsProcessingAlgorithm):
    REGIONS   = "REGIONS"
    NAME_FIELD= "NAME_FIELD"
    POP_FIELD = "POP_FIELD"
    T0_CSV    = "T0_CSV"
    T1_CSV    = "T1_CSV"
    MODE      = "MODE"
    SCENARIO  = "SCENARIO"
    OUT_LAYER = "OUT_LAYER"

    MODE_OPTIONS = ["Point + Buffer", "Polygon deformation (Dougenik)"]
    SCEN_OPTIONS = ["Before (T⁰)", "After (T¹, base-anchored)"]

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterVectorLayer(
            self.REGIONS, tr("지역 레이어"), [0, 2]))
        self.addParameter(QgsProcessingParameterField(
            self.NAME_FIELD, tr("지역명 필드"),
            parentLayerParameterName=self.REGIONS))
        self.addParameter(QgsProcessingParameterField(
            self.POP_FIELD, tr("인구 필드 (해당 시나리오)"),
            parentLayerParameterName=self.REGIONS, type=1))
        self.addParameter(QgsProcessingParameterFile(
            self.T0_CSV, tr("T⁰ OD CSV"),
            behavior=QgsProcessingParameterFile.File, fileFilter="CSV (*.csv)"))
        self.addParameter(QgsProcessingParameterFile(
            self.T1_CSV, tr("T¹ OD CSV"),
            behavior=QgsProcessingParameterFile.File, fileFilter="CSV (*.csv)"))
        self.addParameter(QgsProcessingParameterEnum(
            self.SCENARIO, tr("출력 시나리오"), self.SCEN_OPTIONS, defaultValue=1))
        self.addParameter(QgsProcessingParameterEnum(
            self.MODE, tr("카토그램 모드"), self.MODE_OPTIONS, defaultValue=0))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUT_LAYER, tr("출력 카토그램 레이어")))

    # ------------------------------------------------------------
    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsVectorLayer(parameters, self.REGIONS, context)
        nf = self.parameterAsString(parameters, self.NAME_FIELD, context)
        pf = self.parameterAsString(parameters, self.POP_FIELD, context)
        t0p = self.parameterAsString(parameters, self.T0_CSV, context)
        t1p = self.parameterAsString(parameters, self.T1_CSV, context)
        mode = self.parameterAsEnum(parameters, self.MODE, context)
        scen = self.parameterAsEnum(parameters, self.SCENARIO, context)

        names, lon, lat, pop, area = layer_to_arrays(layer, nf, pf)
        labels0, M0 = read_matrix_csv(t0p)
        labels1, M1 = read_matrix_csv(t1p)
        T0 = align_matrix_to_names(labels0, M0, names)
        T1 = align_matrix_to_names(labels1, M1, names)

        # Base-anchored Embedding
        emb = ST.base_anchored_embedding(T0, T1, dim=2)
        X = emb["X0"] if scen == 0 else emb["X1"]

        # MDS 좌표계는 ℝ² (단위 = 분). 그대로 사용하되 원본 centroid 와의 상대위치
        # 유지를 위해 간단한 선형 변환(평행이동·스케일)을 적용한다.
        ref_centroids = np.column_stack([lon, lat])
        X_fitted = _procrustes_fit_to_reference(X, ref_centroids)

        # 출력 필드 정의
        fields = QgsFields()
        fields.append(QgsField("name",   QVariant.String))
        fields.append(QgsField("pop",    QVariant.Double))
        fields.append(QgsField("area",   QVariant.Double))
        fields.append(QgsField("SCI_i",  QVariant.Double))
        fields.append(QgsField("scenario", QVariant.String))

        # 지역별 SCI
        reg_sci = IX.regional_compression(T0, T1, pop, pop)

        if mode == 0:
            geom_type = QgsWkbTypes.Polygon
            (sink, sink_id) = self.parameterAsSink(
                parameters, self.OUT_LAYER, context,
                fields, geom_type, layer.sourceCrs())

            # 총면적 앵커: reference centroid 전개 영역 × 0.6
            span = max(np.ptp(X_fitted[:,0]), np.ptp(X_fitted[:,1]))
            total_area = (span * span) * 0.6
            radii = CT.point_buffer_radii(pop, total_area)

            for i, n in enumerate(names):
                c = QgsPointXY(X_fitted[i, 0], X_fitted[i, 1])
                geom = QgsGeometry.fromPointXY(c).buffer(radii[i], 32)
                feat = QgsFeature(fields)
                feat.setGeometry(geom)
                feat.setAttributes([n, float(pop[i]), float(area[i]),
                                    float(reg_sci[i]),
                                    self.SCEN_OPTIONS[scen]])
                sink.addFeature(feat, QgsFeatureSink.FastInsert)
            return {self.OUT_LAYER: sink_id}

        # -----------------------------------------------------
        # MODE 1 : Polygon deformation
        # -----------------------------------------------------
        if layer.geometryType() != 2:  # not polygon
            raise QgsProcessingException(
                tr("Polygon 변형 모드는 Polygon 레이어가 필요합니다."))

        geom_type = QgsWkbTypes.Polygon
        (sink, sink_id) = self.parameterAsSink(
            parameters, self.OUT_LAYER, context,
            fields, geom_type, layer.sourceCrs())

        # 원본 폴리곤 vertex 추출 (외곽선만; 간이 구현)
        polys = []
        feats = []
        for f in layer.getFeatures():
            g = f.geometry()
            if g.isMultipart():
                # 가장 큰 part 사용
                parts = g.asMultiPolygon()
                main = max(parts, key=lambda p: QgsGeometry.fromPolygonXY(p).area())
                ring = main[0]
            else:
                ring = g.asPolygon()[0]
            polys.append([(p.x(), p.y()) for p in ring])
            feats.append(f)

        # 목표값: 인구 (= 카토그램이 인구에 비례하도록)
        # 단 시나리오 X에 가중치 적용: after에서는 BAE 스케일 반영
        # 여기서는 target_values = pop 유지 (ENLI 분석용)
        deformed = CT.dougenik_cartogram(polys, pop, max_iter=20, tol=0.03)

        for i, n in enumerate(names):
            ring = [QgsPointXY(x, y) for x, y in deformed[i]]
            if ring[0] != ring[-1]:
                ring.append(ring[0])
            geom = QgsGeometry.fromPolygonXY([ring])
            feat = QgsFeature(fields)
            feat.setGeometry(geom)
            feat.setAttributes([n, float(pop[i]), float(area[i]),
                                float(reg_sci[i]),
                                self.SCEN_OPTIONS[scen]])
            sink.addFeature(feat, QgsFeatureSink.FastInsert)
        return {self.OUT_LAYER: sink_id}

    # ------------------------------------------------------------
    def name(self):        return "cartogram"
    def displayName(self): return tr("3) 카토그램 레이어 생성 (Point-Buffer / Polygon)")
    def group(self):       return tr("KSC-CPEM")
    def groupId(self):     return "ksc_cpem"
    def createInstance(self): return CartogramAlgorithm()
    def shortHelpString(self):
        return tr("Base-anchored Embedding 으로 시간거리 카토그램 레이어를 생성합니다.\n"
                  "  • Point+Buffer: 빠르고 안정적. Polygon/Point 모두 입력 가능.\n"
                  "  • Polygon deform (Dougenik): 원본 폴리곤을 실제로 변형. Polygon 입력 필수.")


# =============================================================
# Procrustes fit (scale + rotation + translation) to reference centroids
# =============================================================
def _procrustes_fit_to_reference(X, ref):
    Xc = X - X.mean(axis=0)
    Rc = ref - ref.mean(axis=0)
    U, S, Vt = np.linalg.svd(Xc.T @ Rc)
    R = U @ Vt
    # 스케일: reference 의 rms / X의 rms
    s = np.sqrt((Rc * Rc).sum() / max((Xc * Xc).sum(), 1e-9))
    X_fit = (Xc @ R) * s + ref.mean(axis=0)
    return X_fit
