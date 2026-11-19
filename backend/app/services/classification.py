"""Deterministic email classification rules (Python port of
``apps/web/src/lib/rules.ts``).

This module is a **pure, side-effect free** implementation of the documented
rules. It performs no I/O, makes no network calls, and never mutates global
state, so it can be exercised in isolation and reproduced across the
TypeScript and Python implementations.

Parity contract
---------------
``apps/web/src/lib/rules.ts`` and this module must produce identical
``category``, ``priority``, ``needs_review``, ``detected_deadline``,
``confidence`` and ``explanation`` for the same input. The shared fixtures in
``packages/shared/fixtures`` are the source of truth and are asserted by both
test suites (see ``tests/test_parity.py``).

Confidence is a **heuristic signal-agreement score in ``[0, 1]``**. It is *not*
a statistically calibrated probability.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from app.core.constants import CLASSIFIER_VERSION, REVIEW_THRESHOLD, is_bulk_category

__all__ = [
    "CLASSIFIER_VERSION",
    "REVIEW_THRESHOLD",
    "RuleInput",
    "ClassificationResult",
    "DeadlineResult",
    "classify_email",
    "detect_deadline",
]

FREE_EMAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "yahoo.com",
        "yahoo.co.in",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "icloud.com",
        "proton.me",
        "protonmail.com",
        "rediffmail.com",
    }
)

ACADEMIC_DOMAIN_PARTS = (".edu", ".ac.", ".university", ".college", "university.", "college.")
SUSPICIOUS_TLDS = (
    ".info",
    ".xyz",
    ".top",
    ".ru",
    ".tk",
    ".gq",
    ".cf",
    ".ml",
    ".buzz",
    ".click",
    ".link",
    ".country",
)

# Insertion order matters: the first brand match wins (mirrors the JS object).
BRANDS: dict[str, str] = {
    "paypal": "paypal.com",
    "google": "google.com",
    "gmail": "google.com",
    "microsoft": "microsoft.com",
    "outlook": "microsoft.com",
    "apple": "apple.com",
    "icloud": "apple.com",
    "amazon": "amazon.com",
    "netflix": "netflix.com",
    "instagram": "instagram.com",
    "facebook": "facebook.com",
    "whatsapp": "whatsapp.com",
    "linkedin": "linkedin.com",
    "steam": "steampowered.com",
    "sbi": "onlinesbi.sbi",
    "hdfc": "hdfcbank.com",
    "icici": "icicibank.com",
    "axis": "axisbank.com",
}

CREDENTIAL_TERMS = (
    "verify your account",
    "confirm your password",
    "update your password",
    "sign in to confirm",
    "login to verify",
    "confirm your identity",
    "validate your account",
    "account has been suspended",
    "account will be suspended",
    "unauthorized login",
    "unusual sign-in",
    "reactivate your account",
    "confirm your card",
    "update your billing",
    "enter your password",
    "provide your otp",
    "share your otp",
    "credit card details",
    "social security number",
    "click the link below to verify",
)

URGENCY_TERMS = (
    "immediately",
    "urgent",
    "within 24 hours",
    "within 24hrs",
    "final notice",
    "act now",
    "expires today",
    "last warning",
    "suspended",
    "locked",
    "failure to",
)

PAYMENT_REQUEST_TERMS = (
    "wire transfer",
    "gift card",
    "bitcoin",
    "crypto payment",
    "pay a fee",
    "processing fee",
    "release your package",
    "customs fee",
    "small fee",
)

SPAM_TERMS = (
    "you have won",
    "congratulations you",
    "claim your prize",
    "you are a winner",
    "free money",
    "no credit check",
    "earn extra cash",
    "earn money from home",
    "risk free",
    "click to claim",
    "cash prize",
    "lucky winner",
    "guaranteed loan",
    "pre-approved",
    "miracle",
    "penny stock",
    "double your income",
)

NEWSLETTER_TERMS = (
    "newsletter",
    "weekly digest",
    "digest",
    "roundup",
    "bulletin",
    "weekly update",
    "issue #",
)

PROMO_TERMS = (
    "sale",
    "% off",
    "percent off",
    "discount",
    "coupon",
    "deal",
    "limited time",
    "shop now",
    "buy now",
    "free shipping",
    "exclusive offer",
    "save up to",
    "clearance",
    "black friday",
    "promo code",
    "best price",
    "flash sale",
    "new arrival",
)

ACADEMIC_TERMS = (
    "assignment",
    "submission",
    "deadline",
    "exam",
    "examination",
    "quiz",
    "grade",
    "grades",
    "professor",
    "lecture",
    "semester",
    "course",
    "syllabus",
    "viva",
    "thesis",
    "internal assessment",
    "marks",
    "faculty",
)

JOB_TERMS = (
    "interview",
    "recruiter",
    "hiring",
    "opportunity",
    "candidate",
    "your application",
    "job",
    "role",
    "position",
    "offer letter",
    "hr team",
    "talent",
    "shortlisted",
    "screening",
    "resume",
    "cv",
)

FINANCE_TERMS = (
    "statement",
    "invoice",
    "payment",
    "due",
    "transaction",
    "bank",
    "credit card",
    "debited",
    "credited",
    "balance",
    "emi",
    "bill",
    "refund",
    "subscription renewal",
    "minimum due",
)

WORK_TERMS = (
    "meeting",
    "project",
    "deadline",
    "sprint",
    "standup",
    "stand-up",
    "client",
    "report",
    "pending",
    "deliverable",
    "review",
    "schedule",
)

TRANSACTIONAL_TERMS = (
    "your order",
    "order shipped",
    "your receipt",
    "verification code",
    "your code is",
    "one-time password",
    "password reset",
    "has been shipped",
    "delivered",
    "payment received",
    "booking confirmed",
    "appointment confirmed",
    "login alert",
    "security alert",
    "delivery status",
    "your ticket",
    "order confirmation",
)

AUTOMATED_SENDER_PARTS = (
    "no-reply",
    "noreply",
    "no_reply",
    "donotreply",
    "do-not-reply",
    "notifications",
    "notification",
    "alerts",
    "alert",
    "notify",
    "mailer",
    "receipts",
    "billing",
    "support",
    "accounts",
    "news",
)

AMBIGUOUS_DEADLINE_PHRASES = (
    "end of the month",
    "end of month",
    "next week",
    "sometime",
    "soon",
    "in the coming days",
    "asap",
)

_MONTHS = {
    "jan": 0, "january": 0, "feb": 1, "february": 1, "mar": 2, "march": 2,
    "apr": 3, "april": 3, "may": 4, "jun": 5, "june": 5, "jul": 6, "july": 6,
    "aug": 7, "august": 7, "sep": 8, "sept": 8, "september": 8, "oct": 9,
    "october": 9, "nov": 10, "november": 10, "dec": 11, "december": 11,
}


@dataclass(frozen=True)
class RuleInput:
    """Normalized email metadata supplied to the classifier."""

    from_name: str
    from_address: str
    subject: str
    snippet: str = ""
    body: str = ""
    received_at: str = ""
    to: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    has_attachments: bool = False


@dataclass(frozen=True)
class DeadlineResult:
    iso: str | None
    ambiguous: bool
    text: str | None


@dataclass(frozen=True)
class ClassificationResult:
    priority: str | None
    category: str
    confidence: float
    explanation: str
    suggested_action: str
    detected_deadline: str | None
    needs_review: bool
    classifier_version: str
    classified_at: str


@dataclass
class _Draft:
    category: str
    priority: str | None
    confidence: float
    explanation: str
    suggested_action: str
    deadline: str | None
    needs_review: bool


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def _domain_of(address: str) -> str:
    at = address.rfind("@")
    return "" if at == -1 else address[at + 1 :].lower()


def _local_part_of(address: str) -> str:
    # Mirrors JS `address.slice(0, address.lastIndexOf('@')).toLowerCase()`,
    # including the quirk that a missing '@' (index -1) drops the final char.
    at = address.rfind("@")
    return (address[:at] if at != -1 else address[:-1]).lower()


def _count_matches(haystack: str, needles: tuple[str, ...]) -> int:
    return sum(1 for needle in needles if needle in haystack)


def _first_match(haystack: str, needles: tuple[str, ...]) -> str | None:
    for needle in needles:
        if needle in haystack:
            return needle
    return None


def _is_academic_domain(domain: str) -> bool:
    return any(part in domain for part in ACADEMIC_DOMAIN_PARTS)


def _is_suspicious_domain(domain: str) -> bool:
    return any(domain.endswith(tld) for tld in SUSPICIOUS_TLDS)


def _clamp(value: float, low: float, high: float) -> float:
    return min(high, max(low, value))


def _js_round2(value: float) -> float:
    """Reproduce JavaScript's ``Math.round(x * 100) / 100`` (half up)."""
    scaled = value * 100
    rounded = math.floor(scaled + 0.5) if scaled >= 0 else math.ceil(scaled - 0.5)
    return rounded / 100


