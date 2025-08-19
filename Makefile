# InboxAI Makefile
# Common development and maintenance tasks

.PHONY: help install install-dev test lint clean run setup-gmail

help:
	@echo "InboxAI Development Commands:"
	@echo "  install      - Install the package and dependencies"
	@echo "  install-dev  - Install with development dependencies"
	@echo "  test         - Run the test suite"
	@echo "  test-cov     - Run tests with coverage report"
	@echo "  lint         - Run code linting (flake8, black)"
	@echo "  format       - Auto-format code with black"
	@echo "  clean        - Clean up build artifacts and cache"
	@echo "  run          - Run InboxAI with default settings"
	@echo "  run-24h      - Process emails from last 24 hours"
	@echo "  run-7d       - Process emails from last 7 days"
	@echo "  setup-gmail  - Instructions for Gmail API setup"
	@echo "  docs         - Generate documentation"

install:
	pip install -e .

install-dev:
	pip install -e ".[dev]"

test:
	cd src && python -m pytest ../tests/ -v

test-cov:
	cd src && python -m pytest ../tests/ --cov=. --cov-report=html --cov-report=term

lint:
	flake8 src/ tests/
	black --check src/ tests/

format:
	black src/ tests/

clean:
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} +
	rm -rf build/
	rm -rf dist/
	rm -rf .coverage
	rm -rf htmlcov/
	rm -rf .pytest_cache/

run:
	cd src && python main.py

run-24h:
	cd src && python main.py --time 24h

run-7d:
	cd src && python main.py --time 7d

run-interactive:
	cd src && python main.py --interactive

setup-gmail:
	@echo "Gmail API Setup Instructions:"
	@echo "1. Go to https://console.cloud.google.com/"
	@echo "2. Create a new project or select existing"
	@echo "3. Enable Gmail API in APIs & Services > Library"
	@echo "4. Create OAuth 2.0 credentials (Desktop Application)"
	@echo "5. Download credentials.json to project root"
	@echo "6. Set GOOGLE_API_KEY in .env file"
	@echo ""
	@echo "For detailed instructions, see README.md"

docs:
	@echo "📖 Documentation available in README.md"
	@echo "🔗 Online docs: https://github.com/your-repo/InboxAI"

# Development helpers
check-env:
	@if [ ! -f .env ]; then echo "❌ .env file not found. Copy from .env.example"; exit 1; fi
	@if [ ! -f credentials.json ]; then echo "⚠️  credentials.json not found. See 'make setup-gmail'"; fi
	@echo "✅ Environment check passed"

# Quick start for new developers
quickstart: install-dev check-env
	@echo "🚀 InboxAI Quick Start Complete!"
	@echo "Next steps:"
	@echo "  1. Set up Gmail API credentials (make setup-gmail)"
	@echo "  2. Update .env with your GOOGLE_API_KEY"
	@echo "  3. Run: make run"
