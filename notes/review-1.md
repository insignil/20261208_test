# 문제 1 코드 리뷰 (review-diff 1, 태그 baseline-1)

결론: 막는 지적 없음. 바뀐 앱 파일은 「바꿀 파일」 2개(`catalog/models.py` · `catalog/views.py`)뿐이다.

| 구분 | 항목 | 결과 | 근거 |
|---|---|---|---|
| 범위 | 바뀐 앱 파일이 「바꿀 파일」 안에만 있다 | 지킴 | `git diff baseline-1 --name-only` |
| 범위 | 테스트 · 검증 도구 · seed · `bakery/diagnostics.py` · 다른 문제 파일 그대로 | 지킴 | `git diff baseline-1 --stat -- harness catalog/tests reservations bakery templates` 출력 없음 |
| 범위 | 테스트 데이터에 맞춘 분기 · 상수 없음 | 없음 | `catalog/models.py:51-91` |
| 기능 | R1 · R2 판매 중 거르기 · 정렬 | 통과 | `catalog/views.py:29-34` |
| 기능 | R3 재료 가나다순 · 「외 N개」 | 통과 | `catalog/models.py:55`, `:63-69` |
| 기능 | R4 영업 중 매장 재고만 | 통과 | `catalog/models.py:56`, `:74-75` |
| 기능 | R5 숨김 리뷰 제외 · 반올림 | 통과 | `catalog/models.py:57`, `:90` |
| 기능 | R6 · R9 상세 링크 · 종류 칸 | 통과 | 템플릿 그대로, `select_related("category")` |
| 기능 | R7 · 제약 1 · 2 캐시 · 페이지 나누기 없음 | 지킴 | `catalog/views.py:27-45` |
| 기능 | R8 상세 별점 | 통과 | 상세는 prefetch 없이 기존 조회 길을 탄다 |
| 요청 | 쿼리 수가 상품 수와 무관 | 충족 | `[재현 테스트] 1개 중 1개 통과` |
| 요청 | 보이는 값 · 형식 그대로 | 충족 | `[회귀 테스트] 9개 중 9개 통과` |
| 요청 | 영향 범위가 테스트로 덮임 | 충족 | `[영향 범위] 바꿀 코드 7곳 → 영향을 받는 기능 10개 · 그중 테스트가 없는 기능 0개` |

## 지적

막는 지적: 없음

| 종류 | 파일:줄 | 내용 | 고칠 방법 |
|---|---|---|---|
| 참고 | `catalog/models.py:63 · 74 · 82` | 미리 가져온 값 여부를 속성 이름(`sorted_ingredients` · `open_stocks` · `visible_reviews`)으로 판단한다. 같은 이름을 다른 뜻으로 붙이면 값이 틀어질 수 있다(지금은 없음). | 이름을 바꿀 때 `list_prefetches`와 함께 바꾼다 |
| 참고 | `catalog/models.py:55` | 재료 순서를 DB 정렬에 맡긴다. 고치기 전과 같아 R3 결과는 같다. | 없음 |

## 사람이 판단할 것

- 시간 비교와 `[범위]`는 이 리뷰가 아니라 `check.py 1 --label after` 출력으로 확인했다(`[범위] 통과`, 표 해시 4곳 중 4곳 같음).
- 실제 화면 데이터(large seed)에서의 동일성은 리뷰에서 확인하지 않았다(추측). 표 해시 비교는 `--label after`에서 같았다.
