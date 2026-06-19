"""
LLM-backed extraction and classification for job-application workflows.

* ``extract_application_target`` — given a pasted LinkedIn post / job description,
  pull out the application email and any stated requirements.
* ``classify_reply`` — classify an incoming reply into an actionable category.

Both accept an injectable ``llm`` so they are unit-testable without network.
"""

import re

from .models import ApplicationTarget, ReplyClassification

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")

REPLY_CATEGORIES = (
    "interview",
    "rejection",
    "request_more_info",
    "recruiter_outreach",
    "auto_ack",
    "other",
)


def _default_llm():
    from langchain.chat_models import init_chat_model

    return init_chat_model("google_genai:gemini-2.5-flash")


def extract_application_target(text: str, llm=None) -> ApplicationTarget:
    """Extract the application email + requirements from a pasted post/JD.

    Falls back to a plain email-regex match if the LLM is unavailable.
    """
    if llm is None:
        llm = _default_llm()

    prompt = f"""
    You are parsing a job posting / LinkedIn post to extract how to apply.

    From the text below, extract:
    - email: the email address to send the application to (empty if none).
    - company: the hiring company name (empty if unclear).
    - role: the role / position title (empty if unclear).
    - subject_requirement: any REQUIRED subject line the post specifies
      (e.g. "Application - Backend Engineer"), else null.
    - must_include: a list of things the application must include
      (e.g. "GitHub link", "portfolio URL", "expected salary"). Empty if none.
    - notes: any other application instructions worth noting.

    TEXT:
    {text[:4000]}
    """

    try:
        structured = llm.with_structured_output(ApplicationTarget)
        result = structured.invoke([{"role": "user", "content": prompt}])
        if isinstance(result, ApplicationTarget):
            target = result
        else:  # be defensive about dict-shaped returns
            target = ApplicationTarget(**dict(result))
    except Exception:
        target = ApplicationTarget()

    # Safety net: if the model missed the email, grab the first one we see.
    if not target.email:
        match = _EMAIL_RE.search(text or "")
        if match:
            target.email = match.group(0)
    return target


def classify_reply(body: str, subject: str = "", sender: str = "", llm=None) -> ReplyClassification:
    """Classify an incoming reply into an actionable job-application category."""
    if llm is None:
        llm = _default_llm()

    prompt = f"""
    Classify this incoming email reply to a job application into exactly one of:
    - interview: invites to interview / schedule a call / next round.
    - rejection: declines the application.
    - request_more_info: asks for more details, documents, availability, etc.
    - recruiter_outreach: a recruiter proactively reaching out about a role.
    - auto_ack: an automated "we received your application" acknowledgement.
    - other: anything else.

    From: {sender}
    Subject: {subject}
    Body:
    {body[:3000]}

    Provide the category, a confidence 0.0-1.0, a one-line summary, and a
    suggested next action for the applicant.
    """

    try:
        structured = llm.with_structured_output(ReplyClassification)
        result = structured.invoke([{"role": "user", "content": prompt}])
        if isinstance(result, ReplyClassification):
            classification = result
        else:
            classification = ReplyClassification(**dict(result))
    except Exception as exc:
        return ReplyClassification(
            category="other", confidence=0.0, summary=f"Classification error: {exc}"
        )

    if classification.category not in REPLY_CATEGORIES:
        classification.category = "other"
    return classification
