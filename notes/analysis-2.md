# 문제 2 원인 분석 — 골드 회원 금액이 화면마다 다르다

코드는 고치지 않았다. 근거는 `docs/request-2.md` · `docs/rules-2.md` · `notes/problems.md` · `harness/CONTRACT-2.md`와 직접 읽은 코드다. `CONTRACT-2.md`의 「재현」 표는 아직 비어 있어서, 금액은 요청서의 고객 문의에 있는 값으로 맞춰 보았다.

## 1. 왜 다른가 — 화면마다 회원가를 따로 계산한다

골드 회원가를 내는 곳이 다섯 화면에 네 갈래로 흩어져 있다. 계산식도 서로 다르다.

| 화면 | URL → 코드 | 계산 | 할인율을 어디서 읽나 | 호두 깜빠뉴(4,350원) 결과 |
|---|---|---|---|---|
| 상품 목록 회원가 칸 | `/products/` → `catalog/views.py:27` → `templates/catalog/product_list.html:22` `member_price` 필터 → `catalog/templatetags/member.py:14-18` | `price * (100 - rate) // 100`에서 10원 미만 버림 | 설정 (`member.py:16`) | 3,910원 (P2와 맞음) |
| 상품 상세 회원가 | `/products/<slug>/` → `catalog/shop_views.py:14-28` → `product_detail.html:9` | 위와 같은 식을 **복사**해 둠 (`shop_views.py:18-19`) | 설정 (`shop_views.py:17`) | 3,910원 (P2와 맞음) |
| 장바구니 단가 · 합계 | `/cart/` → `catalog/shop_views.py:59-75` → `cart.html:13,15,20` | `Decimal(price * 0.9).quantize(Decimal("1E1"), ROUND_HALF_UP)` — **10원 단위 반올림** (`shop_views.py:70`) | **`0.9` 하드코딩** | 3,915 → **3,920원**, ×2 = 7,840원 (P2 위반) |
| 주문 단가 · 금액 (저장) | `POST /order/` → `catalog/shop_views.py:78-101`가 `OrderLine` · `Order.total`에 저장 → `/order/<id>/` `order_complete.html:12,14,19` | `int(price * 0.9) // 10 * 10` — 버림 (`shop_views.py:92`) | **`0.9` 하드코딩** | 3,910원, ×2 = 7,820원 (값은 P2와 맞지만 설정을 따르지 않음) |
| 헤더 배너 | 모든 화면 `templates/base.html:57` → `templates/partials/header_extra.html:11` | 문구 「골드 회원 10% 할인」 | **`10%` 하드코딩** | 할인율을 바꿔도 「10%」 그대로 (P4 위험) |

### 고객 문의 숫자 맞춰 보기 (골드 10%, 호두 깜빠뉴 2개)

| 화면 | 코드로 계산 | 문의한 금액 | 맞나 |
|---|---|---|---|
| 상세 | 4,350 × 90 // 100 = 3,915 → 버림 3,910 | 3,910원 | 맞음 |
| 장바구니 단가 | 4,350 × 0.9 = 3,915.0 → 10원 단위 반올림(HALF_UP) 3,920 | 3,920원 | 맞음 |
| 장바구니 합계 | 3,920 × 2 | 7,840원 | 맞음 |
| 주문 금액 | int(3,915.0) // 10 × 10 = 3,910 → × 2 | 7,820원 | 맞음 |

네 숫자가 모두 코드와 맞는다. 원인은 둘이다.
1. **장바구니만 반올림한다**(`shop_views.py:70`). 그래서 일의 자리가 5 이상이면 장바구니가 상세 · 주문보다 10원 비싸다(C1).
2. **할인율과 끝자리 규칙이 네 곳에 따로 있다.** 설정을 읽는 곳이 두 곳(`member.py:16` · `shop_views.py:17`)이고, `0.9`를 직접 적은 곳이 두 곳(`shop_views.py:70` · `:92`), `10%`를 직접 적은 곳이 한 곳(`header_extra.html:11`)이다. 할인율을 15%로 바꾸면 목록 · 상세만 따라가고 장바구니 · 주문 · 배너는 10%에 남는다(G1 · G2, 제약 1 · 2 위반).

- 하네스 잣대(`harness/problems/p2_member_price.py`)로 세면, 지금 설정 참조는 2곳이고 하드코딩은 3곳이다. 하드코딩 3곳은 `shop_views.py:70` · `:92`(파이썬 주석은 빼고 셈)와 `header_extra.html:11`이다. 이 숫자는 코드를 읽고 센 것이고, 하네스를 돌리지는 않았다(추측).
- 주문의 `int(price * 0.9)`는 부동소수 곱셈 결과를 버린다. 정가에 따라서는 곱셈 결과가 정수 바로 아래(예: x.9999…)로 나와, 10원이 덜 깎일 수 있다. 실제로 그렇게 되는 정가를 찾아보지는 않았다(추측). 고칠 때는 정수 계산(`* (100 - rate) // 100`)으로 바꾸면 이 위험도 사라진다.

