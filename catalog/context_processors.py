"""모든 화면에 회원 등급을 넘긴다(머리글의 등급 선택과 배너, 상품 목록의 회원가 칸에서 쓴다)."""

from . import pricing

TIER_LABELS = {"basic": "일반", "gold": "골드"}


def member(request):
    tier = request.session.get("member_tier", "basic")
    return {
        "member_tier": tier,
        "member_tier_label": TIER_LABELS.get(tier, "일반"),
        "member_discount_rate": pricing.discount_rate(tier) if tier in TIER_LABELS else 0,
        "show_member_price": tier != "basic",
        "cart_count": sum(request.session.get("cart", {}).values()),
    }
