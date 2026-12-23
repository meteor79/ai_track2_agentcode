"""reservations 테스트의 ID와 매핑(notes/FEATURE_MAP.md) 검사."""

from django.test import SimpleTestCase

from catalog.tests.ids import find_errors


class ReservationIdTest(SimpleTestCase):
    def test_ids_match_feature_map(self):
        errors = find_errors("reservations")
        self.assertEqual(errors, [], "\n" + "\n".join(errors))
