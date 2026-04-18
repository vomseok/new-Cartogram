# KSC-CPEM — QGIS Plugin (v1.2.0)

**Kim & Lee (2006) Cartogram-based Policy Evaluation Model**
시간거리 카토그램 기반 정책효과 표준 판정 — QGIS 3.22 LTR+

## v1.2.0 주요 추가 기능 — **T 자동 생성 파이프라인**

원 논문에서 가장 손이 많이 가는 부분이 OD 시간행렬 T 구축이다. v1.2에서는 이를 완전 자동화한다.

- **알고리즘 6 — OD 자동수집** : OSRM / Kakao Mobility / TMAP 중 선택, 이동수단(driving·pedestrian·transit)별 별도 호출
- **알고리즘 7 — 새 노선 오버레이** : T⁰에 신규 KTX·고속도로 등 가설 노선을 얹어 Floyd-Warshall 로 T¹ 산출
- **알고리즘 8 — 모드 결합** : T_car · T_transit · T_pedestrian 등을 min-of-modes 혹은 mode-share 가중평균으로 결합 → 복합이용 반영 T

전형적 사용 흐름:

```
알고리즘 6 (OSRM)     → T_car_before.csv          (자동차, 현재 도로망)
알고리즘 6 (TMAP transit) → T_transit_before.csv  (대중교통, 환승·버스·지하철 포함)
알고리즘 6 (TMAP pedestrian) → T_walk_before.csv  (도보, 근거리용)
알고리즘 8 (min-of-modes 또는 mode-share weighted)
    → T0_combined.csv   (복합이용 반영)

알고리즘 6 재호출 또는 알고리즘 7 (새 노선 오버레이)
    → T1_combined.csv   (정책 시행 후)

알고리즘 2~4 또는 5 (종합 실행)
    → SCI / ENLI / DEI / IPEI + 카토그램 + V1~V6 검증
```

## 디렉토리 구성

```
ksc_cpem/
├── __init__.py              ← classFactory()
├── metadata.txt             ← v1.2.0
├── plugin.py                ← 도구바 + Provider 등록
├── provider.py              ← Processing Provider (8개 알고리즘)
├── icons/ksc_cpem.svg
├── core/                    ← QGIS-독립 수학 코어
│   ├── indices.py           ← SCI, ENLI/FLC, DEI, IPEI, decompose
│   ├── standardize.py       ← Classical MDS + Base-anchored Embedding
│   ├── validate.py          ← V1~V6
│   ├── cartogram.py         ← Point-buffer + Dougenik 벡터화
│   ├── web_routing.py       ← OSRM/Kakao/TMAP 클라이언트 (NEW v1.2)
│   ├── route_overlay.py     ← 새 노선 Floyd-Warshall (NEW v1.1)
│   └── travel_time.py       ← 로컬 Dijkstra (참고용)
├── algorithms/
│   ├── _common.py
│   ├── alg_build_tmatrix.py    ← 1) CSV/라인레이어 T
│   ├── alg_compute_indices.py  ← 2) 지표
│   ├── alg_cartogram.py        ← 3) 카토그램 레이어
│   ├── alg_validate.py         ← 4) 검증
│   ├── alg_run_all.py          ← 5) 종합
│   ├── alg_fetch_od.py         ← 6) 웹 API 자동수집 (NEW v1.2)
│   ├── alg_overlay_routes.py   ← 7) 새 노선 오버레이 (NEW v1.1)
│   └── alg_combine_modes.py    ← 8) 모드 결합 (NEW v1.2)
└── gui/launcher_dialog.py   ← 도구바 위저드
tests/test_core.py           ← 단위 테스트
```

## 8개 Processing 알고리즘

| # | 알고리즘 ID                 | 용도 |
|---|------------------------------|------|
| 1 | `ksc_cpem:build_tmatrix`     | CSV 재정렬 또는 라인레이어 Dijkstra |
| 2 | `ksc_cpem:compute_indices`   | T⁰,T¹,p⁰,p¹,area → SCI/ENLI/DEI/IPEI + 지역별 CSV |
| 3 | `ksc_cpem:cartogram`         | Base-anchored 카토그램 (Point+Buffer / Polygon 변형) |
| 4 | `ksc_cpem:validate`          | V1~V6 자동 검증 |
| 5 | `ksc_cpem:full_assessment`   | 2~4 번 종합 실행 |
| **6** | **`ksc_cpem:fetch_od`**      | **OD 자동수집 (OSRM/Kakao/TMAP × mode)** |
| **7** | **`ksc_cpem:overlay_routes`**| **T⁰ + 새 노선 → T¹ (Floyd-Warshall)** |
| **8** | **`ksc_cpem:combine_modes`** | **복합이용 T (min / weighted avg)** |

## API 키 관리

QgsSettings 에 저장됩니다. 처음 실행시 파라미터로 입력하면 자동 저장되어 다음 실행에 재사용됩니다.

| Provider | 모드 | 키 종류 | 발급처 | 비용 |
|---|---|---|---|---|
| OSRM | driving | 불필요 | 공개 데모 `router.project-osrm.org` |