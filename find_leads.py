"""
find_leads.py — find HVAC businesses that have NO website.

Uses the official Google Places API (New) Text Search endpoint. This is the
legal, ToS-compliant way to get this data. Do NOT scrape google.com/maps in a
browser — that violates Google's Terms of Service and gets you blocked.

The Places API returns a `websiteUri` field. If it's missing, the business
almost certainly has no website => a prospect.

Cost note: Text Search is billed per request by Google. As of 2025 you get a
monthly free credit that covers a lot of testing, but check current pricing at
https://mapsplatform.google.com/pricing/ before running large batches.
"""

from __future__ import annotations

import os
import json
import time
import requests

from config import GOOGLE_PLACES_API_KEY, SEARCH_QUERIES, MIN_REVIEWS, OUTPUT_DIR

PLACES_ENDPOINT = "https://places.googleapis.com/v1/places:searchText"

# Persistent lead store. Each run merges new finds into this file (keyed by
# place id) instead of starting from scratch, so your lead list GROWS over time
# and you never lose past work or pay Google twice for the same query.
STORE_PATH = os.path.join(OUTPUT_DIR, "leads_store.json")

# Only ask Google for the fields we actually use (keeps cost in a cheaper tier).
# This is a COLD-CALLING list, so we pull every contact detail Google will give
# us: both phone formats, the address, and opening hours (so you know when it's
# worth dialing).
FIELD_MASK = ",".join([
    "places.id",
    "places.displayName",
    "places.formattedAddress",
    "places.nationalPhoneNumber",
    "places.internationalPhoneNumber",
    "places.websiteUri",
    "places.rating",
    "places.userRatingCount",
    "places.googleMapsUri",
    "places.primaryTypeDisplayName",
    "places.businessStatus",
    "places.regularOpeningHours",
])


def load_store() -> dict:
    """
    Load the persistent store: every lead we've ever found (keyed by place id)
    plus the set of queries we've already searched. Returns an empty store if
    the file doesn't exist yet or is unreadable.
    """
    if not os.path.exists(STORE_PATH):
        return {"leads": {}, "searched_queries": []}
    try:
        with open(STORE_PATH, encoding="utf-8") as f:
            data = json.load(f)
        # Be defensive about a hand-edited or older-format file.
        data.setdefault("leads", {})
        data.setdefault("searched_queries", [])
        return data
    except (json.JSONDecodeError, OSError) as e:
        print(f"  ! Couldn't read {STORE_PATH} ({e}); starting a fresh store.")
        return {"leads": {}, "searched_queries": []}


def save_store(store: dict) -> None:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2)


def _extract_lead(p: dict) -> dict | None:
    """
    Turn one raw Google place into a lead dict, or None if it doesn't qualify
    (has a website, too few reviews, or no phone number).
    """
    has_website = bool(p.get("websiteUri"))
    reviews = p.get("userRatingCount", 0) or 0
    phone = p.get("nationalPhoneNumber", "")

    # The whole point: no website, but a real, reviewed, reachable business.
    if has_website or reviews < MIN_REVIEWS or not phone:
        return None

    # Opening hours come back as a list of human-readable day strings;
    # keep them joined so you know when it's worth dialing.
    hours_list = (p.get("regularOpeningHours", {}) or {}).get("weekdayDescriptions", [])

    return {
        "place_id": p.get("id"),
        "name": p.get("displayName", {}).get("text", "Unknown"),
        "address": p.get("formattedAddress", ""),
        "phone": phone,
        "phone_intl": p.get("internationalPhoneNumber", ""),
        "rating": p.get("rating", 0),
        "reviews": reviews,
        "maps_url": p.get("googleMapsUri", ""),
        "category": p.get("primaryTypeDisplayName", {}).get("text", "HVAC"),
        "business_status": p.get("businessStatus", ""),
        "hours": " | ".join(hours_list),
    }


def _search_one(query: str) -> list[dict]:
    """Run a single Text Search query and return raw place dicts."""
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_PLACES_API_KEY,
        "X-Goog-FieldMask": FIELD_MASK,
    }
    body = {"textQuery": query, "maxResultCount": 20}
    resp = requests.post(PLACES_ENDPOINT, headers=headers, json=body, timeout=30)
    resp.raise_for_status()
    return resp.json().get("places", [])


def find_leads(fresh: bool = False) -> list[dict]:
    """
    Search the configured queries and MERGE the results into the persistent
    store, then return EVERY lead we've ever found (de-duplicated by place id).

    By default, queries that were already searched in a previous run are
    skipped — re-running with an unchanged config costs nothing and just hands
    back your accumulated list. Add a new city/term to SEARCH_QUERIES and only
    that new query hits the Google API.

    fresh=True ignores the skip list and re-searches every query (use this to
    refresh stale data — e.g. a business that has since added a website will
    then drop out). It still merges into the existing store rather than wiping
    it.
    """
    if not GOOGLE_PLACES_API_KEY:
        raise RuntimeError("GOOGLE_PLACES_API_KEY is not set. Add it to your .env file.")

    store = load_store()
    leads_by_id: dict = store["leads"]
    searched: list[str] = store["searched_queries"]
    new_count = 0

    for query in SEARCH_QUERIES:
        if query in searched and not fresh:
            print(f"  Skipping (already searched): {query}")
            continue

        print(f"  Searching: {query}")
        try:
            places = _search_one(query)
        except requests.HTTPError as e:
            print(f"    ! Google API error: {e} — skipping this query")
            continue

        for p in places:
            lead = _extract_lead(p)
            if lead is None or not lead["place_id"]:
                continue
            pid = lead["place_id"]
            if pid not in leads_by_id:
                new_count += 1
            # Always refresh the stored copy (reviews/hours/website may change).
            leads_by_id[pid] = lead

        if query not in searched:
            searched.append(query)
        time.sleep(0.5)  # be polite to the API

    save_store(store)

    leads = list(leads_by_id.values())
    print(f"  {new_count} new lead(s) this run; {len(leads)} total in the store.")
    return leads
