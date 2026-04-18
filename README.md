# 신(新) 카토그램 — KSC-CPEM

**Kim & Lee (2006) Cartogram-based Policy Evaluation Model**
시간거리 접근성 카토그램 기반 정책효과 표준 판정 모델

김소연·이금숙(2006) "시간거리 접근성 카토그램 제작 및 접근성 공간구조 분석"(한국경제지리학회지 9(2), 149–166)을 출발점으로, **교통 정책의 공간압축**과 **인구유동의 가용국토 축소**를 하나의 표준화된 정량 지표체계로 판정할 수 있도록 확장한 모델이다. 이 저장소는 다음 세 가지를 포함한다.

1. **이론·수식 모델 설계서** (Word) — 논문 수준의 정식화, 표준화 절차, 검증체계
2. **Python 프로토타입** — 한국 32개 시급도시 데이터 기반 실행가능 레퍼런스
3. **QGIS 플러그인** — Processing Toolbox 8개 알고리즘 + 도구바 위저드

## 네 가지 표준 지표

| 지표 | 정의 | 해석 |
|---|---|---|
| **SCI** (Spatial Compression Index) | 1 − V(T¹,p¹)/V(T⁰,p⁰), V = 인구가중 평균 OD시간 | 정책 이후 시간-공간 압축 비율 |
| **ENLI / FLC** (Effective National Land Index / Functional Land Compression) | 면적가중 인구밀도 Gini 기반 | 가용국토 균등성 / 축소 정도 |
| **DEI** (Distributional Equity Index) | Hansen 접근성 Gini 의 정책 전·후 변화 | 지역 간 접근성 격차 개선 |
| **IPEI** (Integrated Policy Effect Index) | ω_t·SCI + ω_p·ΔENLI + ω_e·DEI | 통합 정책효과 |

네 축 모두 "+ 이면 정책 유익"으로 부호 정렬되어 있고, 단위·스케일에 무관한 비율형 지표다.

## 디렉토리 구성

```
신 카토그램 개발/
├── README.md                         ← (본 파일) 프로젝트 개요
├── LICENSE                            ← Apache 2.0
├── KSC-CPEM/                          ← 이론 + 프로토타입
│   ├── KSC-CPEM_모델설계서.docx       ← 학술 논문 수준 모델 설계서
│   ├── README.md
│   ├── run_analysis.py                ← end-to-end 드라이버
│   ├── src/                           ← indices/standardize/validate/cartogram 등
│   ├── figures/                       ← 생성된 그림 8종
│   └── results/                       ← summary.json, regional_indices.csv, validation.csv
└── KSC-CPEM-QGIS-Plugin/              ← QGIS 플러그인 v1.2.1
    ├── README.md
    ├── ksc_cpem/                      ← 플러그인 소스 (QGIS에 설치)
    │   ├── metadata.txt
    │   ├── plugin.py, provider.py
    │   ├── algorithms/                ← 8개 Processing 알고리즘
    │   ├── core/                      ← 수학 코어 (QGIS 독립)
    │   └── gui/                       ← 위저드 다이얼로그
    ├── sample/                        ← 샘플 데이터셋 (regions.gpkg 등)
    ├── tests/                         ← core 모듈 단위 테스트
    ├── ksc_cpem_v1.2.1_FIXED.zip      ← 설치용 zip
    └── ksc_cpem_sample.zip            ← 샘플 zip
```

## 빠른 시작

### A. Python 프로토타입만 돌려보기

```bash
pip install numpy pandas matplotlib koreanize-matplotlib
cd KSC-CPEM
python run_analysis.py
# → figures/ 8종, summary.json, validation.csv 생성
```

### B. QGIS 플러그인으로 설치

1. QGIS 3.22+ → Plugins → Install from ZIP → `KSC-CPEM-QGIS-Plugin/ksc_cpem_v1.2.1_FIXED.zip`
2. Processing Toolbox → **KSC-CPEM** 그룹 확인
3. 도구바 아이콘으로 종합 위저드 실행
4. 샘플: `KSC-CPEM-QGIS-Plugin/sample/regions.gpkg` + `T0.csv` + `T1.csv` 로드하여 즉시 시험

## 8개 Processing 알고리즘

| # | ID | 용도 |
|---|---|---|
| 1 | `ksc_cpem:build_tmatrix` | 수동 CSV 재정렬 또는 라인레이어 Dijkstra |
| 2 | `ksc_cpem:compute_indices` | 4대 지표 산출 |
| 3 | `ksc_cpem:cartogram` | Base-anchored 카토그램 (Point-Buffer / Dougenik Polygon) |
| 4 | `ksc_cpem:validate` | V1~V6 검증 배터리 |
| 5 | `ksc_cpem:full_assessment` | 종합 실행 (1~4 통합) |
| 6 | `ksc_cpem:fetch_od` | **OSRM / Kakao Mobility / TMAP** × mode 자동 수집 |
| 7 | `ksc_cpem:overlay_routes` | 새 노선 오버레이 (Floyd-Warshall) |
| 8 | `ksc_cpem:combine_modes` | **복합이용 T** (min / mode-share 가중평균) |

## 본 모델이 원 논문에 더한 것

| 원 논문 한계 | KSC-CPEM 의 대응 |
|---|---|
| 정량 판정 기준 부재 | SCI / ENLI / DEI / IPEI 4 표준 지표 |
| 시나리오 간 카토그램 직접비교 불가 | Base-anchored Embedding (BAE) |
| 인구분포 변화 미반영 | ENLI/FLC + SCI 분해 (network/population/interaction) |
| 형평성·분배효과 측정 부재 | Hansen 접근도 Gini 변화 (DEI) |
| T 행렬 수동 구축 | OSRM/Kakao/TMAP 자동 수집 + 모드 결합 |
| 신규 노선 시나리오 미지원 | 새 노선 Floyd-Warshall 오버레이 |

## 검증

QGIS 없이도 core 수학은 검증 가능:

```bash
cd KSC-CPEM-QGIS-Plugin
python tests/test_core.py
# → V1~V6 모두 PASS
```

## 인용

본 모델을 사용하거나 참고하실 때:

- **원 모델**: 김소연·이금숙 (2006). 시간거리 접근성 카토그램 제작 및 접근성 공간구조 분석. *한국경제지리학회지* 9(2), 149–166.
- **KSC-CPEM 확장**: 본 저장소의 `KSC-CPEM/KSC-CPEM_모델설계서.docx` 참조.

## 라이선스

Apache License 2.0 (LICENSE 파일 참조).
