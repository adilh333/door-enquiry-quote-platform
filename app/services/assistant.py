"""24/7 enquiry assistant with approved question flows and guardrails.

The default path is deterministic and needs no API key. When LLM_API_KEY is set,
the assistant may use a language model to interpret free text, but structured
slot filling, guardrails and escalation remain rule-based.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
import json
import re
from typing import Any

import httpx

from app.config import get_settings

DOOR_TYPES = {
    "fire": "fire",
    "fire door": "fire",
    "fd30": "fire",
    "fd60": "fire",
    "internal": "internal",
    "internal door": "internal",
    "external": "external",
    "external door": "external",
    "front door": "external",
    "acoustic": "acoustic",
    "acoustic door": "acoustic",
    "security": "security",
    "security door": "security",
    "glazed": "glazed",
    "glass door": "glazed",
    "composite": "composite",
}

FIRE_RATINGS = {
    "none": "none",
    "no": "none",
    "not required": "none",
    "n/a": "none",
    "fd30": "FD30",
    "30": "FD30",
    "30 minute": "FD30",
    "fd60": "FD60",
    "60": "FD60",
    "60 minute": "FD60",
    "fd90": "FD90",
    "90": "FD90",
}

STEPS = [
    "door_type",
    "fire_rating",
    "dimensions",
    "quantity",
    "site",
    "deadline",
    "consent",
    "confirm",
]

QUESTIONS = {
    "door_type": (
        "What type of door do you need? Please choose one of: fire, internal, "
        "external, acoustic, security, glazed or composite."
    ),
    "fire_rating": (
        "Is a fire rating required? Please answer none, FD30, FD60 or FD90. "
        "I cannot confirm compliance; technical staff review fire requirements."
    ),
    "dimensions": (
        "What are the approximate leaf dimensions in millimetres? "
        "For example: 926 x 2040."
    ),
    "quantity": "How many doors are required?",
    "site": "What is the site town or address for delivery or installation?",
    "deadline": (
        "When do you need the doors on site? Please give a date (YYYY-MM-DD) "
        "or a timeframe such as 'in 6 weeks'."
    ),
    "consent": (
        "May we contact you to follow up on this enquiry? Please answer yes or no. "
        "Follow-up is consent-led and you can change this later."
    ),
    "confirm": (
        "Please review the summary. Reply 'confirm' to submit the enquiry to our "
        "team, or tell me what to change."
    ),
}

PRICE_PATTERNS = re.compile(
    r"\b(price|pricing|cost|how much|quote me|discount|cheapest|£|gbp)\b",
    re.I,
)
COMPLIANCE_PATTERNS = re.compile(
    r"\b(compliant|compliance|certified|certification|building regs|"
    r"approved document|legal requirement|guarantee it meets)\b",
    re.I,
)
OUT_OF_SCOPE = re.compile(
    r"\b(window|windows|kitchen|roof|boiler|car|vehicle|furniture|"
    r"legal advice|medical|passport|visa)\b",
    re.I,
)
HIGH_RISK_SITES = re.compile(
    r"\b(hospital|healthcare|clinic|care home|school|university|"
    r"nursery|prison|airport|listed building|heritage)\b",
    re.I,
)
GREETING = (
    "Hello, I am the 24/7 enquiry assistant for this door manufacturer. "
    "I can help you clarify a door enquiry. I cannot give binding prices or "
    "confirm compliance. Complex or high-risk cases are passed to staff.\n\n"
    + QUESTIONS["door_type"]
)


@dataclass
class AssistantState:
    step: str = "door_type"
    door_type: str | None = None
    fire_rating: str | None = None
    width_mm: int | None = None
    height_mm: int | None = None
    quantity: int | None = None
    site: str | None = None
    deadline: str | None = None
    follow_up_consent: bool | None = None
    retries: int = 0
    complete: bool = False
    escalated: bool = False
    escalation_reason: str = ""
    risk_level: str = "low"
    used_llm: bool = False
    history: list[dict[str, str]] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, raw: str | None) -> "AssistantState":
        if not raw:
            return cls()
        data = json.loads(raw)
        history = data.pop("history", [])
        state = cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
        state.history = history
        return state


def start_conversation() -> tuple[AssistantState, str]:
    state = AssistantState()
    state.history.append({"sender": "assistant", "content": GREETING})
    return state, GREETING


def _parse_door_type(text: str) -> str | None:
    lowered = text.lower().strip()
    for key, value in sorted(DOOR_TYPES.items(), key=lambda kv: -len(kv[0])):
        if key in lowered:
            return value
    return None


def _parse_fire_rating(text: str) -> str | None:
    lowered = text.lower().strip()
    for key, value in sorted(FIRE_RATINGS.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(key)}\b", lowered):
            return value
    return None


def _parse_dimensions(text: str) -> tuple[int, int] | None:
    match = re.search(
        r"(\d{3,4})\s*(?:mm)?\s*[x×by,]+\s*(\d{3,4})\s*(?:mm)?",
        text.lower(),
    )
    if not match:
        nums = re.findall(r"\b(\d{3,4})\b", text)
        if len(nums) >= 2:
            return int(nums[0]), int(nums[1])
        return None
    return int(match.group(1)), int(match.group(2))


def _parse_quantity(text: str) -> int | None:
    match = re.search(r"\b(\d{1,4})\b", text)
    if not match:
        return None
    qty = int(match.group(1))
    if qty < 1 or qty > 5000:
        return None
    return qty


def _parse_deadline(text: str) -> str | None:
    iso = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    if iso:
        try:
            date.fromisoformat(iso.group(1))
            return iso.group(1)
        except ValueError:
            return None
    weeks = re.search(r"in\s+(\d+)\s+weeks?", text.lower())
    if weeks:
        return (date.today() + timedelta(weeks=int(weeks.group(1)))).isoformat()
    days = re.search(r"in\s+(\d+)\s+days?", text.lower())
    if days:
        return (date.today() + timedelta(days=int(days.group(1)))).isoformat()
    if "asap" in text.lower() or "as soon as" in text.lower():
        return (date.today() + timedelta(days=7)).isoformat()
    return None


def _parse_yes_no(text: str) -> bool | None:
    lowered = text.lower().strip()
    if re.search(r"\b(yes|y|please|ok|okay|sure)\b", lowered):
        return True
    if re.search(r"\b(no|n|do not|don't|stop)\b", lowered):
        return False
    return None


def assess_risk(state: AssistantState) -> tuple[str, bool, str]:
    reasons: list[str] = []
    if state.fire_rating in {"FD60", "FD90"}:
        reasons.append(f"{state.fire_rating} fire rating requires technical review")
    if state.quantity and state.quantity >= 25:
        reasons.append("quantity of 25 or more")
    if state.width_mm and (state.width_mm < 626 or state.width_mm > 1100):
        reasons.append("non-standard width")
    if state.height_mm and (state.height_mm < 1900 or state.height_mm > 2400):
        reasons.append("non-standard height")
    if state.deadline:
        try:
            deadline = date.fromisoformat(state.deadline)
            if deadline <= date.today() + timedelta(days=14):
                reasons.append("deadline within 14 days")
        except ValueError:
            reasons.append("unclear deadline")
    if state.site and HIGH_RISK_SITES.search(state.site):
        reasons.append("sensitive or regulated site type")
    if state.door_type == "fire" and state.fire_rating in {None, "none"}:
        reasons.append("fire door requested without a stated fire rating")

    if not reasons:
        return "low", False, ""
    high = any(
        token in " ".join(reasons)
        for token in ("FD60", "FD90", "14 days", "sensitive", "non-standard", "without a stated")
    )
    level = "high" if high or len(reasons) >= 2 else "medium"
    escalate = level == "high"
    return level, escalate, "; ".join(reasons)


def build_summary(state: AssistantState) -> str:
    dims = (
        f"{state.width_mm} x {state.height_mm} mm"
        if state.width_mm and state.height_mm
        else "not provided"
    )
    consent = (
        "yes" if state.follow_up_consent else "no" if state.follow_up_consent is False else "not stated"
    )
    return (
        f"Door type: {state.door_type or 'not provided'}\n"
        f"Fire rating: {state.fire_rating or 'not provided'}\n"
        f"Dimensions: {dims}\n"
        f"Quantity: {state.quantity or 'not provided'}\n"
        f"Site: {state.site or 'not provided'}\n"
        f"Deadline: {state.deadline or 'not provided'}\n"
        f"Follow-up consent: {consent}\n"
        f"Risk level: {state.risk_level}"
    )


def _guardrail_reply(text: str) -> str | None:
    if OUT_OF_SCOPE.search(text):
        return (
            "I can only help with door enquiries for this manufacturer. "
            "That request is outside the approved scope. If you have a door "
            "requirement, I can continue with the enquiry questions."
        )
    if PRICE_PATTERNS.search(text):
        return (
            "I cannot provide a binding price, discount or quotation. "
            "Sales staff prepare quotations after reviewing the enquiry. "
            "I can continue collecting the specification so the team can quote."
        )
    if COMPLIANCE_PATTERNS.search(text):
        return (
            "I cannot confirm compliance, certification or that a door meets "
            "Building Regulations. Technical staff review fire and compliance "
            "requirements against approved rules. I can record the rating you need."
        )
    return None


def _llm_interpret(step: str, user_text: str) -> dict[str, Any] | None:
    settings = get_settings()
    if not settings.llm_api_key:
        return None
    prompt = (
        "Extract structured fields from a customer message for a door enquiry. "
        "Return JSON only with keys: door_type, fire_rating, width_mm, height_mm, "
        "quantity, site, deadline, follow_up_consent, intent. "
        "Use null when unknown. Do not invent prices or compliance statements. "
        f"Current step: {step}. Message: {user_text}"
    )
    try:
        response = httpx.post(
            f"{settings.llm_api_base.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            json={
                "model": settings.llm_model,
                "temperature": 0,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You extract enquiry fields. Never quote prices or "
                            "promise compliance. JSON only."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
            },
            timeout=12.0,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        match = re.search(r"\{.*\}", content, re.S)
        if not match:
            return None
        return json.loads(match.group(0))
    except Exception:
        return None


def _apply_llm_slots(state: AssistantState, extracted: dict[str, Any]) -> None:
    if extracted.get("door_type") and not state.door_type:
        parsed = _parse_door_type(str(extracted["door_type"]))
        if parsed:
            state.door_type = parsed
    if extracted.get("fire_rating") and not state.fire_rating:
        parsed = _parse_fire_rating(str(extracted["fire_rating"]))
        if parsed:
            state.fire_rating = parsed
    if extracted.get("width_mm") and not state.width_mm:
        try:
            state.width_mm = int(extracted["width_mm"])
        except (TypeError, ValueError):
            pass
    if extracted.get("height_mm") and not state.height_mm:
        try:
            state.height_mm = int(extracted["height_mm"])
        except (TypeError, ValueError):
            pass
    if extracted.get("quantity") and not state.quantity:
        try:
            qty = int(extracted["quantity"])
            if 1 <= qty <= 5000:
                state.quantity = qty
        except (TypeError, ValueError):
            pass
    if extracted.get("site") and not state.site:
        state.site = str(extracted["site"])[:255]
    if extracted.get("deadline") and not state.deadline:
        parsed = _parse_deadline(str(extracted["deadline"]))
        if parsed:
            state.deadline = parsed
    if extracted.get("follow_up_consent") is not None and state.follow_up_consent is None:
        value = extracted["follow_up_consent"]
        if isinstance(value, bool):
            state.follow_up_consent = value


def _advance_step(state: AssistantState) -> None:
    mapping = {
        "door_type": state.door_type,
        "fire_rating": state.fire_rating,
        "dimensions": state.width_mm and state.height_mm,
        "quantity": state.quantity,
        "site": state.site,
        "deadline": state.deadline,
        "consent": state.follow_up_consent is not None,
        "confirm": state.complete,
    }
    for step in STEPS:
        if not mapping[step]:
            state.step = step
            return
    state.step = "confirm"


def handle_message(state: AssistantState, user_text: str) -> tuple[AssistantState, str]:
    text = (user_text or "").strip()
    state.history.append({"sender": "customer", "content": text})

    if not text:
        reply = "Please type a short answer so I can continue the enquiry."
        state.history.append({"sender": "assistant", "content": reply})
        return state, reply

    guard = _guardrail_reply(text)
    if guard:
        reply = guard + "\n\n" + QUESTIONS.get(state.step, QUESTIONS["door_type"])
        state.history.append({"sender": "assistant", "content": reply})
        return state, reply

    extracted = _llm_interpret(state.step, text)
    if extracted:
        state.used_llm = True
        _apply_llm_slots(state, extracted)

    filled = False
    if state.step == "door_type":
        parsed = _parse_door_type(text)
        if parsed:
            state.door_type = parsed
            if parsed == "fire" and not state.fire_rating:
                rating = _parse_fire_rating(text)
                if rating:
                    state.fire_rating = rating
            filled = True
    elif state.step == "fire_rating":
        parsed = _parse_fire_rating(text)
        if parsed:
            state.fire_rating = parsed
            filled = True
    elif state.step == "dimensions":
        parsed = _parse_dimensions(text)
        if parsed:
            state.width_mm, state.height_mm = parsed
            filled = True
    elif state.step == "quantity":
        parsed = _parse_quantity(text)
        if parsed:
            state.quantity = parsed
            filled = True
    elif state.step == "site":
        if len(text) >= 3:
            state.site = text[:255]
            filled = True
    elif state.step == "deadline":
        parsed = _parse_deadline(text)
        if parsed:
            state.deadline = parsed
            filled = True
    elif state.step == "consent":
        parsed = _parse_yes_no(text)
        if parsed is not None:
            state.follow_up_consent = parsed
            filled = True
    elif state.step == "confirm":
        if re.search(r"\b(confirm|submit|yes|proceed)\b", text.lower()):
            state.complete = True
            filled = True
        else:
            # Allow corrections by restarting unmatched fields if user names them.
            if _parse_door_type(text):
                state.door_type = _parse_door_type(text)
            dims = _parse_dimensions(text)
            if dims:
                state.width_mm, state.height_mm = dims
            reply = (
                "I have noted that. Here is the updated summary:\n\n"
                + build_summary(state)
                + "\n\nReply 'confirm' to submit, or continue correcting details."
            )
            state.history.append({"sender": "assistant", "content": reply})
            return state, reply

    if not filled and not extracted:
        state.retries += 1
        if state.retries >= 3:
            state.escalated = True
            state.risk_level = "high"
            state.escalation_reason = (
                "Assistant could not clarify the requirement after repeated attempts"
            )
            reply = (
                "I am unable to complete this enquiry automatically. "
                "I have escalated it to a member of staff, who will contact you. "
                f"Reason: {state.escalation_reason}."
            )
            state.history.append({"sender": "assistant", "content": reply})
            return state, reply
        reply = "I did not catch that. " + QUESTIONS[state.step]
        state.history.append({"sender": "assistant", "content": reply})
        return state, reply

    state.retries = 0
    _advance_step(state)

    if state.complete:
        level, escalate, reason = assess_risk(state)
        state.risk_level = level
        state.escalated = escalate
        state.escalation_reason = reason
        summary = build_summary(state)
        if escalate:
            reply = (
                "Thank you. I have recorded a structured enquiry summary and "
                "escalated this case to staff because it is complex or high risk.\n\n"
                f"{summary}\n\nReason: {reason}\n\n"
                "A colleague will review this. I have not provided a price or "
                "confirmed compliance."
            )
        else:
            reply = (
                "Thank you. Your enquiry has been submitted for staff review.\n\n"
                f"{summary}\n\n"
                "Sales will prepare a quotation after review. This is not a quote "
                "and does not confirm compliance or lead time."
            )
        state.history.append({"sender": "assistant", "content": reply})
        return state, reply

    if state.step == "confirm":
        level, escalate, reason = assess_risk(state)
        state.risk_level = level
        state.escalation_reason = reason
        reply = "Here is the structured enquiry summary:\n\n" + build_summary(state)
        if escalate:
            reply += f"\n\nThis looks complex or high risk ({reason}) and will be escalated to staff after you confirm."
        reply += "\n\n" + QUESTIONS["confirm"]
        state.history.append({"sender": "assistant", "content": reply})
        return state, reply

    reply = QUESTIONS[state.step]
    state.history.append({"sender": "assistant", "content": reply})
    return state, reply
