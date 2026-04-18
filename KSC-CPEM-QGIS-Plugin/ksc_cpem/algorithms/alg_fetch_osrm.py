"""
alg_fetch_osrm.py — OSRM 라우팅 API 로 OD 시간행렬 자동 수집

지역 레이어의 centroid 좌표를 OSRM /table 엔드포인트로 보내 N×N 시간행렬을 받는다.
N>100 (공개 데모 한도) 일 때 자동 청킹 (50×50 sub-matrix 반복).
QgsSettings 에 OSRM 엔드포인트 URL 저장 가능 (KSC-CPEM/osrm_url).
"""
from __future__ import annotations
import numpy as np

from qgis.PyQt.QtCore import QCoreApplication, QSettings
from qgis.core import (
    QgsProcessingAlgorithm, QgsProcessingParameterVectorLayer,
    QgsProcessingParameterField, QgsProcessingParameterString,
    QgsProcessingParameterFileDestination, QgsProcessingException,
    QgsCoordinateTransform, QgsCoordinateReferenceSystem, QgsProject,
)

from ._common import write_matrix_csv
from ..core import web_routing as WR


def tr(t): return QCoreApplication.translate("KSCCPEM", t)


class FetchOSRMAlgorithm(QgsProcessingAlgorithm):
    REGIONS    = "REGIONS"
    NAME_FIELD = "NAME_FIELD"
    OSRM_URL   = "OSRM_URL"
    PROFILE    = "PROFILE"
    OUTPUT_CSV = "OUTPUT_CSV"

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterVectorLayer(
            self.REGIONS, tr("지역 레이어 (Point/Polygon)"), [0, 2]))
        self.addParameter(QgsProcessingParameterField(
            self.NAME_FIELD, tr("지역명 필드"), parentLayerParameterName=self.REGIONS))

        # 저장된 URL 불러오기 (QgsSettings)
        s = QSettings()
        default_url = s.value("KSC-CPEM/osrm_url", WR.DEFAULT_OSRM_URL)
        self.addParameter(QgsProcessingParameterString(
            self.OSRM_URL, tr("OSRM 엔드포인트 URL"),
            defaultValue=default_url))
        self.addParameter(QgsProcessingParameterString(
            self.PROFILE, tr("프로파일 (driving/walking/cycling)"),
            defaultValue="driving"))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.OUTPUT_CSV, tr("출력 OD CSV"), fileFilter="CSV (*.csv)"))

    # ------------------------------------------------------------
    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsVectorLayer(parameters, self.REGIONS, context)
        nf    = self.parameterAsString(parameters, self.NAME_FIELD, context)
        url   = self.parameterAsString(parameters, self.OSRM_URL, context)
        prof  = self.parameterAsString(parameters, self.PROFILE, context)
        out   = self.parameterAsFileOutput(parameters, self.OUTPUT_CSV, context)

        # 다음 호출을 위해 URL 저장
        QSettings().setValue("KSC-CPEM/osrm_url", url)

        # 좌표계: WGS84 lon/lat 가 OSRM 표준 → 변환 필요시 수행
        src_crs = layer.sourceCrs()
        dst_crs = QgsCoordinateReferenceSystem("EPSG:4326")
        xform = (QgsCoordinateTransform(src_crs, dst_crs, QgsProject.instance())
                 if src_crs.authid() != "EPSG:4326" else None)

        names, coords = [], []
        for f in layer.getFeatures():
            names.append(str(f[nf]))
            c = f.geometry().centroid().asPoint()
            if xform:
                c = xform.transform(c)
            coords.append((c.x(), c.y()))

        n = len(coords)
        feedback.pushInfo(f"OSRM 호출 시작: N={n}, URL={url}")

        def progress_cb(done, total):
            feedback.setProgress(int(100 * done / total))
            if done % 5 == 0 or done == total:
                feedback.pushInfo(f"  진행: {done}/{total} 호출")
            if feedback.isCanceled():
                raise QgsProcessingException(tr("사용자가 취소했습니다."))

        T_min = WR.fetch_osrm_table(coords, base_url=url, profile=prof,
                                    progress_cb=progress_cb)

        # NaN 처리: 도달불가 OD는 매우 큰 값으로 (정책지표 계산시 무한대 회피)
        nan_count = int(np.isnan(T_min).sum())
        if nan_count > 0:
            big = np.nanmax(T_min) * 5
            T_min = np.where(np.isnan(T_min), big, T_min)
            feedback.pushWarning(
                f"{nan_count}개 OD에 도달불가 결과(NaN). {big:.0f}분으로 채움.")

        # 대칭화 (OSRM 결과는 약간의 비대칭 있을 수 있음)
        T_min = 0.5 * (T_min + T_min.T)
        np.fill_diagonal(T_min, 0.0)

        write_matrix_csv(out, names, T_min)
        feedback.pushInfo(f"완료: {out}, mean OD time = {T_min[T_min>0].mean():.1f} min")
        return {self.OUTPUT_CSV: out}

    # ------------------------------------------------------------
    def name(self):        return "fetch_osrm"
    def displayName(self): return tr("6) OSRM 라우팅 API 로 T 행렬 자동 수집")
    def group(self):       return tr("KSC-CPEM")
    def groupId(self):     return "ksc_cpem"
    def createInstance(self): return FetchOSRMAlgorithm()
    def shortHelpString(self):
        return tr(
            "지역 레이어의 centroid 좌표를 OSRM 라우팅 API에 보내 OD 시간행렬을 자동 수집합니다.\n"
            "• 공개 데모: http://router.project-osrm.org (Rate limit 있음, 비상업적)\n"
            "• 자체 호스팅: docker run osrm/osrm-backend ... (대용량 처리 권장)\n"
            "• N>100 인 경우 50×50 청크로 자동 분할 호출 (229 시군구의 경우 약 25 호출).\n"
            "주의: WGS84 (EPSG:4326) 가 아니면 자동 변환됩니다.")
