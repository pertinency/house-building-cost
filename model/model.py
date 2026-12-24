#!/usr/bin/env python3
"""천안시 61평 보유 토지의 신축비·임대 수익 계산 모델.

실행: python3 model/model.py  →  docs/04-계산결과.md 를 다시 생성합니다.
금액 단위는 만원입니다. 아래 가정값을 바꾸면 모든 표가 함께 갱신됩니다.
"""

import math
from pathlib import Path

PY = 3.305785           # 1평 = 3.305785㎡
LOT_M2 = 61 * PY        # 보유 대지 61평
BCR = 0.60              # 건폐율(천안 일반주거 1·2종)

# ── 단가 ────────────────────────────────────────────────
UNIT_MULTI = 730        # 다가구 평당: 2025 단가표 688 × 지수 상승 6%
UNIT_HOUSE = 750        # 단독 평당
DESIGN_PER_PY = 25      # 설계비 평당
SUPERVISION = 0.02      # 감리비(공사비 대비)
CONTINGENCY = 0.07      # 예비비(공사비 대비)
KEPCO = 30.6 * 1.1      # 한전 기본시설부담금 5kW(부가세 포함), 계약 1건

# ── 금융·임대 ────────────────────────────────────────────
DEBT_SHARE = 0.5        # 공사비 중 차입 비중
BUILD_RATE = 0.055      # 공사 기간 금리
LOAN_RATE = 0.05        # 준공 후 금리
VACANCY = 0.10          # 공실률
OPEX = 0.15             # 운영비(수입 대비)
ROOM = dict(rent=45, deposit=500, option=350)     # 원룸(전용 약 27㎡)
TWO = dict(rent=55, deposit=500, option=500)      # 투룸(전용 약 43㎡)

# ── 설계안: 층별 공사면적(㎡), 원룸·투룸 수 ────────────────
PLANS = {
    "S0": dict(name="단독주택(2층 30평)", floors=[15 * PY, 15 * PY],
               rooms=0, twos=0, unit=UNIT_HOUSE, months=7, tax=0.0316),
    "S1": dict(name="3층 원룸3", floors=[118, 118, 105],
               rooms=3, twos=0, unit=UNIT_MULTI, months=8, tax=0.0296),
    "S2": dict(name="4층 원룸3+투룸2(기준)", floors=[118, 118, 118, 92],
               rooms=3, twos=2, unit=UNIT_MULTI, months=10, tax=0.0296),
    "S3": dict(name="4층 원룸6", floors=[118, 118, 118, 92],
               rooms=6, twos=0, unit=UNIT_MULTI, months=10, tax=0.0296),
}
BASE = "S2"

# 공종별 배분(추정). 합계 100%
TRADES = [("가설공사(비계·가설물)", 5), ("토공·기초", 7),
          ("골조(철근콘크리트)", 26), ("조적·방수", 6), ("단열·외벽 마감", 10),
          ("창호·문·금속", 9), ("내부 마감(목공·타일·도장·도배·바닥)", 14),
          ("주방·욕실 기구, 붙박이 가구", 6),
          ("기계설비(급배수·난방·환기)", 9), ("전기·통신·소방", 8)]


def parking(plan):
    """전용 60㎡ 이하 가구 0.7대 + 주인세대 1대, 올림."""
    n = plan["rooms"] + plan["twos"]
    return 1 if n == 0 else math.ceil(round(0.7 * n + 1, 6))


def build(key, unit=None):
    p = PLANS[key]
    unit = unit or p["unit"]
    py = sum(p["floors"]) / PY
    cons = py * unit
    units = p["rooms"] + p["twos"]
    multi = units > 0
    soft = {
        "설계비": py * DESIGN_PER_PY,
        "감리비": cons * SUPERVISION,
        "지질조사·경계측량": 250,
        "전기 시설부담금(한전)": KEPCO * (units + 2 if multi else 1),
        "상하수도·가스·통신 인입": 1400 if multi else 800,
        "주차장 포장·담장·배수": 1500,
        "인허가·등기 수수료": 300 if multi else 200,
        "임대 가전·가구": p["rooms"] * ROOM["option"] + p["twos"] * TWO["option"],
    }
    contingency = cons * CONTINGENCY
    taxable = cons + sum(soft.values()) - soft["임대 가전·가구"]
    items = {"공사비": cons, **soft, "예비비": contingency,
             "신축 취득세 등": taxable * p["tax"],
             "공사 중 금융비용": cons * DEBT_SHARE * BUILD_RATE * p["months"] / 12}
    return dict(plan=p, py=py, items=items, total=sum(items.values()),
                cons=cons)


