"""Pydantic v2 models for MCP/CLI tool input and output."""

from typing import List, Optional

from pydantic import BaseModel, Field


# ----------------------------------------------------------------- sending
class SendEmailRequest(BaseModel):
    """Input for composing a brand-new email (send or draft)."""

    to: List[str] = Field(..., description="Recipient email addresses")
    subject: str = Field(..., description="Email subject line")
    body_text: str = Field(..., description="Plain-text body")
    cc: List[str] = Field(default_factory=list, description="CC recipients")
    bcc: List[str] = Field(default_factory=list, description="BCC recipients")
    body_html: Optional[str] = Field(
        default=None, description="Optional HTML body (multipart alternative)"
    )
    attachments: List[str] = Field(
        default_factory=list,
        description="Absolute local paths to attach (e.g. resume.pdf)",
    )
    company: str = Field(default="", description="Company name (for the send log / dedup)")
    role: str = Field(default="", description="Role/title (for the send log / dedup)")
    template_id: str = Field(default="", description="Template id used, if any")
    add_signature: bool = Field(default=True, description="Append the configured signature")
    dry_run: bool = Field(
        default=False,
        description="Render the full message without sending or logging",
    )
    force: bool = Field(
        default=False,
        description="Send even if a duplicate application is detected",
    )


class SendResult(BaseModel):
    """Result of a send / draft / dry-run operation."""

    status: str = Field(
        ...,
        description="sent | draft_created | dry_run | duplicate | error",
    )
    recipient: str = ""
    subject: str = ""
    message_id: str = ""
    thread_id: str = ""
    draft_id: str = ""
    send_log_id: Optional[int] = None
    dry_run: bool = False
    duplicate: bool = False
    preview: Optional[str] = None
    warnings: List[str] = Field(default_factory=list)
    error: str = ""


class SendDraftRequest(BaseModel):
    """Input for sending a previously created draft."""

    draft_id: str = Field(..., description="Gmail draft id to send")
    send_log_id: Optional[int] = Field(
        default=None, description="Send-log row to update (if known)"
    )


# ------------------------------------------------------------- composition
class TemplateRenderResult(BaseModel):
    """Result of rendering a template with variables."""

    template_id: str
    subject: str
    body_text: str
    missing_vars: List[str] = Field(default_factory=list)


class ApplicationTarget(BaseModel):
    """Extracted application target + stated requirements from a JD/LinkedIn post."""

    email: str = Field(default="", description="The email address to apply to")
    company: str = Field(default="", description="Company name, if stated")
    role: str = Field(default="", description="Role / position title, if stated")
    subject_requirement: Optional[str] = Field(
        default=None,
        description="Required subject line, if the post specifies one",
    )
    must_include: List[str] = Field(
        default_factory=list,
        description="Things the application must include (e.g. 'GitHub link', 'portfolio')",
    )
    notes: str = Field(default="", description="Any other relevant application instructions")


# --------------------------------------------------------- inbox intelligence
class ReplyClassification(BaseModel):
    """Classification of an incoming reply to an application."""

    category: str = Field(
        ...,
        description=(
            "One of: interview | rejection | request_more_info | "
            "recruiter_outreach | auto_ack | other"
        ),
    )
    confidence: float = Field(default=0.8, description="Confidence 0.0-1.0")
    summary: str = Field(default="", description="One-line summary of the reply")
    suggested_action: str = Field(default="", description="What the applicant should do next")
