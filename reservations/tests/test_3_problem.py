"""문제 3 픽업 예약 — 재현 테스트(고치기 전에는 실패가 정상, 고친 뒤 통과).

번호는 harness/CONTRACT-3.md 「재현 테스트」 표의 번호다.
맞다고 보는 결과는 docs/rules-3.md의 규칙(RP1 · RP6)과 결정 테이블(E2 · E3 · E8 · E9)로 정한 것이다.
지금 = 2026-12-01(화) 14:00 서울 시각.
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, product, reserve, saved_counts

NOW = "2026-12-01 14:00"  # 화요일
WALNUT = "walnut-campagne"


def msg_over(remaining):
    return f"선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 {remaining}개)."  # RP6


class PickupProblemTest(TestCase):
    def setUp(self):
        bread = make_category("식빵·하드빵", "bread", display_order=1)
        make_product("호두 깜빠뉴", bread, price=4350, slug=WALNUT)
        self.main = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)  # 월요일 휴무
        DailyCapacity.objects.create(store=self.main, product=product(WALNUT), daily_limit=12)

    def reserve(self, store, quantity, day, time):
        with frozen_now(NOW):
            return reserve(self.client, store, WALNUT, quantity, day, time)

    def add_existing(self, quantity, pickup):
        Reservation.objects.create(store=self.main, product=product(WALNUT), quantity=quantity,
                                   pickup_at=at(pickup), created_at=at(NOW))

    # 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다
    def test_c1_closed_weekday_rejected_other_days_accepted(self):
        monday = self.reserve(self.main, 2, "2026-12-07", "11:00")  # E2: 월요일(휴무)
        self.assertEqual(monday["message"], "선택한 날(월요일)은 본점 휴무일입니다.")
        self.assertEqual(saved_counts(), {"reservations": 0, "notifications": 0})
        sunday = self.reserve(self.main, 2, "2026-12-06", "11:00")  # E3: 일요일(본점 휴무 아님)
        self.assertTrue(sunday["ok"], f"일요일은 받아야 한다: {sunday['message']!r}")
        # 휴무 요일이 다른 매장도 같은 규칙: 일요일(6) 휴무 매장은 일요일만 거절하고 토요일은 받는다
        gangnam = make_pickup_store("강남점", opens=9, closes=21, closed_weekday=6)
        sat = self.reserve(gangnam, 2, "2026-12-05", "11:00")
        self.assertTrue(sat["ok"], f"강남점 토요일은 받아야 한다: {sat['message']!r}")
        sun = self.reserve(gangnam, 2, "2026-12-06", "11:00")
        self.assertEqual(sun["message"], "선택한 날(일요일)은 강남점 휴무일입니다.")
        self.assertEqual(saved_counts(), {"reservations": 2, "notifications": 2})

    # 하루 한도는 시각이 달라도 그날 합계로 센다
    def test_c2_daily_limit_counts_whole_day(self):
        self.add_existing(10, "2026-12-02 11:00")  # 한도 12개 중 10개(11:00)
        over = self.reserve(self.main, 3, "2026-12-02", "12:00")  # E8: 10 + 3 = 13 > 12
        self.assertEqual(over["message"], msg_over(2))
        exact = self.reserve(self.main, 2, "2026-12-02", "12:00")  # E9: 10 + 2 = 12
        self.assertTrue(exact["ok"], f"한도를 딱 채우면 받아야 한다: {exact['message']!r}")
        # 하루의 경계는 서울 시각이다: 08:00 픽업(UTC로는 전날 23:00)도 그날 합계에 든다
        self.add_existing(10, "2026-12-03 08:00")
        self.assertEqual(self.reserve(self.main, 3, "2026-12-03", "11:00")["message"], msg_over(2))
        # 다른 날의 예약은 세지 않는다: 12-05 08:00(UTC로는 12-04 23:00)의 10개는 12-04에 들지 않는다
        self.add_existing(10, "2026-12-05 08:00")
        other_day = self.reserve(self.main, 10, "2026-12-04", "11:00")  # 12-04 합계 0 + 10 ≤ 12
        self.assertTrue(other_day["ok"], f"다른 날 예약은 세지 않아야 한다: {other_day['message']!r}")
        self.assertEqual(saved_counts(), {"reservations": 5, "notifications": 2})
