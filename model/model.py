#!/usr/bin/env python3
"""주택 신축비·임대 수익 계산 모델.

실행: python3 model/model.py  →  docs/04-계산결과.md 를 다시 생성합니다.
금액 단위는 만원입니다. 아래 가정값을 바꾸면 모든 표가 함께 갱신됩니다.
"""

from pathlib import Path

PY = 3.305785  # 1평 = 3.305785㎡

# ── 공통 가정 ────────────────────────────────────────────
LAND_PY = 70          # 대지 면적(평)
LAND_PRICE = 600      # 토지 평당 가격(만원)
LAND_TAX = 0.046      # 토지 취득세 4% + 농특세 0.2% + 지방교육세 0.4%
BROKER = 0.009        # 토지 중개보수 상한 0.9%
LAND_LEGAL = 100      # 등기 대행 등
DEBT_SHARE = 0.5      # 공사 기간 중 차입 비중
BUILD_RATE = 0.055    # 공사 기간 금융 금리
CONTINGENCY = 0.07    # 예비비(공사비 대비)

# ── A. 단독주택 ──────────────────────────────────────────
HOUSE = dict(
    name="단독주택",
    area_m2=30 * PY,       # 연면적 30평, 2층
    unit=750,              # 평당 공사비
    months=8,              # 공사 기간
    soft={
        "설계비": 1000,
        "인허가·부담금": 500,
        "감리비": 500,
        "지질조사·측량": 200,
        "토목·담장·외부": 2000,
        "수도·전기·가스 인입": 600,
    },
    tax=0.0316,            # 원시취득 2.8 + 농특 0.2 + 지방교육 0.16 (85㎡ 초과)
)

# ── B. 원룸 포함 다가구 ──────────────────────────────────
FLOORS = {"1층(필로티 주차·계단)": 138, "2층(원룸 3실)": 138,
          "3층(원룸 3실)": 138, "4층(주인세대)": 114}
BUILDING = dict(
    name="다가구(원룸 6실+주인세대)",
    area_m2=sum(FLOORS.values()),
    unit=700,
    months=10,
    soft={
        "설계비": 3500,
        "인허가·부담금": 1000,
        "감리비": 2200,
        "지질조사·측량": 300,
        "토목·담장·외부": 3000,
        "수도·전기·가스 인입": 2500,
        "원룸 가전·가구": 2100,
    },
    tax=0.0296,            # 가구별 85㎡ 이하 → 농특세 비과세 가정
)

# ── 임대 가정 ────────────────────────────────────────────
ROOMS = 6
DEPOSIT = 1000         # 실당 보증금
RENT = 55              # 실당 월세
VACANCY = 0.05         # 공실률
OPEX = 0.15            # 수선·보험·재산세·중개·공용비(수입 대비)
LOAN_RATE = 0.05       # 준공 후 대출 금리


def land(price=LAND_PRICE, py=LAND_PY):
    cost = price * py
    fees = cost * (LAND_TAX + BROKER) + LAND_LEGAL
    return cost, fees


def build(spec, unit=None, price=LAND_PRICE, extra=0):
    unit = unit or spec["unit"]
    py = spec["area_m2"] / PY
    construction = py * unit
    soft = dict(spec["soft"])
    if extra:
        soft["원룸 가전·가구"] = soft.get("원룸 가전·가구", 0) + extra
    contingency = construction * CONTINGENCY
    taxable = construction + sum(soft.values()) - soft.get("원룸 가전·가구", 0)
    tax = taxable * spec["tax"]
    land_cost, land_fees = land(price)
    interest = DEBT_SHARE * BUILD_RATE * (
        land_cost + construction * spec["months"] / 12)
    items = {"공사비": construction, **soft, "예비비": contingency,
             "신축 취득세 등": tax, "공사 중 금융비용": interest}
    building = sum(items.values())
    return dict(py=py, items=items, building=building, land=land_cost,
                land_fees=land_fees, total=building + land_cost + land_fees)


