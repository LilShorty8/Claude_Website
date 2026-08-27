"""
score_leads.py — rank leads so you contact the best ones first.

Heuristic: a business with MANY reviews and a HIGH rating but NO website is an
established, well-run operation that's clearly leaving online leads on the
table. Those convert best and can afford to pay.
"""

import math


def score(lead: dict) -> float:
    """
    Higher = better prospect.

    - Review count (log-scaled) = how established / busy they are.
    - Rating = how well-run they are (reputation worth protecting online).
    - Having a phone number = reachable, real business.
    """
    reviews = lead.get("reviews", 0) or 0
    rating = lead.get("rating", 0) or 0
    has_phone = 1 if lead.get("phone") else 0

    review_component = math.log1p(reviews) * 10   # diminishing returns
    rating_component = rating * 8                  # 0–40
    phone_component = has_phone * 5

    return round(review_component + rating_component + phone_component, 1)


def score_and_sort(leads: list[dict]) -> list[dict]:
    for lead in leads:
        lead["score"] = score(lead)
    return sorted(leads, key=lambda x: x["score"], reverse=True)
