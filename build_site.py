"""
build_site.py — generate a polished, single-file demo website for a lead
using the Claude API.

Strategy that closes deals: don't pitch a website in the abstract. BUILD the
thing first, host it, and send them a link to their own finished site. It's far
harder to say no to something that already exists with their name on it.

Each site is a self-contained index.html (inline CSS, no build step) so you can
drop it straight onto Netlify Drop, Cloudflare Pages, or GitHub Pages for free.
"""

from __future__ import annotations

import os
import re
import sys
import subprocess
from anthropic import Anthropic

import requests

from config import ADMIN_TOKEN, ANTHROPIC_API_KEY, BACKEND_URL, SITE_MODEL

_client = None

# --- UI/UX Pro Max skill (vendored under ./skills/ui-ux-pro-max) ---------------
# We run the skill's own design-system engine per lead to get a tailored,
# WCAG-checked design system (style + palette + fonts + effects + anti-patterns)
# and inject it into the build prompt. This is the same engine the skill exposes
# to Claude Code, just driven automatically from the pipeline.
_SKILL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skills", "ui-ux-pro-max")
_SKILL_SEARCH = os.path.join(_SKILL_DIR, "scripts", "search.py")

# --- frontend-design skill (vendored under ./skills/frontend-design) -----------
# Anthropic's frontend-design guidance: prose, not code. We inject its design
# philosophy (be distinctive, avoid templated AI defaults, one signature element,
# intentional copy) so the model designs with a point of view instead of falling
# back to generic HVAC-template output.
_FRONTEND_SKILL = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "skills", "frontend-design", "SKILL.md"
)
_philosophy_cache: str | None = None


def _client_lazy() -> Anthropic:
    global _client
    if _client is None:
        if not ANTHROPIC_API_KEY:
            raise RuntimeError("ANTHROPIC_API_KEY is not set. Add it to your .env file.")
        _client = Anthropic(api_key=ANTHROPIC_API_KEY)
    return _client


