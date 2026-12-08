"""문제 3 픽업 예약 — 회귀 테스트(고치기 전후 모두 통과).

번호는 harness/CONTRACT-3.md 「지킬 기능」 표의 번호다.
맞다고 보는 결과는 docs/rules-3.md의 규칙(RP1~RP6 · 제약 1~3)으로 정한 것이다(지금 화면 값을 베끼지 않았다).
지금 = 2026-12-01(화) 14:00 서울 시각. 픽업 날짜는 화~토요일만 쓴다(월 · 일은 재현 테스트 C1이 맡는다).
"""

import re

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, product, reserve, saved_counts

NOW = "2026-12-01 14:00"  # 화요일
WALNUT = "walnut-campagne"  # 본점 하루 한도 12개
LOAF = "plain-loaf"  # 한도를 따로 정하지 않은 상품(기본 한도 20개)

DONE = "예약 완료"
MSG_QUANTITY = "한 번에 1~10개까지 예약할 수 있습니다."  # RP5
MSG_DAYS = "픽업은 오늘부터 7일 이내로만 예약할 수 있습니다."  # RP4
MSG_HOURS = "픽업 시각은 08:00~19:30 사이여야 합니다."  # RP2: 20:00 − 30분 = 19:30
MSG_LEAD = "픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다."  # RP3


def msg_over(remaining):
    return f"선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 {remaining}개)."  # RP6