## 2. 어떻게 고칠까

### 추천: 회원가 계산을 한 함수로 모으고, 모든 화면이 그 함수를 부른다

- 새 파일 `catalog/pricing.py`를 만든다. 여기서만 `settings.MEMBER_DISCOUNT_RATES`를 읽는다(설정 참조 1곳).
  - `discount_rate(tier)`: 그 등급의 할인율(%)
  - `member_price(price, tier)`: P1 · P2. `price * (100 - rate) // 100`에서 10원 미만 버림. 일반 등급(0%)은 정가 그대로다.
- `catalog/templatetags/member.py` 필터 → `pricing.member_price`를 부른다(목록).
- `catalog/shop_views.py` 상세 · 장바구니 · 주문 → 셋 다 `pricing.member_price`를 부른다. `0.9` 두 곳과 복사된 식을 지운다. `if tier == "gold"` 분기도 필요 없다(일반은 0%라 정가가 나온다).
- `catalog/context_processors.py` → 배너에 쓸 할인율 `pricing.discount_rate(tier)`를 컨텍스트로 넘긴다.
- `templates/partials/header_extra.html:11` → `골드 회원 {{ 그 값 }}% 할인`. 문구 모양은 그대로다(제약 4).

이유
- 계산 규칙(할인율 · 10원 미만 버림)이 한 곳에만 남아, 설정 한 줄로 다섯 화면이 따라간다(완료 조건 2 · 제약 1 · 2).
- 목록 · 상세의 지금 식이 이미 P2와 같다. 그 식을 공용으로 옮기므로 목록 · 상세의 값은 바뀌지 않는다. 장바구니만 3,920 → 3,910으로 바로잡힌다.
- 하네스의 「바꿀 코드」 목록(`p2_member_price.py`의 `APP_CODE`)에도 `catalog/pricing.py`가 들어 있다. 공용 모듈을 둔다는 방향과 맞는다.

### 다른 방법과 쓸 수 없는 방법

| 방법 | 판단 |
|---|---|
| 새 파일 없이 `templatetags/member.py`의 필터를 공용 함수로 삼아 뷰 · 컨텍스트 프로세서가 import | 가능하다. 다만 뷰가 템플릿 태그 모듈에 기대게 되어 의존 방향이 어색하다. 바꿀 파일은 4개로 하나 적다. 차선이다 |
| 장바구니 `shop_views.py:70`의 반올림만 버림으로 바꾸기 | C1은 고쳐진다. 그래도 `0.9` · `10%`가 남아 G1 · G2와 완료 조건 2를 못 채운다 |
| `MEMBER_DISCOUNT_RATES` 값을 15로 바꾸거나 설정 구조를 바꾸기 | **제약 3** 위반(설정값은 운영팀이 바꾼다). 제약 1의 위치(`bakery/settings.py`)도 그대로 둔다 |
| 뷰 · 템플릿에 `0.9` · `10%` · `// 10 * 10`을 다시 적기 | **제약 2** 위반 |
| 금액 표시 형식(`won` 필터)이나 표 구성 바꾸기 | **제약 4** 위반. `templates/catalog/*.html`은 고치지 않는다 |

### 업무 규칙을 건드리는 부분 (고칠 때 특히 조심)

- **P2 끝자리**: 반올림이 아니라 10원 미만 **버림**이다(3,915 → 3,910). 15%일 때 3,697.5도 3,690이 되어야 한다. 정수 나눗셈 `// 100`으로 먼저 원 단위를 버린 뒤 10원 미만을 버리는 지금 목록 식이 맞다. `Decimal` 반올림을 쓰면 안 된다.
- **P1**: 일반 등급은 할인율 0이므로 공용 함수가 정가를 그대로 돌려줘야 한다. 장바구니 · 주문에서 `if tier == "gold"`를 지우면 일반 등급도 공용 함수를 지나니 이 점을 꼭 지킨다.
- **P3**: 줄 금액 = 표시 단가 × 수량, 합계 = 줄 금액의 합. 장바구니(`shop_views.py:73-74`)와 주문(`:95-97`)의 이 계산 순서는 그대로 둔다. 총액에 할인을 다시 매기지 않는다.
- **P4**: 배너 숫자는 실제 계산에 쓰는 것과 같은 값(`discount_rate`)에서 온다. 문구 「골드 회원 N% 할인」과 `id="member-banner"`는 그대로 둔다.
- 주문 완료 화면(`order_complete.html`)은 저장된 `OrderLine.unit_price` · `Order.total`을 보여 준다. 계산은 `order_create`에서 고친다. 이미 저장된 옛 주문의 금액은 바꾸지 않는다.

