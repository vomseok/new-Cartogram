"""
alg_fetch_od.py — 통합 OD 행렬 자동 수집 알고리즘

지원 provider × mode:
  OSRM   × driving                          (키 불필요)
  Kakao  × driving                          (REST API Key, QgsSettings)
  TMAP   × driving / pedestrian / transit   (APP KEY,   QgsSettings)

키 저장: QgsSettings 경로
  KSC-CPEM/kakao_rest_key
  KSC-CPEM/tmap_app_key
  KSC-CPEM/osrm_url

결과: N×N CSV (라벨=지역명, 단위=분)
"""
from __future__ import annotations
import numpy as np

from qgis.PyQt.QtCore import QCoreApplication, QSettings
from qgis.core import (
    QgsProcessingAlgorithm, QgsProcessingParameterVectorLayer,
    QgsProcessingParameterField, QgsProcessingParameterString,
    QgsProcessingParameterFileDestination, QgsProcessingParameterEnum,
    QgsProcessingException, QgsCoordinateTransform,
    QgsCoordinateReferenceSystem, QgsProject,
)

from ._common import write_matrix_csv
from ..core import web_routing as WR


def tr(t): return QCoreApplication.translate("KSCCPEM", t)


PROVIDER_MODE_LIST = [
    ("OSRM",  "driving"),
    ("Kakao", "driving"),
    ("TMAP",  "driving"),
    ("TMAP",  "pedestrian"),
    ("TMAP",  "transit"),
]
PROVIDER_MODE_LABELS = [f"{p} — {m}" for (p, m) in PROVIDER_MODE_LIST]


class FetchODAlgorithm(QgsProcessingAlgorithm):
    REGIONS    = "REGIONS"
    NAME_FIELD = "NAME_FIELD"
    PROVIDER_MODE = "PROVIDER_MODE"
    KEY        = "KEY"
    OSRM_URL   = "OSRM_URL"
    OUTPUT_CSV = "OUTPUT_CSV"

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterVectorLayer(
            self.REGIONS, tr("지역 레이어 (Point/Polygon)"), [0, 2]))
        self.addParameter(QgsProcessingParameterField(
            self.NAME_FIELD, tr("지역명 필드"),
            parentLayerParameterName=self.REGIONS))
        self.addParameter(QgsProcessingParameterEnum(
            self.PROVIDER_MODE, tr("Provider × Mode (교통수단)"),
            options=PROVIDER_MODE_LABELS, defaultValue=0))

        s = QSettings()
        saved_key  = s.value("KSC-CPEM/fetch_key", "")
        saved_url  = s.value("KSC-CPEM/osrm_url", WR.DEFAULT_OSRM_URL)

        self.addParameter(QgsProcessingParameterString(
            self.KEY, tr("API 키 (Kakao REST / TMAP APP; OSRM은 빈칸)"),
            defaultValue=str(saved_key), optional=True))
        self.addParameter(QgsProcessingParameterString(
            self.OSRM_URL, tr("OSRM 엔드포인트 URL (OSRM 선택시만)"),
            defaultValue=str(saved_url), optional=True))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.OUTPUT_CSV, tr("출력 OD CSV"), fileFilter="CSV (*.csv)"))

    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsVectorLayer(parameters, self.REGIONS, context)
        nf = self.parameterAsString(parameters, self.NAME_FIELD, context)
        pm_idx = self.parameterAsEnum(parameters, self.PROVIDER_MODE, context)
        provider, mode = PROVIDER_MODE_LIST[pm_idx]

        key = self.parameterAsString(parameters, self.KEY, context).strip()
        osrm_url = self.parameterAsString(parameters, self.OSRM_URL, context).strip()
        out_path = self.parameterAsFileOutput(parameters, self.OUTPUT_CSV, context)

        # 키 영구저장
        s = QSettings()
        if key:     s.setValue("KSC-CPEM/fetch_key", key)
        if osrm_url:s.setValue("KSC-CPEM/osrm_url", osrm_url)

        # centroid 좌표 (WGS84로 변환)
        names, coords = [], []
        src_crs = layer.sourceCrs()
        wgs84   = QgsCoordinateReferenceSystem("EPSG:4326")
        xform   = QgsCoordinateTransform(src_crs, wgs84, QgsProject.instance())
        for f in layer.getFeatures():
            names.append(str(f[nf]))
            c = f.geometry().centroid().asPoint()
            if src_crs != wgs84:
                c = xform.transform(c)
            coords.append((c.x(), c.y()))

        feedback.pushInfo(f"Provider={provider}  Mode={mode}  N={len(names)}")

        # 키 요구 확인
        if provider in ("Kakao", "TMAP") and not key:
            raise QgsProcessingException(
                tr(f"{provider} 는 API 키가 필요합니다. "
                   "Kakao Developers (REST API Key) 또는 SK Open API (APP KEY) 에서 발급받으세요."))

        # progress
        def cb(done, total):
            feedback.setProgress(int(100 * done / max(total, 1)))
            if feedback.isCanceled():
                raise QgsProcessingException("canceled")

        try:
            T = WR.fetch(provider, mode, coords,
                         key=key, base_url=osrm_url, progress_cb=cb)
        except Exception as e:
            raise QgsProcessingException(f"Fetch 실패 ({provider}/{mode}): {e}")

        # nan 경고
        nan_ct = int(np.isnan(T).sum())
        if nan_ct:
            feedback.pushWarning(f"{nan_ct}개 OD가 실패(np.nan). 네트워크/대상 좌표를 확인하세요.")

        write_matrix_csv(out_path, names, np.nan_to_num(T, nan=-1.0))
        feedback.pushInfo(f"OD 행렬 저장: {out_path}  (mean={np.nanmean(T):.2f} min)")
        return {self.OUTPUT_CSV: out_path}

    def name(self):        return "fetch_od"
    def displayName(self): return tr("6) OD 행렬 자동 수집 (OSRM/Kakao/TMAP × 모드)")
    def group(self):       return tr("KSC-CPEM")
    def groupId(self):     return "ksc_cpem"
    def createInstance(self): return FetchODAlgorithm()
    def shortHelpString(self):
        return tr(
            "지역 레이어의 centroid 를 웹 라우팅 API 로 보내 OD 시간행렬(분) CSV 를 자동 생성합니다.\n\n"
            "• OSRM (키 없음): 자동차. 공개 데모는 N≤100 권장.\n"
            "• Kakao Mobility: 자동차 + 실시간 교통. REST API Key 필요.\n"
            "• TMAP: 자동차/도보/대중교통. APP KEY 필요. "
            "대중교통(transit) 모드가 복합이용(환승 등) 을 반영합니다.\n\n"
            "여러 모드를 각각 실행해 T_driving, T_transit, T_pedestrian 을 따로 저장한 뒤, "
            "알고리즘 8) [모드 결합] 으로 통합 T를 만들 수 있습니다.")
