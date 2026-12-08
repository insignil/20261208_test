# 문제 3 픽업 예약 — 원인 분석

코드는 고치지 않았다. 근거는 `docs/request-3.md` · `docs/rules-3.md` · `notes/problems.md`(「휴무일인 월요일 예약이 받아진다」)와 직접 읽은 코드다. 1단계 「재현」 표의 「보인 결과」 칸이 비어 있어, 화면에서 본 값과의 대조는 하지 못했다. 아래 증상과 숫자는 코드로 계산한 값이다.

## 화면 → 코드

- 메뉴 「픽업 예약」(`templates/partials/nav_extra.html:2`) → `/reservations/new/`(`reservations/urls.py:8`) → `reservations/views.py:18` `reservation_new`
- 거절이면 `templates/reservations/new.html:5`(`#result-message`)에 안내가, 받으면 `templates/reservations/done.html:5`에 「예약 완료: 확인 번호 …」가 보인다. 두 화면 모두 아래에 「예약 현황」 표(`templates/reservations/_status.html`, 데이터는 `reservations/status.py:15` `daily_status`)를 보인다.
- 규칙 판단은 `views.py:46-70`의 `if/elif` 사슬 하나다. 순서가 제약 1의 우선순위(수량 → 날짜 범위 → 휴무 → 영업시간 → 2시간 → 한도)와 같다.

## 원인

규칙 판단이 어긋난 곳은 `reservations/views.py` 안의 두 곳이다.

1. **휴무 요일 판단이 요일 번호 체계를 잘못 쓴다 — `reservations/views.py:51`**
   - 설정 `PickupSetting.closed_weekday`는 0=월요일 … 6=일요일이다(`reservations/models.py:9` · `:14`, `reservations/seeding.py:11` 주석, `:13` 본점 = 0). 업무 규칙 RP1도 같다.
   - 코드는 `int(pickup_date.strftime("%w"))`와 비교한다. `%w`는 0=일요일 … 6=토요일이다.
   - 본점(0): 일요일(`%w` = 0)이 휴무로 걸리고, 월요일(`%w` = 1)은 통과한다. 요청의 두 증상과 맞는다. 월요일 예약이 들어오고, 일요일에는 「선택한 날(월요일)은 본점 휴무일입니다.」가 나온다. 안내 문구의 요일은 `WEEKDAYS[setting.closed_weekday]`(:52)라 설정값대로 「월요일」이 찍힌다.
   - 다른 매장도 하루씩 밀린다. 예를 들어 강남점(6 = 일요일)은 토요일이 걸린다(추측: 화면 미확인, 코드로 계산).
2. **하루 한도가 「그날 합계」가 아니라 「같은 시각 합계」다 — `reservations/views.py:65-68`**
   - 이미 잡힌 수량을 `Reservation.objects.filter(store=…, product=…, pickup_at=pickup_at)`으로 모은다. 날짜와 시각이 똑같은 예약만 더한다. RP6은 「픽업 시각이 달라도 같은 날이면 더한다」이다.
   - 예: 본점 호두 깜빠뉴(한도 12, `seeding.py:23`). 11:00에 10개를 넣은 뒤 12:00에 10개를 넣으면, 12:00 합계가 0이라 `0 + 10 ≤ 12`로 받는다. 그날 합계는 20개가 된다. 요청의 「같은 날 예약이 20개」와 맞는다.
   - 「예약 현황」 표(`status.py:25-26`)는 이미 서울 시각 날짜로 묶는다. 그래서 표에는 합계 20, 한도 12, 「한도 초과」가 드러난다. 표의 계산은 맞다. 받지 말아야 할 예약을 받은 것이 문제다.

## 추천 방법과 이유

`reservations/views.py` 안에서 두 줄만 고친다.
- 휴무 판단(:51): `pickup_date.weekday()`(0 = 월)로 `setting.closed_weekday`와 비교한다. `status.py:30`도 같은 `weekday()`를 쓰고 있어 앱 안에서 요일 체계가 하나로 맞는다.
- 한도 합계(:66): 조건 `pickup_at=pickup_at`을 「서울 시각으로 픽업 날짜가 같다」로 바꾼다(`pickup_at__date=pickup_date`). `USE_TZ = True`이고 `TIME_ZONE = "Asia/Seoul"`(`bakery/settings.py:59-61`)이라 Django가 서울 날짜로 비교한다. 저장은 UTC라 08:00 서울 예약이 UTC로는 전날 23:00이다. 이 경계도 서울 날짜로 맞게 묶이는지 테스트로 확인해야 한다(추측: SQLite에서의 시간대 변환은 실행해 보지 않았다).
- 이유: 원인이 이 두 줄에 있다. 판단 순서(제약 1), 저장과 알림(제약 2), 안내 문구와 숫자(제약 3)는 건드리지 않는다. 판단을 별도 함수나 파일로 뽑는 방법은 바꿀 파일이 늘어나서 추천하지 않는다.

