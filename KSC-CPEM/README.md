# KSC-CPEM
**Kim & Lee (2006) Cartogram-based Policy Evaluation Model**
신(新) 카토그램 기반 정책효과 판정 모델

김소연·이금숙(2006) 「시간거리 접근성 카토그램 제작 및 접근성 공간구조 분석」(한국경제지리학회지 9(2), 149–166)을 출발점으로, 교통 정책의 **공간압축**과 인구유동의 **가용국토 축소**를 표준화된 방식으로 정량 판정하는 모델.

## 폴더 구성

```
KSC-CPEM/
├── KSC-CPEM_모델설계서.docx   ← 학술 논문 수준 모델 설계 문서 (이 파일이 본 산출물의 핵심)
├── run_analysis.py            ← 한 번에 실행하는 드라이버 (로컬 Dijkstra)
├── fetch_t_matrix.py          ← ★ T 자동생성 CLI (OSRM/Kakao/TMAP)
├── combine_modes.py           ← ★ 복합이용 T 결합 CLI (min / weighted)
├── overlay_routes.py          ← ★ 새 노선 오버레이 CLI (Floyd-Warshall)
├── src/
│   ├── data.py                ← 한국 32개 시 데이터 + Before/After 시나리오
│   ├── travel_time.py         ← Haversine + Dijkstra OD 시간행렬
│   ├── web_routing.py         ← ★ OSRM/Kakao/TMAP API 클라이언트
│   ├── route_overlay.py       ← ★ Floyd-Warshall 오버레이 코어
│   ├── indices.py             ← SCI / ENLI / FLC / DEI / IPEI 지표
│   ├── standardize.py         ← Base-anchored Embedding 표준화
│   ├── validate.py            ← V1~V6 검증 배터리
│   └── visualize.py           ← 8개 그림 생성
├── figures/                   ← 생성된 시각자료 (PNG ×8)
└── results/
    ├── summary.json           ← 4대 지표 요약값
    ├── regional_indices.csv   ← 도시별 SCIᵢ / Hansen 접근도
    └── validation.csv         ← 6개 검증 결과
```

## ★ T 자동생성 CLI 사용법 (교통부문, v1.2 추가)

QGIS 없이도 순수 Python으로 웹 라우팅 API를 호출해 OD 시간행렬을 자동 생성한다.
입력 CSV 필드: `name, lon, lat` (첫 줄 헤더)

```bash
# 1. OSRM 자동차 (키 불필요)
python fetch_t_matrix.py -i cities.csv -p OSRM -m driving -o T_car.csv

# 2. Kakao Mobility 자동차 + 실시간교통 (REST Key 필요)
export KAKAO_REST_KEY=xxxxxxxxxxxx
python fetch_t_matrix.py -i cities.csv -p Kakao -m driving -o T_kakao.csv

# 3. TMAP 대중교통(환승·버스·지하철 포함) — 다음지도의 현대적 대안 (APP KEY 필요)
export TMAP_APP_KEY=xxxxxxxxxxxx
python fetch_t_matrix.py -i cities.csv -p TMAP -m transit -o T_transit.csv

# 4. 복합이용(multimodal) 결합 — 최단모드
python combine_modes.py T_car.csv T_transit.csv T_walk.csv \
                        --method min --output T_multimodal.csv

#    또는 mode-share 가중평균
python combine_modes.py T_car.csv T_transit.csv T_walk.csv \
                        --method weighted --weights 0.6,0.3,0.1 \
                        --output T_multimodal.csv

# 5. 새 노선 시나리오 오버레이 (예: KTX 가설선 추가)
# new_routes.csv: from_name, to_name, speed_kmh
python overlay_routes.py --t0 T0.csv --routes new_routes.csv \
                         --coords cities.csv --output T1.csv
```

API 키 발급:
- **Kakao Mobility REST Key**: https://developers.kakao.com (무료 한도)
- **TMAP APP KEY**: https://openapi.sk.com (무료 한도)
- OSRM 은 공개 데모 서버(`router.project-osrm.org`) 이므로 불필요.


## 4대 표준 지표 — 무엇을 어떻게 판정하는가

| 지표 | 의미 | 적용 정책 예 |
|---|---|---|
| **SCI** (Spatial Compression Index) | 인구가중 평균 OD 시간이 정책 후 얼마나 줄었는가 | KTX·고속도로 신설, GTX |
| **ENLI** (Effective National Land Index) | 인구밀도의 면적가중 Gini → 가용국토 균등성 | 신도시, 인구분산 |
| **FLC** (Functional Land Compression) | 1 − ENLI. 가용국토 축소 정도 | 수도권 집중 모니터링 |
| **DEI** (Distributional Equity Index) | Hansen 접근도 격차의 변화량 | 균형발전 정책 |
| **IPEI** (Integrated Policy Effect Index) | 위 세 축의 가중합 | 복합·종합 정책 평가 |

## 본 시나리오 결과 (KTX 확충 + 수도권 집중 가상 시나리오)

- V(T⁰, p⁰) = **245.7 min** → V(T¹, p¹) = **152.7 min**
- **SCI = +0.379** (시간-공간 약 38% 압축; 99%가 교통효과)
- ENLI : 0.337 → 0.332 (**ΔENLI = −0.005**, 가용국토 미세 축소)
- **DEI = +0.081** (접근성 격차 축소)
- **IPEI = +0.166** (ω = 0.4/0.4/0.2)
- 검증 V1~V6 **6개 모두 통과**

## 재현

```bash
pip install numpy pandas matplotlib koreanize-matplotlib
python run_analysis.py
```

`figures_v3/` 와 `summary.json` / `regional_indices.csv` / `validation.csv` 가 생성된다.

## 본 모델이 원 논문에 더한 것

| 원 논문 한계 | KSC-CPEM 의 대응 |
|---|---|
| 정량 판정 기준 부재 | SCI / ENLI / DEI / IPEI 표준 지표화 |
| 시나리오 간 카토그램 직접비교 불가 | Base-anchored Embedding (BAE) 표준화 |
| 인구분포 변화 미반영 | ENLI/FLC + SCI 분해 (network/population/interaction) |
| 형평성·분배효과 측정 부재 | Hansen 접근도 인구가중 Gini 의 변화량 (DEI) |

자세한 수식·정식화·검증·해석은 `KSC-CPEM_모델설계서.docx`를 참조.
