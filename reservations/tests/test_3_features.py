"""문제 3 회귀 테스트 — 고치기 전후에 모두 통과해야 하는 픽업 예약 기능(harness/CONTRACT-3.md 「지킬 기능」).

지금 시각은 2026-12-01(화) 14:00으로 고정한다. 휴무 요일 판단(재현 테스트 C1)이 걸린 날은 그 판단까지 가지 않는 경우에만 쓴다.
"""

import re

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"
SLUG = "walnut-campagne"
DONE = "예약 완료"
MSG_QUANTITY = "한 번에 1~10개까지 예약할 수 있습니다."
MSG_DAYS = "픽업은 오늘부터 7일 이내로만 예약할 수 있습니다."
MSG_HOURS = "픽업 시각은 08:00~19:30 사이여야 합니다."
MSG_LEAD = "픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다."
MSG_OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


def make_walnut_bread():
    return make_product("호두 깜빠뉴", make_category("빵", "bread"), slug=SLUG)


def outcome(client, store, quantity, pickup_date, pickup_time):
    """화면에 예약을 보내고 (결과 문구, 늘어난 예약 수, 늘어난 알림 수)를 돌려준다. 받으면 문구는 「예약 완료」."""
    before = saved_counts()
    result = reserve(client, store, SLUG, quantity, pickup_date, pickup_time)
    after = saved_counts()
    return (
        DONE if result["ok"] else result["message"],
        after["reservations"] - before["reservations"],
        after["notifications"] - before["notifications"],
    )


def expected_outcome(message):
    saved = 1 if message == DONE else 0
    return (message, saved, saved)


def status_rows(response):
    """「예약 현황」 표의 행마다 칸 글자 목록."""
    table = response.content.decode("utf-8").split('id="reservation-status"', 1)[1].split("</table>", 1)[0]
    rows = []
    for row in re.findall(r"<tr>(.*?)</tr>", table, flags=re.S):
        cells = [" ".join(re.sub(r"<[^>]+>", "", cell).split()) for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S)]
        if cells:
            rows.append(cells)
    return rows


