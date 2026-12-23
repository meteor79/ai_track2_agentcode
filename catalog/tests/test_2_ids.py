"""catalog 테스트의 ID와 매핑(notes/FEATURE_MAP.md) 검사, 그리고 검사 자체의 테스트."""

from django.test import SimpleTestCase

from catalog.tests.ids import check, find_errors, parse_tests, read_rows

LABEL = "catalog.tests.test_1_features.T.test_r4_open"
FEATURE = "# 기능: 재고 · 리뷰 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-001"
CASE = "# 경우: 영업 3·4 + 휴업 10 → 「7개」"
ENTRY = "T-CATALOG-004-FUNC-001 → test_r4_open (영업 3·4 + 휴업 10 → 「7개」)"


def row(entries=(ENTRY,), feature_id="F-CATALOG-004", name="재고 · 리뷰", column="문제 1 · R4"):
    return (feature_id, name, list(entries), column)


class CatalogIdTest(SimpleTestCase):
    def test_ids_match_feature_map(self):
        errors = find_errors("catalog")
        self.assertEqual(errors, [], "\n" + "\n".join(errors))


class IdRuleTest(SimpleTestCase):
    def assert_caught(self, message, rows=None, comments=(FEATURE, CASE), tests=None):
        errors = check(rows or [row()], tests or {LABEL: list(comments)}, "catalog")
        self.assertTrue(any(message in e for e in errors), f"「{message}」를 못 잡았다: {errors}")

    def test_passes_matching_map_and_comments(self):
        self.assertEqual(check([row()], {LABEL: [FEATURE, CASE]}, "catalog"), [])

    def test_passes_feature_without_tests(self):
        rows = [row(), row((), "F-PICKUP-001", "아직", "문제 3 · OK")]
        self.assertEqual(check(rows, {LABEL: [FEATURE, CASE]}, "catalog"), [])

    def test_passes_smoke_test_without_number(self):
        label = "catalog.tests.test_smoke.T.test_pages_open"
        rows = [row(("T-COMMON-001-FUNC-001 → test_pages_open (/ 열기 → 200)",), "F-COMMON-001", "열린다", "—")]
        comments = ["# 기능: 열린다 · F-COMMON-001 · T-COMMON-001-FUNC-001", "# 경우: / 열기 → 200"]
        self.assertEqual(check(rows, {label: comments}, "catalog"), [])

    def test_passes_other_apps_tests(self):
        self.assertEqual(check([row()], {LABEL: [FEATURE, CASE]}, "reservations"), [])

    def test_catches_missing_comment_lines(self):
        self.assert_caught("「# 경우:", comments=[FEATURE])
        self.assert_caught("「# 기능:", comments=[CASE])
        self.assert_caught("「# 경우:", comments=[FEATURE, "# 경우: 화살표 없음"])

    def test_catches_comment_that_differs_from_map(self):
        self.assert_caught("주석의 ID", comments=[FEATURE.replace("FUNC-001", "FUNC-002"), CASE])
        self.assert_caught("기능 이름", comments=[FEATURE.replace("재고", "별점"), CASE])
        self.assert_caught("검증 기준 번호", comments=[FEATURE.replace("(R4)", "(R5)"), CASE])
        self.assert_caught("「경우」 줄이", comments=[FEATURE, CASE.replace("7개", "8개")])

    def test_catches_function_name_that_differs_from_number(self):
        self.assert_caught("번호(문제 1 · R4)", rows=[row(column="문제 1 · R5")])

    def test_catches_missing_and_unmapped_tests(self):
        other = LABEL.replace("test_r4_open", "test_r4_renamed")
        self.assert_caught("매핑의 테스트가 없다", tests={other: [FEATURE, CASE]})
        self.assert_caught("매핑에 없는 테스트", tests={LABEL: [FEATURE, CASE], other: []})

    def test_catches_ambiguous_name(self):
        other = LABEL.replace("test_1_features", "test_2_features")
        self.assert_caught("이름이 같은 테스트", tests={LABEL: [FEATURE, CASE], other: [FEATURE, CASE]})

    def test_catches_bad_and_duplicate_ids(self):
        self.assert_caught("기능 ID 형식", rows=[row(feature_id="F-STOCK-004")])
        self.assert_caught("테스트 ID 형식", rows=[row((ENTRY.replace("FUNC", "UNIT"),))])
        self.assert_caught("영역 · 번호", rows=[row(feature_id="F-CATALOG-005")])
        self.assert_caught("기능 ID가 겹친다", rows=[row(), row(())])
        self.assert_caught("테스트 ID가 겹친다", rows=[row((ENTRY, ENTRY))])
        self.assert_caught("꼴이", rows=[row(("T-CATALOG-004-FUNC-001 → test_r4_open",))])

    def test_reads_rows_and_comment_block(self):
        text = f"\n## 기능\n| 기능 ID | 기능 | 코드 | 테스트 | 번호 |\n|---|---|---|---|---|\n| F-CATALOG-004 | 재고 · 리뷰 | x | {ENTRY} | 문제 1 · R4 |\n"
        self.assertEqual(read_rows(text), [row()])
        source = f"class T:\n    {FEATURE}\n    {CASE}\n    @dec\n    def test_r4_open(self):\n        pass\n"
        self.assertEqual(parse_tests(source, "catalog.tests.test_1_features"), {LABEL: [FEATURE, CASE]})