def _parse_iso(date_str: str) -> datetime | None:
    if not date_str:
        return None
    try:
        value = date_str.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except ValueError:
        return None


def _iso_day(value: datetime) -> str:
    return value.astimezone(timezone.utc).date().isoformat()


def _add_days(base: datetime, days: int) -> datetime:
    return base + timedelta(days=days)


def detect_deadline(text: str, received_at: str) -> DeadlineResult:
    """Resolve an explicit deadline. Ambiguous phrasing is reported but never
    turned into a fabricated date."""
    hay = _normalize(text)
    base = _parse_iso(received_at) or datetime.now(timezone.utc)

    ambiguous = _first_match(hay, AMBIGUOUS_DEADLINE_PHRASES)
    if ambiguous:
        return DeadlineResult(None, True, ambiguous)

    iso_match = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", hay)
    if iso_match:
        return DeadlineResult(f"{iso_match.group(1)}-{iso_match.group(2)}-{iso_match.group(3)}", False, iso_match.group(0))

    dmy_match = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", hay)
    if dmy_match:
        day = int(dmy_match.group(1))
        month = int(dmy_match.group(2))
        year = int(dmy_match.group(3))
        if 1 <= month <= 12 and 1 <= day <= 31:
            return DeadlineResult(
                _iso_day(datetime(year, month, day, tzinfo=timezone.utc)), False, dmy_match.group(0)
            )

    month_name = re.search(
        r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?\s*(\d{4})?\b",
        hay,
    )
    if month_name:
        day = int(month_name.group(1))
        month = _MONTHS.get(month_name.group(2))
        year = int(month_name.group(3)) if month_name.group(3) else base.year
        if month is not None:
            return DeadlineResult(_iso_day(datetime(year, month + 1, day, tzinfo=timezone.utc)), False, month_name.group(0))

    month_first = re.search(
        r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})?\b",
        hay,
    )
    if month_first:
        month = _MONTHS.get(month_first.group(1))
        day = int(month_first.group(2))
        year = int(month_first.group(3)) if month_first.group(3) else base.year
        if month is not None:
            return DeadlineResult(_iso_day(datetime(year, month + 1, day, tzinfo=timezone.utc)), False, month_first.group(0))

    relative = re.search(r"\b(?:in|within)\s+(\d{1,2})\s*(hours?|hrs?|days?|weeks?)\b", hay)
    if relative:
        amount = int(relative.group(1))
        unit = relative.group(2)
        if unit.startswith("hour") or unit.startswith("hr"):
            days = math.ceil(amount / 24)
        elif unit.startswith("week"):
            days = amount * 7
        else:
            days = amount
        return DeadlineResult(_iso_day(_add_days(base, days)), False, relative.group(0))

    if re.search(r"\btomorrow\b", hay):
        return DeadlineResult(_iso_day(_add_days(base, 1)), False, "tomorrow")
    if re.search(r"\btoday\b", hay):
        return DeadlineResult(_iso_day(base), False, "today")

    return DeadlineResult(None, False, None)