def rental(total, rooms=ROOMS, rent=RENT, deposit=DEPOSIT):
    gross = rooms * rent * 12
    net = gross * (1 - VACANCY) * (1 - OPEX)
    dep = rooms * deposit
    invested = total - dep
    return dict(gross=gross, net=net, deposit=dep, invested=invested,
                yield_=net / invested, max_loan=net / LOAN_RATE)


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
    a, b = build(HOUSE), build(BUILDING)
    r = rental(b["total"])
    doc = ["# 계산 결과",
           "`model/model.py`가 자동 생성한 문서입니다. 금액은 모두 추정치입니다.",
           "### 1. 사업비 총액"]
    doc.append(table(
        ["구분", "A. 단독주택", "B. 다가구 원룸"],
        [["연면적(공사면적)", f"{a['py']:.0f}평", f"{b['py']:.0f}평"],
         ["건축 관련 비용", eok(a["building"]), eok(b["building"])],
         ["토지 매입비", eok(a["land"]), eok(b["land"])],
         ["토지 취득 부대비", eok(a["land_fees"]), eok(b["land_fees"])],
         ["**총사업비**", f"**{eok(a['total'])}**", f"**{eok(b['total'])}**"]]))

    doc.append("### 2. 건축 관련 비용 세부(만원)")
    keys = list(b["items"])
    doc.append(table(
        ["항목", "A. 단독주택", "B. 다가구 원룸"],
        [[k, man(a["items"][k]) if k in a["items"] else "-",
          man(b["items"][k])] for k in keys]
        + [["**합계**", f"**{man(a['building'])}**",
            f"**{man(b['building'])}**"]]))

    doc.append("### 3. 임대 수지(B안)")
    extra_total = b["total"] - a["total"]
    doc.append(table(
        ["항목", "값"],
        [["월세 수입(월)", f"{man(ROOMS * RENT)}만원"],
         ["연 월세 수입", eok(r["gross"])],
         ["공실·운영비 차감 후 연 순수입", eok(r["net"])],
         ["보증금 합계", eok(r["deposit"])],
         ["실투자금(총사업비 − 보증금)", eok(r["invested"])],
         ["실투자금 대비 순수익률", f"{r['yield_']:.1%}"],
         ["원룸 추가분 수익률(B−A 추가 투자 대비)",
          f"{r['net'] / (extra_total - r['deposit']):.1%}"],
         [f"순수입으로 이자를 감당하는 대출 한도(금리 {LOAN_RATE:.0%})",
          eok(r["max_loan"])]]))

    doc.append("### 4. 토지 가격별 총사업비")
    rows = []
    for p, label in [(300, "지방·외곽"), (600, "수도권 외곽 택지(기준)"),
                     (1200, "서울 접경"), (3000, "서울")]:
        a2, b2 = build(HOUSE, price=p), build(BUILDING, price=p)
        rows.append([f"평당 {man(p)}만원 ({label})", eok(a2["total"]),
                     eok(b2["total"]), f"{rental(b2['total'])['yield_']:.1%}"])
    doc.append(table(["토지 가격", "A 총사업비", "B 총사업비", "B 수익률"], rows))
    doc.append("*표의 수익률은 월세를 고정한 값입니다. 토지가 비싼 지역은 "
               "월세도 함께 높으므로 수익률 하락 폭이 표보다 작습니다.*")

    doc.append("### 5. 공사비 단가별 총사업비")
    rows = []
    for ua, ub in [(550, 600), (750, 700), (900, 850)]:
        a2, b2 = build(HOUSE, unit=ua), build(BUILDING, unit=ub)
        rows.append([f"A {ua} / B {ub}", eok(a2["total"]), eok(b2["total"]),
                     f"{rental(b2['total'])['yield_']:.1%}"])
    doc.append(table(["평당 공사비(만원)", "A 총사업비", "B 총사업비",
                      "B 수익률"], rows))

    doc.append("### 6. 월세·실 수별 수익률(B안)")
    plus = build(BUILDING, extra=700)
    rows = []
    for d in (-10, 0, 10):
        rows.append([f"기준 월세 {d:+d}만원",
                     f"{rental(b['total'], rent=RENT + d)['yield_']:.1%}",
                     f"{rental(plus['total'], rooms=8, rent=50 + d)['yield_']:.1%}"])
    doc.append(table(["월세 수준", f"6실(기준 {RENT}만원)",
                      "8실(기준 50만원)"], rows))
    return "\n\n".join(doc) + "\n"


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    (root / "docs" / "04-계산결과.md").write_text(report(), encoding="utf-8")
    print(report())
