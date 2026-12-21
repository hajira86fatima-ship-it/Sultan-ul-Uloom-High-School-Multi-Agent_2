import os
import re
import urllib.parse
from pathlib import Path
import streamlit as st
from pypdf import PdfReader
from google import genai

st.set_page_config(
    page_title="Sultan Ul Uloom Public School — Multi-Agent AI",
    page_icon="🏫",
    layout="wide",
)

# --- Theme CSS (Cream, Emerald Green & Champagne Gold) ---
st.markdown(
    """
    <style>
        .stApp {
            background: linear-gradient(160deg, #faf7f0 0%, #f3efe4 48%, #e9f2ed 100%);
            color: #16261f;
        }
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #133b2e 0%, #0d281f 100%);
            border-right: 2px solid #d4af6a;
        }
        [data-testid="stSidebar"] label,
        [data-testid="stSidebar"] p,
        [data-testid="stSidebar"] .stMarkdown,
        [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
            color: #f8f5ee !important;
        }
        [data-testid="stSidebar"] input {
            color: #16261f !important;
            background-color: #ffffff !important;
        }
        .staff-badge-locked {
            background: rgba(255, 255, 255, 0.14);
            border: 1px solid #d4af6a;
            color: #f8f5ee;
            border-radius: 10px;
            padding: 8px 12px;
            font-size: 0.9rem;
            font-weight: 600;
            margin: 6px 0 12px 0;
        }
        .staff-badge-unlocked {
            background: #1f7a5c;
            border: 1px solid #f0d496;
            color: #ffffff;
            border-radius: 10px;
            padding: 8px 12px;
            font-size: 0.9rem;
            font-weight: 600;
            margin: 6px 0 12px 0;
        }
        .school-hero {
            background: linear-gradient(120deg, #ffffff 0%, #fdfaf3 65%, #eef6f1 100%);
            border: 1.5px solid #d4af6a;
            border-left: 7px solid #155e47;
            border-radius: 18px;
            padding: 18px 24px;
            box-shadow: 0 10px 26px rgba(19, 59, 46, 0.08);
            margin-bottom: 14px;
        }
        .school-hero h1 {
            color: #123c2e !important;
            margin: 0 !important;
            font-size: 2rem !important;
            font-weight: 700 !important;
        }
        .school-sub {
            color: #5a6b62;
            font-size: 0.92rem;
            margin-top: 4px;
        }
        .route-banner {
            background: #133b2e;
            color: #fffdf7;
            border: 1px solid #d4af6a;
            border-radius: 12px;
            padding: 10px 14px;
            margin: 10px 0;
            font-weight: 600;
        }
        .whatsapp-box {
            background: #ffffff;
            border: 1px solid #c9ab6b;
            border-left: 5px solid #1f7a5c;
            border-radius: 14px;
            padding: 14px 16px;
            margin-top: 14px;
        }
        .whatsapp-btn {
            display: inline-block;
            background: #1f7a5c;
            color: #ffffff !important;
            text-decoration: none;
            font-weight: 600;
            padding: 10px 16px;
            border-radius: 10px;
            border: 1px solid #d4af6a;
        }
        [data-testid="stFormSubmitButton"] > button[kind="primary"] {
            background: linear-gradient(90deg, #155e47 0%, #1f7a5c 100%) !important;
            color: #fffdf7 !important;
            border: 1px solid #d4af6a !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- Secrets & Configuration ---
def get_secret(key: str, default: str = "") -> str:
    try:
        val = st.secrets.get(key, default)
        return str(val).strip() if val is not None else default
    except Exception:
        return os.getenv(key, default).strip()

API_KEY = get_secret("GEMINI_API_KEY")
PRIMARY_MODEL = get_secret("GEMINI_MODEL", "gemini-3.5-flash-lite")
STAFF_PIN = get_secret("STAFF_PIN", "2026")
ESCALATION_PHONE = get_secret("ESCALATION_PHONE", "8919365035")
ESCALATION_EMAIL = get_secret("ESCALATION_EMAIL", "hajira86fatima@gmail.com")
WHATSAPP_NUMBER = re.sub(r"\D+", "", get_secret("WHATSAPP_NUMBER", f"91{ESCALATION_PHONE}"))

MODEL_FALLBACKS = [
    m for m in [PRIMARY_MODEL, "gemini-3.5-flash-lite", "gemini-3-flash", "gemini-3-pro"] if m
]

BASE_DIR = Path(__file__).resolve().parent
SEARCH_DIRS = [
    BASE_DIR / "Sultan_ul_Uloom_High_School_Multi_Agent",
    BASE_DIR,
    BASE_DIR / "assets",
    BASE_DIR / "data",
    BASE_DIR / "images",
]

# --- Fee Structure