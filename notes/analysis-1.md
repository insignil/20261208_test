# 문제 1 원인 분석 — 상품 목록이 점점 느려진다

코드는 고치지 않았다. 근거는 `docs/request-1.md` · `docs/rules-1.md` · `notes/problems.md` · `harness/CONTRACT-1.md` 「문제 기록」 재현 표 · 직접 읽은 코드다.

## 1. 왜 느린가 — 코드를 따라간 길

요청 주소 → 뷰 → 템플릿 → 모델 순서.

1. `/products/` → `catalog/urls.py:9` → `catalog/views.py:27` `product_list`
2. 뷰가 하는 쿼리(고정)
   - `catalog/views.py:29` 판매 중 상품 목록 — 1개(종류를 함께 가져오지 않는다: `select_related` 없음)
   - `catalog/views.py:37` → `:11` `category_nav()` 종류 필터 — 1개
   - `catalog/views.py:33` `?category=`가 있을 때만 종류 찾기(`get_object_or_404`) — 1개
3. 템플릿 `templates/catalog/product_list.html:17`이 상품마다 한 줄을 그리며, 줄마다 아래를 따로 조회한다.

| 줄의 칸 | 템플릿 | 모델 | 줄마다 쿼리 |
|---|---|---|---|
| 종류 | `product_list.html:20` `product.category.name` | FK 조회 | 1 |
| 주요 재료 (R3) | `product_list.html:23` | `catalog/models.py:54` `self.ingredients.order_by("name")` | 1 |
| 재고 (R4) | `product_list.html:24` | `catalog/models.py:62` `self.stocks.filter(store__is_open=True).aggregate(...)` | 1 |
| 별점 (R5) | `product_list.html:27` — `rating_summary`를 **두 번** 부른다(`'리뷰 없음'` 비교 + 출력) | `catalog/models.py:68` `self.reviews.filter(is_hidden=False).aggregate(...)` | 2 |

- 머리글(`templates/base.html` · `templates/partials/*.html`)과 회원가 필터(`catalog/templatetags/member.py`)는 쿼리를 하지 않는다.

### 계산한 쿼리 수와 잰 숫자 비교 (N = 목록의 상품 수)

식: 전체 목록 `5N + 2`, 종류를 고른 목록 `5N + 3`

| 화면 | N | 코드로 계산 | 잰 숫자(재현 표) | 맞나 |
|---|---|---|---|---|
| 케이크 `?category=cake` | 20 | 5×20 + 3 = 103 | 103 | 맞다 |
| 식빵·하드빵 `?category=bread` | 120 | 5×120 + 3 = 603 | 603 | 맞다 |
| 전체 `/products/` | 600 | 5×600 + 2 = 3,002 | 3,002 | 맞다 |

세 목록 모두 한 개도 어긋나지 않으므로, 줄마다 쿼리 5개(N+1)가 원인이다. 시간(13.6 → 78.5 → 384.3ms)도 상품 수와 거의 같은 비율로 는다.

## 2. 어떻게 고칠까 — 두 방법 견주기

공통: 뷰에서 종류는 `select_related`, 재료 · 재고(매장) · 리뷰는 `prefetch_related`로 미리 한꺼번에 가져온다. 다른 점은 「미리 가져온 값으로 화면 값을 누가 계산하나」다.

| | 방법 A — 모델 속성이 미리 가져온 값을 쓴다 | 방법 B — 뷰가 값을 계산해 붙이고 템플릿이 그것을 읽는다 |
|---|---|---|
| 하는 일 | `ingredient_names` · `stock_total` · `rating_summary`가 미리 가져온 값이 있으면 그것으로 계산하고, 없으면 지금처럼 조회한다 | 뷰가 재고 합 · 리뷰 합/수를 `annotate`로 붙이고 재료를 미리 가져온다. 템플릿의 세 칸을 새 이름으로 바꾼다 |
| 바꾸는 파일 | `catalog/views.py` · `catalog/models.py` (2개) | `catalog/views.py` · `templates/catalog/product_list.html` + R3 「외 N개」 · R5 반올림을 템플릿에서 못 하므로 템플릿 필터나 모델 쪽 함수 하나 더 (3개 이상) |
| 화면 값 | 계산 규칙(R3 · R4 · R5)이 지금 자리(속성 하나)에 그대로 있다 | R3 · R5 계산이 두 곳(상세용 속성 + 목록용 새 코드)으로 갈라진다 — 나중에 둘이 어긋날 수 있다 |
| 다른 화면 | 상품 상세는 미리 가져오지 않으므로 지금 길(조회)을 그대로 지난다 | 상품 상세는 그대로 |
| 쿼리 수 | 고정 약 5~6개(상품 수와 무관) | 고정 약 3~4개 |

**추천: 방법 A.** 바꾸는 파일이 적고(2개), 템플릿을 건드리지 않아 화면 형식(칸 · `data-col` · 「품절」 · 「리뷰 없음」)이 그대로이며, 계산 규칙이 한 곳에만 남는다. 쿼리 수도 G1 조건(증가 0 · 8개 이하)에 맞다.

### 쓸 수 없는 방법

