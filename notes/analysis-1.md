# 문제 1 원인 분석 — 상품 목록이 점점 느려진다

코드는 고치지 않았다. 아래는 코드를 읽고, 1단계 측정값(`harness/results/1/measure-repro.json`)과 맞춰 본 결과다.

## 1. 요청이 지나가는 길

| 순서 | 위치 | 하는 일 | 쿼리 |
|---|---|---|---|
| 주소 | `bakery/urls.py:4` → `catalog/urls.py:9` | `/products/` → `views.product_list` | — |
| 뷰 | `catalog/views.py:29` | 판매 중 상품 queryset(아직 실행 전). `select_related` · `prefetch_related` 없음 | — |
| 뷰 | `catalog/views.py:33` | 종류를 골랐으면 그 종류를 찾음 | 1 (종류 선택 때만) |
| 템플릿 | `product_list.html:5` | `products\|length`에서 상품 목록 실행(17줄 반복은 같은 결과를 씀) | 1 |
| 템플릿 | `product_list.html:8` | 종류 필터(`category_nav`, `views.py:11`) | 1 |
| 템플릿 → 모델 | `product_list.html:20` → `models.py:43` | 종류 이름 `product.category.name` | **상품마다 1** |
| 템플릿 → 모델 | `product_list.html:23` → `models.py:54` | 재료 `ingredient_names` | **상품마다 1** |
| 템플릿 → 모델 | `product_list.html:24` → `models.py:62` | 재고 `stock_total` (`with`로 한 번만 부름) | **상품마다 1** |
| 템플릿 → 모델 | `product_list.html:27` → `models.py:68` | 별점 `rating_summary`를 **두 번** 부름(`class` 조건 + 글자) | **상품마다 2** |

회원가 칸(`product_list.html:22`)은 계산만 하고 쿼리를 내지 않는다.

## 2. 원인

상품 한 줄을 그릴 때마다 DB를 5번 다시 읽는다(N+1 쿼리). 뷰가 상품만 읽어 오고, 그 상품의 종류 · 재료 · 재고 · 리뷰는 템플릿이 모델을 부를 때 한 상품씩 읽는다.

| 화면 | 코드로 계산한 쿼리 수 | 측정값 |
|---|---|---|
| 케이크(20개) | 5 × 20 + 3 = 103 | 103 |
| 식빵·하드빵(120개) | 5 × 120 + 3 = 603 | 603 |
| 전체(600개) | 5 × 600 + 2 = 3,002 | 3,002 |

세 화면 모두 맞는다. 시간이 쿼리 수를 따라 늘어난 것(126.9 → 685.8 → 3,494.6ms)은 측정값이지만, 그 시간 중 쿼리가 차지하는 몫은 따로 재지 않았다(추측: 대부분).

## 3. 고치는 방법 두 가지

| | 방법 1 — 한꺼번에 미리 읽기 (추천) | 방법 2 — DB에서 합계를 붙여 오기 |
|---|---|---|
| 내용 | 뷰에서 `select_related("category")` + 재료 · 영업 매장 재고 · 리뷰를 `prefetch_related`. 모델 속성은 미리 읽은 것을 쓰도록 바꿈 | 뷰에서 재고 합 · 별점 합 · 리뷰 수를 `annotate`(Subquery)로 붙임. 재료는 여전히 prefetch 필요 |
| 바꾸는 파일 | 2개: `catalog/views.py` · `catalog/models.py` | 3개: 위 2개 + `templates/catalog/product_list.html` (붙인 값의 이름이 속성 이름과 겹칠 수 없어 템플릿이 새 이름을 읽어야 함) |
| 예상 쿼리 수 | 전체 5 · 종류 선택 6 | 전체 3 · 종류 선택 4 |
| 화면 값 | 계산식 그대로 | 별점 · 재고 계산이 두 곳(목록용 · 상세용)으로 갈라짐 |
| 약점 | 리뷰 · 재고 행을 모두 파이썬으로 가져옴 | Subquery가 복잡하고, 한 번에 JOIN하면 재고 합이 리뷰 수만큼 부풀려짐 |