class PickupFeaturesTest(TestCase):
    def setUp(self):
        bread = make_category("식빵·하드빵", "bread", display_order=1)
        make_product("호두 깜빠뉴", bread, price=4350, slug=WALNUT)
        make_product("우유 식빵", bread, price=3500, slug=LOAF)
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)  # 08:00~20:00, 월요일 휴무
        DailyCapacity.objects.create(store=self.store, product=product(WALNUT), daily_limit=12)

    def reserve(self, slug, quantity, day, time):
        with frozen_now(NOW):
            return reserve(self.client, self.store, slug, quantity, day, time)

    def assert_done(self, result):
        self.assertTrue(result["ok"], f"예약 완료여야 한다: {result['message']!r}")

    def assert_refused(self, result, message):
        self.assertEqual(result["message"], message)

    def add_existing(self, slug, quantity, pickup):
        Reservation.objects.create(store=self.store, product=product(slug), quantity=quantity,
                                   pickup_at=at(pickup), created_at=at(NOW))

    # 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다
    def test_ok_valid_reservation_saves_one_and_notifies(self):
        result = self.reserve(WALNUT, 2, "2026-12-02", "11:00")  # E1: 수요일 11:00, 2개
        self.assertEqual(result["status"], 200)
        self.assertTrue(re.fullmatch(r"예약 완료: 확인 번호 P\d{5}", result["message"]), result["message"])
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})
        refused = self.reserve(WALNUT, 11, "2026-12-02", "11:00")  # 거절(RP5)이면 아무것도 저장하지 않는다
        self.assert_refused(refused, MSG_QUANTITY)
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})

    # 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다
    def test_rp2_pickup_time_within_hours(self):
        self.assert_done(self.reserve(LOAF, 1, "2026-12-02", "19:30"))  # 마감 30분 전 시각 포함
        self.assert_refused(self.reserve(LOAF, 1, "2026-12-02", "19:31"), MSG_HOURS)
        self.assert_done(self.reserve(LOAF, 1, "2026-12-02", "08:00"))  # 여는 시각 포함
        self.assert_refused(self.reserve(LOAF, 1, "2026-12-02", "07:59"), MSG_HOURS)
        self.assert_refused(self.reserve(LOAF, 1, "2026-12-02", "19:45"), MSG_HOURS)  # E4
        self.assertEqual(saved_counts(), {"reservations": 2, "notifications": 2})

    # 픽업은 지금부터 2시간 뒤부터 받는다
    def test_rp3_lead_time_two_hours(self):
        self.assert_done(self.reserve(LOAF, 1, "2026-12-01", "16:00"))  # 14:00 + 2시간, 정확히 2시간 뒤 포함
        self.assert_refused(self.reserve(LOAF, 1, "2026-12-01", "15:59"), MSG_LEAD)
        self.assert_refused(self.reserve(LOAF, 1, "2026-12-01", "15:30"), MSG_LEAD)  # E5
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})

    # 픽업 날짜는 오늘부터 7일 이내만 받는다
    def test_rp4_within_seven_days(self):
        self.assert_done(self.reserve(LOAF, 1, "2026-12-08", "11:00"))  # 7일째(화) 포함
        self.assert_refused(self.reserve(LOAF, 1, "2026-12-09", "11:00"), MSG_DAYS)  # 8일째(수), E6
        self.assert_refused(self.reserve(LOAF, 1, "2026-11-28", "11:00"), MSG_DAYS)  # 지난 날(토)
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})

    # 한 번에 1~10개만 받는다
    def test_rp5_quantity_one_to_ten(self):
        self.assert_done(self.reserve(LOAF, 10, "2026-12-02", "11:00"))
        self.assert_done(self.reserve(LOAF, 1, "2026-12-03", "11:00"))
        self.assert_refused(self.reserve(LOAF, 11, "2026-12-04", "11:00"), MSG_QUANTITY)  # E7
        self.assert_refused(self.reserve(LOAF, 0, "2026-12-04", "11:00"), MSG_QUANTITY)
        self.assertEqual(saved_counts(), {"reservations": 2, "notifications": 2})

    # 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다
    def test_rp6_same_time_over_limit(self):
        self.add_existing(WALNUT, 10, "2026-12-02 11:00")  # 한도 12개 중 10개
        self.assert_refused(self.reserve(WALNUT, 3, "2026-12-02", "11:00"), msg_over(2))  # 10 + 3 = 13 > 12
        self.assert_done(self.reserve(WALNUT, 2, "2026-12-02", "11:00"))  # 10 + 2 = 12, 한도를 딱 채운다
        self.assert_refused(self.reserve(WALNUT, 1, "2026-12-02", "11:00"), msg_over(0))  # 12 + 1 > 12
        self.assertEqual(saved_counts(), {"reservations": 2, "notifications": 1})  # 먼저 있던 1건 + 받은 1건

    # 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다
    def test_prio_first_rule_message_only(self):
        self.add_existing(WALNUT, 12, "2026-12-01 15:00")  # 한도를 이미 다 채운 시각
        # 수량(RP5) + 날짜 범위(RP4) + 영업시간(RP2) → 수량
        self.assert_refused(self.reserve(WALNUT, 11, "2026-12-09", "07:00"), MSG_QUANTITY)
        # 날짜 범위(RP4) + 영업시간(RP2) → 날짜 범위
        self.assert_refused(self.reserve(WALNUT, 2, "2026-12-09", "07:00"), MSG_DAYS)
        # 영업시간(RP2) + 2시간(RP3) → 영업시간
        self.assert_refused(self.reserve(WALNUT, 2, "2026-12-01", "07:00"), MSG_HOURS)
        # 2시간(RP3) + 한도(RP6) → 2시간
        self.assert_refused(self.reserve(WALNUT, 2, "2026-12-01", "15:00"), MSG_LEAD)
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 0})  # 먼저 있던 1건뿐

    # 한도를 따로 정하지 않은 상품은 하루 20개까지 받는다
    def test_def_default_daily_limit_twenty(self):
        self.add_existing(LOAF, 10, "2026-12-02 11:00")
        self.add_existing(LOAF, 8, "2026-12-02 11:00")  # 같은 시각 18개
        self.assert_refused(self.reserve(LOAF, 3, "2026-12-02", "11:00"), msg_over(2))  # 18 + 3 = 21 > 20
        self.assert_done(self.reserve(LOAF, 2, "2026-12-02", "11:00"))  # 18 + 2 = 20
        self.assertEqual(saved_counts(), {"reservations": 3, "notifications": 1})

    # 「예약 현황」 표에 예약한 날 · 매장 · 상품별 합계와 하루 한도가 보인다
    def test_stat_status_table_totals(self):
        self.assert_done(self.reserve(WALNUT, 10, "2026-12-02", "11:00"))
        self.assert_done(self.reserve(LOAF, 5, "2026-12-03", "08:00"))  # 08:00 서울 = UTC로는 전날 23:00
        self.add_existing(WALNUT, 13, "2026-12-04 11:00")  # 한도 12개를 넘긴 날(예전 데이터)
        with frozen_now(NOW):
            html = self.client.get("/reservations/new/").content.decode("utf-8")
        rows = status_rows(html)
        self.assertIn(("12-02(수)", "본점 (08:00~20:00, 월요일 휴무)", "호두 깜빠뉴", "10개", "12개", "정상"), rows)
        self.assertIn(("12-03(목)", "본점 (08:00~20:00, 월요일 휴무)", "우유 식빵", "5개", "20개", "정상"), rows)
        self.assertIn(("12-04(금)", "본점 (08:00~20:00, 월요일 휴무)", "호두 깜빠뉴", "13개", "12개", "한도 초과"), rows)
        self.assertEqual(len(rows), 3)


def status_rows(html):
    """「예약 현황」 표(#reservation-status)의 행을 화면 글자 그대로 (날짜, 매장, 상품, 합계, 한도, 상태)로 읽는다."""
    table = re.search(r'id="reservation-status".*?</table>', html, flags=re.S).group(0)
    rows = []
    for tr in re.findall(r"<tr>(.*?)</tr>", table, flags=re.S):
        cells = dict(re.findall(r'data-col="(\w+)"[^>]*>(.*?)</td>', tr, flags=re.S))
        if cells:
            text = {k: " ".join(re.sub(r"<[^>]+>", "", v).split()) for k, v in cells.items()}
            rows.append(tuple(text[k] for k in ("date", "store", "product", "total", "limit", "state")))
    return rows
