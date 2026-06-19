# 🚀 InboxAI Quick Setup Guide

## Prerequisites Check ✅

Before setting up InboxAI, make sure you have:

- Python 3.12+ installed
- A Gmail account
- A Google Cloud Console account

## Step 1: Install InboxAI 📦

```bash
# Clone or download the InboxAI project
cd InboxAI

# Install with uv (recommended)
uv add google-api-python-client google-auth-oauthlib google-auth-httplib2

# Or install with pip
pip install -e .
```

## Step 2: Get Google API Credentials 🔑

### 2.1 Create Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select an existing one
3. Note your project ID

### 2.2 Enable Gmail API

1. Navigate to **APIs & Services** → **Library**
2. Search for "Gmail API"
3. Click **Enable**

### 2.3 Create OAuth 2.0 Credentials

1. Go to **APIs & Services** → **Credentials**
2. Click **+ CREATE CREDENTIALS** → **OAuth 2.0 Client IDs**
3. Configure consent screen if prompted
4. Choose **Desktop Application** as application type
5. Name it "InboxAI" or similar
6. Click **Create**
7. **Download** the JSON file
8. Rename it to `credentials.json` and place in project root

### 2.4 Get Google AI API Key

1. Go to [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Click **Create API Key**
3. Copy the generated key

## Step 3: Configure Environment 🔧

Create a `.env` file in the project root:

```env
# Required: Google AI API Key for Gemini
GOOGLE_API_KEY=your_google_ai_api_key_here

# Optional: Customize settings
LLM_MODEL=google_genai:gemini-2.5-flash
DEFAULT_TIME_WINDOW=24h
LOG_LEVEL=INFO
```

## Step 4: Test Installation 🧪

```bash
# Test the CLI
uv run inboxai --help

# Process your inbox (requires valid Gmail credentials — there is no demo/mock fallback)
uv run inboxai --time 24h

# Run tests (fully mocked — no Gmail credentials or network required)
uv run pytest tests/ -v
```

## Step 5: First Run 🏁

```bash
# Basic usage - process last 24 hours
uv run inboxai

# Interactive mode
uv run inboxai --interactive

# Process last 7 days
uv run inboxai --time 7d
```

## Troubleshooting 🔧

### Common Issues:

**"API key not valid"**

- Check your `GOOGLE_API_KEY` in the `.env` file
- Ensure the API key is from Google AI Studio, not Google Cloud Console

**"Credentials file not found"**

- Ensure `credentials.json` is in the project root
- Check that it's a valid OAuth 2.0 client credentials file

**"No module named 'googleapiclient'"**

```bash
uv add google-api-python-client google-auth-oauthlib
```

**"No emails found"**

- Check you have unread emails in Gmail
- Try a longer time window: `--time 7d`
- Verify Gmail API is enabled in Google Cloud Console

**"Re-authorization required" / consent screen reopens**

- InboxAI now requests the `gmail.compose` scope (for `send_email` and drafts)
  in addition to read/send/modify. The first run after upgrading detects that
  your existing `token.json` lacks the new scope and re-opens the OAuth consent
  flow automatically. Approve it once; the refreshed token is saved and reused.

### Getting Help

1. Check the main [README.md](./README.md) for detailed documentation
2. Run `uv run inboxai --help` for CLI options
3. See [MCP_GUIDE.md](./MCP_GUIDE.md) for every MCP tool with example calls

## Next Steps 🎯

Once setup is complete:

1. **Explore Interactive Mode**: `uv run inboxai --interactive`
2. **Try Reply Features**: Use `--reply` and `--suggestions` options
3. **Customize**: Edit `src/inboxai/graph.py` to add custom email categories
4. **Integrate**: Use the MCP tools in your AI assistant workflows (see [MCP_GUIDE.md](./MCP_GUIDE.md))

## Security Notes 🔒

- Never commit `credentials.json` or `.env` files to version control
- The `.gitignore` file is configured to exclude these sensitive files
- Your email data is processed locally and not sent to external services (except Google's AI API for classification)

---

**Need help?** Check the [README.md](./README.md) for more detailed instructions!
