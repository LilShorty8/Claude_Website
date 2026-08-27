"""
config.py — central settings for the HVAC lead pipeline.

Keys are read from environment variables (or a .env file in this folder).
Never hard-code keys here or commit them to git.
"""

import os
from dotenv import load_dotenv

load_dotenv()  # loads a local .env file if present

# --- API keys (set these in .env) ---
GOOGLE_PLACES_API_KEY = os.getenv("GOOGLE_PLACES_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# --- Claude model ---
# Cheaper/faster for drafts; bump to an Opus model for higher-quality sites.
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")

# Site generation is where design quality matters most, so it defaults to a
# stronger model with better design instincts. Override with the SITE_MODEL env
# var (e.g. set it to claude-sonnet-4-6 if your key lacks Opus access or to save
# cost). Falls back to CLAUDE_MODEL if SITE_MODEL is unset.
SITE_MODEL = os.getenv("SITE_MODEL", "claude-opus-4-8")

# --- Backend (lead-capture service under ./backend) ---
# Base URL the generated sites call for form submits, chat, and booking. In local
# dev this is the uvicorn server; in production set BACKEND_URL to your deployed
# backend. Leave it as-is and the injected widget just points at localhost.
BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")

# Shared admin secret the pipeline uses to register each business with the
# backend at BACKEND_URL. Must match the backend's ADMIN_TOKEN. Change both in
# production (set the same value in .env here and in the deployed backend's env).
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "dev-admin-token")

# --- Search defaults ---
# Each (query) is sent to the Google Places Text Search endpoint.
# Add as many cities/terms as you like.
SEARCH_QUERIES = [
    # --- Original 3 (already searched; skipped on re-run unless --fresh) ---
    "HVAC contractor in Town and Country, MO",
    "air conditioning repair in Chesterfield, MO",
    "heating and cooling in Ballwin, MO",
    # --- More west St. Louis County towns (varied terms widen coverage) ---
    "HVAC contractor in Wildwood, MO",
    "air conditioning repair in Ellisville, MO",
    "heating and cooling in Manchester, MO",
    "furnace repair in Kirkwood, MO",
    "HVAC company in Webster Groves, MO",
    "AC installation in Des Peres, MO",
    "heating and cooling in Creve Coeur, MO",
    "HVAC contractor in Maryland Heights, MO",
    "air conditioning repair in Eureka, MO",
    "furnace repair in Valley Park, MO",
    "heating repair in Fenton, MO",
    "HVAC company in Sunset Hills, MO",
]

# Only keep businesses with at least this many reviews.
# Lots of reviews + no website = an established business with money that is
# leaving leads on the table. Those are your best prospects.
MIN_REVIEWS = 8

# Where outputs get written
OUTPUT_DIR = "output"

# --- YOUR details, used to introduce yourself in the cold-call scripts (and
#     handy if you text/email the demo link during a call). Fill these in. ---
YOUR_NAME = "George Avagyan"
YOUR_BUSINESS = "Two Toned Web"
YOUR_EMAIL = "twotonedwebdev@gmail.com"
YOUR_PHONE = "(314)-370-4435"
