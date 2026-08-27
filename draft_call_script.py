"""
draft_call_script.py — write a short, personalized COLD-CALL script for each lead.

This replaces the old email-drafting step. The goal is no longer to send anything
automatically — it's to hand you everything you need to pick up the phone and
call the business yourself: their number, their hours, and a tight opener tuned
to that specific shop.

Keep it conversational. A call script you read word-for-word sounds like a
telemarketer; use this as a guide, not a script to recite.
"""

from anthropic import Anthropic

from config import (
    ANTHROPIC_API_KEY, CLAUDE_MODEL,
    YOUR_NAME, YOUR_BUSINESS,
)

_client = None


def _client_lazy() -> Anthropic:
    global _client
    if _client is None:
        if not ANTHROPIC_API_KEY:
            raise RuntimeError("ANTHROPIC_API_KEY is not set. Add it to your .env file.")
        _client = Anthropic(api_key=ANTHROPIC_API_KEY)
    return _client


CALL_PROMPT = """Write a short cold-CALL script (not an email) for me to use \
when I phone the owner of a local HVAC business. I am a web designer, and I have \
already built them a free demo website that I want them to look at.

Business: {name} in {address}, rated {rating} stars from {reviews} Google reviews.
Their phone: {phone}

Write it as a phone call, structured with these labeled beats:
- OPENER: a warm one-liner that names the business and a genuine, specific \
compliment about their reviews/reputation. Ask if I caught them at an ok time.
- HOOK: I noticed they don't have a website, so I already built one for them — \
offer to text or email them the link right now so they can look while we talk.
- VALUE: one sentence on why an established, well-reviewed shop with no website \
is leaving easy local jobs on the table.
- OBJECTIONS: 2-3 likely pushbacks ("not interested", "too busy", "how much?") \
with a short, friendly one-line response to each.
- CLOSE: a low-pressure ask — can I send the link, and would they take 5 minutes \
later this week to look at it.

Rules:
- Sound like a real person, casual and confident, NOT a telemarketer reading a script.
- Short. No hype, no fake urgency, no invented facts about their business.
- I am {your_name} from {your_business} — use that when I introduce myself.
- Return ONLY the script with the labeled beats. No preamble, no sign-off."""


def draft_call_script(lead: dict) -> str:
    """Return a cold-call script (string) for one lead."""
    client = _client_lazy()
    prompt = CALL_PROMPT.format(
        name=lead["name"],
        address=lead["address"],
        rating=lead.get("rating", "—"),
        reviews=lead.get("reviews", 0),
        phone=lead.get("phone", ""),
        your_name=YOUR_NAME,
        your_business=YOUR_BUSINESS,
    )
    msg = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=700,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(b.text for b in msg.content if b.type == "text").strip()
