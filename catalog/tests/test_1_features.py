"""문제 1 회귀 테스트: 상품 목록에서 고치기 전후에 바뀌면 안 되는 기능.

맞는 값은 업무 규칙(docs/rules-1.md)으로 계산한 값이다. 번호는 harness/CONTRACT-1.md 「지킬 기능」 표를 따른다.
"""

import re

from django.test import TestCase

from catalog.models import Review, Stock
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import by_name, names, read_rows


class ListTestCase(TestCase):
    def setUp(self):
        self.cake = make_category("케이크", "cake", display_order=1)

    def rows(self, url="/products/"):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return read_rows(response.content)

    def cells(self, column):
        """{상품명: 그 칸의 글자}"""
        return {name: row[column] for name, row in by_name(self.rows()).items()}

    def make_rating_products(self):
        """별점 정답 데이터. {상품명: (상품, 규칙으로 계산한 별점 글자)}"""
        data = {
            "올림 케이크": ([4, 4, 5, 4, (1, True)], "4.3 (4)"),  # 17 / 4 = 4.25
            "내림 케이크": ([4] * 19 + [5] * 6, "4.2 (25)"),  # 106 / 25 = 4.24
            "한개 케이크": ([5], "5.0 (1)"),
            "없음 케이크": ([], "리뷰 없음"),
            "숨김 케이크": ([(5, True)], "리뷰 없음"),
        }
        return {
            name: (make_product(name, self.cake, reviews=reviews), expected)
            for name, (reviews, expected) in data.items()
        }