def rental(key, delta=0, vacancy=VACANCY, total=None):
    p = PLANS[key]
    total = total or build(key)["total"]
    month = (p["rooms"] * (ROOM["rent"] + delta)
             + p["twos"] * (TWO["rent"] + delta))
    dep = p["rooms"] * ROOM["deposit"] + p["twos"] * TWO["deposit"]
    net = month * 12 * (1 - vacancy) * (1 - OPEX)
    extra = total - dep - build("S0")["total"]
    return dict(month=month, deposit=dep, net=net, cash=total - dep,
                yield_=net / (total - dep), extra=extra,
                extra_yield=net / extra, max_loan=net / LOAN_RATE)


# ── 단계 증축(1층 먼저 → 2·3층 증축) ─────────────────────
FLOOR = 95              # 층당 면적(㎡). 마당 주차 4대를 남기는 크기(추정)
EARLY_PREMIUM = 1.10    # 1층 단계: 3층 하중 기초·기둥, 지붕을 장래 바닥으로
ADD_PREMIUM = 1.10      # 증축 단계: 비계·양중·이음·거주 중 시공 할증
TIE_IN = 1500           # 기존 지붕 방수 철거, 철근·설비 이음
ESCALATION = 0.06       # 연간 공사비 상승률(2026년 8월 지수 상승률)


def phased(years=0):
    """1단계: 1층 주인세대. 2단계: 2·3층 임대 4가구(years년 뒤)."""
    py1, py2 = FLOOR / PY, 2 * FLOOR / PY
    c1 = py1 * UNIT_HOUSE * EARLY_PREMIUM
    s1 = {"설계비": py1 * DESIGN_PER_PY, "3층 하중 구조설계": 500,
          "감리비": c1 * SUPERVISION, "지질조사·경계측량": 250,
          "전기 시설부담금": KEPCO, "인입": 800, "주차·담장·배수": 1500,
          "인허가·등기": 200}
    c2 = py2 * UNIT_MULTI * ADD_PREMIUM
    s2 = {"설계비": py2 * DESIGN_PER_PY, "기존부 구조 재확인": 300,
          "감리비": c2 * SUPERVISION, "기존 지붕 철거·이음": TIE_IN,
          "전기 시설부담금": KEPCO * 5, "인입·부담금 추가": 1000,
          "주차장 정비": 500, "인허가·등기": 300}
    option = 4 * TWO["option"]

    def total(cons, soft, extra, months):
        base = cons + sum(soft.values())
        return (base + extra + cons * CONTINGENCY + base * 0.0296
                + cons * DEBT_SHARE * BUILD_RATE * months / 12)

    factor = (1 + ESCALATION) ** years
    first = total(c1, s1, 0, 7)
    second = total(c2, s2, option, 8) * factor
    return dict(py1=py1, py2=py2, c1=c1, c2=c2 * factor, first=first,
                second=second, total=first + second)


def at_once():
    """같은 최종 건물(3층, 임대 4가구)을 한 번에 짓는 경우."""
    PLANS["P"] = dict(name="3층 일괄", floors=[FLOOR] * 3, rooms=0, twos=4,
                      unit=UNIT_MULTI, months=9, tax=0.0296)
    try:
        return build("P")["total"]
    finally:
        del PLANS["P"]


def eok(v):
    return f"{v / 10000:.2f}억"


def man(v):
    return f"{v:,.0f}"


