"""문제 3 재현 테스트 — 고치기 전에는 실패하고 고친 뒤 통과해야 한다(harness/CONTRACT-3.md 「재현 테스트」).

지금 시각은 2026-12-01(화) 14:00으로 고정한다. 본점은 08:00~20:00, 월요일 휴무.
"""

from django.test import TestCase

from reservations.models import DailyCapacity
from reservations.tests.flow import frozen_now, make_pickup_store, reserve
from reservations.tests.test_3_features import (
    DONE, MSG_OVER, NOW, SLUG, expected_outcome, make_walnut_bread, outcome,
)

MSG_CLOSED = "선택한 날(월요일)은 본점 휴무일입니다."


class PickupProblemTest(TestCase):
    # 기능: 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다 (C1) · F-PICKUP-008 · T-PICKUP-008-REG-001
    # 경우: 월요일 12-07 11:00 / 일요일 12-06 11:00 / 월요일 12-07 19:31 → 「선택한 날(월요일)은 본점 휴무일입니다.」 저장 0건 / 예약 완료 / 영업시간보다 앞선 휴무 안내
    def test_c1_closed_weekday_only_is_rejected(self):
        # Given
        make_walnut_bread()
        store = make_pickup_store()
        for pickup_date, pickup_time, expected in [
            ("2026-12-07", "11:00", MSG_CLOSED),
            ("2026-12-06", "11:00", DONE),
            ("2026-12-07", "19:31", MSG_CLOSED),
        ]:
            with self.subTest(pickup_date=pickup_date, pickup_time=pickup_time):
                # When
                with frozen_now(NOW):
                    seen = outcome(self.client, store, 2, pickup_date, pickup_time)
                # Then
                self.assertEqual(seen, expected_outcome(expected), f"{pickup_date} {pickup_time} → 「{seen[0]}」")

    # 기능: 하루 한도는 시각이 달라도 그날 합계로 센다 (C2) · F-PICKUP-009 · T-PICKUP-009-REG-001
    # 경우: 한도 12, 12-02 11:00에 10개 뒤 12:00에 3개 / 2개, 12-03에 10개 뒤 12-02에 10개 → 「남은 수량 2개」 거절 / 예약 완료 / 예약 완료
    def test_c2_daily_limit_counts_whole_day(self):
        product = make_walnut_bread()
        for name, prior_date, quantity, expected in [
            ("같은날초과", "2026-12-02", 3, MSG_OVER),
            ("같은날딱", "2026-12-02", 2, DONE),
            ("다른날", "2026-12-03", 10, DONE),
        ]:
            with self.subTest(store=name):
                # Given — 행마다 다른 매장이라 앞 행의 예약이 합계에 섞이지 않는다
                store = make_pickup_store(name)
                DailyCapacity.objects.create(store=store, product=product, daily_limit=12)
                with frozen_now(NOW):
                    self.assertTrue(reserve(self.client, store, SLUG, 10, prior_date, "11:00")["ok"])
                    # When
                    seen = outcome(self.client, store, quantity, "2026-12-02", "12:00")
                # Then
                self.assertEqual(seen, expected_outcome(expected), f"12:00 {quantity}개 → 「{seen[0]}」")
