"""기능 ID · 테스트 ID 검사의 공통 로직. 규칙은 CLAUDE.md 「ID 규칙」 · 「매핑 작성 기준」, 매핑은 notes/FEATURE_MAP.md."""

import ast
import re
from collections import Counter
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2]
MAP_FILE = APP_DIR / "notes" / "FEATURE_MAP.md"
APPS = ("catalog", "reservations")

DOMAIN = r"(?:CATALOG|PRICING|PICKUP|COMMON)"
NUMBER = r"(?!000)\d{3}"
FEATURE_ID = re.compile(rf"F-({DOMAIN})-({NUMBER})")
TEST_ID = re.compile(rf"T-({DOMAIN})-({NUMBER})-(?:FUNC|REG|INT|PERF)-{NUMBER}")
ID_LIKE = re.compile(r"(?<![\w-])[FT]-[A-Za-z0-9_-]+")
# 「테스트 ID → 함수 이름 (경우 → 정답)」. 이름이 겹치면 '파일.클래스.함수'처럼 앞을 붙여 적는다.
TEST_ENTRY = re.compile(r"(\S+)\s*→\s*([\w.]+)\s*\((.*→.*)\)")
FEATURE_LINE = re.compile(r"# 기능:\s*(?P<name>.*?)(?:\s*\((?P<number>[A-Z]+\d*)\))?\s*·\s*(?P<ids>[FT]-.*)")
CASE_LINE = re.compile(r"# 경우:\s*(.*→.*)")

# 주석 두 줄과 매핑 행이 꼭 있어야 하는 테스트 파일. ID 검사 파일(test_N_ids)은 기능 테스트가 아니다.
ID_REQUIRED = re.compile(r"test_\d+_(?:features|problem)|test_smoke")


def read_rows(text):
    """「## 기능」 표의 행: (기능 ID, 기능 이름, [테스트 칸의 항목], 검증 기준 번호 칸)."""
    section = text.split("\n## 기능", 1)[-1].split("\n## ", 1)[0]
    rows = []
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not line.startswith("|") or len(cells) != 5 or cells[0] == "기능 ID" or set(cells[0]) <= {"-"}:
            continue
        rows.append((cells[0], cells[1], [e.strip() for e in cells[3].split("<br>") if e.strip()], cells[4]))
    return rows


def parse_tests(source, module):
    """{'앱.tests.파일.클래스.함수': [함수 바로 위에 이어진 주석 줄]}."""
    tests = {}
    lines = source.splitlines()
    for owner in ast.parse(source).body:
        if not isinstance(owner, ast.ClassDef):
            continue
        for node in owner.body:
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
                continue
            index = min([node.lineno, *(d.lineno for d in node.decorator_list)]) - 2
            comments = []
            while index >= 0 and lines[index].strip().startswith("#"):
                comments.insert(0, lines[index].strip())
                index -= 1
            tests[f"{module}.{owner.name}.{node.name}"] = comments
    return tests


def read_tests():
    tests = {}
    for app in APPS:
        for file in sorted((APP_DIR / app / "tests").glob("test_*.py")):
            tests.update(parse_tests(file.read_text(encoding="utf-8"), f"{app}.tests.{file.stem}"))
    return tests


def duplicates(values):
    return sorted(value for value, count in Counter(values).items() if count > 1)


def check_number(label, name, column):
    """함수 이름 앞의 번호(test_r4_…)와 파일의 문제 번호가 매핑의 「검증 기준 번호」와 같은지 본다."""
    module, function = label.split(".")[2], label.split(".")[-1]
    problem = re.match(r"test_(\d+)_", module)
    if not problem:  # test_smoke: 검증 기준 번호가 없는 공통 테스트
        return [] if column == "—" else [f"{name}: 검증 기준 번호가 없는 테스트인데 매핑에 {column!r}"]
    prefix = re.match(r"test_([a-z]+\d*)_", function)
    expected = f"문제 {problem.group(1)} · {prefix.group(1).upper() if prefix else '?'}"
    return [] if column == expected else [f"{name}: 함수 이름 · 파일의 번호({expected})가 매핑의 {column!r}와 다르다"]


