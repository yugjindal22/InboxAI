# 🎯 InboxAI

The email engine for an automated job/internship application system, built on
LangGraph, LangChain, and Google's Gemini AI. It started as a Gmail organizer
(classify / summarize / reply) and now also composes and sends applications with
attachments, tracks every send, never double-applies, throttles to avoid looking
like a bot, and detects & triages the replies (interviews, rejections, requests
for more info).

## 🌟 Features

### Job-application engine

- **Compose & send** brand-new emails with attachments (`send_email`), proper
  MIME multipart, and a `dry_run` preview on everything that sends.
- **Drafts-first rollout**: `create_draft` → review → `send_draft` (safe by
  default); `send_email` for auto mode; `enqueue_send` + `process_due_sends` for
  throttled, randomly-spaced auto-send that never bursts.
- **Application tracker** (SQLite, gitignored `data/`): records recipient,
  company, role, attachment, template, Gmail ids, status, follow-up count.
- **Never double-apply**: dedup by company+role or recipient (`check_duplicate`).
- **Bounce detection** marks failed/invalid sends.
- **Templating** with `{{variables}}`, configurable **signature**, and a
  **target extractor** that reads a pasted LinkedIn post / JD for the apply-to
  email and stated requirements.
- **Reply triage**: classifies replies into interview / rejection /
  request_more_info / recruiter_outreach / auto_ack / other and links them to
  the originating application.
- **Auto follow-up**: one polite, in-thread nudge after N days, capped, never
  after a reply.

### Inbox organizer (original)

- **Intelligent Email Classification**: Automatically categorizes emails into:

  - 📰 **Informative** (newsletters, updates, notifications)
  - 💬 **Requires Reply** (emails needing your response)
  - 🗑️ **Ignored** (spam, promotions, unimportant messages)

- **AI-Powered Summarization**:

  - Concise summaries of informative emails
  - Context extraction for emails requiring replies
  - Smart reply generation with multiple tone options

- **LangGraph Workflow**: State-machine orchestrated email processing pipeline

- **Model Context Protocol (MCP) Server**: Ready-to-use MCP server for AI assistant integration with Claude Desktop and other AI assistants

- **Gmail API Integration**: Full read/write access to your Gmail account

## 🏗️ Architecture

```
📧 InboxAI Workflow
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Fetch Emails  │───▶│ Classify Emails │───▶│   Summarize     │
│                 │    │                 │    │   Informative   │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                                │                        │
                                ▼                        ▼
                       ┌─────────────────┐    ┌─────────────────┐
                       │   Summarize     │───▶│  Present to     │
                       │ Requires Reply  │    │     User        │
                       └─────────────────┘    └─────────────────┘
```

### 🔧 Project Structure

```
InboxAI/
├── src/inboxai/                # Importable package (src-layout)
│   ├── main.py                 # CLI (console script: inboxai)
│   ├── mcp_server.py           # MCP server (console script: inboxai-mcp)
│   ├── graph.py                # LangGraph workflow definition
│   ├── config.py               # Settings + signature (env-driven)
│   ├── models.py               # Pydantic I/O models for tools
│   ├── store.py                # SQLite send-log / queue / tracker
│   ├── sending.py              # Send service: signature, dedup, logging, dry_run
│   ├── queue.py                # Rate-limited send queue
│   ├── bounce.py               # Bounce / deliverability detection
│   ├── templates.py            # Template store + render_template
│   ├── intelligence.py         # extract_application_target + classify_reply
│   ├── inbox.py                # triage_replies, process_followups, search_email
│   └── tools/
│       ├── gmail.py            # Gmail client: read/compose/drafts/attachments
│       ├── summarise_email.py  # Email summarization functions
│       └── reply_email.py      # Email reply generation and sending
├── tests/                      # Pytest suite (Gmail + LLM fully mocked)
├── data/                       # SQLite + templates (gitignored)
├── pyproject.toml              # Project config, console scripts, tooling
├── setup.cfg                   # flake8 config
└── README.md                   # This file
```

