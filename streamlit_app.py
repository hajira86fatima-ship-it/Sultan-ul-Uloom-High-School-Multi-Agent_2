import base64
import os
import re
from pathlib import Path
import streamlit as st

try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None

try:
    from google import genai
except Exception:
    genai = None

st.set_page_config(
    page_title="Sultan Ul Uloom High School — Main Agent Hub",
    page_icon="🏫",
    layout="wide",
)

SCHOOL_DIR_CANDIDATES = [
    Path("Sultan_ul_Uloom_High_School_Multi_Agent"),
    Path("sultan_ul_uloom_high_school_multi_agent"),
]

BUILTIN_SCHOOL_PACK_MD = """# Sultan Ul Uloom Public School - Syed (Ali Chabutra, Hyd.)

## Fee Structure 2026-2027
- Nursery: 700
- L.K.G: 1,000
- U.K.G: 1,100
- Class I: 1,200
- Class II: 1,300
- Class III & IV: 1,400
- Class V: 1,400
- Class VI: 1,500
- Class VII: 1,500
- Class VIII: 1,700
- Class IX: 1,700
- Class X: 1,700
- Orphan: 400
- Application Form: 200
- Registration Fee: 300

## Transport Fee (Pending Official Rate Sheet)
- Route-wise / monthly bus charges: Not listed in uploaded PDFs or 2026-2027 fee poster. Confirm exact route slab with Accounts/Transport Desk.

## Uniform Details (Incomplete in PDFs)
- Notice recorded: Winter uniform compliance begins on December 21, 2026.
- Color, fabric, stitching/pattern, and tie/badge details: Not documented in uploaded PDFs.

## Library & Academic Year Books (Incomplete in PDFs)
- Library catalog / borrowing rules / book list: Not documented in uploaded PDFs.
- Academic year book set & individual book prices: Not documented in uploaded PDFs.
"""

SPECIALIST_AGENTS = [
    {
        "id": "admissions",
        "name": "Admissions",
        "emoji": "📝",
        "x": 83,
        "keywords": ["admission", "enroll", "age", "document", "form", "seat", "apply", "tc", "eligibility"],
    },
    {
        "id": "library",
        "name": "Library",
        "emoji": "📚",
        "x": 250,
        "keywords": ["book", "books", "library", "borrow", "return", "isbn", "catalog", "reading"],
    },
    {
        "id": "academics",
        "name": "Academics",
        "emoji": "🎓",
        "x": 417,
        "keywords": ["syllabus", "exam", "subject", "homework", "timetable", "marks", "teacher", "curriculum", "uniform"],
    },
    {
        "id": "fees",
        "name": "Fees",
        "emoji": "💳",
        "x": 583,
        "keywords": ["fee", "fees", "tuition", "payment", "challan", "scholarship", "discount", "due", "installment", "slip"],
    },
    {
        "id": "transport",
        "name": "Transport",
        "emoji": "🚌",
        "x": 750,
        "keywords": ["bus", "route", "transport", "pickup", "drop", "stop", "van"],
    },
    {
        "id": "principal",
        "name": "Principal & Staff",
        "emoji": "🏛️",
        "x": 917,
        "keywords": ["principal", "staff", "policy", "circular", "leave", "discipline", "pin", "admin", "accounts"],
    },
]


def get_secret(key: str, default: str = "") -> str:
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return os.getenv(key, default)


def find_school_dir() -> Path | None:
    for candidate in SCHOOL_DIR_CANDIDATES:
        if candidate.exists() and candidate.is_dir():
            return candidate
    return None


@st.cache_data(show_spinner=False)
def load_school_assets() -> tuple[list[dict], list[Path]]:
    folder = find_school_dir()
    docs = [
        {
            "name": "builtin/school_reference_pack_2026_2027.md",
            "text": BUILTIN_SCHOOL_PACK_MD,
            "error": "",
        }
    ]
    images: list[Path] = []

    if folder is None:
        return docs, images

    for file_path in sorted(folder.rglob("*")):
        if not file_path.is_file():
            continue
        suffix = file_path.suffix.lower()
        rel_name = str(file_path.relative_to(folder))

        if suffix in {".png", ".jpg", ".jpeg", ".webp"}:
            images.append(file_path)
        elif suffix == ".pdf":
            if PdfReader is None:
                docs.append({"name": rel_name, "text": "", "error": "pypdf unavailable"})
                continue
            try:
                reader = PdfReader(str(file_path))
                pages = []
                for idx, page in enumerate(reader.pages, start=1):
                    txt = (page.extract_text() or "").strip()
                    if txt:
                        pages.append(f"[Page {idx}] {txt}")
                docs.append({"name": rel_name, "text": "\n".join(pages), "error": ""})
            except Exception as exc:
                docs.append({"name": rel_name, "text": "", "error": str(exc)})
        elif suffix in {".txt", ".md", ".csv", ".json"}:
            try:
                txt = file_path.read_text(encoding="utf-8", errors="ignore")
                docs.append({"name": rel_name, "text": txt, "error": ""})
            except Exception as exc:
                docs.append({"name": rel_name, "text": "", "error": str(exc)})
    return docs, images