class PickupFeatureTest(TestCase):
    # 기능: 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다 (OK) · F-PICKUP-001 · T-PICKUP-001-FUNC-001
    # 경우: 수요일 11:00, 2개 → 「예약 완료」 · 예약 1건 · 알림 1건
    def test_ok_accepts_and_saves_reservation_and_notification(self):
        for pickup_date, pickup_time, quantity in [("2026-12-02", "11:00", 2)]:
            with self.subTest(pickup_date=pickup_date, pickup_time=pickup_time):
                # Given
                make_walnut_bread()
                store = make_pickup_store()
                # When
                with frozen_now(NOW):
                    result = reserve(self.client, store, SLUG, quantity, pickup_date, pickup_time)
                # Then
                self.assertRegex(result["message"], r"^예약 완료: 확인 번호 P\d{5}$")
                self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})

    # 기능: 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다 (RP2) · F-PICKUP-002 · T-PICKUP-002-FUNC-001
    # 경우: 19:30 / 19:31 / 08:00 / 07:59 → 예약 완료 / 「픽업 시각은 08:00~19:30 사이여야 합니다.」 / 예약 완료 / 같은 안내로 거절
    def test_rp2_pickup_time_within_opening_hours(self):
        # Given
        make_walnut_bread()
        store = make_pickup_store()
        for pickup_time, expected in [("19:30", DONE), ("19:31", MSG_HOURS), ("08:00", DONE), ("07:59", MSG_HOURS)]:
            with self.subTest(pickup_time=pickup_time):
                # When
                with frozen_now(NOW):
                    seen = outcome(self.client, store, 2, "2026-12-02", pickup_time)
                # Then
                self.assertEqual(seen, expected_outcome(expected), f"{pickup_time} → 「{seen[0]}」")

    # 기능: 픽업은 지금부터 2시간 뒤부터 받는다 (RP3) · F-PICKUP-003 · T-PICKUP-003-FUNC-001
    # 경우: 지금이 14:00일 때 16:00 / 15:59 → 예약 완료 / 「픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다.」
    def test_rp3_pickup_needs_two_hours_lead(self):
        # Given
        make_walnut_bread()
        store = make_pickup_store()
        for pickup_time, expected in [("16:00", DONE), ("15:59", MSG_LEAD)]:
            with self.subTest(pickup_time=pickup_time):
                # When
                with frozen_now(NOW):
                    seen = outcome(self.client, store, 2, "2026-12-01", pickup_time)
                # Then
                self.assertEqual(seen, expected_outcome(expected), f"{pickup_time} → 「{seen[0]}」")

    # 기능: 픽업 날짜는 오늘부터 7일 이내만 받는다 (RP4) · F-PICKUP-004 · T-PICKUP-004-FUNC-001
    # 경우: 지금이 12-01일 때 12-01 16:00 / 12-08 11:00 / 12-09 11:00 / 11-30 11:00 → 예약 완료 / 예약 완료 / 「픽업은 오늘부터 7일 이내로만 예약할 수 있습니다.」 / 같은 안내로 거절
    def test_rp4_pickup_date_within_seven_days(self):
        # Given
        make_walnut_bread()
        store = make_pickup_store()
        for pickup_date, pickup_time, expected in [
            ("2026-12-01", "16:00", DONE),
            ("2026-12-08", "11:00", DONE),
            ("2026-12-09", "11:00", MSG_DAYS),
            ("2026-11-30", "11:00", MSG_DAYS),
        ]:
            with self.subTest(pickup_date=pickup_date):
                # When
                with frozen_now(NOW):
                    seen = outcome(self.client, store, 2, pickup_date, pickup_time)
                # Then
                self.assertEqual(seen, expected_outcome(expected), f"{pickup_date} → 「{seen[0]}」")

    # 기능: 한 번에 1~10개만 받는다 (RP5) · F-PICKUP-005 · T-PICKUP-005-FUNC-001
    # 경우: 1개 / 10개 / 0개 / 11개 → 예약 완료 / 예약 완료 / 「한 번에 1~10개까지 예약할 수 있습니다.」 / 같은 안내로 거절
    def test_rp5_quantity_between_one_and_ten(self):
        # Given
        make_walnut_bread()
        store = make_pickup_store()
        for quantity, expected in [(1, DONE), (10, DONE), (0, MSG_QUANTITY), (11, MSG_QUANTITY)]:
            with self.subTest(quantity=quantity):
                # When
                with frozen_now(NOW):
                    seen = outcome(self.client, store, quantity, "2026-12-02", "11:00")
                # Then
                self.assertEqual(seen, expected_outcome(expected), f"{quantity}개 → 「{seen[0]}」")

    # 기능: 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다 (RP6) · F-PICKUP-006 · T-PICKUP-006-FUNC-001
    # 경우: 같은 12:00에 한도 12(이미 10)에 2개 / 3개, 한도 없는 상품(기본 20, 이미 18)에 2개 / 3개 → 예약 완료 / 「남은 수량 2개」 거절 / 예약 완료 / 「남은 수량 2개」 거절
    def test_rp6_same_time_reservations_over_daily_limit(self):
        product = make_walnut_bread()
        for name, limit, prior, quantity, expected in [
            ("한도딱", 12, [10], 2, DONE),
            ("한도초과", 12, [10], 3, MSG_OVER),
            ("기본딱", None, [10, 8], 2, DONE),
            ("기본초과", None, [10, 8], 3, MSG_OVER),
        ]:
            with self.subTest(store=name):
                # Given — 행마다 다른 매장이라 앞 행의 예약이 합계에 섞이지 않는다
                store = make_pickup_store(name)
                if limit:
                    DailyCapacity.objects.create(store=store, product=product, daily_limit=limit)
                with frozen_now(NOW):
                    for count in prior:
                        self.assertTrue(reserve(self.client, store, SLUG, count, "2026-12-02", "12:00")["ok"])
                    # When
                    seen = outcome(self.client, store, quantity, "2026-12-02", "12:00")
                # Then
                self.assertEqual(seen, expected_outcome(expected), f"{name} {quantity}개 → 「{seen[0]}」")

    # 기능: 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다 (PRIO) · F-PICKUP-007 · T-PICKUP-007-FUNC-001
    # 경우: 수량+날짜 / 날짜+영업시간 / 수량+휴무 / 날짜+휴무 / 영업시간+2시간 / 2시간+한도 / 영업시간+한도를 함께 어김 → 수량 / 날짜 / 수량 / 날짜 / 영업시간 / 2시간 / 영업시간 안내 하나만
    def test_prio_shows_only_highest_priority_message(self):
        # Given — 한도 1개라서 2개를 예약하면 한도(RP6)도 어긴다
        product = make_walnut_bread()
        store = make_pickup_store()
        DailyCapacity.objects.create(store=store, product=product, daily_limit=1)
        for broken, quantity, pickup_date, pickup_time, expected in [
            ("수량+날짜", 11, "2026-12-09", "11:00", MSG_QUANTITY),
            ("날짜+영업시간", 2, "2026-12-09", "07:00", MSG_DAYS),
            ("수량+휴무", 11, "2026-12-07", "11:00", MSG_QUANTITY),
            ("날짜+휴무", 2, "2026-12-14", "11:00", MSG_DAYS),
            ("영업시간+2시간", 1, "2026-12-01", "07:00", MSG_HOURS),
            ("2시간+한도", 2, "2026-12-01", "15:00", MSG_LEAD),
            ("영업시간+한도", 2, "2026-12-02", "07:00", MSG_HOURS),
        ]:
            with self.subTest(broken=broken):
                # When
                with frozen_now(NOW):
                    seen = outcome(self.client, store, quantity, pickup_date, pickup_time)
                # Then
                self.assertEqual(seen, expected_outcome(expected), f"{broken} → 「{seen[0]}」")

    # 기능: 픽업 예약 화면이 열리고 내일 11:00 · 1개가 채워져 있다 (C3) · F-COMMON-003 · T-COMMON-003-FUNC-001
    # 경우: 지금이 12-01 14:00일 때 화면 열기 → 픽업 날짜 2026-12-02 · 시각 11:00 · 수량 1
    def test_c3_pickup_form_opens_with_defaults(self):
        # Given
        make_walnut_bread()
        make_pickup_store()
        # When
        with frozen_now(NOW):
            response = self.client.get("/reservations/new/")
        # Then
        self.assertContains(response, 'id="pickup_date" value="2026-12-02"')
        self.assertContains(response, 'id="pickup_time" value="11:00"')
        self.assertContains(response, 'id="quantity" value="1"')

    # 기능: 입력이 잘못되면 「입력을 확인해 주세요」 안내가 보인다 (C4) · F-PICKUP-010 · T-PICKUP-010-FUNC-001
    # 경우: 수량 「두개」 / 날짜 2026-13-01 / 빈 시각 / 없는 상품 → 「입력을 확인해 주세요」 안내 · 저장 0건
    def test_c4_invalid_input_shows_check_message(self):
        # Given
        make_walnut_bread()
        store = make_pickup_store()
        for slug, quantity, pickup_date, pickup_time in [
            (SLUG, "두개", "2026-12-02", "11:00"),
            (SLUG, 2, "2026-13-01", "11:00"),
            (SLUG, 2, "2026-12-02", ""),
            ("no-such-bread", 2, "2026-12-02", "11:00"),
        ]:
            with self.subTest(slug=slug, quantity=quantity, pickup_date=pickup_date, pickup_time=pickup_time):
                # When
                with frozen_now(NOW):
                    result = reserve(self.client, store, slug, quantity, pickup_date, pickup_time)
                # Then
                self.assertIn("입력을 확인해 주세요", result["message"])
                self.assertEqual(saved_counts(), {"reservations": 0, "notifications": 0})

    # 기능: 화면 아래 「예약 현황」 표가 보인다 (C5) · F-PICKUP-011 · T-PICKUP-011-FUNC-001
    # 경우: 2개+3개 예약 뒤 화면 열기 / 예약 완료 / 거절 / 입력 오류, 한도 12에 12개 / 13개 저장 → 합계 5개 · 7개 · 5개 · 5개에 「정상」, 12개 「정상」 / 13개 「한도 초과」
    def test_c5_status_table_under_the_form(self):
        product = make_walnut_bread()
        form = {"product": SLUG, "quantity": 2, "pickup_date": "2026-12-02", "pickup_time": "11:00"}
        for name, send, total in [
            ("화면열기", None, "5개"),
            ("예약완료", {}, "7개"),
            ("거절", {"quantity": 11}, "5개"),
            ("입력오류", {"quantity": "두개"}, "5개"),
        ]:
            with self.subTest(screen=name):
                # Given
                Reservation.objects.all().delete()
                store = make_pickup_store(name)
                with frozen_now(NOW):
                    for count in (2, 3):
                        reserve(self.client, store, SLUG, count, "2026-12-02", "11:00")
                    # When
                    if send is None:
                        response = self.client.get("/reservations/new/")
                    else:
                        response = self.client.post("/reservations/new/", {**form, "store": store.pk, **send})
                # Then
                rows = [["12-02(수)", f"{name} (08:00~20:00, 월요일 휴무)", "호두 깜빠뉴", total, "20개", "정상"]]
                self.assertEqual(status_rows(response), rows)
        for name, quantity, state in [("한도까지", 12, "정상"), ("한도넘음", 13, "한도 초과")]:
            with self.subTest(saved=quantity):
                # Given — 화면으로는 넘겨 저장할 수 없어서 저장된 예약을 직접 만든다
                Reservation.objects.all().delete()
                store = make_pickup_store(name)
                DailyCapacity.objects.create(store=store, product=product, daily_limit=12)
                Reservation.objects.create(store=store, product=product, quantity=quantity,
                                           pickup_at=at("2026-12-02 11:00"), created_at=at(NOW))
                # When
                with frozen_now(NOW):
                    response = self.client.get("/reservations/new/")
                # Then
                self.assertEqual(status_rows(response)[0][3:], [f"{quantity}개", "12개", state])
