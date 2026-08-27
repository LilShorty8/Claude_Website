"""
backend/seed.py — register a business (and set a dashboard password).

Use it to wire a site that was built before the backend existed, or to reset a
password. Business ID must match the site's folder name under output/sites/.

    python seed.py --id american-society-of-heating-cooling-specialists \\
        --name "American Society of Heating & Cooling Specialists" \\
        --phone "(314) 337-8337" --password mypass123

With no --password, a random one is generated and printed.
"""

from __future__ import annotations

import argparse
import secrets

import db


def main() -> None:
    ap = argparse.ArgumentParser(description="Register/update a business.")
    ap.add_argument("--id", required=True, help="business_id (site folder slug)")
    ap.add_argument("--name", required=True)
    ap.add_argument("--phone", default="")
    ap.add_argument("--email", default="", help="where lead notifications go")
    ap.add_argument("--address", default="")
    ap.add_argument("--hours", default="")
    ap.add_argument("--services", default="AC repair, heating, installation, maintenance, emergency service")
    ap.add_argument("--faq", default="")
    ap.add_argument("--password", default="", help="dashboard password (random if omitted)")
    args = ap.parse_args()

    db.init_db()
    existing = db.get_business(args.id)
    # Set a password only when one is given, or when the business is brand new.
    # Re-registering an existing business (e.g. a pipeline re-run) keeps its login.
    if args.password:
        password = args.password
    elif existing:
        password = None
    else:
        password = secrets.token_urlsafe(9)

    db.upsert_business(
        args.id,
        args.name,
        phone=args.phone,
        email=args.email,
        address=args.address,
        hours=args.hours,
        services=args.services,
        faq=args.faq,
        password=password,
    )
    print(f"Registered '{args.id}'.")
    if password:
        print(f"  Dashboard login → id='{args.id}'  password='{password}'")
    else:
        print(f"  (kept existing dashboard password for '{args.id}')")


if __name__ == "__main__":
    main()