def _days_until(deadline: str, received_at: str) -> int:
    target = _parse_iso(deadline)
    now = _parse_iso(received_at)
    if target is None or now is None:
        return 0
    start_now = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
    start_target = datetime(target.year, target.month, target.day, tzinfo=timezone.utc)
    return round((start_target - start_now).total_seconds() / 86400)


def _finalize(draft: _Draft, classified_at: str) -> ClassificationResult:
    priority = None if is_bulk_category(draft.category) else draft.priority
    needs_review = draft.needs_review or draft.confidence < REVIEW_THRESHOLD
    return ClassificationResult(
        priority=priority,
        category=draft.category,
        confidence=_clamp(_js_round2(draft.confidence), 0, 1),
        explanation=draft.explanation,
        suggested_action=draft.suggested_action,
        detected_deadline=draft.deadline,
        needs_review=needs_review,
        classifier_version=CLASSIFIER_VERSION,
        classified_at=classified_at,
    )


def _priority_from_deadline(
    deadline: str | None, received_at: str, red_days: int, yellow_days: int, fallback: str
) -> str:
    if not deadline:
        return fallback
    days = _days_until(deadline, received_at)
    if days < 0:
        return fallback
    if days <= red_days:
        return "RED"
    if days <= yellow_days:
        return "YELLOW"
    return fallback


