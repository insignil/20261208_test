"""문제 1 상품 목록 — 재현 테스트(고치기 전에는 실패가 정상, 고친 뒤 통과).

번호는 harness/CONTRACT-1.md 「재현 테스트」 표의 번호다.
"""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from catalog.tests.factories import make_category, make_products, make_store
from catalog.tests.pages import read_rows

MAX_QUERIES = 8


class ProductListProblemTest(TestCase):
    def count_queries(self, url="/products/"):
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return len(captured.captured_queries), len(read_rows(response.content))

    # 목록을 여는 쿼리 수가 상품 수와 무관하다
    def test_g1_query_count_independent_of_products(self):
        category = make_category("대량", "bulk", display_order=1)
        stores = [make_store(), make_store(), make_store(is_open=False)]

        make_products(5, category=category, stores=stores)
        small, small_rows = self.count_queries()
        make_products(20, category=category, stores=stores)
        large, large_rows = self.count_queries()

        self.assertEqual((small_rows, large_rows), (5, 25), f"목록 줄 수 : 상품 {small_rows}개 · {large_rows}개")
        message = (f"상품 {small_rows}개 → 쿼리 {small}개, 상품 {large_rows}개 → 쿼리 {large}개"
                   f"({large - small}개 증가, 한도 {MAX_QUERIES}개)")
        self.assertEqual(large - small, 0, message)
        self.assertLessEqual(large, MAX_QUERIES, message)
