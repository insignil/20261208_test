"""회원가 계산: 모든 화면이 이 모듈 하나로 회원가와 할인율을 얻는다."""

from django.conf import settings


def discount_rate(tier):
    """회원 등급의 할인율(%). 설정을 읽는 유일한 곳이다."""
    return settings.MEMBER_DISCOUNT_RATES[tier]


def member_price(price, tier):
    """정가와 등급으로 회원가(원)를 계산한다. 10원 미만은 버린다."""
    rate = discount_rate(tier)
    if rate == 0:
        return price  # 할인이 없으면 정가 그대로
    discounted = price * (100 - rate) // 100
    return discounted - discounted % 10
