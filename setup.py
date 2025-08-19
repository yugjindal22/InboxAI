#!/usr/bin/env python3
"""
Setup script for InboxAI development installation.
"""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="inboxai",
    version="0.1.0",
    author="InboxAI Team",
    description="AI-powered Gmail inbox organizer using LangGraph and LangChain",
    long_description=long_description,
    long_description_content_type="text/markdown",
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.12",
    ],
    python_requires=">=3.12",
    install_requires=[
        "langchain[google-genai]>=0.3.26",
        "langgraph>=0.4.10",
        "python-dotenv>=1.1.1",
        "google-api-python-client>=2.161.0",
        "google-auth-oauthlib>=1.2.1",
        "google-auth-httplib2>=0.2.0",
        "pydantic>=2.7.0",
        "typing-extensions>=4.12.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-mock>=3.0.0",
            "pytest-cov>=4.0.0",
            "black>=23.0.0",
            "flake8>=6.0.0",
            "mypy>=1.0.0",
            "pre-commit>=3.0.0",
        ],
        "test": [
            "pytest>=7.0.0",
            "pytest-mock>=3.0.0",
            "pytest-cov>=4.0.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "inboxai=main:main",
        ],
    },
)
