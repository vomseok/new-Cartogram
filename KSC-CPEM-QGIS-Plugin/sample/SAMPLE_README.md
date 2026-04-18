# KSC-CPEM 샘플 데이터셋

한국 32개 대표 시(서울·부산·대전 등 광역시 + 주요 시) 의 Voronoi 폴리곤과,
KTX·고속도로 확충 + 수도권/세종 인구 집중 가상 시나리오의 Before/After 데이터입니다.

## 파일 구성

| 파일 | 형식 | 설명 |
|---|---|---|
| `regions.gpkg`         | GeoPackage Polygon (CRS EPSG:4326) | 지역 폴리곤. 컬럼: name, pop0, pop1, area_km2 |
| `network_before.gpkg`  | GeoPackage LineString (CRS EPSG:4326) | Before 시나리오 도로/철도. speed (km/h) |
| `network_after.gpkg`   | GeoPackage LineString (CRS EPSG:4326) | After 시나리오 (KTX/고속도로 확충). speed (km/h) |
| `T0.csv`               | OD 시간행렬 (32×32, 단위 분) | Before |
| `T1.csv`               | OD 시간행렬 (32×32, 단위 분) | After |

## QGIS에서 사용 — 5분 안내

1. **레이어 로드**: regions.gpkg → 캔버스에 드래그
2. **플러그인 도구바 아이콘 클릭** → 위저드 다이얼로그
   - 지역 레이어: regions
   - 지역명 필드: name, p⁰: pop0, p¹: pop1, 면적: area_km2
   - T⁰ CSV: T0.csv,  T¹ CSV: T1.csv
   - 카토그램 모드: Point + Buffer (또는 Polygon deformation)
   - 출력 폴더 선택 → 종합 실행
3. **결과 확인**: 출력 폴더에 다음이 생성됩니다.
   - summary.json (SCI, ENLI, DEI, IPEI 등)
   - regional_indices.csv (지역별 SCI_i, Hansen 접근도)
   - cartogram_before.gpkg / cartogram_after.gpkg (카토그램 레이어)
   - validation.csv (V1~V6 통과여부)

## 또는 Processing Toolbox 에서 단계별로

- `KSC-CPEM ▸ 1) 시간거리 OD 행렬 구축` (이미 T0/T1.csv 가 있으므로 CSV 모드 검증용으로만 사용 가능)
- `KSC-CPEM ▸ 2) 정책효과 지표 산출` ← 핵심
- `KSC-CPEM ▸ 3) 카토그램 레이어 생성` ← Before/After 두 번 실행해 시각비교
- `KSC-CPEM ▸ 4) 검증 배터리`
- `KSC-CPEM ▸ 5) 종합 실행` ← 위 1번 위저드와 동일

## 예상 결과 (참고)

본 샘플로 종합 실행 시 다음 값이 나오는 것이 정상입니다.

| 지표 | 값 |
|---|---|
| V(T⁰, p⁰) | ~245.7 min |
| V(T¹, p¹) | ~152.7 min |
| SCI       | +0.379 |
| ΔENLI     | -0.005 |
| DEI       | +0.081 |
| IPEI      | +0.166 |
| V1~V6     | 모두 PASS |

## 주의

- 좌표는 WGS84 (EPSG:4326). Line layer Dijkstra 모드 사용 시에는
  미터 단위 투영(예: EPSG:5179 — Korea TM)으로 변환해 거리·시간이 정확히 계산되도록 하세요.
- 본 데이터의 인구·면적·속도는 실제 값의 근사이며, 정책 보고용으로는
  국가교통DB·KOSIS 공인 자료로 교체해 사용하시길 권장합니다.