## 🚀 Quick Start

### 1. Prerequisites

- Python 3.12+
- Gmail account with API access
- Google Cloud Project with Gmail API enabled

### 2. Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/InboxAI.git
cd InboxAI

# Install dependencies with uv (recommended)
uv sync

# Or install with pip
pip install -e .
```

### 3. Gmail API Setup

1. **Create a Google Cloud Project**:

   - Go to [Google Cloud Console](https://console.cloud.google.com/)
   - Create a new project or select existing one

2. **Enable Gmail API**:

   - Navigate to "APIs & Services" > "Library"
   - Search for "Gmail API" and enable it

3. **Create Credentials**:

   - Go to "APIs & Services" > "Credentials"
   - Click "Create Credentials" > "OAuth 2.0 Client IDs"
   - Choose "Desktop Application"
   - Download the JSON file as `credentials.json`

4. **Place Credentials**:
   ```bash
   # Place the downloaded file in the project root
   cp ~/Downloads/credentials.json ./credentials.json
   ```

### 4. Environment Setup

Create a `.env` file in the project root:

```env
# Google AI API Key (for Gemini)
GOOGLE_API_KEY=your_google_ai_api_key_here

# Optional: Customize LLM model
LLM_MODEL=google_genai:gemini-2.5-flash
```

### 5. First Run

```bash
# Run InboxAI
uv run inboxai

# Or specify time window
uv run inboxai --time 7d

# Interactive mode
uv run inboxai --interactive
```

## 📖 Usage

### Command Line Interface

```bash
# Basic usage - process last 24 hours
uv run inboxai

# Specify time window
uv run inboxai --time 12h    # Last 12 hours
uv run inboxai --time 7d     # Last 7 days
uv run inboxai --time 3d     # Last 3 days

# Show processing statistics
uv run inboxai --stats --time 24h

# Reply to an email
uv run inboxai --reply email_id_123 --reply-text "Thanks for your message!"

# Generate reply suggestions
uv run inboxai --suggestions email_id_123

# Interactive mode
uv run inboxai --interactive
```

### Interactive Mode Commands

```
📧 InboxAI> process 24h           # Process emails from last 24 hours
📧 InboxAI> stats 7d              # Show statistics for last 7 days
📧 InboxAI> reply 123 Thank you!  # Reply to email with ID 123
📧 InboxAI> suggest 123           # Get reply suggestions for email 123
📧 InboxAI> quit                  # Exit interactive mode
```

### Python API

```python
from inboxai.graph import process_inbox
from inboxai.tools.reply_email import reply_to_email_mcp

# Process emails (classify + summarize)
result = process_inbox("24h")
print(result)

# Reply to an email (auto-generated replies are grounded in the real message)
reply_result = reply_to_email_mcp(
    email_id="123",
    reply_text="Thank you for your email!",
    auto_generate=False,
)
auto_reply = reply_to_email_mcp(email_id="123", auto_generate=True, tone="professional")
```

## 🔧 Configuration

### Environment Variables

| Variable                                                          | Description                              | Default                         |
| ----------------------------------------------------------------- | ---------------------------------------- | ------------------------------- |
| `GOOGLE_API_KEY`                                                  | Google AI API key for Gemini             | Required                        |
| `LLM_MODEL`                                                       | Language model to use                    | `google_genai:gemini-2.5-flash` |
| `INBOXAI_MY_NAME` / `_EMAIL` / `_PHONE` / `_PORTFOLIO` / `_GITHUB`| Signature fields                         | empty                           |
| `INBOXAI_MAX_SENDS_PER_HOUR`                                      | Queue rate limit                         | `8`                             |
| `INBOXAI_MIN_SPACING_SECONDS` / `_MAX_SPACING_SECONDS`            | Randomized spacing between queued sends  | `120` / `600`                   |
| `INBOXAI_SEND_WINDOW_START` / `_END`                              | Optional send-window hours (local 24h)   | unset                           |
| `INBOXAI_FOLLOWUP_AFTER_DAYS` / `INBOXAI_MAX_FOLLOWUPS`           | Follow-up policy                         | `5` / `1`                       |
| `INBOXAI_DATA_DIR`                                                | SQLite + templates dir (gitignored)      | `./data`                        |

### Gmail API Scopes

The application requires these Gmail API scopes (the `gmail.compose` scope was
added for `send_email`/drafts; existing tokens trigger an automatic re-consent):

- `https://www.googleapis.com/auth/gmail.readonly` - Read emails
- `https://www.googleapis.com/auth/gmail.send` - Send emails
- `https://www.googleapis.com/auth/gmail.modify` - Modify emails
- `https://www.googleapis.com/auth/gmail.compose` - Compose / manage drafts