쓸 수 없는 방법
- 설정 · 시드의 요일 번호를 `%w` 체계로 바꿔 맞추기: 제약 3(숫자는 운영팀이 정한다)에 걸리고, 「폴더」 표에서 seed는 고치지 않는다고 정했다. `models.py:18` `label`(매장 선택 칸의 「월요일 휴무」)과 `status.py`도 틀어진다.
- 안내 문구를 바꾸거나 판단 순서를 바꾸기: 제약 1 · 3.
- 한도를 「예약 현황」 표(`status.py`)의 값으로 판단하기: `status.py:3`이 「판단은 여기서 하지 않는다」고 역할을 나눴다. 예약 전체를 읽어 파이썬에서 더하므로 판단용으로 쓰면 바꿀 파일과 영향이 커진다.

업무 규칙의 계산 규칙을 건드리는 부분
- RP1(휴무 요일)과 RP6(하루 합계)의 판단이 바뀐다. 남은 수량 안내 `max(daily_limit - already, 0)`(:70)의 식은 그대로지만 `already`가 그날 합계로 바뀌므로, 안내에 나오는 숫자도 달라진다(예: 12:00에 3개면 「남은 수량 2개」).

## 바꿀 파일

- `reservations/views.py`

## 건드리지 않을 파일

- `reservations/status.py`: 「예약 현황」 표의 계산은 이미 맞다(:25-26).
- `reservations/models.py` · `reservations/seeding.py` · `bakery/settings.py`: 요일 번호의 뜻과 숫자는 그대로 둔다(제약 3, 「폴더」 표).
- `templates/reservations/` · `templates/partials/` · `reservations/urls.py`
- `bakery/diagnostics.py`
- 문제 1 · 2의 파일(`catalog/` 전체, `catalog/tests/` 포함): 읽기만 한다.
- `reservations/tests/flow.py`(제공 도구) · `harness/`의 `.py`

## 고친 코드가 닿는 화면

- `reservation_new`는 `reservations/urls.py:8` 한 곳에서만 연결된다. 앱 안에 다른 호출이 없다(검색 결과).
- 이 함수가 그리는 화면은 둘이다.
  - 예약 접수 화면: 거절 안내 `new.html:5`
  - 예약 완료 화면: `done.html:5-8`
- 두 화면 모두 「예약 현황」 표(`_status.html`)를 함께 보인다. 표의 코드는 그대로지만, 거절이 늘면 표에 쌓이는 예약이 줄어든다. 이미 저장된 한도 초과 예약(재현 때 넣은 것)은 고친 뒤에도 표에 「한도 초과」로 남는다. `seed --size large`로 지워야 한다.
- `WEEKDAYS`는 `views.py:15`와 `status.py:12`에 따로 있다. 이번에는 바꾸지 않는다.

## 지킬 기능 후보

`notes/keep-3.md`에는 예시 한 줄(RP2)뿐이다. 아래 후보는 모두 바꿀 두 줄과 같은 판단 사슬(`views.py:46-84`)에 있어서 이번 수정에 영향을 받는다(★).
- ★ 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다. 거절하면 아무것도 저장하지 않는다(OK, 제약 2): `:72-84`
- ★ 픽업 시각은 영업시간 안, 마감 30분 전까지(RP2): `:54-59`
- ★ 지금부터 2시간 뒤부터(RP3): `:60-61`
- ★ 오늘부터 7일 이내(RP4) · 한 번에 1~10개(RP5): `:47-50`. 휴무 판단보다 먼저 걸려야 한다.
- ★ 같은 시각에 몰린 예약이 한도를 넘으면 남은 수량을 안내하고 거절한다. 한도를 딱 채우는 예약은 받는다(RP6, E9): `:63-70`
- ★ 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다(PRIO, 제약 1): `:46-70`
- 새 기능: 한도를 따로 정하지 않은 상품은 기본 한도 20을 쓴다(`:63-64`). 바꿀 한도 판단과 같은 줄에 있다.
- 새 기능: 하루의 경계는 서울 시각이다. 08:00 픽업(UTC로는 전날)도 그날 합계에 들어간다. 바꿀 한도 조건이 이 경계를 다룬다.
