"""문제 2 회원가 — 회귀 테스트(지킬 기능: 고치기 전후 모두 통과).

맞다고 보는 금액은 docs/rules-2.md의 규칙으로 계산한 값이다(지금 화면 값을 베끼지 않았다).
할인율은 운영 설정 MEMBER_DISCOUNT_RATES에서 읽는다 — 운영팀이 설정을 바꿔도 규칙대로 다시 계산된다.
번호는 harness/CONTRACT-2.md 「지킬 기능」 표의 번호다.

장바구니 · 주문은 「일의 자리가 5 이상으로 떨어지는 정가」(예: 4,350원)를 쓰지 않는다.
그 경우 장바구니가 다른 것은 지금 고칠 문제라서 재현 테스트 C1이 맡는다.
"""

import re

from django.conf import settings
from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from catalog.tests.pages import read_rows
from catalog.tests.pricing_flow import screen_prices, set_tier


def rate(tier):
    return settings.MEMBER_DISCOUNT_RATES[tier]


def rule_price(price, tier):
    """P1 · P2: 정가 × (100 − 할인율) ÷ 100, 10원 미만 버림. 일반(0%)은 정가."""
    discounted = price * (100 - rate(tier)) // 100
    return discounted - discounted % 10


def won(amount):
    return f"{amount:,}원"


def text_by_id(html, element_id):
    m = re.search(rf'id="{element_id}"[^>]*>(.*?)</', html, flags=re.S)
    return " ".join(re.sub(r"<[^>]+>", "", m.group(1)).split()) if m else None


def data_rows(html):
    """장바구니 · 주문 표(data-line 행)를 read_rows 형식으로 읽는다."""
    return read_rows(html.replace("<tr data-line=", "<tr data-product="))


