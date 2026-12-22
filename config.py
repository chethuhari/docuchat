"""
config.py - Central configuration for DocuChat.

Reads secrets (SECRET_KEY, GEMINI_API_KEY) from the .env file so you
never hardcode passwords or API keys directly in your Python code.
"""

import os
from dotenv import load_dotenv

# Base directory of the project (where config.py lives)
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Load variables from .env into os.environ
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    """Application settings loaded by Flask via app.config.from_object(Config)."""

    # Secret key for signing login session cookies (change this in .env!)
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-this-secret-key")

    # Local paths for SQLite database and uploaded PDF files
    DATABASE_PATH = os.path.join(BASE_DIR, "instance", "docuchat.db")
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")

    # File upload limits and allowed extensions
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max PDF size
    ALLOWED_EXTENSIONS = {"pdf"}

    # RAG & LLM settings (API key comes ONLY from .env)
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    CHUNK_SIZE = 800       # Characters per text chunk
    CHUNK_OVERLAP = 150    # Overlapping characters between neighbor chunks
    TOP_K_CHUNKS = 3       # Number of best chunks sent to the LLM

    # Cookie security defaults
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
