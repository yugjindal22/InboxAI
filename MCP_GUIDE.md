# 🔌 InboxAI MCP Server

The Model Context Protocol (MCP) server exposes InboxAI's email engine to AI
assistants (Claude Desktop / Cowork). It now covers the full automated
job-application workflow: compose & send applications with attachments, track
every send, dedup, throttle, classify replies, and follow up — all with a
`dry_run` safety switch and drafts-first defaults.

## 🚀 Quick Start

### Start the MCP server

```bash
# From the InboxAI project root (console script installed by `uv sync`)
uv run inboxai-mcp
```

### Use with Claude Desktop / Cowork

```json
{
  "mcpServers": {
    "inboxai": {
      "command": "uv",
      "args": ["run", "inboxai-mcp"],
      "cwd": "/path/to/InboxAI"
    }
  }
}
```

> **Scope upgrade / re-auth:** InboxAI now requests the `gmail.compose` scope in
> addition to read/send/modify. The first run after upgrading detects that your
> existing `token.json` lacks the new scope and automatically reopens the OAuth
> consent flow. Approve once; the refreshed token is reused.

## 🧭 The rollout: batch-review → auto

InboxAI is **SAFE by default** — composing an application produces a *draft* you
approve, not an immediate send.

- **Batch-review mode (recommended):** `create_draft` → you review in Gmail →
  `send_draft`. Nothing leaves your account until you approve it.
- **Auto mode:** `send_email` sends immediately (still logged & deduped).
- **Throttled auto mode:** `enqueue_send` queues with randomized spacing; an
  external scheduler calls `process_due_sends` to release them within your rate
  limit and send window — never bursts.

Every send-capable tool accepts `dry_run=true` to render the full message
(headers, body, signature, attachment list) **without sending or logging**.

## 🛠️ Tools

### Reading & replying (original 4 — unchanged)

#### `summarise_emails_mcp(time_window="24h")`
Fetch, classify, and summarize unread primary-inbox emails.
```python
summarise_emails_mcp("7d")
```

#### `reply_to_email_mcp(email_id, reply_text="", auto_generate=False, tone="professional")`
Reply to an email. Auto-generated replies are now **grounded in the real
message body** fetched from Gmail.
```python
reply_to_email_mcp("msg_123", auto_generate=True, tone="friendly")
```

#### `get_email_suggestions(email_id, num_suggestions=3)`
Generate multiple tone variants of a reply (fetches the original once).

#### `process_inbox_full(time_window="24h")`
Run the full LangGraph workflow. (`time_window` is now honored correctly.)

---

### Sending core

#### `send_email(to, subject, body_text, cc=[], bcc=[], body_html=None, attachments=[], company="", role="", template_id="", add_signature=True, dry_run=False, force=False)`
Compose and **send** a brand-new email with attachments. Records the send in the
tracker and blocks duplicates (same company+role or recipient) unless `force=True`.
```python
# Dry run first
send_email(
    to=["careers@acme.com"],
    subject="Application - Backend Intern",
    body_text="Hi Acme team, ...",
    attachments=["/Users/yug/resume.pdf"],
    company="Acme", role="Backend Intern",
    dry_run=True,
)
# Then for real
send_email(to=["careers@acme.com"], subject="Application - Backend Intern",
           body_text="Hi Acme team, ...", attachments=["/Users/yug/resume.pdf"],
           company="Acme", role="Backend Intern")
```

#### `create_draft(... same params ...)`
Same as `send_email` but saves a Gmail **draft** (the safe batch-review path).
Returns `draft_id` + `send_log_id`.

#### `send_draft(draft_id, send_log_id=None)`
Send a previously created draft (the approval step) and mark it sent in the log.

---

### State, safety, dedup

#### `enqueue_send(...)` 
Queue an application for throttled, randomly-spaced sending instead of sending
now. Returns `queue_item_id` and the scheduled `due_at`.

#### `process_due_sends(limit=25)`
Release due queued items, honoring the per-hour rate limit and optional send
window. Call on a schedule (e.g. a Cowork scheduled task). Never bursts.

#### `process_bounces()`
Scan recent delivery-failure notifications and mark matching applications as
`bounced`.

#### `check_duplicate(company="", role="", email="")`
Check whether you've already applied before composing. Returns
`already_applied` + matching prior sends.

#### `list_applications(status="")`
The application tracker: every send/draft with status, company, role,
attachment, reply classification, and follow-up count. Optional status filter.

---

### Composition

