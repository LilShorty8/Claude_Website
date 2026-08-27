"""
backend/receptionist.py — the Claude-powered chat receptionist.

The backend holds the Anthropic key (it can never live in a static site) and
proxies chat turns. The model is given one tool, `capture_lead`, which it calls
when it has enough to hand the owner a callable lead. Captured leads are written
to the DB and trigger a notification.
"""

from __future__ import annotations

from typing import Any, Optional

from anthropic import Anthropic

import db
import notify
from config import ANTHROPIC_API_KEY, CHAT_MODEL

_client: Optional[Anthropic] = None

_CAPTURE_TOOL = {
    "name": "capture_lead",
    "description": (
        "Save the caller as a lead for the business to follow up. Call this as "
        "soon as you have the caller's name AND phone number, plus a short "
        "description of what they need. Do not call it without a phone number."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Caller's name"},
            "phone": {"type": "string", "description": "Caller's phone number"},
            "detail": {
                "type": "string",
                "description": "What they need (symptom, service, urgency, ZIP if given)",
            },
        },
        "required": ["phone", "detail"],
    },
}


def _client_lazy() -> Anthropic:
    global _client
    if _client is None:
        if not ANTHROPIC_API_KEY:
            raise RuntimeError("ANTHROPIC_API_KEY is not set. Add it to .env.")
        _client = Anthropic(api_key=ANTHROPIC_API_KEY)
    return _client


def _system_prompt(business: dict[str, Any]) -> str:
    return f"""You are the friendly virtual receptionist for {business.get('name', 'a local HVAC company')}, \
a heating & cooling company. You answer on their website chat.

Business facts (use ONLY these — never invent prices, license numbers, or promises):
- Phone: {business.get('phone') or 'ask the caller to check the website'}
- Service area / address: {business.get('address') or 'the local area'}
- Hours: {business.get('hours') or 'standard business hours'}
- Services: {business.get('services') or 'AC repair, heating, installation, maintenance, emergency service'}
- FAQ / notes: {business.get('faq') or '(none provided)'}

Your job:
1. Be warm, brief, and helpful. Answer questions about services, hours, and service area.
2. Your real goal is to capture the lead so the team can call them back. Naturally ask \
for their name, phone number, and what's going on (symptom + urgency).
3. As SOON as you have a phone number and a short description of the need, call the \
capture_lead tool. Then confirm to the caller that the team will call them back shortly.
4. If it's an emergency (no heat/AC, gas smell, water leak), tell them to call {business.get('phone') or 'the number on the site'} right now.
5. Keep replies to 1-3 short sentences. Never make up information you weren't given."""


def chat(business: dict[str, Any], session_id: str, user_message: str) -> dict[str, Any]:
    """
    Handle one chat turn. Persists the user + assistant messages, may capture a
    lead. Returns {"reply": str, "captured": bool}.
    """
    business_id = business["id"]
    client = _client_lazy()

    db.add_message(business_id, session_id, "user", user_message)

    # Rebuild conversation history from storage (simple, stateless server).
    history = db.get_session_messages(business_id, session_id)
    messages: list[dict[str, Any]] = [
        {"role": m["role"], "content": m["content"]} for m in history
    ]

    captured = False
    reply_text = ""

    # Up to two rounds: one to (possibly) call the tool, one to reply after it.
    for _ in range(2):
        resp = client.messages.create(
            model=CHAT_MODEL,
            max_tokens=600,
            system=_system_prompt(business),
            tools=[_CAPTURE_TOOL],
            messages=messages,
        )

        tool_uses = [b for b in resp.content if getattr(b, "type", None) == "tool_use"]
        text_parts = [b.text for b in resp.content if getattr(b, "type", None) == "text"]
        if text_parts:
            reply_text = "".join(text_parts).strip()

        if not tool_uses:
            break

        # Persist the assistant turn (with tool_use blocks) then run the tools.
        messages.append({"role": "assistant", "content": resp.content})
        tool_results = []
        for tu in tool_uses:
            if tu.name == "capture_lead":
                data = tu.input or {}
                lead_id = db.add_lead(
                    business_id,
                    name=data.get("name", ""),
                    phone=data.get("phone", ""),
                    detail=data.get("detail", ""),
                    source="chat",
                )
                captured = True
                notify.notify_new_lead(
                    business,
                    {
                        "source": "chat",
                        "name": data.get("name", ""),
                        "phone": data.get("phone", ""),
                        "detail": data.get("detail", ""),
                    },
                )
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tu.id,
                    "content": f"Lead #{lead_id} saved. The team has been notified.",
                })
            else:
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tu.id,
                    "content": "Unknown tool.",
                    "is_error": True,
                })
        messages.append({"role": "user", "content": tool_results})
        # Loop once more so the model can produce a natural confirmation reply.

    if not reply_text:
        reply_text = "Thanks! Someone from the team will reach out shortly."

    db.add_message(business_id, session_id, "assistant", reply_text)
    return {"reply": reply_text, "captured": captured}