def table(head, rows):
    out = ["| " + " | ".join(head) + " |",
           "|" + "|".join(["---"] + ["---:"] * (len(head) - 1)) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def report():
    res = {k: build(k) for k in PLANS}
    heads = [f"{k} {v['name']}" for k, v in PLANS.items()]
    doc = ["# 계산 결과(천안, 대지 61평 보유)",
           "`model/model.py`가 자동 생성한 문서입니다. 금액은 모두 추정치이며 "
           "토지 가격은 포함하지 않았습니다.",
           "### 1. 설계안별 사업비(만원)"]
    keys = list(res[BASE]["items"])
    rows = [["연면적(평)"] + [f"{r['py']:.0f}" for r in res.values()],
            ["주차 필요 대수"] + [str(parking(PLANS[k])) for k in PLANS]]
    rows += [[i] + [man(r["items"][i]) for r in res.values()] for i in keys]
    rows.append(["**합계**"] + [f"**{man(r['total'])}**" for r in res.values()])
    doc.append(table(["항목"] + heads, rows))

    doc.append("### 2. 임대 수지")
    rent_keys = [k for k in PLANS if k != "S0"]
    r = {k: rental(k) for k in rent_keys}
    spec = [("월세 수입(월, 만원)", lambda v: man(v["month"])),
            ("보증금 합계", lambda v: eok(v["deposit"])),
            ("연 순수입", lambda v: eok(v["net"])),
            ("실투자금(토지 제외)", lambda v: eok(v["cash"])),
            ("순수익률(토지 제외)", lambda v: f"{v['yield_']:.1%}"),
            ("단독주택 대비 추가 투자금", lambda v: eok(v["extra"])),
            ("추가 투자금 대비 수익률", lambda v: f"{v['extra_yield']:.1%}"),
            (f"순수입 = 이자가 되는 대출액(금리 {LOAN_RATE:.0%})",
             lambda v: eok(v["max_loan"]))]
    doc.append(table(["항목"] + [f"{k} {PLANS[k]['name']}" for k in rent_keys],
                     [[n] + [f(r[k]) for k in rent_keys] for n, f in spec]))

    doc.append("### 3. 기준안(S2) 공종별 공사비(추정 배분)")
    cons = res[BASE]["cons"]
    doc.append(table(["공종", "비중", "금액(만원)"],
                     [[n, f"{s}%", man(cons * s / 100)] for n, s in TRADES]
                     + [["**합계**", "**100%**", f"**{man(cons)}**"]]))

    doc.append("### 4. 평당 공사비별 총사업비")
    rows = []
    for um, uh in [(650, 600), (730, 750), (850, 900)]:
        rows.append([f"다가구 {um} / 단독 {uh}"] + [
            eok(build(k, unit=uh if k == "S0" else um)["total"])
            for k in PLANS])
    doc.append(table(["평당 공사비(만원)"] + list(PLANS), rows))

    doc.append("### 5. 월세·공실률별 추가 투자금 대비 수익률(S2)")
    rows = [[f"월세 {d:+d}만원"] + [
        f"{rental(BASE, delta=d, vacancy=v)['extra_yield']:.1%}"
        for v in (0.05, 0.10, 0.20)] for d in (-5, 0, 5, 10)]
    doc.append(table(["월세 수준", "공실 5%", "공실 10%", "공실 20%"], rows))
    doc.append("### 6. 단계 증축(1층 → 3층)")
    ph = phased()
    once = at_once()
    doc.append(table(
        ["항목", "금액"],
        [["1단계 공사면적", f"{ph['py1']:.1f}평"],
         ["1단계 공사비", eok(ph["c1"])],
         ["**1단계 사업비**", f"**{eok(ph['first'])}**"],
         ["2단계 공사면적", f"{ph['py2']:.1f}평"],
         ["2단계 공사비(현재 가격)", eok(ph["c2"])],
         ["**2단계 사업비(현재 가격)**", f"**{eok(ph['second'])}**"],
         ["**단계 합계(현재 가격)**", f"**{eok(ph['total'])}**"],
         ["같은 건물 일괄 신축", eok(once)],
         ["단계 시공의 추가 비용", eok(ph["total"] - once)]]))
    doc.append(table(
        ["증축 시점", "2단계 사업비", "1·2단계 합계"],
        [[("즉시" if y == 0 else f"{y}년 뒤"), eok(phased(y)["second"]),
          eok(phased(y)["total"])] for y in (0, 3, 5)]))
    month = 4 * 50
    net = month * 12 * (1 - VACANCY) * (1 - OPEX)
    doc.append(f"증축 후 월세는 4가구 × 50만원 = {month}만원, "
               f"연 순수입은 {eok(net)}이며 2단계 사업비 대비 "
               f"{net / (ph['second'] - 4 * TWO['deposit']):.1%}입니다.")
    return "\n\n".join(doc) + "\n"


if __name__ == "__main__":
    for k, p in PLANS.items():
        # 건축면적은 건폐율 이내여야 합니다.
        assert max(p["floors"]) <= LOT_M2 * BCR + 1e-6, k
    assert sum(s for _, s in TRADES) == 100
    root = Path(__file__).resolve().parent.parent
    (root / "docs" / "04-계산결과.md").write_text(report(), encoding="utf-8")
    print(report())
