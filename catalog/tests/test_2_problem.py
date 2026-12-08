"""문제 2 회원가 — 재현 테스트(고치기 전에는 실패가 정상, 고친 뒤 통과).

번호는 harness/CONTRACT-2.md 「재현 테스트」 표의 번호다.
맞다고 보는 금액은 docs/rules-2.md의 규칙으로 계산한 값이다(지금 화면 값을 베끼지 않았다).
"""

from django.conf import settings
from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices
from harness.problems.p2_member_price import describe_follow, follow_report, source_report

WALNUT_PRICE = 4350  # 호두 깜빠뉴 정가 — 할인 뒤 일의 자리가 5로 떨어진다(반올림과 버림이 갈리는 값)


def rule_price(price, rate):
    """P2: 정가 × (100 − 할인율) ÷ 100, 10원 미만 버림."""
    discounted = price * (100 - rate) // 100
    return discounted - discounted % 10


def won(amount):
    return f"{amount:,}원"


class MemberPriceProblemTest(TestCase):
    def setUp(self):
        bread = make_category("식빵·하드빵", "bread", display_order=1)
        make_product("호두 깜빠뉴", bread, price=WALNUT_PRICE, slug="walnut-campagne")

    # 장바구니 단가도 상세 화면의 회원가와 같다
    def test_c1_cart_matches_detail_and_order(self):
        seen = screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold")
        unit = rule_price(WALNUT_PRICE, settings.MEMBER_DISCOUNT_RATES["gold"])  # 4,350 × 90 ÷ 100 = 3,915 → 3,910
        self.assertEqual(seen["detail"], won(unit), "상세 회원가")
        self.assertEqual(seen["cart_unit"], seen["detail"], f"장바구니 단가 {seen['cart_unit']} ≠ 상세 회원가 {seen['detail']}")
        self.assertEqual(seen["cart_line"], won(unit * 2), "장바구니 줄 금액")
        self.assertEqual(seen["cart_total"], seen["order_total"],
                         f"장바구니 합계 {seen['cart_total']} ≠ 주문 금액 {seen['order_total']}")
        self.assertEqual(seen["order_total"], won(unit * 2), "주문 금액")

    # 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다
    def test_g1_all_screens_follow_setting(self):
        with override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 15}):
            report = follow_report(screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold"))
        # 규칙으로 계산한 15% 값: 4,350 × 85 ÷ 100 = 3,697.5 → 3,690원, 배너 「골드 회원 15% 할인」
        self.assertEqual(won(rule_price(WALNUT_PRICE, 15)), "3,690원")
        following = sum(ok for ok, _ in report.values())
        self.assertEqual(following, 5, describe_follow(report))

    # 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다
    def test_g2_single_setting_read_no_literals(self):
        found = source_report()
        self.assertEqual(len(found["setting_reads"]), 1, f"설정 참조: {found['setting_reads']}")
        self.assertEqual(found["literals"], [], f"하드코딩: {found['literals']}")