def _design_philosophy() -> str:
    """
    Load the frontend-design skill's guidance (the markdown body, minus YAML
    frontmatter). Cached after first read. Returns "" if the skill isn't present
    so the build still works without it.
    """
    global _philosophy_cache
    if _philosophy_cache is not None:
        return _philosophy_cache
    if not os.path.exists(_FRONTEND_SKILL):
        _philosophy_cache = ""
        return ""
    try:
        with open(_FRONTEND_SKILL, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        _philosophy_cache = ""
        return ""
    # Strip the leading "--- ... ---" YAML frontmatter block, keep the guidance.
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            text = parts[2]
    _philosophy_cache = text.strip()
    return _philosophy_cache


def _design_system_for(lead: dict) -> str:
    """
    Ask the UI/UX Pro Max engine for a design system tailored to this business.
    Returns a markdown block to inject into the build prompt, or "" if the skill
    isn't available (in which case the site still builds, just without it).
    """
    if not os.path.exists(_SKILL_SEARCH):
        return ""
    category = lead.get("category", "HVAC")
    query = f"{category} heating cooling home services local trustworthy reliable"
    try:
        proc = subprocess.run(
            [
                sys.executable, _SKILL_SEARCH, query,
                "--design-system", "--stack", "html-tailwind",
                "-f", "markdown", "-p", lead.get("name", "Local HVAC"),
            ],
            cwd=os.path.join(_SKILL_DIR, "scripts"),
            capture_output=True, text=True, timeout=30,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
        print(f"      ! UI/UX skill returned no design system (rc={proc.returncode})")
    except Exception as e:
        print(f"      ! UI/UX skill failed ({e}); building without it")
    return ""


SITE_PROMPT = """You are the design lead at a small studio known for giving every \
local business a visual identity that could not be mistaken for anyone else's. \
Build a complete, production-grade ONE-PAGE marketing website for a local HVAC \
company. Output a single self-contained index.html with all CSS inline in a \
<style> tag and any JS inline. No external build step, no frameworks (a Google \
Fonts <link> is fine).

Business details:
- Name: {name}
- Location / service area: {address}
- Phone: {phone}
- Google rating: {rating} stars from {reviews} reviews
- Category: {category}

DESIGN PHILOSOPHY — this is your overarching approach; internalize it and design \
with a real point of view rather than a generic HVAC template:
{philosophy}
{design_system}
Build requirements (the quality floor — these are non-negotiable on top of the \
philosophy above):
- Sections: sticky header with a click-to-call button; a hero that opens with \
the most characteristic thing about this business; services (AC repair, heating, \
installation, maintenance, emergency service); a trust bar showing the REAL \
Google rating and review count; service-area mention; a contact section with the \
phone number and a request-service form; and a footer.
- The contact/request form MUST carry the attribute data-ttw-lead on the <form> \
element, and include fields with these exact name attributes: name="name", \
name="phone" (type="tel"), and name="details". Include a status message element \
with id="formMsg" just after the form's submit button. (A separate script wires \
this form to a real backend; do not add your own fetch/submit code — a simple \
client-side preventDefault acknowledgement is fine as a fallback.)
- Primary CTAs: "Call Now" (tel: link) and "Request Service". All phone links \
must be tap-friendly tel: links.
- Mobile-first and fully responsive (check 375 / 768 / 1024 / 1440). Visible \
keyboard focus states. Respect prefers-reduced-motion.
- Fast: no heavy libraries. Use motion deliberately, not as decoration.
- Use SVG icons (Heroicons/Lucide style), never emojis as icons.
- Write copy that sounds like THIS specific local business (see the writing \
guidance in the philosophy). Do NOT invent fake awards, license numbers, or prices.

Return ONLY the raw HTML, starting with <!DOCTYPE html>. No markdown fences, no \
explanation."""


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "lead"


def _inject_widget(html: str, business_id: str) -> str:
    """
    Insert the Two Toned Web widget loader before </body>. The widget wires the
    contact form to the backend and adds the AI-receptionist chat + booking.
    """
    snippet = (
        f'\n<!-- Two Toned Web lead widget -->\n'
        f'<script>window.TTW={{businessId:"{business_id}",'
        f'apiBase:"{BACKEND_URL.rstrip("/")}"}};</script>\n'
        f'<script src="{BACKEND_URL.rstrip("/")}/widget.js" defer></script>\n'
    )
    if "</body>" in html:
        return html.replace("</body>", snippet + "</body>", 1)
    return html + snippet


def _register_business(lead: dict, business_id: str) -> None:
    """
    Register/refresh this business in the backend at BACKEND_URL via its admin
    API, so the business lands in the SAME backend the generated site will call
    (local in dev, your deployed server in production). Prints the owner's
    dashboard login the first time a business is created.

    Best-effort: if the backend isn't reachable, the site still builds — you can
    register it later (re-run the pipeline once the backend is up, or use
    backend/seed.py locally).
    """
    url = f"{BACKEND_URL.rstrip('/')}/api/v1/admin/businesses"
    try:
        resp = requests.post(
            url,
            headers={"X-Admin-Token": ADMIN_TOKEN},
            json={
                "business_id": business_id,
                "name": lead["name"],
                "phone": lead.get("phone", ""),
                "address": lead.get("address", ""),
            },
            timeout=15,
        )
        if resp.status_code == 200:
            data = resp.json()
            if data.get("created") and data.get("password"):
                print(f"      → dashboard login: id='{business_id}'  "
                      f"password='{data['password']}'  ({data.get('dashboard_url', '')})")
        elif resp.status_code == 401:
            print("      ! backend rejected admin token — check ADMIN_TOKEN matches "
                  "on both sides; site built, register later")
        else:
            print(f"      ! backend register failed (HTTP {resp.status_code}); "
                  f"site built, register later")
    except requests.RequestException as e:
        print(f"      ! backend not reachable at {BACKEND_URL} ({e}); "
              f"site built — start/deploy the backend, then re-run to register")


def build_site(lead: dict, out_dir: str) -> str:
    """Generate a demo site for one lead. Returns the path to the written file."""
    client = _client_lazy()

    philosophy = _design_philosophy()
    if not philosophy:
        philosophy = ("Make deliberate, opinionated choices about palette, typography, "
                      "and layout specific to this business. Avoid templated, generic "
                      "AI-looking design.")

    design_system = _design_system_for(lead)
    if design_system:
        design_block = (
            "\nDESIGN SYSTEM (researched by UI/UX Pro Max — a strong, "
            "accessibility-checked starting point):\n"
            f"{design_system}\n"
            "Use its exact hex values as your palette and its font pairing (loaded "
            "from Google Fonts), and treat its WCAG/contrast checklist and "
            "anti-patterns as HARD rules. You may push the layout, hero, and "
            "type treatment further per the DESIGN PHILOSOPHY to avoid a generic "
            "look — but never drop below its accessibility floor.\n"
        )
    else:
        design_block = ""

    prompt = SITE_PROMPT.format(
        name=lead["name"],
        address=lead["address"],
        phone=lead.get("phone", "(call for details)"),
        rating=lead.get("rating", "—"),
        reviews=lead.get("reviews", 0),
        category=lead.get("category", "HVAC"),
        philosophy=philosophy,
        design_system=design_block,
    )

    msg = client.messages.create(
        model=SITE_MODEL,
        max_tokens=16000,  # a full inline-CSS page can exceed 8K output tokens
        messages=[{"role": "user", "content": prompt}],
    )

    html = "".join(block.text for block in msg.content if block.type == "text")
    # Strip accidental markdown fences just in case.
    html = re.sub(r"^```html\n?|```$", "", html.strip()).strip()

    # Make the demo a working product: wire the form + add chat/booking, and
    # register the business in the backend so its dashboard exists.
    business_id = _slug(lead["name"])
    _register_business(lead, business_id)
    html = _inject_widget(html, business_id)

    site_dir = os.path.join(out_dir, "sites", _slug(lead["name"]))
    os.makedirs(site_dir, exist_ok=True)
    path = os.path.join(site_dir, "index.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path
