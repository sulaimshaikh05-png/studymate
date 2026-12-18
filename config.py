import os

from dotenv import load_dotenv

# ==========================================================
# Load Environment Variables
# ==========================================================
load_dotenv()


def _get_secret(name, default=None):
    """
    Read a setting from the environment (.env) first, then from
    Streamlit secrets.
    """
    value = os.getenv(name)

    if value:
        return value

    try:
        import streamlit as st

        return st.secrets.get(name, default)
    except Exception:
        return default


# ==========================================================
# Application
# ==========================================================
APP_NAME = "StudyMate AI"
APP_VERSION = "2.0.0"

# ==========================================================
# AI Providers
# ==========================================================
DEFAULT_PROVIDER = "auto"

GROQ_API_KEY = _get_secret("GROQ_API_KEY")
OPENROUTER_API_KEY = _get_secret("OPENROUTER_API_KEY")

# ==========================================================
# Models
# ==========================================================
GROQ_MODEL = _get_secret("GROQ_MODEL", "llama-3.3-70b-versatile")

OPENROUTER_MODEL = _get_secret(
    "OPENROUTER_MODEL",
    "meta-llama/llama-3.3-70b-instruct"
)

LLM_TEMPERATURE = 0.3

LLM_TIMEOUT_SECONDS = 60

# ==========================================================
# ChromaDB
# ==========================================================
CHROMA_DB_PATH = "data/chroma_db"

# Every browser session gets its own collection: <prefix>_<session id>
COLLECTION_PREFIX = "studymate"

# Collections older than this are deleted automatically
STALE_COLLECTION_HOURS = 24

# ==========================================================
# Embeddings
# ==========================================================
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

# ==========================================================
# Upload Settings
# ==========================================================
SUPPORTED_FILE_TYPES = [
    "pdf",
    "docx",
    "pptx",
    "txt"
]

MAX_UPLOAD_SIZE_MB = 50

MAX_FILES = 5

# Scanned PDF pages are OCR'd only if Tesseract is installed
ENABLE_OCR = True

MAX_OCR_PAGES = 30

# Word / text files have no pages, so they are split into sections
SECTION_SIZE_CHARS = 3000

# ==========================================================
# Text Chunking
# ==========================================================
CHUNK_SIZE = 800

CHUNK_OVERLAP = 150

# ==========================================================
# Retrieval Settings
# ==========================================================
RETRIEVAL_TOP_K = 8

# Chunks farther than this (cosine distance) are treated as unrelated
RETRIEVAL_MAX_DISTANCE = 0.85

# Maximal Marginal Relevance: 1.0 = pure relevance, 0.0 = pure diversity
MMR_LAMBDA = 0.6

MMR_FETCH_MULTIPLIER = 3

MAX_CONTEXT_CHUNKS = 8

# Maximum characters of lecture text sent to the LLM in one request.
# Keeps requests inside free-tier token limits (Groq / OpenRouter) while
# giving the richer summary / quiz prompts enough of the document.
MAX_CONTEXT_CHARS = 16000

# Number of previous chat messages included in Ask AI prompts
CHAT_HISTORY_MESSAGES = 6

# ==========================================================
# Quiz Settings
# ==========================================================
QUIZ_PASS_PERCENTAGE = 50

QUIZ_MAX_RETRIES = 2

# ==========================================================
# Languages
# ==========================================================
LANGUAGES = [
    "English",
    "Hindi",
    "Marathi",
    "Sinhala",
    "Mixed"
]

DEFAULT_LANGUAGE = "English"

# ==========================================================
# UI Settings
# ==========================================================
SIDEBAR_STATE = "expanded"

LAYOUT = "wide"

# ==========================================================
# Theme Colors
# ==========================================================
PRIMARY_COLOR = "#2563EB"

SUCCESS_COLOR = "#16A34A"

WARNING_COLOR = "#F59E0B"

ERROR_COLOR = "#DC2626"

BACKGROUND_COLOR = "#FFFFFF"

SIDEBAR_COLOR = "#F8FAFC"

BORDER_COLOR = "#E5E7EB"

TEXT_COLOR = "#111827"

# ==========================================================
# Session Keys
# ==========================================================
SESSION_ID = "session_id"

SESSION_DOCUMENT = "current_document"

SESSION_PAGE_COUNT = "page_count"

SESSION_CHUNK_COUNT = "chunk_count"

SESSION_SIGNATURE = "upload_signature"

SESSION_LANGUAGE = "language"

SESSION_MESSAGES = "messages"

SESSION_QUIZ = "quiz"
