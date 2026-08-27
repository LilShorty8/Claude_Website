"""
backend/notify.py — tell the business owner about a new lead.

Every channel is optional. With nothing configured, a new lead just prints to the
server console (which is fine for local MVP testing). Configure Resend for email
and/or Twilio for SMS in backend/.env to notify for real.

Network calls use urllib from the standard library so there are no extra deps.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from config import (
    NOTIFY_FROM_EMAIL,
    RESEND_API_KEY,
    TWILIO_ACCOUNT_SID,
    TWILIO_AUTH_TOKEN,
    TWILIO_FROM_NUMBER,
)


def _post_json(url: str, headers: dict[str, str], payload: dict[str, Any]) -> None:
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp.read()


def _post_form(url: str, headers: dict[str, str], fields: dict[str, str]) -> None:
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp.read()


def _send_email(to_email: str, subject: str, body: str) -> None:
    if not (RESEND_API_KEY and to_email):
        return
    try:
        _post_json(
            "https://api.resend.com/emails",
            {
                "Authorization": f"Bearer {RESEND_API_KEY}",
                "Content-Type": "application/json",
            },
            {
                "from": NOTIFY_FROM_EMAIL,
                "to": [to_email],
                "subject": subject,
                "text": body,
            },
        )
    except urllib.error.URLError as e:
        print(f"[notify] email failed: {e}")


def _send_sms(to_number: str, body: str) -> None:
    if not (TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_FROM_NUMBER and to_number):
        return
    auth = base64.b64encode(f"{TWILIO_ACCOUNT_SID}:{TWILIO_AUTH_TOKEN}".encode()).decode()
    try:
        _post_form(
            f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Messages.json",
            {
                "Authorization": f"Basic {auth}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            {"From": TWILIO_FROM_NUMBER, "To": to_number, "Body": body[:1500]},
        )
    except urllib.error.URLError as e:
        print(f"[notify] sms failed: {e}")


def notify_new_lead(business: dict[str, Any], lead: dict[str, Any]) -> None:
    """Fire-and-forget notification for a new lead/booking/chat capture."""
    biz_name = business.get("name", business.get("id", "your business"))
    source = lead.get("source", "form")
    summary = (
        f"New {source} lead for {biz_name}\n"
        f"Name:   {lead.get('name') or '—'}\n"
        f"Phone:  {lead.get('phone') or '—'}\n"
        f"Email:  {lead.get('email') or '—'}\n"
        f"Detail: {lead.get('detail') or '—'}"
    )
    # Always log to console — this is the MVP's guaranteed channel.
    print(f"\n=== LEAD NOTIFICATION ===\n{summary}\n=========================\n")

    _send_email(business.get("email", ""), f"New {source} lead — {biz_name}", summary)
    _send_sms(
        business.get("phone", ""),
        f"New {source} lead: {lead.get('name') or '?'} "
        f"{lead.get('phone') or ''} — {lead.get('detail') or ''}".strip(),
    )