class ListFeatureTest(ListTestCase):
    # 기능: 판매 중인 상품만 목록에 보인다 (R1) · F-CATALOG-001 · T-CATALOG-001-FUNC-001
    # 경우: 판매 중 5개 + 판매 중지 1개 → 5줄만 보이고 판매 중지 상품은 없다
    def test_r1_only_active_products(self):
        for number in range(1, 6):
            make_product(f"판매 {number}", self.cake)
        make_product("중지 상품", self.cake, is_active=False)

        shown = names(self.rows())
        self.assertEqual(shown, [f"판매 {n}" for n in range(1, 6)], f"판매 중 5개 + 중지 1개 → 화면 {len(shown)}줄 {shown}")

    # 기능: 종류 순서대로, 같은 종류 안에서는 상품명 가나다순으로 나열한다 (R2) · F-CATALOG-002 · T-CATALOG-002-FUNC-001
    # 경우: 식빵 「우유 식빵」, 케이크 「호두 롤」 「녹차 롤」 순으로 등록 → 녹차 롤, 호두 롤, 우유 식빵
    def test_r2_category_order_then_name(self):
        bread = make_category("식빵", "bread", display_order=2)
        make_product("우유 식빵", bread)
        make_product("호두 롤", self.cake)
        make_product("녹차 롤", self.cake)

        shown = names(self.rows())
        self.assertEqual(shown, ["녹차 롤", "호두 롤", "우유 식빵"], f"화면 순서 {shown}")

    # 기능: 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다 (R3) · F-CATALOG-003 · T-CATALOG-003-FUNC-001
    # 경우: 재료 3개(호두, 설탕, 달걀) → 「달걀, 설탕, 호두」
    def test_r3_three_ingredients_shows_all(self):
        make_product("세 재료", self.cake, ingredients=["호두", "설탕", "달걀"])

        shown = self.cells("ingredients")["세 재료"]
        self.assertEqual(shown, "달걀, 설탕, 호두", f"재료 3개 → 화면 「{shown}」")

    # 기능: 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다 (R3) · F-CATALOG-003 · T-CATALOG-003-FUNC-002
    # 경우: 재료 4개(호두, 설탕, 밀가루, 달걀) → 「달걀, 밀가루, 설탕 외 1개」
    def test_r3_four_ingredients_shows_one_more(self):
        make_product("네 재료", self.cake, ingredients=["호두", "설탕", "밀가루", "달걀"])

        shown = self.cells("ingredients")["네 재료"]
        self.assertEqual(shown, "달걀, 밀가루, 설탕 외 1개", f"재료 4개 → 화면 「{shown}」")

    # 기능: 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-001
    # 경우: 영업 매장 재고 0개 / 1개 → 「품절」 / 「1개」
    def test_r4_zero_is_soldout_and_one_is_shown(self):
        store = make_store("본점")
        make_product("재고 0", self.cake, stocks=[(store, 0)])
        make_product("재고 1", self.cake, stocks=[(store, 1)])

        shown = self.cells("stock")
        self.assertEqual(shown, {"재고 0": "품절", "재고 1": "1개"}, f"영업 매장 0개 · 1개 → 화면 {shown}")

    # 기능: 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-002
    # 경우: 영업 3·4 + 휴업 10 / 휴업만 5 → 「7개」 / 「품절」
    def test_r4_only_open_stores_are_summed(self):
        main, gangnam = make_store("본점"), make_store("강남점")
        closed = make_store("수원점", is_open=False)
        # 리뷰를 함께 넣어, 재고와 리뷰를 한 번에 JOIN해 합계가 부풀려지는 실수도 잡는다
        make_product("합산", self.cake, stocks=[(main, 3), (gangnam, 4), (closed, 10)], reviews=[4, 5])
        make_product("휴업만", self.cake, stocks=[(closed, 5)])

        shown = self.cells("stock")
        self.assertEqual(shown, {"합산": "7개", "휴업만": "품절"}, f"영업 3+4 · 휴업 10 / 휴업만 5 → 화면 {shown}")

    # 기능: 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다 (R5) · F-CATALOG-005 · T-CATALOG-005-FUNC-001
    # 경우: 4·4·5·4점+숨김 1점 / 4점 19개+5점 6개 / 5점 1개 / 리뷰 0개 / 숨김 리뷰만 1개 → 「4.3 (4)」 / 「4.2 (25)」 / 「5.0 (1)」 / 「리뷰 없음」 / 「리뷰 없음」
    def test_r5_rating_average_and_count(self):
        expected = {name: text for name, (_, text) in self.make_rating_products().items()}

        shown = self.cells("rating")
        wrong = {name: f"{shown.get(name)} (정답 {text})" for name, text in expected.items() if shown.get(name) != text}
        self.assertEqual(wrong, {}, f"별점이 다른 상품 {len(wrong)}개: {wrong}")

    # 기능: 상품명을 누르면 그 상품의 상세 화면으로 간다 (R6) · F-CATALOG-006 · T-CATALOG-006-FUNC-001
    # 경우: slug cake-001 · cake-002 상품명의 링크 → /products/cake-001/ · /products/cake-002/, 상세에 같은 상품명
    def test_r6_name_links_to_detail(self):
        make_product("호두 파운드", self.cake, slug="cake-001")
        make_product("녹차 파운드", self.cake, slug="cake-002")

        links = {name: row["href"] for name, row in by_name(self.rows()).items()}
        self.assertEqual(
            links, {"호두 파운드": "/products/cake-001/", "녹차 파운드": "/products/cake-002/"}, f"화면 링크 {links}"
        )
        self.assertContains(self.client.get(links["호두 파운드"]), '<h1 id="product-name">호두 파운드</h1>', html=True)

    # 기능: 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다 (R7) · F-CATALOG-007 · T-CATALOG-007-FUNC-001
    # 경우: 본점 재고 3개를 8개로 변경(강남점 4개) → 「7개」가 「12개」로
    def test_r7_stock_change_shows_on_next_request(self):
        main, gangnam = make_store("본점"), make_store("강남점")
        product = make_product("재고 변경", self.cake, stocks=[(main, 3), (gangnam, 4)])
        before = self.cells("stock")["재고 변경"]

        Stock.objects.filter(product=product, store=main).update(quantity=8)

        after = self.cells("stock")["재고 변경"]
        self.assertEqual((before, after), ("7개", "12개"), f"본점 3 → 8개: 화면 {before} → {after}")

    # 기능: 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다 (R7) · F-CATALOG-007 · T-CATALOG-007-FUNC-002
    # 경우: 5점 리뷰 1개 추가 → 「리뷰 없음」이 「5.0 (1)」로
    def test_r7_review_change_shows_on_next_request(self):
        product = make_product("리뷰 변경", self.cake)
        before = self.cells("rating")["리뷰 변경"]

        Review.objects.create(product=product, rating=5)

        after = self.cells("rating")["리뷰 변경"]
        self.assertEqual((before, after), ("리뷰 없음", "5.0 (1)"), f"5점 리뷰 추가: 화면 {before} → {after}")

    # 기능: 상품 상세의 별점도 목록과 같게 보인다 (C1) · F-CATALOG-008 · T-CATALOG-008-FUNC-001
    # 경우: R5와 같은 리뷰 데이터의 상세 화면 → 「4.3 (4)」 / 「4.2 (25)」 / 「5.0 (1)」 / 「리뷰 없음」 / 「리뷰 없음」
    def test_c1_detail_rating_matches_rule(self):
        wrong = {}
        for name, (product, expected) in self.make_rating_products().items():
            html = self.client.get(f"/products/{product.slug}/").content.decode("utf-8")
            found = re.search(r"<h2>리뷰\s*<span[^>]*>(.*?)</span>", html, re.S)
            shown = found.group(1).strip() if found else None
            if shown != expected:
                wrong[name] = f"{shown} (정답 {expected})"

        self.assertEqual(wrong, {}, f"상세 별점이 다른 상품 {len(wrong)}개: {wrong}")

    # 기능: 종류를 고르면 그 종류의 상품만 보이고, 없는 종류는 404다 (C2) · F-CATALOG-009 · T-CATALOG-009-FUNC-001
    # 경우: 케이크 1개 · 식빵 1개에서 ?category=bread / none → 식빵 상품만 / 404
    def test_c2_category_filter_and_unknown_category(self):
        bread = make_category("식빵", "bread", display_order=2)
        make_product("호두 롤", self.cake)
        make_product("우유 식빵", bread)

        shown = names(self.rows("/products/?category=bread"))
        self.assertEqual(shown, ["우유 식빵"], f"식빵 선택 → 화면 {shown}")
        status = self.client.get("/products/?category=none").status_code
        self.assertEqual(status, 404, f"없는 종류 → 응답 {status}번")

    # 기능: 목록 제목에 상품 수 「N개」가 보이고, 상품이 없으면 안내 문구가 보인다 (C3) · F-CATALOG-010 · T-CATALOG-010-FUNC-001
    # 경우: 상품 0개 / 판매 중 2개 + 중지 1개 → 「0개」와 안내 문구 / 「2개」
    def test_c3_row_count_and_empty_message(self):
        empty = self.client.get("/products/")
        self.assertContains(empty, '<span class="muted" id="row-count">0개</span>', html=True)
        self.assertContains(empty, "판매 중인 상품이 없습니다.")

        make_product("호두 롤", self.cake)
        make_product("녹차 롤", self.cake)
        make_product("중지 상품", self.cake, is_active=False)

        filled = self.client.get("/products/")
        self.assertContains(filled, '<span class="muted" id="row-count">2개</span>', html=True)
        self.assertNotContains(filled, "판매 중인 상품이 없습니다.")

    # 기능: 정가 · 종류 이름 칸과 골드 회원의 회원가 칸이 보인다 (C4) · F-PRICING-008 · T-PRICING-008-FUNC-001
    # 경우: 정가 4,000원을 일반 / 골드 등급으로 → 「케이크」 「4,000원」에 회원가 칸 없음 / 골드 회원가 「3,600원」
    def test_c4_price_category_and_member_price(self):
        # 4,000원은 10% 할인값이 3,600원으로 딱 떨어진다(절사 방식은 문제 2의 몫)
        make_product("호두 롤", self.cake, price=4000)

        basic = self.rows()[0]
        self.assertEqual((basic["category"], basic["price"]), ("케이크", "4,000원"), f"일반 회원 화면 {basic}")
        self.assertNotIn("member_price", basic, f"일반 회원 화면에 회원가 칸이 있다: {basic}")

        self.client.post("/member/tier/", {"tier": "gold"})

        gold = self.rows()[0]
        self.assertEqual(
            (gold["price"], gold.get("member_price")), ("4,000원", "3,600원"), f"골드 회원 화면 {gold}"
        )