class MemberPriceFeatureTest(TestCase):
    def setUp(self):
        self.bread = make_category("식빵·하드빵", "bread", display_order=1)

    def get(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, f"{url} 응답 {response.status_code}")
        return response.content.decode("utf-8")

    def order(self, items):
        """장바구니를 비우고 (slug, 수량)을 담은 뒤 장바구니 화면과 주문 완료 화면 HTML을 돌려준다."""
        self.client.post("/cart/clear/")
        for slug, quantity in items:
            self.client.post(f"/cart/add/{slug}/", {"quantity": quantity})
        cart = self.get("/cart/")
        done = self.client.post("/order/", follow=True)
        self.assertEqual(done.status_code, 200)
        return cart, done.content.decode("utf-8")

    # 일반 등급에는 모든 화면에서 정가가 보인다
    def test_p1_basic_tier_sees_list_price_everywhere(self):
        # 일의 자리가 5로 떨어지는 4,350원도 일반은 정가 그대로여야 한다
        for price, slug in [(4350, "walnut"), (5000, "milk")]:
            make_product(f"상품 {slug}", self.bread, price=price, slug=slug)
            seen = screen_prices(self.client, slug, quantity=2, tier="basic")
            expected = won(rule_price(price, "basic"))
            self.assertEqual(expected, won(price), "일반 등급 할인율은 0%여야 한다")
            for key in ("list", "detail", "cart_unit", "order_unit"):
                self.assertEqual(seen[key], expected, f"일반 등급 {key} (정가 {price:,}원)")
            self.assertEqual(seen["cart_line"], won(price * 2))
            self.assertEqual(seen["order_total"], won(price * 2))

    # 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다
    def test_p2_gold_price_floors_to_ten_won(self):
        # 목록 · 상세: 할인 뒤 일의 자리가 5(경계) · 6(넘음) · 1 · 0인 정가
        list_detail = {"p4350": 4350, "p1040": 1040, "p2990": 2990, "p5000": 5000}
        for slug, price in list_detail.items():
            make_product(f"상품 {slug}", self.bread, price=price, slug=slug)
        set_tier(self.client, "gold")
        rows = {r["slug"]: r for r in read_rows(self.get("/products/?category=bread"))}
        for slug, price in list_detail.items():
            expected = won(rule_price(price, "gold"))
            self.assertEqual(rows[slug]["member_price"], expected, f"목록 골드 회원가 (정가 {price:,}원)")
            self.assertEqual(text_by_id(self.get(f"/products/{slug}/"), "member-price"), expected,
                             f"상세 골드 회원가 (정가 {price:,}원)")
        # 장바구니 · 주문: 일의 자리가 5로 떨어지지 않는 정가(5,000 → 4,500 · 2,990 → 2,691 → 2,690)
        for slug in ("p5000", "p2990"):
            seen = screen_prices(self.client, slug, quantity=1, tier="gold")
            expected = won(rule_price(list_detail[slug], "gold"))
            self.assertEqual(seen["cart_unit"], expected, f"장바구니 골드 단가 {slug}")
            self.assertEqual(seen["order_unit"], expected, f"주문 골드 단가 {slug}")

    # 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다
    def test_p3_line_and_total_in_cart_and_order(self):
        make_product("우유 식빵", self.bread, price=5000, slug="milk")
        make_product("통밀 식빵", self.bread, price=2990, slug="wheat")
        for tier in ("gold", "basic"):
            set_tier(self.client, tier)
            cart, done = self.order([("milk", 2), ("wheat", 1)])
            milk, wheat = rule_price(5000, tier), rule_price(2990, tier)
            lines = {"milk": milk * 2, "wheat": wheat * 1}
            total = sum(lines.values())
            for html, total_id, screen in [(cart, "cart-total", "장바구니"), (done, "order-total", "주문 완료")]:
                rows = {r["slug"]: r for r in data_rows(html)}
                self.assertEqual(rows["milk"]["quantity"], "2")
                self.assertEqual(rows["milk"]["unit_price"], won(milk), f"{screen} {tier} 단가")
                for slug, line_total in lines.items():
                    self.assertEqual(rows[slug]["line_total"], won(line_total), f"{screen} {tier} {slug} 줄 금액")
                self.assertEqual(text_by_id(html, total_id), won(total), f"{screen} {tier} 합계")

    # 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다
    def test_p4_banner_rate_matches_setting(self):
        make_product("우유 식빵", self.bread, price=5000, slug="milk")
        set_tier(self.client, "gold")
        expected = f"골드 회원 {rate('gold')}% 할인"
        for url in ("/", "/products/", "/products/milk/", "/cart/"):
            self.assertEqual(text_by_id(self.get(url), "member-banner"), expected, f"{url} 배너")
        # 배너의 할인율로 계산한 값이 실제 상세 회원가와 같다
        detail = self.get("/products/milk/")
        self.assertEqual(text_by_id(detail, "member-price"), won(rule_price(5000, "gold")))

    # 일반 등급에는 목록에 회원가 칸이 없고 상세에 회원가 문구가 없다
    def test_p5_basic_has_no_member_price_column(self):
        make_product("우유 식빵", self.bread, price=5000, slug="milk")
        set_tier(self.client, "basic")
        listing = self.get("/products/")
        self.assertNotIn("member_price", read_rows(listing)[0])
        self.assertNotIn("회원가", listing)
        detail = self.get("/products/milk/")
        self.assertIsNone(text_by_id(detail, "member-price"))
        self.assertEqual(text_by_id(detail, "list-price"), "5,000원")
        # 골드로 바꾸면 칸과 문구가 생긴다
        set_tier(self.client, "gold")
        self.assertIn("member_price", read_rows(self.get("/products/"))[0])
        self.assertIsNotNone(text_by_id(self.get("/products/milk/"), "member-price"))

    # 배너는 골드일 때만 보이고 일반에는 없다
    def test_p6_banner_only_for_gold(self):
        make_product("우유 식빵", self.bread, price=5000, slug="milk")
        set_tier(self.client, "basic")
        for url in ("/", "/products/", "/products/milk/", "/cart/"):
            html = self.get(url)
            self.assertIsNone(text_by_id(html, "member-banner"), f"{url} 일반 등급 배너")
            self.assertNotIn("할인", html, f"{url} 일반 등급에 할인 문구")
        set_tier(self.client, "gold")
        self.assertIsNotNone(text_by_id(self.get("/"), "member-banner"))

    # 등급 이름이 목록 회원가 칸 제목 · 상세 회원가 문구 · 장바구니 제목에 보인다
    def test_p7_tier_label_shown(self):
        make_product("우유 식빵", self.bread, price=5000, slug="milk")
        set_tier(self.client, "gold")
        self.assertIn("<th class=\"num\">골드 회원가</th>", self.get("/products/"))
        self.assertIn("골드 회원가", self.get("/products/milk/"))
        self.assertIn("(골드 회원)", self.get("/cart/"))
        set_tier(self.client, "basic")
        self.assertIn("(일반 회원)", self.get("/cart/"))
        select = self.get("/")
        self.assertRegex(select, r'<option value="basic"\s+selected')

    # 메뉴의 「장바구니 (N)」에 담은 수량의 합이 보인다
    def test_p8_cart_count_in_menu(self):
        make_product("우유 식빵", self.bread, price=5000, slug="milk")
        make_product("통밀 식빵", self.bread, price=2990, slug="wheat")
        set_tier(self.client, "gold")
        self.assertEqual(text_by_id(self.get("/"), "nav-cart"), "장바구니 (0)")
        self.client.post("/cart/add/milk/", {"quantity": 2})
        self.client.post("/cart/add/wheat/", {"quantity": 1})
        for url in ("/", "/products/", "/cart/", "/reservations/new/"):
            self.assertEqual(text_by_id(self.get(url), "nav-cart"), "장바구니 (3)", f"{url} 장바구니 개수")

    # 픽업 예약 화면에도 머리글의 등급 선택과 배너가 보인다
    def test_p9_reservation_page_header(self):
        set_tier(self.client, "gold")
        html = self.get("/reservations/new/")
        self.assertIn('id="tier-form"', html)
        self.assertRegex(html, r'<option value="gold"\s+selected')
        self.assertEqual(text_by_id(html, "member-banner"), f"골드 회원 {rate('gold')}% 할인")
        set_tier(self.client, "basic")
        self.assertIsNone(text_by_id(self.get("/reservations/new/"), "member-banner"))

    # 금액은 「3,910원」 형식으로 보인다
    def test_p10_won_format(self):
        make_product("큰 케이크", self.bread, price=12340, slug="big")
        seen = screen_prices(self.client, "big", quantity=1, tier="basic")
        for key in ("list", "detail", "cart_unit", "order_unit", "order_total"):
            self.assertEqual(seen[key], "12,340원", key)
        set_tier(self.client, "gold")
        rows = read_rows(self.get("/products/"))
        self.assertEqual(rows[0]["member_price"], won(rule_price(12340, "gold")))
        self.assertRegex(rows[0]["member_price"], r"^\d{1,3}(,\d{3})*원$")