def _detect_phishing(input: RuleInput, hay: str, domain: str, display_name: str) -> _Draft | None:
    display = _normalize(display_name)
    brand: str | None = None
    official: str | None = None
    for candidate, candidate_domain in BRANDS.items():
        if candidate in display or candidate in hay:
            brand, official = candidate, candidate_domain
            break

    impersonates_brand = bool(brand and official and not domain.endswith(official))
    free_mail_impersonation = bool(brand and domain in FREE_EMAIL_DOMAINS)
    lookalike = bool(brand and domain and brand in domain) or bool(
        re.search(r"\b(secure|verify|account|login|update|support|billing)[-.]", domain)
    )
    suspicious_tld = _is_suspicious_domain(domain)

    credential = _count_matches(hay, CREDENTIAL_TERMS)
    urgency = _count_matches(hay, URGENCY_TERMS)
    payment = _count_matches(hay, PAYMENT_REQUEST_TERMS)
    generic_greeting = bool(re.search(r"\b(dear (customer|user|sir|madam|member|account holder|valued))\b", hay))

    domain_score = 0.0
    if impersonates_brand or free_mail_impersonation:
        domain_score += 0.45
    if suspicious_tld:
        domain_score += 0.2
    if lookalike:
        domain_score += 0.2

    content_score = 0.0
    if credential >= 1:
        content_score += 0.3
    if credential >= 2:
        content_score += 0.15
    if urgency >= 1 and credential >= 1:
        content_score += 0.15
    if payment >= 1:
        content_score += 0.3
    if generic_greeting:
        content_score += 0.1

    score = _clamp(domain_score + content_score, 0, 1)
    if score < 0.45:
        return None

    evidence: list[str] = []
    if impersonates_brand:
        evidence.append(f'sender claims to be "{brand}" but the domain "{domain}" is not the official {official}')
    if free_mail_impersonation:
        evidence.append(f'brand "{brand}" is sent from a free email address')
    if suspicious_tld:
        evidence.append("unusual sender domain ending")
    if credential >= 1:
        evidence.append("asks you to verify credentials or account details")
    if payment >= 1:
        evidence.append("requests payment outside a normal channel")
    if urgency >= 1:
        evidence.append("uses pressure/urgency language")

    strong = score >= 0.65
    return _Draft(
        category="Suspected Phishing",
        priority=None,
        confidence=_clamp(0.6 + score * 0.35, 0, 0.92) if strong else 0.5,
        explanation=f"Potential phishing: {'; '.join(evidence)}.",
        suggested_action="Do not click links or enter credentials. Verify the sender through an official channel before acting.",
        deadline=None,
        needs_review=not strong,
    )


