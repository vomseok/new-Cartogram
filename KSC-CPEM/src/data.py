"""
data.py — 한국 시·군·구 대표 도시 기초 데이터 및 네트워크 시나리오

김소연·이금숙(2006) 원 논문의 160개 시군 데이터의 대체로, 재현·확장 가능한
32개 대표 도시 데이터를 포함한다. 좌표는 시청 소재지의 공개 좌표 근사치이며,
인구와 면적은 2023년경 공표 자료를 라운드한 값이다. 네트워크 스피드는 표준
시나리오(Before: 일반 도로+재래철도, After: KTX/고속도로망 확충)를 모사한다.

이 모듈은 정책 효과 판정 모델(KSC-2006 Cartogram Policy Evaluation Model,
이하 KSC-CPEM)의 입력 데이터 계층이다.
"""

from __future__ import annotations
import numpy as np
import pandas as pd

# --------------------------------------------------------------------------
# 도시 기초 정보 (대표 32개 도시)
# - lon/lat: 시청 근사 좌표 (WGS84 deg)
# - pop: 2023년 공표 인구(천명) 근사치
# - area: 행정구역 면적(km²) 근사치
# --------------------------------------------------------------------------
CITIES = [
    # name,          lon,     lat,    pop_thousand, area_km2
    ("Seoul",       126.98, 37.57, 9428,   605),
    ("Busan",       129.07, 35.18, 3300,   770),
    ("Incheon",     126.70, 37.46, 2970,  1065),
    ("Daegu",       128.60, 35.87, 2380,   884),
    ("Daejeon",     127.38, 36.35, 1440,   540),
    ("Gwangju",     126.85, 35.16, 1420,   501),
    ("Ulsan",       129.31, 35.54, 1110,  1061),
    ("Suwon",       127.03, 37.26, 1200,   121),
    ("Sejong",      127.29, 36.48,  385,   465),
    ("Changwon",    128.68, 35.23, 1030,   748),
    ("Cheongju",    127.49, 36.64,  860,   940),
    ("Jeonju",      127.15, 35.82,  650,   206),
    ("Pohang",      129.37, 36.03,  495,  1129),
    ("Chuncheon",   127.73, 37.88,  290,  1116),
    ("Gangneung",   128.88, 37.75,  210,  1040),
    ("Wonju",       127.95, 37.34,  360,   868),
    ("Mokpo",       126.39, 34.81,  215,    51),
    ("Yeosu",       127.66, 34.76,  275,   512),
    ("Gunsan",      126.71, 35.97,  260,   396),
    ("Jeju",        126.53, 33.50,  490,  1849),
    ("Asan",        127.00, 36.78,  345,   542),
    ("Cheonan",     127.14, 36.82,  660,   636),
    ("Gimhae",      128.89, 35.23,  530,   463),
    ("Jinju",       128.11, 35.18,  345,   712),
    ("Andong",      128.73, 36.57,  155,  1521),
    ("Gumi",        128.34, 36.12,  410,   616),
    ("Gyeongju",    129.22, 35.86,  250,  1324),
    ("Sokcho",      128.59, 38.21,   81,   105),
    ("Samcheok",    129.17, 37.45,   66,  1185),
    ("Uljin",       129.40, 36.99,   48,   989),
    ("Geoje",       128.62, 34.88,  243,   402),
    ("Iksan",       126.95, 35.95,  275,   508),
]

CITY_COLUMNS = ["name", "lon", "lat", "pop_thousand", "area_km2"]

# --------------------------------------------------------------------------
# 네트워크 시나리오
# 표현: (시나리오명, 간선목록). 간선은 (출발, 도착, 평균속도 km/h, 직선거리가중 1.0/미포함 ∞)
# 속도는 실제 교통망(고속도로 100 km/h, 국도 60, KTX 최대 300km/h→평균유효 180 등)을
# 스키마틱하게 근사한 값이며, 표준화 이후 지표는 스케일에 불변임.
# --------------------------------------------------------------------------
#  간선 집합은 "상위 교통축"만 정의하고 나머지 OD는 great-circle fallback이
#  적용된다 (travel_time.py 참조).
# --------------------------------------------------------------------------

BEFORE_EDGES = [
    # 경부축 (국도+일반철도)
    ("Seoul", "Suwon",     70),
    ("Suwon", "Cheonan",   70),
    ("Cheonan","Daejeon",  70),
    ("Daejeon","Gumi",     70),
    ("Gumi", "Daegu",      75),
    ("Daegu","Ulsan",      75),
    ("Ulsan","Busan",      80),
    ("Busan","Gimhae",     60),
    ("Gimhae","Changwon",  60),

    # 호남축
    ("Daejeon","Iksan",    65),
    ("Iksan","Jeonju",     55),
    ("Jeonju","Gwangju",   65),
    ("Gwangju","Mokpo",    65),
    ("Gwangju","Yeosu",    60),

    # 중부·강원·영남 연결
    ("Seoul","Chuncheon",  55),
    ("Chuncheon","Gangneung", 50),
    ("Wonju","Gangneung",  55),
    ("Seoul","Wonju",      60),
    ("Daejeon","Cheongju", 60),
    ("Cheongju","Cheonan", 60),
    ("Daegu","Andong",     55),
    ("Daegu","Pohang",     75),
    ("Pohang","Uljin",     50),
    ("Uljin","Samcheok",   45),
    ("Samcheok","Gangneung", 55),
    ("Gangneung","Sokcho", 55),

    # 남해안
    ("Busan","Geoje",      45),
    ("Geoje","Jinju",      50),
    ("Jinju","Yeosu",      50),
    ("Jinju","Changwon",   55),

    # 세종·아산
    ("Sejong","Daejeon",   60),
    ("Sejong","Cheonan",   60),
    ("Asan","Cheonan",     55),
    ("Asan","Sejong",      55),

    # 군산
    ("Gunsan","Iksan",     55),

    # 서울-인천·광주(경기)
    ("Seoul","Incheon",    55),

    # 경주
    ("Daegu","Gyeongju",   70),
    ("Gyeongju","Pohang",  65),
    ("Gyeongju","Ulsan",   65),
]