def image_to_data_uri(path: Path) -> str:
    ext = path.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in {"jpg", "jpeg"} else f"image/{ext}"
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


def match_agent_image(agent_id: str, images: list[Path], fallback_idx: int) -> str | None:
    if not images:
        return None
    aliases = {
        "main": ["main", "hub", "manager", "coordinator", "ai"],
        "admissions": ["admission", "enroll"],
        "library": ["library", "book"],
        "academics": ["academic", "syllabus", "teacher"],
        "fees": ["fee", "fees", "account", "finance"],
        "transport": ["transport", "bus"],
        "principal": ["principal", "staff", "admin"],
    }
    for term in aliases.get(agent_id, [agent_id]):
        for img in images:
            if term in img.stem.lower():
                return image_to_data_uri(img)
    if agent_id == "main":
        return image_to_data_uri(images[0])
    return image_to_data_uri(images[fallback_idx % len(images)])


def build_context(docs: list[dict], max_chars: int = 32000) -> str:
    chunks = []
    total = 0
    for d in docs:
        if not d["text"]:
            continue
        piece = f"--- SOURCE: {d['name']} ---\n{d['text']}\n"
        if total + len(piece) > max_chars:
            piece = piece[: max(0, max_chars - total)]
        chunks.append(piece)
        total += len(piece)
        if total >= max_chars:
            break
    return "\n".join(chunks)


def route_question(prompt: str) -> str:
    q = prompt.lower()
    if re.search(r"\b(fee|fees|tuition|challan|installment|scholarship|payment|due|slip)\w*\b", q):
        return "fees"
    if re.search(r"\b(bus|route|transport|pickup|drop|van|stop)\w*\b", q):
        return "transport"
    if re.search(r"\b(library|book|books|borrow|return|isbn|catalog)\w*\b", q):
        return "library"
    if re.search(r"\b(admission|enroll|age|document|form|seat|apply|tc)\w*\b", q):
        return "admissions"
    if re.search(r"\b(principal|staff|policy|circular|leave|discipline|pin|admin|accounts)\w*\b", q):
        return "principal"

    scores = {a["id"]: 0 for a in SPECIALIST_AGENTS}
    for agent in SPECIALIST_AGENTS:
        for kw in agent["keywords"]:
            if re.search(rf"\b{re.escape(kw)}\w*\b", q):
                scores[agent["id"]] += 1
    best_id = max(scores, key=lambda k: scores[k])
    return best_id if scores[best_id] > 0 else "academics"


def ask_main_agent(
    prompt: str,
    routed_agent: str,
    context: str,
    api_key: str,
    model_name: str,
) -> str:
    if not api_key:
        return "GEMINI_API_KEY missing hai. Streamlit Cloud -> Settings -> Secrets mein add karein."
    if genai is None:
        return "google-genai install nahi hua."

    client = genai.Client(api_key=api_key)
    instruction = (
        f"You are the Main Agent for Sultan Ul Uloom High School. "
        f"Answer ONLY what the user asked via the {routed_agent} Agent in 2-4 short lines. "
        "Do NOT write backticks, filenames, JSON keys, or internal agent codes. "
        "Do NOT add extra disclaimers about unrelated missing items unless the user specifically asked about them. "
        "Only if the user's actual question cannot be answered from Documents, end with:\n"
        "Contact: 8919365035 (https://wa.me/918919365035) | hajira86fatima@gmail.com"
    )
    full_prompt = f"{instruction}\n\nDocuments:\n{context}\n\nQuestion:\n{prompt}"

    for candidate in [model_name, "gemini-2.5-flash", "gemini-2.0-flash"]:
        if not candidate:
            continue
        try:
            resp = client.models.generate_content(model=candidate, contents=full_prompt)
            text = getattr(resp, "text", None)
            if text:
                return text
        except Exception:
            continue
    return "Model se response nahi aaya. API key ya model access check karein."