**추천: 방법 1.** 바꾸는 파일이 적고, R3~R5 계산식이 `models.py` 한 곳에 남는다. 쿼리 수는 검증 기준 G1(8개 이하, 증가 0) 안이다.

### 방법 1에서 지킬 점

- 지금 `self.ingredients.order_by(...)` · `self.stocks.filter(...)` · `self.reviews.filter(...)`는 미리 읽은 결과를 쓰지 않고 새 쿼리를 낸다. 그래서 뷰만 고쳐서는 줄지 않고 `models.py`도 바꿔야 한다.
- 재료: `self.ingredients.all()`을 파이썬에서 이름순 정렬한다(정렬을 빼면 R3이 깨진다).
- 별점: `self.reviews.all()`에서 숨김 리뷰를 걸러 계산한다(R5). `ROUND_HALF_UP` 유지.
- 재고: 영업 매장 조건(`store__is_open=True`)을 건 `Prefetch`를 `models.py`에 두고, 미리 읽은 것이 없으면 지금처럼 쿼리한다(R4).
- 값은 요청마다 새로 읽는다. 캐시 · 페이지 나누기는 쓰지 않는다(제약 1 · 2, R7).

### 한계

쿼리 수는 상품 수와 무관해지지만, 600줄을 그리고 리뷰 · 재고 행을 읽는 시간은 상품 수에 따라 여전히 늘어난다(제약 1 때문에 한 화면에 모두 그린다). 요청서의 「시간이 함께 늘지 않는다」를 글자 그대로는 만족하지 못할 수 있다. 얼마나 빨라지는지는 고친 뒤 측정해야 안다.

## 4. 범위

- **수정 파일:** `catalog/views.py` · `catalog/models.py`
- **건드리지 않을 파일:** `templates/catalog/product_list.html`, `catalog/shop_views.py`, `templates/catalog/product_detail.html`, `catalog/context_processors.py`, `catalog/templatetags/`, `reservations/`, `bakery/`, migrations, seed
- **함께 영향받는 화면:** 상품 상세 `/products/<slug>/` — 「리뷰」 제목 옆 별점이 같은 `rating_summary`를 쓴다(`product_detail.html:21`)
- **영향 없는 곳:** `ingredient_names` · `stock_total`은 목록 템플릿만 쓴다. 상세의 재료 · 매장별 재고 · 리뷰 목록은 `shop_views.py:24-26`의 별도 쿼리다. 장바구니 · 주문 · 예약은 세 속성을 쓰지 않는다. 홈은 `category_nav`를 쓰지만 바꾸지 않는다.

## 5. 지킬 기능 후보 (체크리스트 `notes/keep-1.md`에 지금은 「품절」 하나만 있다)

1. ★ 판매 중인 상품만 보인다 (R1)
2. ★ 종류 순서, 그 안에서 상품명 가나다순 (R2)
3. ★ 재료 가나다순 3개까지, 넘으면 「외 N개」 (R3)
4. ★ 재고는 영업 매장만 합산, 0이면 「품절」 (R4)
5. ★ 목록의 별점 (숨김 제외, 반올림, 리뷰 수, 「리뷰 없음」) (R5)
6. ★ 상품 상세의 별점 — 목록과 같은 값
7. 상품명을 누르면 상세로 간다 (R6)
8. ★ 재고 · 리뷰 변경이 다음 요청에 바로 보인다 (R7)
9. 종류를 고르면 그 종류만 보인다. 없는 종류는 404
10. 제목의 상품 수 「N개」, 상품이 없을 때의 안내 문구
11. 정가 · 종류 이름 칸, 골드 회원일 때 회원가 칸(값 자체는 문제 2의 몫 — 목록에서 지금 값이 안 바뀌는지만)
