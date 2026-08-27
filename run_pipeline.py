"""
run_pipeline.py — orchestrate the whole flow.

    1. Find HVAC businesses with no website   (Google Places API)
    2. Score & rank them                       (best prospects first)
    3. Build a demo website for the top N       (Claude API)
    4. Draft a personalized cold-CALL script    (Claude API)
    5. Write everything to ./output             (call_sheet.csv, sites/, scripts/)

This is a COLD-CALLING workflow: it never sends anything. It collects every
business's contact info — phone number front and center — into a call sheet,
and gives you a tailored call script per lead so you can pick up the phone.

Run:
    python run_pipeline.py              # full run, top 5 leads
    python run_pipeline.py --top 10     # build sites + scripts for top 10
    python run_pipeline.py --no-sites   # call sheet + scripts only (cheaper)
    python run_pipeline.py --dry-run    # just find & score, no Claude calls
    python run_pipeline.py --fresh      # re-search every query (refresh stale data)
    python run_pipeline.py --only "Ballwin Heating"  # build a site for one named lead

Leads accumulate across runs in output/leads_store.json. Re-running with an
unchanged config skips queries already searched (costs nothing) and just hands
back your growing list. Add a town/term to SEARCH_QUERIES to find more.
"""

import os
import csv
import json
import argparse

from config import OUTPUT_DIR
from find_leads import find_leads
from score_leads import score_and_sort
from build_site import build_site
from draft_call_script import draft_call_script


def write_call_sheet(leads: list[dict], out_dir: str) -> None:
    """Write a phone-forward call sheet — the columns you want while dialing."""
    path = os.path.join(out_dir, "call_sheet.csv")
    fields = [
        "phone", "name", "score", "hours", "rating", "reviews",
        "address", "phone_intl", "category", "business_status", "maps_url",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for lead in leads:
            w.writerow(lead)
    print(f"  Wrote {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description="HVAC website lead pipeline")
    ap.add_argument("--top", type=int, default=5, help="How many top leads to build sites/emails for")
    ap.add_argument("--no-sites", action="store_true", help="Skip website generation")
    ap.add_argument("--dry-run", action="store_true", help="Find & score only; no Claude API calls")
    ap.add_argument("--fresh", action="store_true",
                    help="Re-search every query instead of skipping ones already searched "
                         "(refreshes stale data; still merges into the existing store)")
    ap.add_argument("--only", type=str, default=None,
                    help="Build a site/script only for lead(s) whose name contains this text "
                         "(case-insensitive), instead of the top N")
    args = ap.parse_args()

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("[1/4] Finding website-less HVAC businesses...")
    leads = find_leads(fresh=args.fresh)
    if not leads:
        print("No leads found. Try different SEARCH_QUERIES or lower MIN_REVIEWS in config.py.")
        return

    print("[2/4] Scoring & ranking...")
    leads = score_and_sort(leads)
    write_call_sheet(leads, OUTPUT_DIR)

    # Save full lead data as JSON too
    with open(os.path.join(OUTPUT_DIR, "leads.json"), "w", encoding="utf-8") as f:
        json.dump(leads, f, indent=2)

    if args.dry_run:
        print("\nDry run complete. Top prospects to call:")
        for lead in leads[:args.top]:
            print(f"  [{lead['score']}] {lead['phone']}  {lead['name']} — {lead['reviews']} reviews")
        print(f"\nFull call list (phone numbers and all) -> {os.path.join(OUTPUT_DIR, 'call_sheet.csv')}")
        return

    # Pick which leads get a site + script. --only targets specific business(es)
    # by name; otherwise we take the top N by score.
    if args.only:
        needle = args.only.lower()
        targets = [lead for lead in leads if needle in lead["name"].lower()]
        if not targets:
            print(f"\nNo lead matches --only \"{args.only}\". Names in your call sheet:")
            for lead in leads:
                print(f"  - {lead['name']}")
            return
        print(f"\nMatched {len(targets)} lead(s) for --only \"{args.only}\".")
    else:
        targets = leads[:args.top]

    scripts_dir = os.path.join(OUTPUT_DIR, "scripts")
    os.makedirs(scripts_dir, exist_ok=True)

    for i, lead in enumerate(targets, 1):
        print(f"\n[3/4] ({i}/{len(targets)}) {lead['name']}")

        site_note = "[no demo site built — run without --no-sites to build one]"
        if not args.no_sites:
            try:
                site_path = build_site(lead, OUTPUT_DIR)
                print(f"      site -> {site_path}")
                site_note = f"(local file) {site_path}"
            except Exception as e:
                print(f"      ! site generation failed: {e}")

        print(f"[4/4] ({i}/{len(targets)}) drafting call script...")
        try:
            script = draft_call_script(lead)
            slug = lead["name"].lower().replace(" ", "-")
            spath = os.path.join(scripts_dir, f"{i:02d}_{slug}.txt")
            with open(spath, "w", encoding="utf-8") as f:
                f.write(f"CALL: {lead['name']}\n")
                f.write(f"PHONE: {lead['phone']}\n")
                if lead.get("phone_intl"):
                    f.write(f"PHONE (intl): {lead['phone_intl']}\n")
                f.write(f"ADDRESS: {lead['address']}\n")
                if lead.get("hours"):
                    f.write(f"HOURS: {lead['hours']}\n")
                f.write(f"RATING: {lead.get('rating', '—')} stars, {lead.get('reviews', 0)} reviews\n")
                f.write(f"DEMO SITE: {site_note}\n")
                f.write("\n--- CALL SCRIPT ---\n\n")
                f.write(script)
            print(f"      script -> {spath}")
        except Exception as e:
            print(f"      ! call script failed: {e}")

    print("\nDone. Your call sheet and scripts are in ./output.")
    print("Grab call_sheet.csv, dial the top prospects, and use each script as a guide.")
    print("If you built demo sites, host them free (Netlify Drop / Cloudflare Pages /")
    print("GitHub Pages) and offer to text or email the link while you're on the call.")


if __name__ == "__main__":
    main()
