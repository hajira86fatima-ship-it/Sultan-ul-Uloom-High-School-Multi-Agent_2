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

SPECIALIST_AGENTS = [
    {
        "id": "admissions",
        "name": "Admissions",
        "emoji": "📝",
        "color": "#1b7f4b",
        "keywords": ["admission", "enroll", "age", "document", "form", "seat", "apply", "tc"],
    },
    {
        "id": "library",
        "name": "Library",
        "emoji": "📚",
        "color": "#2563eb",
        "keywords": ["book", "library", "borrow", "return", "isbn", "catalog", "reading"],
    },
    {
        "id": "academics",
        "name": "Academics",
        "emoji": "🎓",
        "color": "#7c3aed",
        "keywords": ["syllabus", "exam", "subject", "class", "homework", "timetable", "marks", "teacher"],
    },
    {
        "id": "fees",
        "name": "Fees",
        "emoji": "💳",
        "color": "#d97706",
        "keywords": ["fee", "fees", "tuition", "payment", "challan", "scholarship", "discount", "due"],
    },
    {
        "id": "transport",
        "name": "Transport",
        "emoji": "🚌",
        "color": "#0891b2",
        "keywords": ["bus", "route", "transport", "pickup", "drop", "stop", "van"],
    },
    {
        "id": "principal",
        "name": "Principal & Staff",
        "emoji": "🏛️",
        "color": "#be123c",
        "keywords": ["principal", "staff", "policy", "circular", "leave", "discipline", "pin", "admin"],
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
    if folder is None:
        return [], []

    docs = []
    images = []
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
    for img in images:
        if agent_id in img.stem.lower():
            return image_to_data_uri(img)
    return image_to_data_uri(images[fallback_idx % len(images)])


def build_context(docs: list[dict], max_chars: int = 24000) -> str:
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
        f"All user questions come to you first; search the provided documents and answer via the {routed_agent} Agent. "
        "Cite source filenames and page numbers when present, and say clearly if something is missing."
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


# --- State ---
if "active_agent_id" not in st.session_state:
    st.session_state.active_agent_id = "admissions"
if "messages" not in st.session_state:
    st.session_state.messages = []
if "staff_unlocked" not in st.session_state:
    st.session_state.staff_unlocked = False

api_key = get_secret("GEMINI_API_KEY")
model_name = get_secret("GEMINI_MODEL", "gemini-2.5-flash")
staff_pin = get_secret("STAFF_PIN", "2026")
contact_info = get_secret("SCHOOL_CONTACT", "Hyderabad, Telangana")
docs, images = load_school_assets()
context_text = build_context(docs)

# --- Styles ---
st.markdown(
    """
    <style>
    .main-hub-box {
        background: linear-gradient(135deg, #0f3d2e 0%, #1b5e47 100%);
        color: #ffffff;
        border-radius: 18px;
        padding: 18px 22px;
        text-align: center;
        margin: 0 auto 6px auto;
        max-width: 520px;
        box-shadow: 0 8px 24px rgba(15, 61, 46, 0.18);
    }
    .agent-node {
        border: 1.5px solid #dbe4de;
        border-radius: 16px;
        padding: 12px;
        background: #ffffff;
        text-align: center;
        min-height: 175px;
    }
    .agent-node.active {
        border: 2.5px solid #1b7f4b;
        background: #edf9f1;
        box-shadow: 0 6px 18px rgba(27, 127, 75, 0.16);
    }
    .agent-avatar {
        width: 68px;
        height: 68px;
        border-radius: 50%;
        object-fit: cover;
        margin: 0 auto 8px auto;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 30px;
        background: #f1f5f9;
        border: 2px solid #cbd5e1;
    }
    .tick-badge {
        display: inline-block;
        margin-top: 6px;
        padding: 2px 10px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 600;
        background: #1b7f4b;
        color: #ffffff;
    }
    .idle-badge {
        display: inline-block;
        margin-top: 6px;
        padding: 2px 10px;
        border-radius: 999px;
        font-size: 12px;
        background: #eef2f6;
        color: #475569;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- Top Hub ---
active_agent = next(a for a in SPECIALIST_AGENTS if a["id"] == st.session_state.active_agent_id)

st.markdown(
    f"""
    <div class="main-hub-box">
        <div style="font-size:13px;opacity:0.9;">SULTAN UL ULOOM HIGH SCHOOL</div>
        <div style="font-size:24px;font-weight:700;margin:4px 0;">🧠 Main Agent Hub</div>
        <div style="font-size:13px;">Connected to 6 Agents • Active Tick: <strong>✅ {active_agent['name']}</strong></div>
    </div>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <svg viewBox="0 0 1000 56" style="width:100%;height:48px;display:block;">
        <line x1="500" y1="0" x2="500" y2="24" stroke="#1b7f4b" stroke-width="3"/>
        <line x1="166" y1="24" x2="833" y2="24" stroke="#94a3b8" stroke-width="2.5"/>
        <line x1="166" y1="24" x2="166" y2="56" stroke="#94a3b8" stroke-width="2.5"/>
        <line x1="500" y1="24" x2="500" y2="56" stroke="#94a3b8" stroke-width="2.5"/>
        <line x1="833" y1="24" x2="833" y2="56" stroke="#94a3b8" stroke-width="2.5"/>
    </svg>
    """,
    unsafe_allow_html=True,
)

# --- Connected Specialist Agents with Images & Tick ---
cols = st.columns(3)
for idx, agent in enumerate(SPECIALIST_AGENTS):
    is_active = agent["id"] == st.session_state.active_agent_id
    img_uri = match_agent_image(agent["id"], images, idx)
    avatar_html = (
        f'<img class="agent-avatar" src="{img_uri}" alt="{agent["name"]}"/>'
        if img_uri
        else f'<div class="agent-avatar">{agent["emoji"]}</div>'
    )
    badge_html = (
        '<div class="tick-badge">✅ Active</div>'
        if is_active
        else '<div class="idle-badge">Connected</div>'
    )
    cls = "agent-node active" if is_active else "agent-node"

    with cols[idx % 3]:
        st.markdown(
            f"""
            <div class="{cls}">
                {avatar_html}
                <div style="font-weight:700;font-size:15px;">{agent["name"]}</div>
                {badge_html}
            </div>
            """,
            unsafe_allow_html=True,
        )

# --- Sidebar: Assets & Optional Staff PIN ---
with st.sidebar:
    st.header("Hub Status")
    st.write(f"**Active Agent:** ✅ {active_agent['name']}")
    st.write(f"**Docs:** {len(docs)} | **Images:** {len(images)}")
    st.write(f"**API Key:** {'Configured' if api_key else 'Missing'}")
    st.write(f"**Contact:** {contact_info}")

    if active_agent["id"] == "principal":
        pin_input = st.text_input("Principal / Staff PIN", type="password")
        if pin_input == staff_pin:
            st.session_state.staff_unlocked = True
            st.success("Staff access unlocked.")
        elif pin_input:
            st.error("Galat PIN.")

    if docs:
        with st.expander("Loaded Docs"):
            for d in docs:
                status = f"ERR: {d['error']}" if d["error"] else f"{len(d['text'])} chars"
                st.write(f"- `{d['name']}` ({status})")

# --- Principal Gate ---
if active_agent["id"] == "principal" and not st.session_state.staff_unlocked:
    st.info("Main Agent ne sawaal Principal & Staff se route kiya hai — sidebar mein PIN (2026) enter karein.")

# --- Conversation ---
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg.get("routed_to"):
            st.caption(f"Main Agent → ✅ {msg['routed_to']}")
        st.markdown(msg["content"])

# --- Single Main Agent Input ---
prompt = st.chat_input("Main Agent se sawaal poochein (kisi bhi agent ka topic)...")
if prompt:
    routed_id = route_question(prompt)
    st.session_state.active_agent_id = routed_id
    routed_agent = next(a for a in SPECIALIST_AGENTS if a["id"] == routed_id)

    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        st.caption(f"Main Agent → ✅ {routed_agent['name']}")
        with st.spinner("Main Agent searching documents..."):
            reply = ask_main_agent(prompt, routed_agent["name"], context_text, api_key, model_name)
            st.markdown(reply)

    st.session_state.messages.append(
        {"role": "assistant", "content": reply, "routed_to": routed_agent["name"]}
    )
    st.rerun()
