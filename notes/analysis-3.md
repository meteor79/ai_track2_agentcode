# 문제 3 원인 분석 — 받으면 안 되는 픽업 예약이 들어온다

## 결론
서로 다른 원인 두 개다. 둘 다 `reservations/views.py:reservation_new` 안에 있다. 추천안은 이 파일의 두 줄을 고친다. 코드는 고치지 않았다.

## 요청 주소부터 따라간 길
| 단계 | 하는 일 | 파일:줄 |
|---|---|---|
| URL | `/reservations/` 를 reservations 앱에 연결 | `bakery/urls.py:5` |
| URL | `new/` → `reservation_new` | `reservations/urls.py:8` |
| 뷰 | 영업 매장 · 판매 상품을 읽고, GET이면 기본값과 화면 | `reservations/views.py:20-27` |
| 뷰 | 입력 해석(실패하면 400 안내) | `views.py:30-39` |
| 뷰 | 지금 · 픽업 일시(서울 시각), 매장 픽업 설정 | `views.py:41-43` |
| 뷰 | RP5 → RP4 → RP1 → RP2 → RP3 → RP6 순서로 판단 | `views.py:47-70` |
| 뷰 | 거절이면 안내만, 아니면 예약 1건 · 알림 1건 저장 | `views.py:72-83` |
| 템플릿 | `new.html` 또는 `done.html`, 둘 다 `_status.html` 포함 | `views.py:75`, `84` |
| 표 | 예약을 서울 날짜 · 매장 · 상품별로 합산(표시 전용) | `reservations/status.py:21-40` |
| 모델 | `closed_weekday` 0=월 … 6=일 | `reservations/models.py:14` |

## 원인
### ① 휴무 요일 (`views.py:51`)
`int(pickup_date.strftime("%w"))`는 0=일 … 6=토인데 설정 `closed_weekday`는 0=월 … 6=일이다. 문구는 설정값으로 만든다(`views.py:52`).

### ② 하루 한도 (`views.py:66`)
`filter(..., pickup_at=pickup_at)`는 날짜와 시각이 모두 같은 예약만 더한다. RP6은 그날 하루의 합계다.

## 관찰한 결과와 대조 (본점: 휴무 0, 호두 깜빠뉴 한도 12)
| 관찰 | 코드대로 계산 | 일치 |
|---|---|---|
| 월요일(12-07) 예약이 받아짐 | `%w`=1 ≠ 0 → 통과, 이후 규칙도 통과 → 예약 완료 | 예 |
| 일요일(12-06)이 「월요일 휴무」로 거절 | `%w`=0 == 0 → `WEEKDAYS[0]`="월" | 예 |
| 시각만 바꾸면 20개까지 받아짐 | 11:00 10개 뒤 12:00 10개: 합산 0 + 10 ≤ 12 → 받음, 합계 20 | 예 |

측정 기록(`harness/results/3/measure-repro.json`): 규칙과 같은 경우 2/5. 월요일 · 일요일 · 「10개 뒤 다른 시각 3개」가 다르고, 위 코드 계산과 같다.

## 한 원인인가
아니다. 읽는 줄(51 / 66)과 데이터(매장 휴무 설정 / 예약 합계)가 다르고, 한쪽을 고쳐도 다른 쪽 증상은 남는다.
「예약 현황」 표는 `weekday()`와 서울 날짜 합산을 써서(`status.py:25-36`) 두 버그가 없다. 그래서 표에는 「한도 초과」가 보인다.

## 고칠 방법 비교
| | A. 뷰의 두 줄 (추천) | B. 날짜 합계 함수를 `status.py`에 두고 뷰가 사용 |
|---|---|---|
| 내용 | `pickup_date.weekday()`, `pickup_at__date=pickup_date` | 요일은 A와 같고, 합계를 새 함수로 옮김 |
| 바꾸는 파일 | `reservations/views.py` | `reservations/views.py` · `reservations/status.py` |
| 화면 값 | 규칙대로 | 규칙대로 |
| 규칙 · 제약 | 지킴(순서 · 문구 · 숫자 · 저장 그대로) | 지킴 |
| 약점 | 날짜별 합산이 뷰와 표에 따로 있음 | 파일이 늘고, 「판단은 뷰에서」라는 `status.py` 설명과 어긋남 |

설정의 요일 번호를 `%w`에 맞추는 방법은 seed(고치지 않는 파일) · 모델 · 표의 표시까지 바꿔야 해서 뺐다.

## 범위
- 수정 파일: `reservations/views.py`
- 건드리지 않을 파일: `reservations/models.py` · `status.py` · `urls.py` · `migrations/` · `seeding.py` · `tests/flow.py`, `templates/reservations/`, `bakery/`, `catalog/`, `templates/catalog/`
- 함께 영향받는 화면: 다른 주소의 화면 없음. 같은 화면에서 모든 매장의 휴무 판단이 달라진다(예: 강남점은 토요일 거절 → 일요일 거절).
- 지킬 기능 후보: OK · RP2 · RP3 · RP4 · RP5 · RP6 · PRIO, 그리고 검증 기준에 없는 것 — 화면 열림과 기본값, 입력 오류 안내, 「예약 현황」 표. `notes/keep-3.md`에 없는 것은 테스트로 지켜야 한다.

## 한계
- 이미 저장된 한도 초과 · 휴무일 예약은 고쳐도 남는다. 표의 「한도 초과」도 그대로다.
- (추측) 합계 확인과 저장이 한 트랜잭션 · 잠금이 아니어서(`views.py:65-78`) 동시에 들어온 요청은 한도를 넘길 수 있다. 재현하지 않았고 이번 요청 범위 밖이다.
- (추측) `pickup_at__date`는 Django가 현재 시간대(`TIME_ZONE="Asia/Seoul"`, `USE_TZ`) 날짜로 비교한다고 보고 제안했다. 코드를 고쳐 실행해 확인하지는 않았다.