def check(rows, tests, app):
    """매핑의 행과 테스트 주석이 어긋나는 곳. ID는 전부 보고, 테스트 쪽 어긋남은 app의 것만 돌려준다."""
    errors = []
    mapped = {}  # {라벨: (기능 ID, 기능 이름, 테스트 ID, 경우, 검증 기준 번호)}
    map_test_ids = []
    for feature_id, name, entries, column in rows:
        feature = FEATURE_ID.fullmatch(feature_id)
        if not feature:
            errors.append(f"기능 ID 형식이 틀리다: {feature_id}")
        for entry in entries:  # 테스트 칸이 빈 행(아직 테스트가 없는 기능)은 여기서 건너뛴다
            found = TEST_ENTRY.fullmatch(entry)
            if not found:
                errors.append(f"{feature_id}: 테스트 칸의 꼴이 「ID → 이름 (경우 → 정답)」이 아니다: {entry}")
                continue
            test_id, written, case = found.groups()
            map_test_ids.append(test_id)
            test = TEST_ID.fullmatch(test_id)
            if not test:
                errors.append(f"테스트 ID 형식이 틀리다: {test_id}")
            elif feature and test.groups() != feature.groups():
                errors.append(f"{test_id}의 영역 · 번호가 기능 {feature_id}와 다르다")
            labels = [label for label in tests if label == written or label.endswith(f".{written}")]
            if not labels:
                errors.append(f"{test_id}: 매핑의 테스트가 없다: {written}")
            elif len(labels) > 1:
                errors.append(f"{test_id}: 이름이 같은 테스트가 {len(labels)}개다. 파일.클래스.함수로 적는다: {written}")
            else:
                mapped[labels[0]] = (feature_id, name, test_id, case, column)

    errors += [f"매핑에서 기능 ID가 겹친다: {i}" for i in duplicates(row[0] for row in rows)]
    errors += [f"매핑에서 테스트 ID가 겹친다: {i}" for i in duplicates(map_test_ids)]

    comment_test_ids = []
    for label, comments in tests.items():
        feature_lines = [c for c in comments if c.startswith("# 기능:")]
        case_lines = [c for c in comments if c.startswith("# 경우:")]
        ids = [i for line in feature_lines for i in ID_LIKE.findall(line)]
        comment_test_ids += [i for i in ids if i.startswith("T-")]
        if label.split(".")[0] != app:
            continue
        errors += [f"{label}: 주석의 ID 형식이 틀리다: {i}" for i in ids
                   if not (FEATURE_ID.fullmatch(i) or TEST_ID.fullmatch(i))]
        if not (ID_REQUIRED.fullmatch(label.split(".")[2]) or ids or label in mapped):
            continue

        feature = FEATURE_LINE.fullmatch(feature_lines[0]) if len(feature_lines) == 1 else None
        case = CASE_LINE.fullmatch(case_lines[0]) if len(case_lines) == 1 else None
        if not feature:
            errors.append(f"{label}: 「# 기능: 이름 (번호) · F-… · T-…」 줄이 하나 있어야 한다")
        if not case:
            errors.append(f"{label}: 「# 경우: 입력 → 정답」 줄이 하나 있어야 한다")
        if label not in mapped:
            errors.append(f"{label}: 매핑에 없는 테스트다")
            continue
        feature_id, name, test_id, map_case, column = mapped[label]
        errors += check_number(label, label, column)
        if feature:
            if feature["name"] != name:
                errors.append(f"{label}: 주석의 기능 이름이 매핑({feature_id})과 다르다: {feature['name']!r}")
            if ids != [feature_id, test_id]:
                errors.append(f"{label}: 주석의 ID {ids} ≠ 매핑의 {[feature_id, test_id]}")
            number = column.split(" · ")[-1] if column != "—" else None
            if feature["number"] != number:
                errors.append(f"{label}: 주석의 검증 기준 번호 {feature['number']} ≠ 매핑의 {number}")
        if case and case.group(1) != map_case:
            errors.append(f"{label}: 「경우」 줄이 매핑의 괄호 안과 다르다: {case.group(1)!r}")

    errors += [f"테스트 주석에서 테스트 ID가 겹친다: {i}" for i in duplicates(comment_test_ids)]
    return errors


def find_errors(app):
    rows = read_rows(MAP_FILE.read_text(encoding="utf-8"))
    if not rows:
        return ["매핑의 「기능」 표를 읽지 못했다"]
    return check(rows, read_tests(), app)