## 3. 범위

### 바꿀 파일 (5개)
- `catalog/pricing.py` (새 파일 — 회원가 · 할인율 공용 함수)
- `catalog/shop_views.py` (`product_detail` :14-28 · `cart_view` :59-75 · `order_create` :78-101)
- `catalog/templatetags/member.py` (`member_price` 필터 :14-18)
- `catalog/context_processors.py` (`member` :6-13 — 배너 할인율 넘기기)
- `templates/partials/header_extra.html` (:11 배너 문구)

### 건드리지 않을 파일
- `bakery/settings.py` — 제약 1 · 3(할인율 설정은 운영팀 몫, 위치도 그대로)
- `templates/catalog/product_list.html` · `product_detail.html` · `cart.html` · `order_complete.html` · `templates/base.html` — 제약 4. 표시 형식과 화면 구성이 그대로이고, 값만 뷰 · 필터에서 바뀐다
- `catalog/views.py` · `catalog/models.py` — 문제 1의 파일(목록은 필터를 거쳐 영향만 받는다)
- `catalog/templatetags/bakery_format.py`(`won` 표시 형식) — 제약 4
- `reservations/` 전체 — 문제 3
- 테스트 · 제공 테스트 도구(`catalog/tests/pricing_flow.py` 등) · `harness/`의 `.py` · seed · `bakery/diagnostics.py` — CLAUDE.md 「폴더」 표

### 고친 코드가 닿는 화면
- 상품 목록의 골드 회원가 칸 — `member_price` 필터를 쓴다(`product_list.html:22`)
- 상품 상세의 회원가 — `shop_views.py:14-28` → `product_detail.html:9`
- 장바구니의 단가 · 금액 · 합계 — `shop_views.py:59-75` → `cart.html:13,15,20`
- 주문 완료의 단가 · 금액 · 주문 금액 — `order_create`가 저장하고 `order_complete.html:12,14,19`가 보여 준다
- 헤더 배너와 등급 선택 — `header_extra.html`이 `base.html:57`로 들어가, `base.html`을 잇는 **모든 화면**(홈 · 목록 · 상세 · 장바구니 · 주문 완료 · 픽업 예약 `reservations/new.html` · `done.html`)에 나온다. 컨텍스트 프로세서(`bakery/settings.py:43`에 등록)도 모든 화면에서 돈다. 그래서 등급 이름(`member_tier_label`) · 회원가 칸 표시 여부(`show_member_price`) · 장바구니 개수(`cart_count`)가 바뀌지 않게 해야 한다

### 지킬 기능 후보와 근거

| 기능 (화면의 말) | 근거 | 지킬 기능 표 |
|---|---|---|
| 일반 등급에는 목록 · 상세 · 장바구니 · 주문 모두 정가가 보인다 | `context_processors.py:11` · `shop_views.py:71-72` · `:93-94` | P1 |
| 골드 회원가는 정가 × (100 − 할인율) ÷ 100에서 10원 미만을 버린 값이고, 목록 · 상세 · 장바구니 · 주문이 같다 | `member.py:17-18` · `shop_views.py:18-19` · `:70` · `:92` | P2 |
| 장바구니 줄 금액 = 단가 × 수량, 합계 = 줄 금액의 합(주문도 같다) | `shop_views.py:73-74` · `:95-98` | P3 |
| 헤더 배너의 할인율 = 실제 할인율 | `header_extra.html:11` | P4 |
| 일반 등급에는 목록에 회원가 칸이 없고, 상세에 회원가 문구가 없다 | `context_processors.py:11` · `shop_views.py:23` · `product_list.html:14,22` · `product_detail.html:9` | 새 기능 |
| 배너는 골드일 때만 보인다(일반에는 없다) | `header_extra.html:11` | 새 기능 |
| 등급 이름(「골드」)이 목록 회원가 칸 제목 · 상세 회원가 문구 · 장바구니 제목에 보인다 | `context_processors.py:10` · `product_list.html:14` · `product_detail.html:9` · `cart.html:5` | 새 기능 |
| 메뉴의 「장바구니 (N)」 개수 | `context_processors.py:12` → `templates/partials/nav_extra.html:1` | 새 기능 |
| 픽업 예약 화면에도 머리글 · 배너가 그대로 보인다 | `reservations/new.html` · `done.html`이 `base.html`을 잇는다 | 새 기능 |