## 🧪 Testing

The suite mocks Gmail + the LLM, so no credentials or network are needed.

```bash
# Install dev dependencies (pytest, pytest-mock, pytest-cov, black, flake8, mypy)
uv sync --dev

# Run tests
uv run pytest tests/ -v

# Run with coverage
uv run pytest tests/ --cov=src --cov-report=html

# Lint + type-check (mirrors CI)
uv run black --check src/ tests/ && uv run flake8 src/ tests/ && uv run mypy src/
```

### Test Structure

- **Unit Tests**: Individual component testing
- **Integration Tests**: Complete workflow testing
- **Mock Tests**: Gmail API and LLM interaction testing
- **Error Handling**: Exception and edge case testing

## 🔌 MCP Integration

InboxAI provides a Model Context Protocol server for integration with AI assistants like Claude Desktop:

### Available Tools (20)

**Inbox organizer:** `summarise_emails_mcp`, `reply_to_email_mcp`,
`get_email_suggestions`, `process_inbox_full`.

**Sending core:** `send_email`, `create_draft`, `send_draft`.

**State / safety:** `enqueue_send`, `process_due_sends`, `process_bounces`,
`check_duplicate`, `list_applications`.

**Composition:** `render_template`, `list_templates`, `add_template`,
`extract_application_target`, `get_signature`.

**Inbox intelligence:** `search_email`, `triage_replies`, `process_followups`.

Every tool has typed Pydantic I/O and a docstring; everything that sends accepts
`dry_run`. See [MCP_GUIDE.md](./MCP_GUIDE.md) for every tool with example calls.

### Usage with Claude Desktop / Cowork

```bash
# Start MCP server
uv run inboxai-mcp
```

### Rollout: batch-review → auto

InboxAI is **SAFE by default** (composing creates a draft, not a send):

- **Batch-review:** `create_draft` → review in Gmail → `send_draft`.
- **Auto:** `send_email` sends immediately (still logged + deduped).
- **Throttled auto:** `enqueue_send` then a scheduler calls `process_due_sends`
  (rate-limited, randomized spacing, optional send window — never bursts).

### End-to-end dry-run walkthrough

This proves the "draft application with resume → log → reply classification →
follow-up" path with **no real email sent**. Steps 1, 2 and 4 below run without
any Gmail credentials (verified in CI); step 3's real `create_draft`/`send_draft`
needs an authorized Gmail token. Runnable as Python:

```python
from inboxai.config import Settings, Signature, set_settings
from inboxai.store import SendStore, set_store
from inboxai import sending, inbox
from inboxai.models import SendEmailRequest
from inboxai.templates import render_template

# Isolated state for the demo
set_store(SendStore("data/demo.db"))
set_settings(Settings(signature=Signature(name="Yug Jindal", github="github.com/yug")))

# 1. Render an application from a template
tpl = render_template("application", {
    "company": "Acme", "role": "Backend Intern",
    "my_name": "Yug Jindal", "hook": "I love distributed systems.",
})

# 2. DRY RUN — render the full message + signature, nothing is sent or logged
req = SendEmailRequest(
    to=["careers@acme.com"], subject=tpl.subject, body_text=tpl.body_text,
    company="Acme", role="Backend Intern", dry_run=True,
)
print(sending.compose(req, as_draft=False).preview)

# 3. Create a draft for review (safe path), then it would be approved via send_draft
draft = sending.compose(req.model_copy(update={"dry_run": False}), as_draft=True)
print(draft.status, draft.draft_id, draft.send_log_id)

# 4. Reply classification + follow-up preview (mocked sources; see tests/ for full runs)
print(inbox.process_followups(dry_run=True))
```