- 화면 결과나 계산 값을 저장해 두었다 보여 주기(캐시) — 제약 2 · R7 위반.
- 페이지를 나눠 한 번에 적게 보여 주기 — 제약 1 위반.
- 모델의 기본 매니저가 늘 미리 가져오게 하기 — 상품을 쓰는 모든 화면(픽업 예약 · 장바구니 · 주문)의 쿼리가 바뀌어 영향이 문제 1 밖으로 번진다.

### 업무 규칙을 건드리는 부분 (고칠 때 특히 조심)

방법 A에서는 DB가 하던 거르기 · 정렬 · 합계를 파이썬이 하게 된다. 아래를 빠뜨리면 값이 바뀐다.

- R3: 재료를 이름 가나다순으로 정렬해야 한다. 지금은 DB `order_by("name")`이 한다. 한글은 DB(SQLite 바이트 순)와 파이썬 문자열 순이 같은 순서다(추측 — UTF-8 바이트 순이 코드 포인트 순과 같다는 성질에 근거, 테스트로 확인할 것).
- R4: 휴업 매장(`store.is_open=False`) 재고를 빼야 한다. 합이 0이면 「품절」.
- R5: 숨김 리뷰(`is_hidden=True`)를 빼야 한다. 반올림은 지금처럼 `Decimal` + `ROUND_HALF_UP`(학교 반올림)을 써야 한다 — 파이썬 `round()`는 4.25 → 4.2라서 규칙과 다르다(`docs/rules-1.md` 「용어 · 참고」).
- R7: 미리 가져오기는 요청마다 새로 하므로 다음 요청에 바로 반영된다. 요청 사이에 값을 들고 있지 않게 해야 한다.
- R1 · R2 · R6: 뷰의 거르기 · 정렬 · 상품 slug는 그대로 둔다.

## 3. 고치면 어디까지 영향이 가나

바꿀 코드마다 쓰는 곳을 앱 전체(`.py` · `.html`, 검증 도구 폴더 제외)에서 검색했다.

| 바꿀 코드 | 쓰는 곳 | 화면 |
|---|---|---|
| `catalog/views.py:27` `product_list` | `catalog/urls.py:9` | 상품 목록(전체 · 종류별) |
| `catalog/models.py:52` `ingredient_names` | `templates/catalog/product_list.html:23` | 상품 목록만 |
| `catalog/models.py:60` `stock_total` | `templates/catalog/product_list.html:24` | 상품 목록만 |
| `catalog/models.py:66` `rating_summary` | `templates/catalog/product_list.html:27` · `templates/catalog/product_detail.html:21` | 상품 목록 · **상품 상세** |

- 상품 상세(`catalog/shop_views.py:14`)는 재료 · 재고를 속성이 아니라 자기 쿼리로 보여 준다(`shop_views.py:24 · 25`). 그래서 상세에서 영향을 받는 것은 리뷰 제목 옆 별점뿐이다.
- 홈(`catalog/views.py:16`)은 `category_nav`를 쓰지만 이번에 바꾸지 않는다.
- 픽업 예약(`reservations/views.py:21`)은 상품을 따로 조회하고 세 속성을 쓰지 않는다.

## 바꿀 파일

`catalog/views.py` · `catalog/models.py`

## 건드리지 않을 파일

- `templates/catalog/product_list.html` — 방법 A는 템플릿을 그대로 둔다.
- `catalog/shop_views.py` · `templates/catalog/product_detail.html` — 상세는 읽기만 한다.
- `catalog/templatetags/` · `catalog/context_processors.py` · `templates/partials/` — 회원가는 문제 2다(`notes/problems.md`).
- `reservations/` · `templates/reservations/` — 문제 3이다.
- `catalog/seeding.py` · `bakery/diagnostics.py` · `harness/`의 `.py` · `catalog/tests/`의 제공 도구 — 「폴더」 표에서 고치지 않는 파일.

## 고친 코드가 닿는 화면

- 상품 목록 `/products/` · `/products/?category=<slug>` — 고치는 대상
- 상품 상세 `/products/<slug>/` — 리뷰 제목 옆 평균 별점(`rating_summary` 공유)

## 지킬 기능 후보와 근거

| 기능 | 근거 | `notes/keep-1.md`에 있나 |
|---|---|---|
| 판매 중인 상품만 보인다 (R1) | `views.py:29` | 없다 |
| 종류 순서 · 상품명 가나다순 (R2) | `views.py:29` | 없다 |
| 종류 칸 이름 | `product_list.html:20` — `select_related`로 바뀐다 | 없다 |
| 재료 가나다순 3개 + 「외 N개」 (R3) | `models.py:52~57` | 없다 |
| 재고는 영업 매장만, 0이면 「품절」 (R4) | `models.py:60~63` | 있다(예시 줄) |
| 별점은 숨김 빼고 평균 · 리뷰 수 · 「리뷰 없음」 · 학교 반올림 (R5) | `models.py:66~72` | 없다 |
| 상품명 링크 (R6) | `product_list.html:19` | 없다 |
| 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다 (R7) | 제약 2 | 없다 |
| 상품 상세의 평균 별점 | `product_detail.html:21` → `models.py:66` | 없다 — ★로 더할 것 |
