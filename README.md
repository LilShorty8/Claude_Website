# HVAC Website Lead Pipeline (cold-call edition)

Finds local HVAC businesses that have **no website**, ranks the best prospects,
pulls their full contact info into a **call sheet** (phone numbers front and
center), auto-builds a demo site for each with Claude, and writes a tailored
**cold-call script** per lead so you can pick up the phone.

It never sends anything. The deliverable is a list of businesses to call.

The pitch that closes: you don't sell them on a website in the abstract — you
**hand them a finished one with their name on it** and ask if they want it made
live. Much harder to say no to on a call.

---

## Setup (on your Mac, ~10 minutes)

```bash
cd hvac_pipeline
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then open .env and paste in your two keys
```

You need two keys:

1. **Google Places API key** — enable the *Places API (New)* in a Google Cloud
   project at https://console.cloud.google.com → APIs & Services → Credentials.
2. **Anthropic API key** — from https://console.anthropic.com (you already have
   credits).

Then edit `config.py`:
- Set `SEARCH_QUERIES` to your target cities/terms.
- Fill in the `YOUR_NAME` / `YOUR_BUSINESS` / contact block (required for legal
  email — see below).

---

## Run it

```bash
python run_pipeline.py --dry-run     # find + rank only, ZERO Claude cost
python run_pipeline.py --top 5       # build sites + call scripts for top 5
python run_pipeline.py --no-sites    # call sheet + scripts only (cheaper)
```

Everything lands in `./output`:
- `call_sheet.csv` — every prospect, ranked, **phone number first** (plus hours,
  address, rating) — the file you actually dial from
- `leads.json` — the same data in full
- `sites/<business>/index.html` — a ready-to-host demo site each
- `scripts/NN_<business>.txt` — a tailored cold-call script each (with the lead's
  phone, hours, and a demo-site note at the top)

**Workflow:** open `call_sheet.csv` → call down the list, top score first → use
each lead's script as a guide. If you built demo sites, host them free (drag the
folder onto [Netlify Drop](https://app.netlify.com/drop), or use Cloudflare Pages
/ GitHub Pages) and offer to text or email the live link while you're on the call.

---

## What it costs

- **Google Places:** billed per search request. Google includes a recurring
  monthly free credit that covers plenty of testing. Check current pricing
  before big batches: https://mapsplatform.google.com/pricing/
- **Claude:** one site + one email per lead. Sonnet is cheap; `--dry-run` and
  `--no-sites` let you spend nothing / less while you tune your targeting.

Start with `--dry-run`, eyeball the leads, then spend.

---

## Play it straight (this protects you and converts better)

- **Don't scrape Google Maps in a browser.** It violates Google's Terms of
  Service and gets you blocked. This tool uses the official Places API instead.
- **The tool never contacts anyone.** It builds a call list and scripts; you
  make the calls. Read every script — Claude can get a detail wrong.
- **Cold-calling rules still apply.** Call during business hours (the call sheet
  shows each shop's hours), don't call anyone on the Do-Not-Call registry, and
  honor "take me off your list" immediately. Keep it personal and low-volume —
  it converts better and keeps you out of trouble.
- **No fake claims on the demo sites.** The generator is told not to invent
  awards, license numbers, or prices. Keep it that way.

---

## How it fits together

```
run_pipeline.py
   ├── find_leads.py        Google Places API → businesses with no websiteUri,
   │                        with phone + hours pulled for calling
   ├── score_leads.py       rank: many reviews + high rating + no site = best
   ├── build_site.py        UI/UX Pro Max → design system, then Claude → index.html
   └── draft_call_script.py Claude API → personalized cold-call script (you call)
```

Tweak `MIN_REVIEWS`, `SEARCH_QUERIES`, and the prompts in `build_site.py` /
`draft_call_script.py` to dial in your niche and voice.

---

## Working software on every site (the backend)

The demo sites aren't static mockups — each one ships a working **contact form,
AI-receptionist chat, and online booking**, all backed by one small service in
[`backend/`](backend/). When the pipeline builds a site it:

1. injects a widget that wires the form + adds chat/booking, pointing at `BACKEND_URL`;
2. registers the business on that backend (so it has a leads **dashboard** the
   owner can log into).

Leads land in the backend DB, notify the owner (console by default; optional
email/SMS), and show up at `/dashboard`. Locally this all runs on
`http://127.0.0.1:8000`; to make the sites work for real prospects you host the
backend once and point `BACKEND_URL` at it.

```bash
# run the backend locally
cd backend && pip install -r requirements.txt && uvicorn main:app --reload
```

- Backend overview & endpoints: [backend/README.md](backend/README.md)
- Make it live for prospects: [backend/DEPLOY.md](backend/DEPLOY.md)

---

## Design quality (UI/UX Pro Max skill)

The demo sites are built with help from the **UI/UX Pro Max** skill
(<https://github.com/nextlevelbuilder/ui-ux-pro-max-skill>), vendored into
`skills/ui-ux-pro-max/`. For each lead, `build_site.py` runs the skill's own
design-system engine — `skills/ui-ux-pro-max/scripts/search.py --design-system`
— to pick a tailored, WCAG-checked style, color palette, font pairing, effects,
and anti-patterns for that business, then injects that design system into the
site-build prompt so Claude follows it exactly.

- **No extra setup.** The skill is pure Python standard library (no `pip`
  install, no `npm`, no `uipro` CLI). It runs automatically inside the pipeline.
- **Stronger model for sites.** Site generation uses `SITE_MODEL` (default
  `claude-opus-4-8`) instead of the cheaper draft model, because that's where
  design quality matters most. Override it in `.env` (e.g. set it back to
  `claude-sonnet-4-6`) if your API key lacks Opus access or you want to save cost.
- **Graceful fallback.** If the skill folder is missing or its engine errors,
  the site still builds — just without the injected design system.

To preview what the engine recommends for a business, run it directly:

```bash
cd skills/ui-ux-pro-max/scripts
python3 search.py "HVAC heating cooling local trustworthy" --design-system --stack html-tailwind -f markdown
```
