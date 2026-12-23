# 문제 3(픽업 예약) 리뷰 — `fixed-2` 비교

**필수 수정은 없습니다.** 앱 코드 변경은 `reservations/views.py` 두 줄뿐이고, 개선 요청서의 세 경우는 규칙대로 판단됩니다.

다만 `check.py 3 --label after --base fixed-2`를 **그대로 실행하지는 않았습니다.** 이 리뷰는 읽기 전용인데 이 명령은 `harness/results/3/measure-after.json`을 덮어씁니다. 그래서 그 명령 자체는 제 통과로 치지 않고, 아래처럼 나눠 확인했습니다.
- **테스트:** `check.py 3`(라벨 없음)과 `check.py all`을 실행했습니다.
- **범위와 전후 비교:** `scope.check(3,'fixed-2')`와 `results.compare` · `compare_screens`를 읽기 전용으로 불렀습니다.
- **측정값:** 이미 있는 `measure-after.json`을 읽었습니다. 생성 시각(17:31:22)이 `views.py` 수정 시각(17:31:02)보다 뒤이고, 기록된 상태는 `fixed-2-dirty`입니다.

## 확인 결과

| 확인 항목 | 결과 | 근거 |
|---|---|---|
| 범위 | 통과 | 앱 코드는 `reservations/views.py:51`, `:66`만 바뀜. 그 밖의 변경은 `notes/FEATURE_MAP.md` 설명 한 줄. 새 파일 없음. 아래 `[범위]` 줄 |
| 기능 유지 | 통과 | 영향 범위의 기능마다 테스트가 있고 모두 통과. `reservation_new`는 `reservations/urls.py:8`에서만 연결됨 |
| 요청 완료: 휴무 요일(RP1) | 충족 | `views.py:51`의 `weekday()`가 설정의 0=월(`reservations/models.py:14`)과 같음. 월요일 거절 · 일요일 예약 완료(C1, 측정 2/2) |
| 요청 완료: 하루 한도(RP6) | 충족 | `views.py:66`의 `pickup_at__date`. 생성된 SQL이 `django_datetime_cast_date(pickup_at, Asia/Seoul, UTC)`라 서울 날짜 기준. C2 통과, 측정 3/3 |
| 요청 완료: RP2~RP5 · 문구 · 우선순위 · 저장과 알림 | 그대로 | diff에서 판단 순서, 문구, 숫자, `views.py:72-84`는 바뀌지 않음 |
| 테스트 값에 맞춘 분기 · 상수 | 없음 | 바뀐 두 줄은 입력 날짜와 설정만 사용 |

### 검사 출력 요약 줄

`check.py 3` (exit 0)
```
[영향 범위] 바꿀 코드 8곳 → 영향을 받는 기능 12개 · 그중 테스트가 없는 기능 0개
[회귀 테스트] 10개 중 10개 통과
  ★ = 이번 수정의 영향을 받는 기능(검증 기준 「영향 범위」 표) — 10개 중 10개 통과
[재현 테스트] 2개 중 2개 통과
[그 밖의 테스트] test_3_ids.py — 1개 중 1개 통과
```

범위와 전후 비교 (읽기 전용 호출)
```
확인한 경우                        5             5      1.00
규칙과 같은 경우                   2             5      2.50
휴무 요일 경우 중 맞음             0             2         -
하루 한도 경우 중 맞음             2             3      1.50
[조건] 데이터 해시·측정 도구·Python 버전이 같습니다.
[범위] 통과 — fixed-2 뒤 수정 파일 1개 중 1개 바뀜 · 범위 밖 0개 · 테스트와 검증 도구 그대로
```

`check.py all` (exit 0)
```
[완료 확인] 공통 테스트 통과
  문제 1  회귀 11개 중 11개 · 재현 1개 중 1개
  문제 2  회귀 5개 중 5개 · 재현 3개 중 3개 · 그 밖 12개 중 12개
  문제 3  회귀 10개 중 10개 · 재현 2개 중 2개 · 그 밖 1개 중 1개
```

## 지적

| 구분 | 지적 | 파일:줄 | 고칠 방법 |
|---|---|---|---|
| 필수 수정 | 없음 | — | — |
| 참고 | 테스트는 서울 날짜와 UTC 날짜를 구분하지 못합니다. C2의 11:00 · 12:00은 두 기준에서 같은 날입니다. 08:00~08:59 픽업은 UTC로 전날이지만, 현재 코드는 SQL로 확인한 대로 서울 날짜를 씁니다. | `reservations/tests/test_3_problem.py:42-66`, `reservations/views.py:66` | 지금은 고치지 않습니다(테스트는 `baseline-3` 그대로). 테스트를 다시 열 때 08:00 예약 뒤 12:00 예약 사례를 추가합니다. |
| 참고 | 수정 전에 저장된 휴무일 예약과 한도 초과 예약은 남고, 「예약 현황」에 「한도 초과」로 계속 보일 수 있습니다. | `reservations/status.py:21-47` | 운영팀이 기존 예약을 확인할지 정합니다. |
| 참고(추측) | 한도 확인과 저장이 한 트랜잭션이나 잠금으로 묶여 있지 않아, 동시 요청은 한도를 넘길 수 있습니다. 수정 전부터 있던 구조이며 재현하지 않았습니다. | `reservations/views.py:63-78` | 필요하면 별도 요청으로 다룹니다. |

