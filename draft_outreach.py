"""
draft_outreach.py — write a personalized cold email draft for each lead.

IMPORTANT: this DRAFTS emails for you to review and send yourself. It does not
send anything. Read every draft before sending. For US commercial email, follow
CAN-SPAM: an accurate "From"/subject, an accurate identity, and a working
opt-out. The footer below includes your identity and opt-out; keep it.

Personalized, low-volume, genuinely-useful outreach also just converts far
better than spam — and protects your sending domain.
"""

from anthropic import Anthropic

from config import (
    ANTHROPIC_API_KEY, CLAUDE_MODEL,
    YOUR_NAME, YOUR_BUSINESS, YOUR_EMAIL, YOUR_PHONE,
)

_client = None


def _client_lazy() -> Anthropic:
    global _client
    if _client is None:
        if not ANTHROPIC_API_KEY:
            raise RuntimeError("ANTHROPIC_API_KEY is not set. Add it to your .env file.")
        _client = Anthropic(api_key=ANTHROPIC_API_KEY)
    return _client


EMAIL_PROMPT = """Write a short, warm, non-salesy cold outreach email to the \
owner of a local HVAC business. I am a web designer who already built them a \
free demo website and want them to look at it.

Business: {name} in {address}, rated {rating} stars from {reviews} Google reviews.

Rules:
- Lead with a genuine, specific compliment about their reviews/reputation.
- The hook: I noticed they don't have a website, so I already built one for them \
to look at — link placeholder is {demo_link}.
- Friendly and brief (under 130 words). No hype, no pressure, no fake urgency.
- One clear call to action: take a look, reply if they'd like it made live.
- Plain text. Sign as {your_name} from {your_business}.
- Return ONLY the email body. No subject line, no preamble."""


def draft_email(lead: dict, demo_link: str = "[your demo link here]") -> dict:
    """Return {subject, body} for one lead. Review before sending."""
    client = _client_lazy()
    prompt = EMAIL_PROMPT.format(
        name=lead["name"],
        address=lead["address"],
        rating=lead.get("rating", "—"),
        reviews=lead.get("reviews", 0),
        demo_link=demo_link,
        your_name=YOUR_NAME,
        your_business=YOUR_BUSINESS,
    )
    msg = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=600,
        messages=[{"role": "user", "content": prompt}],
    )
    body = "".join(b.text for b in msg.content if b.type == "text").strip()

    # CAN-SPAM-compliant footer (real identity, address, opt-out).
    footer = (
        f"\n\n—\n{YOUR_NAME} · {YOUR_BUSINESS}\n"
        f"{YOUR_EMAIL} · {YOUR_PHONE}\n"
        f"Not interested? Reply 'no thanks' and I won't contact you again."
    )

    subject = f"Built a quick website for {lead['name']}"
    return {"subject": subject, "body": body + footer}
