"""문제 2 회귀 테스트: 회원가에서 고치기 전후에 바뀌면 안 되는 기능.

맞는 값은 업무 규칙(docs/rules-2.md)으로 계산한 값이다. 번호는 harness/CONTRACT-2.md 「지킬 기능」 표를 따른다.
골드 4,350원의 장바구니 금액은 지금 틀린 알려진 버그라 여기서 보지 않는다(재현 C1이 본다).
"""

import re

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import _rows, _text, screen_prices, set_tier


@override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 10})
class MemberPriceFeatureTest(TestCase):
    # 기능: 일반 등급에는 모든 화면에서 정가가 보인다 (P1) · F-PRICING-001 · T-PRICING-001-FUNC-001
    # 경우: 일반 4,350원 / 골드 4,350원 / 일반 2,995원 3개 → 4,350원 / 3,910원 / 단가 2,995원 · 줄 금액 8,985원 · 배너 없음
    def test_p1_basic_sees_list_price(self):
        cases = [
            ("basic", 4350, 2, {"list": "4,350원", "detail": "4,350원", "cart_unit": "4,350원",
                                "order_unit": "4,350원", "banner": ""}),
            # 골드의 장바구니 칸은 C1이 본다
            ("gold", 4350, 2, {"list": "3,910원", "detail": "3,910원", "order_unit": "3,910원"}),
            ("basic", 2995, 3, {"list": "2,995원", "detail": "2,995원", "cart_unit": "2,995원",
                                "cart_line": "8,985원", "cart_total": "8,985원", "order_unit": "2,995원",
                                "order_total": "8,985원", "banner": ""}),
        ]
        for tier, price, quantity, expected in cases:
            with self.subTest(tier=tier, price=price):
                # Given
                key = f"p1-{tier}-{price}"
                product = make_product(f"빵 {key}", make_category(slug=key), price=price, slug=key)
                # When
                seen = screen_prices(self.client, product.slug, quantity=quantity, tier=tier)
                # Then
                self.assertEqual({name: seen[name] for name in expected}, expected)

    # 기능: 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다 (P2) · F-PRICING-002 · T-PRICING-002-FUNC-001
    # 경우: 정가 4,350원 / 5,000원 → 3,910원 / 4,500원
    def test_p2_gold_price_is_floored(self):
        cases = [
            # 버릴 끝자리가 있는 4,350원의 장바구니 칸은 C1이 본다
            (4350, "3,910원", ("list", "detail", "order_unit")),
            (5000, "4,500원", ("list", "detail", "cart_unit", "order_unit")),
        ]
        for price, expected, screens in cases:
            with self.subTest(price=price):
                # Given
                product = make_product(f"빵 {price}", make_category(slug=f"p2-{price}"), price=price)
                # When
                seen = screen_prices(self.client, product.slug, tier="gold")
                # Then
                self.assertEqual({name: seen[name] for name in screens}, dict.fromkeys(screens, expected))

    # 기능: 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다 (P3) · F-PRICING-003 · T-PRICING-003-FUNC-001
    # 경우: 골드 3,910원 2개 / 3,910원 2개 + 4,500원 1개 → 줄 금액 7,820원 / 주문 금액 12,320원
    def test_p3_line_and_total_amounts(self):
        def number(text):
            return int(re.sub(r"\D", "", text))

        cases = [
            # [(정가, 수량, 골드 줄 금액)], 골드 주문 금액
            ([(4350, 2, "7,820원")], "7,820원"),
            ([(4350, 2, "7,820원"), (5000, 1, "4,500원")], "12,320원"),
        ]
        for row, (items, expected_total) in enumerate(cases):
            with self.subTest(total=expected_total):
                # Given
                category = make_category(slug=f"p3-{row}")
                quantities, expected_lines = {}, {}
                for price, quantity, line_total in items:
                    product = make_product(f"빵 {row}-{price}", category, price=price)
                    quantities[product.slug], expected_lines[product.slug] = quantity, line_total
                set_tier(self.client, "gold")
                self.client.post("/cart/clear/")

                # When
                for slug, quantity in quantities.items():
                    self.client.post(f"/cart/add/{slug}/", {"quantity": quantity})
                cart = self.client.get("/cart/").content.decode("utf-8")
                order = self.client.post("/order/", follow=True).content.decode("utf-8")

                # Then: 장바구니는 보이는 단가로 관계만 본다(단가 값은 P2 · C1)
                cart_rows = _rows(cart, "data-line")
                self.assertEqual(
                    {r["slug"]: number(r["line_total"]) for r in cart_rows},
                    {r["slug"]: number(r["unit_price"]) * quantities[r["slug"]] for r in cart_rows},
                )
                self.assertEqual({r["slug"] for r in cart_rows}, set(quantities))
                self.assertEqual(number(_text(cart, "cart-total")), sum(number(r["line_total"]) for r in cart_rows))
                self.assertEqual({r["slug"]: r["line_total"] for r in _rows(order, "data-line")}, expected_lines)
                self.assertEqual(_text(order, "order-total"), expected_total)

    # 기능: 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다 (P4) · F-PRICING-004 · T-PRICING-004-FUNC-001
    # 경우: 할인율 10%인 골드 등급 → 「골드 회원 10% 할인」
    def test_p4_banner_shows_applied_rate(self):
        # Given
        product = make_product("배너 빵", make_category(slug="p4"), price=4350)
        set_tier(self.client, "gold")

        # When
        screens = {path: self.client.get(path) for path in
                   ("/", "/products/", f"/products/{product.slug}/", "/reservations/new/")}
        self.client.post(f"/cart/add/{product.slug}/", {"quantity": 1})
        screens["/cart/"] = self.client.get("/cart/")
        screens["주문 완료"] = self.client.post("/order/", follow=True)

        # Then
        for screen, response in screens.items():
            with self.subTest(screen=screen):
                self.assertEqual(_text(response.content.decode("utf-8"), "member-banner"), "골드 회원 10% 할인")

    # 기능: 머리글에서 회원 등급을 바꾼다 (C2) · F-COMMON-002 · T-COMMON-002-FUNC-001
    # 경우: 머리글에서 골드 / 일반 선택 → 골드가 선택되고 「골드 회원 10% 할인」 / 일반이 선택되고 배너 없음
    def test_c2_tier_choice_from_header(self):
        cases = [("gold", "골드", "골드 회원 10% 할인"), ("basic", "일반", "")]
        for tier, label, banner in cases:  # 골드를 고른 뒤 일반으로 되돌린다
            with self.subTest(tier=tier):
                # Given: 등급 선택 말고는 데이터가 필요 없다
                # When
                set_tier(self.client, tier)
                response = self.client.get("/")
                # Then
                self.assertContains(response, f'<option value="{tier}" selected>{label}</option>', html=True)
                self.assertEqual(_text(response.content.decode("utf-8"), "member-banner"), banner)
