"""문제 1 상품 목록 — 회귀 테스트(지킬 기능: 고치기 전후 모두 통과).

맞다고 보는 값은 docs/rules-1.md의 규칙으로 계산한 값이다(지금 화면 값을 베끼지 않았다).
번호는 harness/CONTRACT-1.md 「지킬 기능」 표의 번호다.
"""

import re

from django.test import TestCase

from catalog.models import Review, Stock
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import by_name, names, read_rows

RATING_HEAD = re.compile(r"<h2>리뷰\s*<span[^>]*>(.*?)</span>", re.S)


def list_rows(client, url="/products/"):
    response = client.get(url)
    assert response.status_code == 200, f"{url} 응답 {response.status_code}"
    return read_rows(response.content)


def detail_rating(client, slug):
    """상품 상세 화면의 리뷰 제목 옆 별점 글자(화면에 보이는 그대로)."""
    html = client.get(f"/products/{slug}/").content.decode("utf-8")
    found = RATING_HEAD.search(html)
    return " ".join(found.group(1).split()) if found else None


class ProductListFeatureTest(TestCase):
    # 판매 중인 상품만 목록에 보인다
    def test_r1_only_active_products(self):
        cake = make_category("케이크", "cake", display_order=1)
        bread = make_category("식빵", "bread", display_order=2)
        make_product("호두 롤", cake)
        make_product("녹차 롤", cake, is_active=False)
        make_product("우유 식빵", bread)
        make_product("통밀 식빵", bread, is_active=False)

        # 판매 중 2개 + 판매 중지 2개 → 2줄
        all_names = names(list_rows(self.client))
        self.assertEqual(sorted(all_names), sorted(["호두 롤", "우유 식빵"]),
                         f"전체 목록 : 판매 중 2개만 보여야 한다 — 보인 상품 {len(all_names)}개 {all_names}")
        # 종류를 골라도 판매 중지 상품은 빠진다: 케이크 판매 중 1개 + 판매 중지 1개 → 1줄
        cake_names = names(list_rows(self.client, "/products/?category=cake"))
        self.assertEqual(cake_names, ["호두 롤"],
                         f"케이크 목록 : 판매 중 1개만 보여야 한다 — 보인 상품 {len(cake_names)}개 {cake_names}")

    # 종류 순서대로, 같은 종류 안에서는 상품명 가나다순으로 나열한다
    def test_r2_category_order_then_name(self):
        # 만든 순서 · 종류 이름순 · slug 순이 모두 규칙의 순서와 다르게 넣는다
        bread = make_category("가 식빵", "bread", display_order=2)
        cake = make_category("나 케이크", "cake", display_order=1)
        make_product("우유 식빵", bread, slug="a-milk")
        make_product("호두 롤", cake, slug="b-walnut")
        make_product("녹차 롤", cake, slug="c-greentea")
        make_product("감자 식빵", bread, slug="d-potato")

        # 케이크(1): 녹차 롤, 호두 롤 → 식빵(2): 감자 식빵, 우유 식빵
        expected = ["녹차 롤", "호두 롤", "감자 식빵", "우유 식빵"]
        shown = names(list_rows(self.client))
        self.assertEqual(shown, expected, f"전체 목록 순서 : {shown}")
        shown_cake = names(list_rows(self.client, "/products/?category=cake"))
        self.assertEqual(shown_cake, ["녹차 롤", "호두 롤"], f"케이크 목록 순서 : {shown_cake}")

    # 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다
    def test_r3_ingredients_sorted_and_trimmed(self):
        cake = make_category("케이크", "cake")
        # 재료는 모두 가나다순과 다른 순서로 처음 만든다(넣은 순서 ≠ 이름순)
        make_product("재료 셋", cake, ingredients=["버터", "밀가루", "달걀"])
        make_product("재료 넷", cake, ingredients=["호두", "버터", "밀가루", "설탕"])
        make_product("재료 다섯", cake, ingredients=["호두", "버터", "밀가루", "설탕", "달걀"])
        make_product("재료 하나", cake, ingredients=["호두"])

        rows = by_name(list_rows(self.client))
        expected = {
            "재료 셋": "달걀, 밀가루, 버터",                # 3개 → 줄이지 않는다
            "재료 넷": "밀가루, 버터, 설탕 외 1개",          # 4개 → 3개 + 외 (4 - 3)개
            "재료 다섯": "달걀, 밀가루, 버터 외 2개",        # 5개 → 3개 + 외 (5 - 3)개
            "재료 하나": "호두",
        }
        for name, value in expected.items():
            with self.subTest(product=name):
                self.assertEqual(rows[name]["ingredients"], value, f"{name} 주요 재료 : {rows[name]['ingredients']}")

    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_open_store_stock_and_soldout(self):
        cake = make_category("케이크", "cake")
        main, gangnam = make_store("본점"), make_store("강남점")
        suwon = make_store("수원점", is_open=False)
        # 리뷰를 함께 넣는다: 재고와 리뷰를 한 번에 묶어 세면 합계가 리뷰 수만큼 부풀려지는 실수를 잡는다
        make_product("세 매장", cake, stocks=[(main, 3), (gangnam, 4), (suwon, 10)], reviews=[4, 5, (1, True)])
        make_product("영업 0개", cake, stocks=[(main, 0), (suwon, 5)], reviews=[4, 5])
        make_product("영업 1개", cake, stocks=[(main, 1), (suwon, 5)], reviews=[4, 5, 3])
        make_product("휴업만", cake, stocks=[(suwon, 5)], reviews=[5, 5])
        make_product("재고 없음", cake)

        rows = by_name(list_rows(self.client))
        expected = {
            "세 매장": "7개",     # 3 + 4 (휴업 10 제외)
            "영업 0개": "품절",   # 0 (휴업 5 제외) → 품절
            "영업 1개": "1개",    # 1 (휴업 5 제외) — 품절 경계 바로 위
            "휴업만": "품절",     # 영업 매장 재고 없음
            "재고 없음": "품절",
        }
        for name, value in expected.items():
            with self.subTest(product=name):
                self.assertEqual(rows[name]["stock"], value, f"{name} 재고 : {rows[name]['stock']}")

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_rating_excludes_hidden_and_rounds_half_up(self):
        cake = make_category("케이크", "cake")
        make_product("반올림", cake, reviews=[4, 4, 5, 4, (1, True)])
        make_product("리뷰 0개", cake)
        make_product("리뷰 1개", cake, reviews=[5])
        make_product("숨김만", cake, reviews=[(5, True)])
        make_product("숨김 섞임", cake, reviews=[3, 4, (1, True), (1, True)])

        rows = by_name(list_rows(self.client))
        expected = {
            "반올림": "4.3 (4)",       # (4+4+5+4)/4 = 4.25 → 5 이상 올림 4.3, 숨김 1 제외
            "리뷰 0개": "리뷰 없음",
            "리뷰 1개": "5.0 (1)",     # 5/1 = 5.0
            "숨김만": "리뷰 없음",     # 보이는 리뷰 0개
            "숨김 섞임": "3.5 (2)",    # (3+4)/2 = 3.5, 숨김 2 제외
        }
        for name, value in expected.items():
            with self.subTest(product=name):
                self.assertEqual(rows[name]["rating"], value, f"{name} 별점 : {rows[name]['rating']}")

    # 상품명을 누르면 그 상품의 상세 화면으로 간다
    def test_r6_name_links_to_detail(self):
        cake = make_category("케이크", "cake")
        make_product("녹차 롤", cake, slug="cake-001")
        make_product("호두 롤", cake, slug="cake-002")

        rows = by_name(list_rows(self.client))
        for name, slug in {"녹차 롤": "cake-001", "호두 롤": "cake-002"}.items():
            with self.subTest(product=name):
                href = rows[name]["href"]
                self.assertEqual(href, f"/products/{slug}/", f"{name} 링크 : {href}")
                detail = self.client.get(href)
                self.assertEqual(detail.status_code, 200, f"{name} 상세 응답 : {detail.status_code}")
                self.assertIn(f'<h1 id="product-name">{name}</h1>', detail.content.decode("utf-8"),
                              f"{name} 상세 화면 : 그 상품의 이름이 보이지 않는다")

    # 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다
    def test_r7_changes_show_on_next_request(self):
        cake = make_category("케이크", "cake")
        main, gangnam = make_store("본점"), make_store("강남점")
        product = make_product("호두 롤", cake, stocks=[(main, 3), (gangnam, 4)], reviews=[4, 4])

        before = by_name(list_rows(self.client))["호두 롤"]
        self.assertEqual((before["stock"], before["rating"]), ("7개", "4.0 (2)"), f"바꾸기 전 : {before}")

        # 본점 재고 3 → 8: 8 + 4 = 12개 / 리뷰 5 하나 더: (4+4+5)/3 = 4.33… → 4.3 (3)
        Stock.objects.filter(store=main, product=product).update(quantity=8)
        Review.objects.create(product=product, rating=5)
        after = by_name(list_rows(self.client))["호두 롤"]
        self.assertEqual((after["stock"], after["rating"]), ("12개", "4.3 (3)"), f"바꾼 뒤 다음 요청 : {after}")

        # 리뷰 하나를 숨기고 재고를 모두 0으로: 품절 / (4+5)/2 = 4.5 (2)
        one_four = Review.objects.filter(product=product, rating=4).order_by("id").first()
        Review.objects.filter(pk=one_four.pk).update(is_hidden=True)
        Stock.objects.filter(product=product).update(quantity=0)
        last = by_name(list_rows(self.client))["호두 롤"]
        self.assertEqual((last["stock"], last["rating"]), ("품절", "4.5 (2)"), f"숨기고 비운 뒤 다음 요청 : {last}")

    # 상품 상세의 별점도 목록과 같게 보인다
    def test_r8_detail_rating_matches_rule(self):
        cake = make_category("케이크", "cake")
        made = {
            "반올림": make_product("반올림", cake, reviews=[4, 4, 5, 4, (1, True)]),
            "리뷰 1개": make_product("리뷰 1개", cake, reviews=[5]),
            "숨김만": make_product("숨김만", cake, reviews=[(5, True)]),
            "리뷰 0개": make_product("리뷰 0개", cake),
        }
        expected = {"반올림": "4.3 (4)", "리뷰 1개": "5.0 (1)", "숨김만": "리뷰 없음", "리뷰 0개": "리뷰 없음"}
        rows = by_name(list_rows(self.client))
        for name, value in expected.items():
            with self.subTest(product=name):
                shown = detail_rating(self.client, made[name].slug)
                self.assertEqual(shown, value, f"{name} 상세 별점 : {shown}")
                self.assertEqual(rows[name]["rating"], shown, f"{name} 목록 {rows[name]['rating']} · 상세 {shown}")

    # 종류 칸에 상품의 종류 이름이 보인다
    def test_r9_category_column_shows_category_name(self):
        cake = make_category("케이크", "cake", display_order=1)
        bread = make_category("식빵·하드빵", "bread", display_order=2)
        make_product("호두 롤", cake)
        make_product("우유 식빵", bread)
        make_product("녹차 롤", cake)

        expected = {"호두 롤": "케이크", "녹차 롤": "케이크", "우유 식빵": "식빵·하드빵"}
        for url, count in [("/products/", 3), ("/products/?category=bread", 1)]:
            rows = by_name(list_rows(self.client, url))
            self.assertEqual(len(rows), count, f"{url} 줄 수 : {len(rows)}개")
            for name, row in rows.items():
                with self.subTest(url=url, product=name):
                    self.assertEqual(row["category"], expected[name], f"{url} {name} 종류 칸 : {row['category']}")