if "active_agent_id" not in st.session_state:
    st.session_state.active_agent_id = None
if "qa_history" not in st.session_state:
    st.session_state.qa_history = []
if "staff_unlocked" not in st.session_state:
    st.session_state.staff_unlocked = False
if "scroll_to_bottom" not in st.session_state:
    st.session_state.scroll_to_bottom = False

api_key = get_secret("GEMINI_API_KEY")
model_name = get_secret("GEMINI_MODEL", "gemini-2.5-flash")
staff_pin = get_secret("STAFF_PIN", "2026")
contact_info = get_secret("SCHOOL_CONTACT", "Hyderabad, Telangana")
docs, images = load_school_assets()
context_text = build_context(docs)

st.markdown(
    """
    <style>
    [data-testid="stHeader"] {
        background: transparent;
        height: 2.6rem;
    }
    .fixed-hub-wrap {
        position: fixed;
        top: 0;
        left: 0;
        right: 0;
        z-index: 9999;
        background: #f8fafc;
        border-bottom: 2px solid #cbd5e1;
        padding: 6px 18px 10px 64px;
        box-shadow: 0 6px 18px rgba(15, 23, 42, 0.12);
    }
    .school-title {
        font-size: 22px;
        font-weight: 800;
        color: #0f3d2e;
        margin: 0 0 6px 0;
        line-height: 1.15;
        text-align: center;
    }
    .main-hub-card {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 14px;
        background: linear-gradient(135deg, #0f3d2e 0%, #1b5e47 100%);
        color: #ffffff;
        border-radius: 14px;
        padding: 8px 22px;
        margin: 0 auto 2px auto;
        max-width: 560px;
        box-shadow: 0 4px 12px rgba(15, 61, 46, 0.22);
    }
    .main-avatar {
        width: 46px;
        height: 46px;
        border-radius: 50%;
        object-fit: cover;
        border: 2px solid #a7f3d0;
        background: #ffffff;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 22px;
        color: #0f3d2e;
        flex-shrink: 0;
    }
    .main-hub-title {
        font-size: 16px;
        font-weight: 800;
        line-height: 1.2;
    }
    .main-hub-sub {
        font-size: 12px;
        opacity: 0.95;
        line-height: 1.2;
    }
    .agents-horizontal-row {
        display: grid;
        grid-template-columns: repeat(6, minmax(0, 1fr));
        gap: 8px;
        margin-top: 2px;
    }
    .agent-node {
        border: 1.5px solid #cbd5e1;
        border-radius: 11px;
        padding: 6px 4px;
        background: #ffffff;
        text-align: center;
        opacity: 1;
    }
    .agent-node.active {
        border: 2.5px solid #1b7f4b;
        background: #edf9f1;
        box-shadow: 0 4px 12px rgba(27, 127, 75, 0.22);
    }
    .agent-avatar {
        width: 36px;
        height: 36px;
        border-radius: 50%;
        object-fit: cover;
        margin: 0 auto 3px auto;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 17px;
        background: #f1f5f9;
        border: 1.5px solid #cbd5e1;
    }
    .agent-name {
        font-weight: 700;
        font-size: 11px;
        line-height: 1.15;
        color: #0f172a;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .tick-badge {
        display: inline-block;
        margin-top: 3px;
        padding: 1px 7px;
        border-radius: 999px;
        font-size: 10px;
        font-weight: 700;
        background: #1b7f4b;
        color: #ffffff;
    }
    .idle-badge {
        display: inline-block;
        margin-top: 3px;
        padding: 1px 7px;
        border-radius: 999px;
        font-size: 10px;
        background: #f1f5f9;
        color: #475569;
    }
    .main .block-container {
        padding-top: 215px !important;
        padding-bottom: 145px !important;
    }
    [data-testid="stChatInput"] {
        position: fixed !important;
        left: 16px;
        right: 120px;
        bottom: 44px;
        z-index: 9998;
        background: #ffffff;
        padding: 6px 12px;
        border: 1px solid #cbd5e1;
        border-radius: 14px;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.08);
    }
    @media (max-width: 900px) {
        .fixed-hub-wrap { padding: 6px 10px 8px 54px; }
        .main .block-container { padding-top: 235px !important; padding-bottom: 155px !important; }
        .school-title { font-size: 18px; }
        .main-avatar { width: 38px; height: 38px; }
        [data-testid="stChatInput"] { left: 10px; right: 10px; bottom: 52px; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

active_id = st.session_state.active_agent_id
active_agent = next((a for a in SPECIALIST_AGENTS if a["id"] == active_id), None)

main