def _detect_academic(input: RuleInput, hay: str, domain: str) -> _Draft | None:
    academic_domain = _is_academic_domain(domain)
    matches = _count_matches(hay, ACADEMIC_TERMS)
    if matches < (1 if academic_domain else 2):
        return None

    dl = detect_deadline(f"{input.subject} {input.body}", input.received_at)
    priority = _priority_from_deadline(dl.iso, input.received_at, 3, 7, "GREEN")
    confidence = _clamp(0.6 + (0.15 if academic_domain else 0) + min(matches, 3) * 0.05 + (0.05 if dl.iso else 0), 0, 0.95)

    explanation = (
        f"Academic email from an institutional domain" + (f" with a deadline around {dl.iso}" if dl.iso else "") + "."
        if academic_domain
        else f"Mentions academic terms ({matches} signals)"
        + (f" and a deadline around {dl.iso}" if dl.iso else "")
        + "."
    )
    if priority == "RED":
        action = "Act before the deadline — review requirements and submit early."
    elif priority == "YELLOW":
        action = "Add to your plan and prepare for this academic item."
    else:
        action = "No immediate action needed; keep for reference."

    return _Draft(
        category="Academic",
        priority=priority,
        confidence=confidence,
        explanation=explanation,
        suggested_action=action,
        deadline=dl.iso,
        needs_review=dl.ambiguous,
    )


def _detect_job(input: RuleInput, hay: str) -> _Draft | None:
    matches = _count_matches(hay, JOB_TERMS)
    if matches < 1:
        return None
    has_interview = "interview" in hay
    has_offer = bool(re.search(r"offer letter|we are pleased to offer|job offer", hay))
    is_recruiter = bool(re.search(r"recruiter|talent|hiring|opportunity|shortlisted|screening", hay))
    is_application = bool(re.search(r"your application|application status|candidate|resume|cv", hay))
    is_rejection = bool(
        re.search(r"not be moving forward|not shortlisted|not selected|unfortunately|other candidates|position has been filled", hay)
    )

    if not has_interview and not has_offer and not is_recruiter and not is_application:
        return None

    dl = detect_deadline(f"{input.subject} {input.body}", input.received_at)
    priority = "GREEN"
    action = "No immediate action needed."
    explanation = ""

    if is_rejection:
        priority = "GREEN"
        action = "No action required. Keep for your records."
        explanation = "Application status update (not selected)."
    elif has_offer:
        priority = "RED"
        action = "Review the offer details and respond within the stated window."
        explanation = "Contains a job offer, which usually requires a time-bound response."
    elif has_interview:
        if dl.iso:
            days = _days_until(dl.iso, input.received_at)
            priority = "RED" if 0 <= days <= 7 else "YELLOW"
            action = "Confirm the interview and prepare; check the scheduled date and time."
            explanation = f"Interview invitation with a scheduled date ({dl.iso})."
        else:
            priority = "YELLOW"
            action = "Reply to schedule the interview and propose available slots."
            explanation = "Interview-related message without a confirmed date."
    elif is_recruiter:
        priority = "YELLOW"
        action = "Review the role and decide whether to respond to the recruiter."
        explanation = "Recruiter outreach about a potential opportunity."
    else:
        priority = "GREEN"
        action = "Note the application status; no action required unless asked."
        explanation = "Job application status update."

    confidence = _clamp(0.6 + (0.15 if dl.iso else 0) + min(matches, 3) * 0.06, 0, 0.92)
    return _Draft(
        category="Job/Career",
        priority=priority,
        confidence=confidence,
        explanation=explanation,
        suggested_action=action,
        deadline=dl.iso,
        needs_review=dl.ambiguous,
    )