CLI equivalents for the scheduler/tracker operations:

```bash
uv run inboxai --applications              # show the application tracker
uv run inboxai --followups --dry-run       # preview follow-ups
uv run inboxai --process-due               # release due queued sends
uv run inboxai --process-bounces           # mark bounced applications
```

See [MCP_GUIDE.md](./MCP_GUIDE.md) for the full tool reference and config env vars.

## 🎨 Customization

### Adding New Email Categories

1. Update the `EmailClassification` model in `graph.py`:

   ```python
   category: Literal["informative", "requires_reply", "ignored", "urgent"] = Field(...)
   ```

2. Modify classification logic in `classify_emails_node()`
3. Add corresponding summarization logic

### Custom LLM Models

```python
# In graph.py, change the LLM initialization
llm = init_chat_model("openai:gpt-4")  # Use OpenAI
llm = init_chat_model("anthropic:claude-3")  # Use Anthropic
```

## 🐛 Troubleshooting

### Common Issues

1. **"Import googleapiclient.discovery could not be resolved"**

   ```bash
   uv add google-api-python-client google-auth-oauthlib
   ```

2. **Gmail API Authentication Failed**

   - Ensure `credentials.json` is in the correct location
   - Check that Gmail API is enabled in Google Cloud Console
   - Verify OAuth 2.0 client ID is configured for "Desktop Application"

3. **"No module named 'google.generativeai'"**

   ```bash
   uv add google-generativeai
   ```

4. **Empty Email Results**
   - Check Gmail API quotas and limits
   - Verify time window format (e.g., "24h", "7d")
   - Ensure you have unread emails in the specified timeframe

### Debug Mode

Enable detailed logging:

```bash
export PYTHONPATH=$PYTHONPATH:./src
uv run inboxai --time 1h --verbose
```

## 🚧 Development

### Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature-name`
3. Make changes and add tests
4. Run tests: `uv run pytest tests/`
5. Submit a pull request

### Development Setup

```bash
# Install development dependencies
uv sync --dev

# Install pre-commit hooks (optional)
pre-commit install

# Run linting
uv run flake8 src/ tests/
uv run black src/ tests/

# Type checking
uv run mypy src/
```

## 🏗️ Technical Architecture

### LangGraph State Machine

The email processing workflow is implemented as a LangGraph state machine with the following nodes:

- **Fetch Node**: Retrieves emails from Gmail API with time filtering
- **Classify Node**: Uses Gemini AI to categorize emails into types
- **Summarize Informative Node**: Generates concise summaries for informative emails
- **Summarize Reply Node**: Extracts context and suggests replies for actionable emails
- **Present Node**: Formats and presents results to the user

### AI Integration

- **Classification**: Uses structured output with Pydantic models for reliable categorization
- **Summarization**: Context-aware prompts optimized for different email types
- **Reply Generation**: Multi-tone reply suggestions with professional/casual/friendly options

### Data Privacy

- All email processing happens locally
- Only email classification/summarization uses external AI API (Google Gemini)
- No email content is stored permanently
- OAuth credentials are securely managed

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🙏 Acknowledgments

- **LangChain** & **LangGraph** for the orchestration framework
- **Google Gemini** for AI capabilities
- **Gmail API** for email access
- **Python ecosystem** for excellent tooling

## 📞 Support

- 📖 [Documentation](./README.md)
- 🔧 [Setup Guide](./SETUP.md)
- 🔌 [MCP Integration](./MCP_GUIDE.md)
- 🐛 [Issue Tracker](https://github.com/yourusername/InboxAI/issues)

---

**Built with ❤️ using LangGraph, LangChain, and Google AI**

_Designed for developers who want to leverage AI for intelligent email management._
