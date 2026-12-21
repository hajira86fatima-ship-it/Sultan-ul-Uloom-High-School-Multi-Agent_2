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

BUILTIN_FEE_STRUCTURE_MD = """# Sultan Ul Uloom Public School - Syed (Ali Chabutra, Hyd.)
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
"""

SPECIALIST_AGENTS = [
    {
        "id": "admissions",
        "name": "Admissions",
        "emoji": "📝",
        "x": 166,
        "keywords": ["admission", "enroll", "age", "document", "form", "seat", "apply", "tc", "eligibility"],
    },
    {
        "id": "library",
        "name": "Library",
        "emoji": "📚",
        "x": 500,
        "keywords": ["book", "library", "borrow", "return", "isbn", "catalog", "reading"],
    },
    {
        "id": "academics",
        "name": "Academics",
        "emoji": "🎓",
        "x": 833,
        "keywords": ["syllabus", "exam", "subject", "homework", "timetable", "marks", "teacher", "curriculum", "uniform"],
    },
    {
        "id": "fees",
        "name": "Fees",
        "emoji": "💳",
        "x": 166,
        "keywords": ["fee", "fees", "tuition", "payment", "challan", "scholarship", "discount", "due", "installment", "slip"],
    },
    {
        "id": "transport",
        "name": "Transport",
        "emoji": "🚌",
        "x": 500,
        "keywords": ["bus", "route", "transport", "pickup", "drop", "stop", "van"],
    },
    {
        "id": "principal",
        "name": "Principal & Staff",
        "emoji": "🏛️",
        "x": 833,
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
            "name": "builtin/fee_structure_2026_2027.md",
            "text": BUILTIN_FEE_STRUCTURE_MD,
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
    if re.search(r"\b(library|book|borrow|return|isbn|catalog)\w*\b", q):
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
        f"All questions come to you first; search the provided documents and answer via the {routed_agent} Agent. "
        "Only cite filenames that actually appear in Documents. "
        "If specific uniform color/fabric/design details are missing from Documents, state clearly that only whatever notice exists is available and do not invent extra uniform rules. "
        "IMPORTANT ESCALATION RULE: Whenever ANY requested detail, fee, transport charge, or inquiry is NOT found in the provided documents, "
        "you MUST end your reply with:\n"
        "For further details, please contact us directly:\n"
        "- Phone / WhatsApp: 8919365035 (https://wa.me/918919365035)\n"
        "- Email: hajira86fatima@gmail.com"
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
    st.session_state.active_agent_id = "academics"
if "qa_history" not in st.session_state:
    st.session_state.qa_history = []
if "staff_unlocked" not in st.session_state:
    st.session_state.staff_unlocked = False

api_key = get_secret("GEMINI_API_KEY")
model_name = get_secret("GEMINI_MODEL", "gemini-2.5-flash")
staff_pin = get_secret("STAFF_PIN", "2026")
contact_info = get_secret("SCHOOL_CONTACT", "Hyderabad, Telangana")
docs, images = load_school_assets()
context_text = build_context(docs)

st.markdown(
    """
    <style>
    .school-banner { text-align: center; padding: 6px 10px 2px 10px; }
    .school-title { font-size:
