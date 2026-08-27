"""
backend/config.py — settings for the lead-capture backend.

Reads from environment / a .env file. Falls back to the project root .env so you
can keep one keys file for the whole repo if you like.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent

# Load backend/.env first (if present), then the repo-root .env as a fallback.
load_dotenv(_HERE / ".env")
load_dotenv(_ROOT / ".env")

# --- Anthropic (powers the AI receptionist) ---
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
# A small, fast, cheap model is the right call for a chat receptionist.
CHAT_MODEL = os.getenv("CHAT_MODEL", "claude-haiku-4-5-20251001")

# --- Database ---
# SQLite file lives next to this module by default. Override with DATABASE_PATH.
DATABASE_PATH = os.getenv("DATABASE_PATH", str(_HERE / "data" / "backend.db"))

# --- Server / public URL ---
# The base URL the static sites will call. In local dev this is localhost; in
# production set it to your deployed backend's URL (e.g. https://api.example.com).
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000")

# Secret used to sign dashboard session cookies. CHANGE THIS in production.
SESSION_SECRET = os.getenv("SESSION_SECRET", "dev-insecure-change-me")

# Shared secret the pipeline uses to register businesses via the admin API.
# Must match ADMIN_TOKEN wherever build_site.py runs. CHANGE THIS in production.
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "dev-admin-token")

# True when we're clearly running locally (used to gate loud prod warnings).
IS_LOCAL = "localhost" in PUBLIC_BASE_URL or "127.0.0.1" in PUBLIC_BASE_URL

# --- Notifications (all optional; without them, leads just log to console) ---
# Resend (https://resend.com) email notify. Leave blank to disable email.
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
NOTIFY_FROM_EMAIL = os.getenv("NOTIFY_FROM_EMAIL", "leads@example.com")

# Twilio SMS notify. Leave blank to disable SMS.
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER", "")