def _detect_finance(input: RuleInput, hay: str, domain: str) -> _Draft | None:
    matches = _count_matches(hay, FINANCE_TERMS)
    looks_like_bank = bool(re.search(r"bank|statement|invoice|billing|payment", domain)) or bool(
        re.search(r"bank|statement|invoice", hay)
    )
    if matches < 2 and not looks_like_bank:
        return None

    dl = detect_deadline(f"{input.subject} {input.body}", input.received_at)
    no_action = bool(re.search(r"no action (is )?required", hay))
    urgent_failure = bool(re.search(r"declined|failed|payment failed", hay))
    action_required = (not no_action) and bool(
        re.search(r"action required|payment due|amount due|minimum due|overdue|failed|declined", hay)
    )
    if urgent_failure:
        priority = "RED"
    elif action_required:
        priority = _priority_from_deadline(dl.iso, input.received_at, 3, 7, "YELLOW")
    else:
        priority = _priority_from_deadline(dl.iso, input.received_at, 3, 7, "GREEN")

    explanation = (
        f"Financial message requesting action" + (f" with a due date around {dl.iso}" if dl.iso else "") + "."
        if (action_required or urgent_failure)
        else f"Routine financial/statement message"
        + (f" referencing {dl.iso}" if dl.iso else " with no action required")
        + "."
    )
    return _Draft(
        category="Finance/Billing",
        priority=priority,
        confidence=_clamp(0.6 + min(matches, 3) * 0.06 + (0.1 if dl.iso else 0) + (0.1 if action_required else 0), 0, 0.93),
        explanation=explanation,
        suggested_action=(
            "Review the amount and due date, then make the payment before it is overdue."
            if action_required
            else "Keep for your records; no action needed."
        ),
        deadline=dl.iso,
        needs_review=dl.ambiguous,
    )


def _detect_newsletter(hay: str, domain: str, subject: str, promo_matches: int) -> _Draft | None:
    explicit = _first_match(hay, NEWSLETTER_TERMS) or _first_match(_normalize(subject), NEWSLETTER_TERMS)
    has_unsubscribe = "unsubscribe" in hay
    bulk_like = has_unsubscribe and domain not in FREE_EMAIL_DOMAINS and promo_matches < 2
    if not explicit and not bulk_like:
        return None
    if explicit:
        explanation = f'Newsletter/digest format (matched "{explicit}"). Bulk mail is excluded from priority.'
    else:
        explanation = "Bulk mailing with an unsubscribe link, typical of newsletters. Excluded from priority."
    return _Draft(
        category="Newsletters",
        priority=None,
        confidence=0.85 if explicit else 0.65,
        explanation=explanation,
        suggested_action="Read later if useful; no action required.",
        deadline=None,
        needs_review=False,
    )


def _detect_promotion(hay: str) -> _Draft | None:
    matches = _count_matches(hay, PROMO_TERMS)
    if matches < 2:
        return None
    return _Draft(
        category="Promotions",
        priority=None,
        confidence=_clamp(0.6 + min(matches, 3) * 0.08, 0, 0.9),
        explanation=f"Marketing/promotional content ({matches} promotional signals). Excluded from priority.",
        suggested_action="No action required. Review only if you are interested.",
        deadline=None,
        needs_review=False,
    )


def _detect_notification(input: RuleInput, hay: str, domain: str, local_part: str) -> _Draft | None:
    automated = any(part in local_part for part in AUTOMATED_SENDER_PARTS)
    transactional = _count_matches(hay, TRANSACTIONAL_TERMS) >= 1
    if not automated and not transactional:
        return None
    action_required = bool(re.search(r"action required|failed|declined|suspended|verify", hay))
    explanation = "Automated/transactional notification with no action or deadline" + (
        " beyond a requested confirmation." if action_required else "."
    )
    return _Draft(
        category="Notifications",
        priority="YELLOW" if action_required else "GREEN",
        confidence=_clamp(0.6 + (0.15 if transactional else 0) + (0.1 if automated else 0), 0, 0.9),
        explanation=explanation,
        suggested_action=(
            "Confirm or review the requested action if it is expected." if action_required else "No action required."
        ),
        deadline=None,
        needs_review=False,
    )