# After: 고속철도·고속도로 확장 네트워크
#   - 경부·호남 KTX 축 유효 평균속도 대폭 향상
#   - 강원·영동축은 KTX 경강선/중앙선 확장 효과 부분 반영
#   - 일부 지역(울진·삼척·속초)은 고속 인프라 미공급으로 상대적 격차 발생
AFTER_EDGES = [
    # 경부 KTX / 경부고속도로
    ("Seoul", "Suwon",     85),
    ("Suwon", "Cheonan",   110),   # 경부고속+KTX 직선축
    ("Cheonan","Daejeon",  160),   # KTX 경부
    ("Daejeon","Gumi",     160),
    ("Gumi", "Daegu",      180),
    ("Daegu","Ulsan",      120),
    ("Ulsan","Busan",      180),   # KTX 부산
    ("Busan","Gimhae",     80),
    ("Gimhae","Changwon",  80),

    # 호남 KTX
    ("Daejeon","Iksan",    150),
    ("Iksan","Jeonju",     90),
    ("Jeonju","Gwangju",   130),
    ("Gwangju","Mokpo",    130),
    ("Gwangju","Yeosu",    70),

    # 중부·수도권 연결축 강화
    ("Seoul","Chuncheon",  90),    # ITX·경춘축 개선
    ("Chuncheon","Gangneung", 80), # 경강선 부분 반영
    ("Wonju","Gangneung",  130),   # KTX 강릉
    ("Seoul","Wonju",      150),
    ("Daejeon","Cheongju", 90),
    ("Cheongju","Cheonan", 90),
    ("Daegu","Andong",     90),    # 중앙선 개량
    ("Daegu","Pohang",     150),   # KTX 포항
    ("Pohang","Uljin",     55),    # 도로만
    ("Uljin","Samcheok",   50),
    ("Samcheok","Gangneung", 60),
    ("Gangneung","Sokcho", 60),

    # 남해안
    ("Busan","Geoje",      55),    # 거가대교 효과
    ("Geoje","Jinju",      60),
    ("Jinju","Yeosu",      55),
    ("Jinju","Changwon",   100),   # 남해고속

    # 세종·아산·천안
    ("Sejong","Daejeon",   90),
    ("Sejong","Cheonan",   90),
    ("Asan","Cheonan",     70),
    ("Asan","Sejong",      70),

    # 군산
    ("Gunsan","Iksan",     75),

    ("Seoul","Incheon",    70),
    ("Daegu","Gyeongju",   130),
    ("Gyeongju","Pohang",  130),
    ("Gyeongju","Ulsan",   120),
]

# After 시나리오에서는 인구도 재분포된다는 추가 가정 (정책 조합효과)
#   - 수도권·대도시 집중 심화 가정(연 0.8% 씩 5년 누적 +4%, 비수도권 감소)
POPULATION_DRIFT_AFTER = {
    "Seoul":    0.03,   # +3% (가상 정책 시나리오)
    "Incheon":  0.04,
    "Suwon":    0.05,
    "Sejong":   0.12,
    "Asan":     0.06,
    "Cheonan":  0.03,
    # 비수도권 감소
    "Mokpo":   -0.08,
    "Yeosu":   -0.05,
    "Samcheok":-0.10,
    "Uljin":   -0.12,
    "Sokcho":  -0.06,
    "Gunsan":  -0.07,
    "Andong":  -0.08,
    "Gangneung":-0.03,
}


def cities_df() -> pd.DataFrame:
    """32개 도시 기초 데이터 DataFrame."""
    return pd.DataFrame(CITIES, columns=CITY_COLUMNS)


def apply_population_drift(df: pd.DataFrame,
                           drift: dict = POPULATION_DRIFT_AFTER) -> pd.DataFrame:
    """after-시나리오용 인구 재분포 적용 (총인구 보존)."""
    df2 = df.copy()
    raw = df2["pop_thousand"].to_numpy(dtype=float)
    mult = np.ones_like(raw)
    for i, name in enumerate(df2["name"]):
        if name in drift:
            mult[i] = 1.0 + drift[name]
    new = raw * mult
    # 총인구 보존 — 정책효과 모델에서 '분배' 변화만 보기 위함
    new = new * raw.sum() / new.sum()
    df2["pop_thousand"] = new
    return df2


def get_scenario(name: str):
    """시나리오별 (도시, 간선) 튜플 반환."""
    df = cities_df()
    if name == "before":
        return df, BEFORE_EDGES
    elif name == "after":
        return apply_population_drift(df), AFTER_EDGES
    else:
        raise ValueError(f"unknown scenario: {name}")
