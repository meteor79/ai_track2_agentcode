# 문제 2 원인 분석 — 골드 회원 금액이 화면마다 다르다

코드는 고치지 않았다. 아래는 코드를 읽고, 1단계 재현 측정(`harness\measure.py 2 --label repro`)과 맞춰 본 결과다.

## 1. 요청이 지나가는 길

| 화면 | 주소 → 뷰 | 템플릿 | 회원가를 정하는 곳 |
|---|---|---|---|
| 목록 `/products/` | `catalog/urls.py:9` → `views.product_list` | `product_list.html:22` | `templatetags/member.py:16-18` (설정 → 10원 미만 버림) |
| 상세 `/products/<slug>/` | `urls.py:10` → `shop_views.py:14` | `product_detail.html:8-9` | `shop_views.py:17-19` (설정 → 10원 미만 버림, 따로 적음) |
| 장바구니 `/cart/` | `urls.py:12` → `shop_views.py:59` | `cart.html:13-20` | `shop_views.py:68-72` (`× 0.9`, 10원 단위 반올림) |
| 주문 `POST /order/` | `urls.py:15` → `shop_views.py:79` | (저장 후 이동) | `shop_views.py:91-94` (`× 0.9`, 10원 미만 버림) |
| 주문 완료 `/order/<번호>/` | `urls.py:16` → `shop_views.py:104` | `order_complete.html:12-19` | 저장된 값을 보여 줌 |
| 배너(모든 화면) | `base.html:57` | `partials/header_extra.html:11` | 고정 글자 「골드 회원 10% 할인」 |

등급은 세션 `member_tier`에서 읽는다(`context_processors.py:7`, `shop_views.py:16` · `:60` · `:80`). 설정은 `bakery/settings.py:69`, 금액 표시는 `bakery_format.won`.

## 2. 원인

회원가 계산이 네 곳에 따로 적혀 있고 배너는 고정 글자다. 장바구니만 끝자리를 반올림한다.

| 화면 | 계산 (정가 4,350원, 2개) | 화면 값 |
|---|---|---|
| 상세 | 4,350 × 90 // 100 = 3,915 → 3,915 − 3,915 % 10 = 3,910 | 3,910원 |
| 장바구니 | 4,350 × 0.9 = 3915.0 → 10원 단위 `ROUND_HALF_UP` = 3,920, × 2 = 7,840 | 3,920원 / 7,840원 |
| 주문 | int(3915.0) // 10 × 10 = 3,910, × 2 = 7,820 | 7,820원 |

관찰한 두 금액(3,910 · 3,920)과 문의의 7,840 · 7,820이 모두 맞는다. 장바구니가 규칙과 어긋나는 것은 `정가 × 0.9`의 10원 아래 몫이 5원 이상일 때다.

## 3. 할인율을 15%로 바꿀 때 지금 고칠 곳: 4곳

1. `bakery/settings.py:69` (설정)
2. `catalog/shop_views.py:70` (장바구니 `0.9`)
3. `catalog/shop_views.py:92` (주문 `0.9`)
4. `templates/partials/header_extra.html:11` (배너 `10%`)

목록과 상세는 설정을 따른다. 주석의 「10%」(`shop_views.py:69` · `:92`)는 화면에 영향이 없다. 고친 뒤에는 1번 한 곳이어야 한다.

## 4. 고치는 방법 두 가지

| | 방법 1 — `templatetags/member.py`에 모으기 (추천) | 방법 2 — 새 `catalog/pricing.py`에 모으기 |
|---|---|---|
| 내용 | 설정을 읽는 함수 하나와 `member_price`를 두고 상세 · 장바구니 · 주문이 부름. 배너는 새 할인율 필터 사용 | 계산을 `pricing.py`에 두고 필터 · 뷰 · 배너 값이 그것을 부름 |
| 바꾸는 파일 | 3: `templatetags/member.py` · `shop_views.py` · `partials/header_extra.html` | 4: `pricing.py`(새) · `templatetags/member.py` · `shop_views.py` · `header_extra.html` |
| 화면 값(골드 10%) | 3,910 / 7,820, 배너 10% | 같음 |
| 규칙 · 제약 | P1~P4, 설정 참조 1곳, 숫자 직접 적기 0곳. 설정값은 안 바꿈 | 같음 |
| 약점 | 뷰가 템플릿 태그 모듈을 import하고, 계산 규칙이 화면 표시용 모듈에 남음 | 파일이 하나 더 늘고, `pricing.py`를 매핑에 새로 올려야 함 |

**추천: 방법 1.** 규칙과 제약을 지키면서 바꾸는 파일이 적다.

### 지킬 점
- 일반 등급은 정가 그대로 돌려준다. 지금 `member_price`를 그대로 장바구니 · 주문에 쓰면 할인율 0이어도 10원 미만을 버려 P1이 깨진다(예: 2,995원 → 2,990원).
- 설정 접근은 코드 전체에서 한 곳이다(G2). `.py`의 docstring · 템플릿에 `0.9` · `10%` 글자를 남기지 않는다.
- `header_extra.html`은 include되는 조각이라 그 안에서 `{% load member %}`를 해야 한다.
- `ROUND_HALF_UP` · `Decimal` import는 쓰는 곳이 없어지면 지운다.
- 이미 저장된 주문 금액은 다시 계산하지 않는다(`order_complete`는 저장값을 보여 줌).

## 5. 범위
- **수정 파일:** `catalog/templatetags/member.py` · `catalog/shop_views.py` · `templates/partials/header_extra.html`
- **건드리지 않을 파일:** `bakery/settings.py`, `catalog/context_processors.py`, `catalog/views.py`, `catalog/models.py`, `catalog/urls.py`, `catalog/templatetags/bakery_format.py`, `templates/base.html`, `templates/catalog/`, `templates/reservations/`, `reservations/`, migrations, seed
- **함께 영향받는 화면:** 상품 목록(골드 회원가 칸) · 상세 · 장바구니 · 주문 완료 · 머리글 배너가 있는 모든 화면(홈 · 픽업 예약 포함)
- **영향 요약:** 파일 3개를 바꾸면 상품 목록 · 상세 · 장바구니 · 주문의 회원가와 금액, 모든 화면 머리글의 할인 배너가 영향을 받는다.

## 6. 지킬 기능 후보 (`notes/keep-2.md`에는 P1만 있다)
1. ★ F-PRICING-001 일반 등급에는 모든 화면에서 정가가 보인다
2. ★ F-PRICING-002 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다
3. ★ F-PRICING-003 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다
4. ★ F-PRICING-004 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다
5. F-PRICING-008 정가 · 종류 이름 칸과 골드 회원의 회원가 칸이 보인다 (문제 1 C4)
6. 상세 화면이 열리고 별점 · 상품명이 보인다 (F-CATALOG-006 · 008, F-COMMON-001)