def _detect_work(hay: str) -> _Draft | None:
    matches = _count_matches(hay, WORK_TERMS)
    if matches < 2:
        return None
    urgent = bool(re.search(r"deadline|asap|today|tomorrow", hay))
    return _Draft(
        category="Work",
        priority="YELLOW" if urgent else "GREEN",
        confidence=_clamp(0.55 + min(matches, 3) * 0.07, 0, 0.85),
        explanation=f"Work-related message ({matches} work signals).",
        suggested_action="Check the deadline and respond promptly." if urgent else "Review when convenient.",
        deadline=None,
        needs_review=False,
    )


def _detect_personal(input: RuleInput, hay: str, domain: str) -> _Draft | None:
    if domain not in FREE_EMAIL_DOMAINS:
        return None
    conversational = bool(
        re.search(r"hi |hello|hey |thanks|how are you|let's|catch up|dinner|birthday|weekend|love|miss you", hay)
    )
    return _Draft(
        category="Personal",
        priority="GREEN",
        confidence=0.75 if conversational else 0.6,
        explanation="Personal message from a free email provider with no action signals.",
        suggested_action="No action required; reply at your convenience.",
        deadline=None,
        needs_review=not conversational,
    )


def classify_email(input: RuleInput, classified_at: str | None = None) -> ClassificationResult:
    """Classify a single email. Pure and deterministic."""
    if classified_at is None:
        classified_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    domain = _domain_of(input.from_address)
    local_part = _local_part_of(input.from_address)
    hay = _normalize(f"{input.subject} {input.snippet} {input.body}")

    phishing = _detect_phishing(input, hay, domain, input.from_name)
    if phishing:
        return _finalize(phishing, classified_at)

    spam_matches = _count_matches(hay, SPAM_TERMS)
    if spam_matches >= 2:
        return _finalize(
            _Draft(
                category="Spam",
                priority=None,
                confidence=_clamp(0.65 + min(spam_matches, 3) * 0.08, 0, 0.9),
                explanation=f"Unsolicited bulk/scam content ({spam_matches} spam signals). Excluded from priority.",
                suggested_action="No action required. Do not engage.",
                deadline=None,
                needs_review=False,
            ),
            classified_at,
        )

    academic = _detect_academic(input, hay, domain)
    if academic:
        return _finalize(academic, classified_at)

    job = _detect_job(input, hay)
    if job:
        return _finalize(job, classified_at)

    promo_matches = _count_matches(hay, PROMO_TERMS)
    newsletter = _detect_newsletter(hay, domain, input.subject, promo_matches)
    if newsletter:
        return _finalize(newsletter, classified_at)

    finance = _detect_finance(input, hay, domain)
    if finance:
        return _finalize(finance, classified_at)

    promotion = _detect_promotion(hay)
    if promotion:
        return _finalize(promotion, classified_at)

    work = _detect_work(hay)
    if work:
        return _finalize(work, classified_at)

    notification = _detect_notification(input, hay, domain, local_part)
    if notification:
        return _finalize(notification, classified_at)

    personal = _detect_personal(input, hay, domain)
    if personal:
        return _finalize(personal, classified_at)

    return _finalize(
        _Draft(
            category="Other",
            priority="GREEN",
            confidence=0.35,
            explanation="Signals were insufficient to classify this email confidently; flagged for review.",
            suggested_action="Review this email and set the correct category and priority.",
            deadline=None,
            needs_review=True,
        ),
        classified_at,
    )