#### `render_template(template_id, variables)`
Render a subject/body template with `{{variables}}` (`company`, `role`,
`my_name`, `hook`, ...). Built-ins: `application`, `application_short`,
`followup`.
```python
render_template("application", {"company": "Acme", "role": "Backend Intern",
                                "my_name": "Yug", "hook": "I love distributed systems."})
```

#### `list_templates()` / `add_template(template_id, subject, body)`
List available templates / create a custom one (persisted to
`data/templates.json`).

#### `extract_application_target(text)`
Parse a pasted LinkedIn post / JD and extract the application email, company,
role, any required subject line, and stated requirements ("include your GitHub").
```python
extract_application_target("We're hiring! Email careers@acme.com with subject "
                           "'Application - SRE' and include your GitHub.")
```

#### `get_signature()`
Return the configured signature (auto-appended to composed emails). Configure it
via env: `INBOXAI_MY_NAME`, `INBOXAI_MY_EMAIL`, `INBOXAI_MY_PHONE`,
`INBOXAI_MY_PORTFOLIO`, `INBOXAI_MY_GITHUB`.

---

### Inbox intelligence (job-application aware)

#### `search_email(query, max_results=25)`
Find threads by sender / company / keyword (raw Gmail query).

#### `triage_replies(query="newer_than:14d in:inbox", max_results=25)`
Classify recent replies into `interview | rejection | request_more_info |
recruiter_outreach | auto_ack | other`, link each to its application in the send
log, and surface the actionable ones.

#### `process_followups(dry_run=False)`
Send ONE polite, in-thread follow-up per application with no reply after the
configured number of days (capped). Never nudges after a reply. Use
`dry_run=True` to preview.

## 🔁 End-to-end dry-run walkthrough

A full "apply with resume → log → reply classification → follow-up" path, no
real email sent. (See README "End-to-end dry-run walkthrough" for the runnable
version.)

```text
1. extract_application_target("...Email careers@acme.com, subject 'Application - SRE', include GitHub...")
   -> { email: "careers@acme.com", subject_requirement: "Application - SRE", must_include: ["GitHub"] }

2. check_duplicate(company="Acme", role="SRE")            -> { already_applied: false }

3. render_template("application", {company:"Acme", role:"SRE", my_name:"Yug", hook:"..."})
   -> { subject: "Application - SRE at Acme", body_text: "..." }

4. create_draft(to=["careers@acme.com"], subject="Application - SRE",
                body_text="...", attachments=["/abs/resume.pdf"],
                company="Acme", role="SRE", dry_run=true)
   -> { status: "dry_run", preview: "To: careers@acme.com\nSubject: ...\n\n<body+signature>" }

5. create_draft(... dry_run=false)  -> { status: "draft_created", draft_id, send_log_id }
6. send_draft(draft_id, send_log_id) -> { status: "sent", message_id }
7. list_applications()               -> shows Acme/SRE as 'sent'
8. triage_replies()                  -> links the reply, marks it 'interview'
9. process_followups(dry_run=true)   -> previews a nudge only for un-replied, stale apps
```

## ⚙️ Configuration (env vars)

| Variable | Default | Meaning |
|---|---|---|
| `INBOXAI_MY_NAME` / `_EMAIL` / `_PHONE` / `_PORTFOLIO` / `_GITHUB` | empty | Signature fields |
| `INBOXAI_MAX_SENDS_PER_HOUR` | 8 | Queue rate limit |
| `INBOXAI_MIN_SPACING_SECONDS` / `_MAX_SPACING_SECONDS` | 120 / 600 | Randomized spacing |
| `INBOXAI_SEND_WINDOW_START` / `_END` | unset | Optional send-window hours (local) |
| `INBOXAI_FOLLOWUP_AFTER_DAYS` | 5 | Days before a follow-up |
| `INBOXAI_MAX_FOLLOWUPS` | 1 | Max nudges per application |
| `INBOXAI_DATA_DIR` | `./data` | SQLite + templates location (gitignored) |

## 📋 Requirements

- `credentials.json` in project root (Gmail OAuth desktop client)
- `GOOGLE_API_KEY` in `.env` (Google AI Studio key for Gemini)
- `uv sync` to install dependencies

## 🔒 Security

- All persistent data lives in the gitignored `data/` dir; no secrets committed.
- Only classification/summarization/extraction use the external Gemini API.
- Sending defaults to drafts; nothing sends without an explicit send call.

## 🔗 Related

- [README.md](./README.md) — full project documentation
- [SETUP.md](./SETUP.md) — installation & OAuth setup
- [MCP Official Docs](https://modelcontextprotocol.io/)