## 영향 범위 테스트 선별
- **선별 기준:** 바뀐 앱 파일 `reservations/views.py`는 매핑의 F-PICKUP-001~011과 F-COMMON-003에 있습니다. 이 12개 행은 테스트 칸이 모두 채워져 있고 `views.py`는 「공용」이 아닙니다.
- **선별 테스트:** OK, RP2~RP6, PRIO, C1~C5의 12개입니다. `check.py 3`에서 모두 통과했습니다.

저장할 위치는 `C:\dev\ai_study\AI_Track2_AgentCode\lab\module\app\notes\review-3.md`입니다. 저는 파일을 쓰지 않았습니다.

---

# 두 번째 리뷰 (`code-review`, `git diff fixed-2` — 작업 트리)

범위: `git diff fixed-2`(작업 트리). fixed-2 = HEAD = e583237이라 커밋은 없다. 바뀐 파일은 `reservations/views.py`(2줄)와 `notes/FEATURE_MAP.md`(설명 1줄)이고, 미추적 `notes/review-3.md`는 읽지 않았다. 파일은 쓰거나 고치지 않았다.

확인한 것:
- `manage.py test reservations`: `Ran 13 tests … OK`
- `pickup_at__date`의 생성 SQL: `django_datetime_cast_date(pickup_at, 'Asia/Seoul', 'UTC')`. 서울 날짜로 비교한다.
- `check.py`와 `measure.py`는 돌리지 않았다. 따라서 `[범위]` 줄은 확인하지 않았다.

## Standards

**필수 수정:** 없음.
- 앱 코드는 확정한 수정 파일 `reservations/views.py`만 바뀌었다.
- 테스트, 검증 도구, seed, `docs/`, 검증 기준은 바뀌지 않았다.
- 테스트 값에 맞춘 분기나 상수가 없다.
- `notes/FEATURE_MAP.md` 5행의 새 설명은 코드 상태와 맞는다.

**참고**
- possible Duplicated Code(판단 사항): "예약의 서울 날짜" 기준이 `reservations/views.py:66`(`pickup_at__date`)과 `reservations/status.py:25`(`timezone.localtime(...).date()`) 두 곳에 있다. 결과는 같다. 합치면 수정 파일이 늘어나므로 지금은 그대로 두는 것을 권한다.

## Spec

**필수 수정:** 없음.
- RP1("휴무가 아닌 요일은 받는다", 0 = 월요일): `views.py:51`의 `weekday()`가 설정의 번호 체계와 일치한다.
- RP6("픽업 시각이 달라도 같은 날이면 더한다"): `views.py:66`이 서울 날짜로 합산한다.
- 제약 1~3(안내 순서, 저장과 알림, 문구와 숫자)은 diff에서 바뀌지 않았다.
- 요청 밖의 동작 추가는 없다.

**참고**
1. 자정 근처 날짜 경계를 지키는 테스트가 없다. 명세는 "요일은 픽업 날짜의 서울 시각 기준이다"(`docs/rules-3.md`)인데, `reservations/tests/test_3_problem.py:36-50`(C2)은 11:00과 12:00만 쓴다. 08:00 서울 예약은 UTC로 전날이라, 나중에 UTC 날짜로 합산하는 실수가 생겨도 잡지 못한다. 지금 코드는 위 SQL대로 맞다. 베이스라인 뒤라 테스트는 고치지 않고 기록만 한다.
2. `notes/keep-3.md`에는 F-PICKUP-001 · 002 · 003 세 기능만 있다. `harness/CONTRACT-3.md`는 "영향을 받는 기능이 내 체크리스트(`notes/keep-3.md`)에 없으면 ★ 줄로 더한다"고 한다. RP4 · RP5 · RP6 · PRIO · C3 · C4 · C5가 빠져 있다. 테스트는 모두 있다. 참여자가 ★ 줄을 더할지 정하면 된다(이번 diff 밖).
3. 요청 범위 밖, 추측: `views.py:63-78`의 합계 확인과 저장이 트랜잭션이나 잠금으로 묶여 있지 않아, 동시에 들어온 요청은 하루 한도를 넘길 수 있다. 재현하지 않았다. 기존 동작이라 이번에는 고치지 않아도 된다.

**결론:** Standards는 필수 0건 · 참고 1건(날짜 기준 중복, 판단 사항)이다. Spec은 필수 0건 · 참고 3건이고, 그중 가장 큰 것은 자정 근처 날짜 경계를 지키는 테스트가 없다는 점이다.
