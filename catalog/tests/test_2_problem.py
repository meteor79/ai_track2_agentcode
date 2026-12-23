"""문제 2 재현 테스트: 고치기 전에는 실패가 정상이고, 고친 뒤에는 통과해야 한다.

번호는 harness/CONTRACT-2.md 「재현 테스트」 표를 따른다. G1 · G2는 측정과 같은 잣대(harness)를 쓴다.
"""

from django.test import SimpleTestCase, TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices
from harness.problems.p2_member_price import describe_follow, follow_report, source_report


class MemberPriceProblemTest(TestCase):
    # 기능: 장바구니 단가도 상세 화면의 회원가와 같다 (C1) · F-PRICING-005 · T-PRICING-005-REG-001
    # 경우: 골드, 정가 4,350원 2개 → 장바구니 단가 = 상세 회원가 3,910원, 장바구니 합계 = 주문 금액 7,820원
    @override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 10})
    def test_c1_cart_unit_matches_detail(self):
        # Given
        product = make_product("호두 깜빠뉴", make_category(slug="c1"), price=4350, slug="walnut-campagne")
        # When
        seen = screen_prices(self.client, product.slug, quantity=2, tier="gold")
        # Then
        shown = (seen["cart_unit"], seen["detail"], seen["cart_total"], seen["order_total"])
        self.assertEqual(
            shown, ("3,910원", "3,910원", "7,820원", "7,820원"),
            f"장바구니 단가 {shown[0]} · 상세 {shown[1]} · 장바구니 합계 {shown[2]} · 주문 {shown[3]}",
        )

    # 기능: 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다 (G1) · F-PRICING-006 · T-PRICING-006-REG-001
    # 경우: 테스트 안에서만 할인율 15%, 골드 정가 4,350원 2개 → 다섯 곳 모두 3,690원 · 「골드 회원 15% 할인」
    @override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 15})
    def test_g1_rate_setting_reaches_all_screens(self):
        # Given
        product = make_product("호두 깜빠뉴", make_category(slug="g1"), price=4350, slug="walnut-campagne")
        # When
        report = follow_report(screen_prices(self.client, product.slug, quantity=2, tier="gold"))
        # Then
        self.assertEqual([name for name, (ok, _) in report.items() if not ok], [], describe_follow(report))


class MemberRateSourceTest(SimpleTestCase):
    # 기능: 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다 (G2) · F-PRICING-007 · T-PRICING-007-REG-001
    # 경우: 앱 코드를 읽기 → 설정 참조 1곳, 하드코딩 0곳
    def test_g2_rate_is_read_in_one_place(self):
        # Given: 지금 저장소의 앱 코드
        # When
        found = source_report()
        # Then
        reads, literals = found["setting_reads"], found["literals"]
        self.assertEqual((len(reads), len(literals)), (1, 0), f"설정 참조 {len(reads)}곳 · 하드코딩 {len(literals)}곳")
