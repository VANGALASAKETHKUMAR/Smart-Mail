"""Synthetic training data generated from the documented classification rules."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.constants import CATEGORIES
from app.services.classification import FREE_EMAIL_DOMAINS, RuleInput, classify_email

RECEIVED_AT = datetime(2026, 3, 1, 9, 0, tzinfo=timezone.utc)
_FIXTURE_PATH = Path(__file__).resolve().parents[3] / "packages" / "shared" / "fixtures" / "demo-emails.json"
_FREE_DOMAINS = tuple(sorted(FREE_EMAIL_DOMAINS))


@dataclass(frozen=True)
class TrainingExample:
    input: RuleInput
    category: str
    priority: str | None


def received_at_iso() -> str:
    return RECEIVED_AT.isoformat().replace("+00:00", "Z")


def _date_text(days: int, variant: int) -> str:
    target = RECEIVED_AT + timedelta(days=days)
    style = variant % 4
    if style == 0:
        return f"in {days} days"
    if style == 1:
        return target.date().isoformat()
    if style == 2:
        return f"{target.day} {target.strftime('%B')} {target.year}"
    return f"{target.strftime('%B')} {target.day}, {target.year}"


def _mail(name: str, address: str, subject: str, body: str, snippet: str = "") -> RuleInput:
    return RuleInput(
        from_name=name,
        from_address=address,
        subject=subject,
        snippet=snippet,
        body=body,
        received_at=received_at_iso(),
    )


def _pick(values: tuple[str, ...], variant: int) -> str:
    return values[variant % len(values)]


_PERSONAL_NAMES = (
    "Aarav Mehta",
    "Sofia Rodriguez",
    "Noah Williams",
    "Priya Nair",
    "Liam Johnson",
    "Meera Iyer",
)
_PERSONAL_SUBJECTS = (
    "Coffee this weekend?",
    "Dinner plans",
    "How was your trip?",
    "Catching up",
    "Birthday plans",
    "Weekend hike",
)
_PERSONAL_BODIES = (
    "Hi! Thanks for the note. How are you? Let's catch up this weekend.",
    "Hello! Are you free for dinner on Friday? I miss you all.",
    "Hey, thanks for the birthday wishes. Love the photos from the weekend.",
    "Hi there, how are you doing? Let's plan a catch-up soon.",
    "Hello again, thanks for the update. Talk soon!",
)


def _personal(variant: int) -> TrainingExample:
    name = _pick(_PERSONAL_NAMES, variant)
    domain = _FREE_DOMAINS[variant % len(_FREE_DOMAINS)]
    local = name.lower().split()[0]
    return TrainingExample(
        _mail(
            name,
            f"{local}@{domain}",
            _pick(_PERSONAL_SUBJECTS, variant),
            _pick(_PERSONAL_BODIES, variant // 2),
        ),
        "Personal",
        "GREEN",
    )


_WORK_NAMES = ("Maya Chen", "Daniel Woods", "Aisha Khan", "Owen Brooks", "Leila Hassan")
_WORK_DOMAINS = ("acme.example", "northwind.example", "globex.example", "initech.example")
_WORK_SUBJECTS = (
    "Project standup notes",
    "Client report review",
    "Sprint deliverable pending",
    "Schedule for next week",
    "Team meeting recap",
    "Quarterly report draft",
    "Project standup and sprint review",
)
_WORK_GREEN_BODIES = (
    "Please review the project report when you have time. The client notes are attached.",
    "The sprint deliverable is ready for review. See the pending items in the shared document.",
    "Here is the meeting schedule and the report outline for the project.",
)
_WORK_YELLOW_BODIES = (
    "The project report has a deadline today. Please review the pending deliverable.",
    "Client review is ASAP. The sprint report and pending items need attention tomorrow.",
    "The deliverable deadline is approaching. Please review the schedule with the team.",
    "Reminder: the project standup is tomorrow and the sprint review is on {date}. Please review the deliverables before the meeting.",
)


def _work(variant: int) -> TrainingExample:
    urgent = variant % 2 == 1
    name = _pick(_WORK_NAMES, variant)
    domain = _pick(_WORK_DOMAINS, variant // 3)
    local = name.lower().split()[0]
    bodies = _WORK_YELLOW_BODIES if urgent else _WORK_GREEN_BODIES
    body = _pick(bodies, variant // 2)
    if "{date}" in body:
        body = body.format(date=_date_text(4 + variant % 5, variant))
    return TrainingExample(
        _mail(
            name,
            f"{local}@{domain}",
            _pick(_WORK_SUBJECTS, variant),
            body,
        ),
        "Work",
        "YELLOW" if urgent else "GREEN",
    )


_ACADEMIC_SENDERS = (
    ("Northfield Registrar", "registrar@northfield.edu"),
    ("Riverbend Exams Office", "exams@riverbend.ac.in"),
    ("Lakeside Faculty", "faculty@lakeside.university.edu"),
    ("Greenfield Course Team", "courses@greenfield.college.edu"),
)
_ACADEMIC_TEMPLATES = (
    (
        "Assignment 3 submission deadline",
        "The assignment submission deadline is {date}. Please review the grading notes on the course page.",
        "DYNAMIC",
    ),
    (
        "Midterm exam schedule",
        "The midterm exam is {date}. The professor will discuss the syllabus in the next lecture.",
        "DYNAMIC",
    ),
    (
        "Thesis feedback and viva",
        "Thesis feedback and quiz marks are available. The final viva is {date}.",
        "DYNAMIC",
    ),
    (
        "Project viva reschedule",
        "The project viva is rescheduled to in 5 days. Please confirm your slot and prepare your presentation.",
        "YELLOW",
    ),
    (
        "Overdue book reminder",
        'The book "Operating System Concepts" is overdue. Please return it before the deadline to avoid a fine.',
        "GREEN",
    ),
    (
        "Thesis submission deadline",
        "The thesis submission deadline is at the end of the month. Please plan accordingly.",
        "GREEN",
    ),
    (
        "Merit scholarship application open",
        "Applications for the merit scholarship are open. The application deadline is in 10 days. Submit your marks and recommendation letter.",
        "GREEN",
    ),
    (
        "Course syllabus update",
        "The course syllabus is available. The professor will review it in the next lecture.",
        "GREEN",
    ),
    (
        "Quiz grades published",
        "Quiz grades are published. The semester internal assessment marks are on the course page.",
        "GREEN",
    ),
)


def _academic(variant: int) -> TrainingExample:
    sender_name, address = _pick(_ACADEMIC_SENDERS, variant)
    subject, body, priority = _pick(_ACADEMIC_TEMPLATES, variant)
    if priority == "DYNAMIC":
        days = (variant % 21) + 1
        priority = "RED" if days <= 3 else "YELLOW" if days <= 7 else "GREEN"
        body = body.format(date=_date_text(days, variant))
    return TrainingExample(_mail(sender_name, address, subject, body), "Academic", priority)


_JOB_SENDERS = (
    ("Northwind Talent", "talent@northwind.example"),
    ("Globex Hiring", "hiring@globex.example"),
    ("Initech Recruiting", "recruit@initech.example"),
)
_JOB_TEMPLATES = (
    (
        "Interview scheduled for Backend Engineer",
        "We are pleased to invite you to an interview for the role. The interview is in 2 days. Please confirm your availability.",
        "RED",
    ),
    (
        "Interview availability",
        "We would like to schedule an interview for the role. Please share your availability for a screening call.",
        "YELLOW",
    ),
    (
        "Offer letter for your new role",
        "We are pleased to offer you the position. Please review the offer letter and respond within 3 days.",
        "RED",
    ),
    (
        "Opportunity at our talent team",
        "Our talent team is hiring for a role. Are you open to an opportunity with our company?",
        "YELLOW",
    ),
    (
        "Introducing myself — recruiter at HireSphere",
        "Hello, I am a recruiter and I work with students on internship opportunities. I have a role that might interest you.",
        "YELLOW",
    ),
    (
        "Screening call for the internship",
        "You have been shortlisted for a screening call. Please book a slot on {date} using the link. The call will last 30 minutes.",
        "YELLOW",
    ),
    (
        "Application status update",
        "Your application is under review. The candidate portal has the latest status.",
        "GREEN",
    ),
    (
        "Update on your application",
        "Thank you for applying. Your application will not be moving forward with the position at this time.",
        "GREEN",
    ),
)


def _job(variant: int) -> TrainingExample:
    sender_name, address = _pick(_JOB_SENDERS, variant)
    subject, body, priority = _pick(_JOB_TEMPLATES, variant)
    if "{date}" in body:
        body = body.format(date=_date_text(8 + variant % 5, variant))
    return TrainingExample(_mail(sender_name, address, subject, body), "Job/Career", priority)


_FINANCE_SENDERS = (
    ("Northbank Billing", "billing@northbank.example"),
    ("Citybank Statements", "statements@citybank.example"),
    ("Payments Desk", "accounts@payments.example"),
    ("CloudHost Invoices", "invoice@cloudhost.example"),
    ("Payment Gateway", "alerts@payflow.example"),
    ("State Utilities Board", "billing@statepower.example"),
    ("Refunds Team", "refunds@shopmart.example"),
)
_FINANCE_TEMPLATES = (
    ("Your monthly statement is ready", "Your monthly statement is ready. No action is required.", "GREEN"),
    (
        "Invoice payment is due",
        "Invoice payment is due in 5 days. The amount due is listed in your account.",
        "YELLOW",
    ),
    (
        "Payment failed for your subscription",
        "Payment failed for your credit card subscription renewal. Please update the payment method.",
        "RED",
    ),
    (
        "Bill payment reminder",
        "Your bill payment is due in 2 days. Please avoid the late fee.",
        "RED",
    ),
    (
        "Invoice INV-2043 for your subscription",
        "Your invoice for this month is available. The subscription renewal will be billed in 12 days. No action required.",
        "GREEN",
    ),
    (
        "Transaction declined",
        "Your recent transaction of 1,499 was declined. Please update your payment method to continue using the service.",
        "RED",
    ),
    (
        "Electricity bill for the current cycle",
        "Your electricity bill is ready. The payment due date is in 6 days. Minimum due applies only after the due date.",
        "YELLOW",
    ),
    (
        "Your refund has been processed",
        "Your refund of 899 has been processed and credited to your original payment method. No action required.",
        "GREEN",
    ),
)


def _finance(variant: int) -> TrainingExample:
    sender_name, address = _pick(_FINANCE_SENDERS, variant)
    subject, body, priority = _pick(_FINANCE_TEMPLATES, variant)
    return TrainingExample(_mail(sender_name, address, subject, body), "Finance/Billing", priority)


_PROMOTION_SENDERS = (
    ("Shopmart Offers", "offers@shopmart.example"),
    ("Storefront Deals", "deals@storefront.example"),
    ("Marketplace Promos", "promos@marketplace.example"),
)
_PROMOTION_TEMPLATES = (
    ("Flash sale: 40% off everything", "Shop now and get 40% off with free shipping today."),
    ("Exclusive offer just for you", "Save up to 50% with this promo code on your next order."),
    ("Black Friday clearance", "Limited time deals and best prices across the clearance collection."),
    ("New arrival discount", "Get a discount on new arrivals with coupon code at checkout."),
)


def _promotion(variant: int) -> TrainingExample:
    sender_name, address = _pick(_PROMOTION_SENDERS, variant)
    subject, body = _pick(_PROMOTION_TEMPLATES, variant)
    return TrainingExample(_mail(sender_name, address, subject, body), "Promotions", None)


_NEWSLETTER_SENDERS = (
    ("Tech Weekly", "news@techweekly.example"),
    ("Design Digest", "newsletter@designdigest.example"),
    ("Industry Bulletin", "bulletin@industrynews.example"),
)
_NEWSLETTER_TEMPLATES = (
    ("Weekly digest: product news", "This is our weekly digest with the top product stories. Unsubscribe anytime."),
    ("Monthly roundup", "Read the monthly roundup and issue highlights in this bulletin."),
    ("Issue #42", "The weekly update covers new tools, articles, and community news."),
)


def _newsletter(variant: int) -> TrainingExample:
    sender_name, address = _pick(_NEWSLETTER_SENDERS, variant)
    subject, body = _pick(_NEWSLETTER_TEMPLATES, variant)
    return TrainingExample(_mail(sender_name, address, subject, body), "Newsletters", None)


_NOTIFICATION_SENDERS = (
    ("Shopmart Shipping", "no-reply@shopmart.example"),
    ("Delivery App", "alerts@deliveryapp.example"),
    ("Booking Service", "notifications@booking.example"),
    ("Store Receipts", "receipts@store.example"),
    ("WebMail", "no-reply@webmail.example"),
    ("Account Alerts", "alerts@securemail.example"),
)
_NOTIFICATION_TEMPLATES = (
    (
        "Your order has been shipped",
        "Your order has been shipped. Delivery status is available in your account.",
        "GREEN",
    ),
    (
        "Verification code",
        "Your verification code is 481920. This code expires in 10 minutes. Do not share it with anyone.",
        "GREEN",
    ),
    (
        "Reset your password",
        "A password reset was requested for your account. If this was you, click the link below. If not, ignore this message.",
        "GREEN",
    ),
    (
        "Appointment confirmed",
        "Your appointment is confirmed for in 5 days at 4:30 PM. Please arrive 10 minutes early.",
        "GREEN",
    ),
    (
        "New sign-in to your account",
        "A new sign-in to your account was detected from an unrecognised device. If this wasn't you, verify your account and secure it now.",
        "YELLOW",
    ),
    (
        "Action required: please confirm your appointment details",
        "Action required: please confirm your appointment details.",
        "YELLOW",
    ),
    (
        "Security alert",
        "Security alert: verify this login if it was you.",
        "YELLOW",
    ),
    (
        "Your receipt",
        "Your receipt is ready for the booking confirmed yesterday.",
        "GREEN",
    ),
)


def _notification(variant: int) -> TrainingExample:
    sender_name, address = _pick(_NOTIFICATION_SENDERS, variant)
    subject, body, priority = _pick(_NOTIFICATION_TEMPLATES, variant)
    return TrainingExample(_mail(sender_name, address, subject, body), "Notifications", priority)


_SPAM_SENDERS = (
    ("Prize Center", "winner@lucky-offers.info"),
    ("Easy Loans", "claims@prize-center.xyz"),
    ("Cash Rewards", "loan@easy-cash.top"),
)
_SPAM_TEMPLATES = (
    ("You have won a cash prize", "Congratulations you have won a cash prize. Claim your prize now."),
    ("Guaranteed loan approval", "Guaranteed loan with no credit check. Pre-approved and risk free."),
    ("Earn extra cash", "Earn money from home with free money and double your income."),
)


def _spam(variant: int) -> TrainingExample:
    sender_name, address = _pick(_SPAM_SENDERS, variant)
    subject, body = _pick(_SPAM_TEMPLATES, variant)
    return TrainingExample(_mail(sender_name, address, subject, body), "Spam", None)


_PHISHING_SENDERS = (
    ("PayPal Security", "security@paypal-verify.info"),
    ("Microsoft Account Team", "account@microsoft-login.xyz"),
    ("Apple Support", "support@apple-update.top"),
    ("Amazon Billing", "billing@amazon-secure.click"),
    ("Google Security", "verify@google-account.ru"),
    ("Rewards", "rewards@getrewards.info"),
)
_PHISHING_TEMPLATES = (
    (
        "Your account will be suspended",
        "Dear customer, unusual sign-in detected. Verify your account immediately by confirming your password at the link below.",
    ),
    (
        "Unusual sign-in detected",
        "Dear account holder, your account will be suspended. Enter your password to reactivate your account.",
    ),
    (
        "Confirm your identity",
        "We detected an unauthorized login. Please provide your OTP and confirm your identity to avoid suspension.",
    ),
    (
        "Package delivery failure",
        "Your package cannot be delivered. Pay a processing fee using a gift card to release your package.",
    ),
    (
        "Security Alert: Verify your account to claim reward",
        "Your account needs verification to receive your reward. Verify your account today to claim it.",
    ),
)


def _phishing(variant: int) -> TrainingExample:
    sender_name, address = _pick(_PHISHING_SENDERS, variant)
    subject, body = _pick(_PHISHING_TEMPLATES, variant)
    return TrainingExample(_mail(sender_name, address, subject, body), "Suspected Phishing", None)


_OTHER_SENDERS = (
    ("Team Inbox", "internal@example-corp.example"),
    ("Operations Desk", "ops@example-group.example"),
    ("Shared Mailbox", "shared@example-org.example"),
    ("Notifications", "hello@strangedomain.co"),
    ("Events Desk", "events@nebulaworks.net"),
    ("Unknown Sender", "contact@mysterybox.net"),
)
_OTHER_TEMPLATES = (
    ("Important", "Please review when you have a moment."),
    ("Please review", "Sharing this for your reference."),
    ("FYI", "No further context was provided."),
    ("Update", "Let me know your thoughts when convenient."),
    ("Important", "Please see the details and get back to us if required."),
    ("Save the date", "Something is happening soon. We will share the exact schedule sometime. Keep an eye out."),
    ("Regarding our earlier conversation", "Following up on our earlier conversation. Let me know how you would like to proceed."),
)


def _other(variant: int) -> TrainingExample:
    sender_name, address = _pick(_OTHER_SENDERS, variant)
    subject, body = _pick(_OTHER_TEMPLATES, variant)
    return TrainingExample(_mail(sender_name, address, subject, body), "Other", "GREEN")


_BUILDERS = {
    "Personal": _personal,
    "Work": _work,
    "Academic": _academic,
    "Job/Career": _job,
    "Finance/Billing": _finance,
    "Promotions": _promotion,
    "Newsletters": _newsletter,
    "Notifications": _notification,
    "Spam": _spam,
    "Suspected Phishing": _phishing,
    "Other": _other,
}


def build_synthetic_examples(variants_per_class: int = 160, seed: int = 42) -> list[TrainingExample]:
    examples: list[TrainingExample] = []
    for category in CATEGORIES:
        builder = _BUILDERS[category]
        for variant in range(variants_per_class):
            example = builder(variant + seed)
            rules = classify_email(example.input, received_at_iso())
            if rules.category != example.category or rules.priority != example.priority:
                raise ValueError(
                    f"Synthetic label disagrees with rules: {category} {rules.category} "
                    f"{rules.priority} {example.priority} :: {example.input.subject}"
                )
            examples.append(example)
    return examples


def _expand_body(body: str, base: datetime) -> str:
    def replace(match: re.Match[str]) -> str:
        prefix, raw = match.group(1).split(":", 1)
        target = base + timedelta(days=int(raw))
        if prefix == "longdate":
            return f"{target.day} {target.strftime('%B')} {target.year}"
        return target.date().isoformat()

    return re.sub(r"\{\{([a-z]+:-?\d+)\}\}", replace, body)


def load_fixture_examples() -> list[TrainingExample]:
    if not _FIXTURE_PATH.exists():
        return []
    data = json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))
    base_day = RECEIVED_AT.replace(hour=0, minute=0, second=0, microsecond=0)
    examples: list[TrainingExample] = []
    for email in data["emails"]:
        offset = int(email["receivedAtOffsetDays"])
        received = (base_day - timedelta(days=max(0, -offset))).replace(
            hour=int(email["hour"]), minute=int(email["minute"])
        )
        received_iso = received.isoformat().replace("+00:00", "Z")
        message_base = received.replace(hour=0, minute=0, second=0, microsecond=0)
        example_input = RuleInput(
            from_name=email["from"]["name"],
            from_address=email["from"]["address"],
            subject=email["subject"],
            snippet=email.get("snippet", ""),
            body=_expand_body(email["body"], message_base),
            received_at=received_iso,
            has_attachments=bool(email.get("hasAttachments", False)),
        )
        expected = email["expected"]
        examples.append(TrainingExample(example_input, expected["category"], expected.get("priority")))
    return examples
