"""문제 1 재현 테스트: 목록을 여는 쿼리 수가 상품 수를 따라 늘어난다(고치기 전에는 실패가 정상)."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from catalog.tests.factories import make_category, make_products, make_store
from catalog.tests.pages import read_rows


class ListQueryCountTest(TestCase):
    def count_queries(self, expected_rows):
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get("/products/")
        self.assertEqual(len(read_rows(response.content)), expected_rows)
        return len(captured.captured_queries)

    # 기능: 목록을 여는 쿼리 수가 상품 수와 무관하다 (G1) · F-CATALOG-011 · T-CATALOG-011-REG-001
    # 경우: 상품 5개일 때와 25개일 때 /products/ 열기 → 쿼리 수가 같고 8개 이하
    def test_g1_query_count_does_not_grow_with_products(self):
        category = make_category("대량", "bulk", display_order=1)
        stores = [make_store(), make_store(), make_store(is_open=False)]
        make_products(5, category=category, stores=stores)
        small = self.count_queries(5)

        make_products(20, category=category, stores=stores)
        large = self.count_queries(25)

        message = f"상품 5개 → 쿼리 {small}개, 상품 25개 → 쿼리 {large}개({large - small}개 증가)"
        self.assertEqual(small, large, message)
        self.assertLessEqual(large, 8, message)
