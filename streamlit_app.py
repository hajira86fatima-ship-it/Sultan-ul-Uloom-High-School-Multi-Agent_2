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
        "x": 166,
        "keywords": ["admission", "enroll", "age", "document", "form", "seat", "apply", "tc", "eligibility"],
    },
    {
        "id": "library",
        "name": "Library",
        "emoji": "📚",
        "x": 500,
        "keywords": ["book", "books", "library", "borrow", "return", "isbn", "catalog", "reading"],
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
        f"All questions come to you first; search the provided documents and answer via the {routed_agent} Agent. "
        "Only cite filenames that actually appear in Documents. Never invent prices, uniform colors/fabrics, or book titles. "
        "IMPORTANT ESCALATION RULE: Whenever ANY requested detail (transport fee, uniform color/fabric, library books, book prices, or inquiry) "
        "is missing or incomplete in Documents, clearly state what is missing and end with:\n"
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
    .sticky-hub-wrap {
        position: sticky;
        top: 2.75rem;
        z-index: 90;
        background: #f8fafc;
        border: 1px solid #cbd5e1;
        border-radius: 18px;
        padding: 10px 14px 12px 14px;
        box-shadow: 0 8px 22px rgba(15, 23, 42, 0.10);
        margin-bottom: 14px;
    }
    .school-banner { text-align: center; padding: 2px 8px; }
    .school-title { font-size: 28px; font-weight: 800; color: #0f3d2e; margin: 0; line-height: 1.15; }
    .main-hub-compact {
        display: flex; align-items: center; justify-content: center; gap: 12px;
        background: linear-gradient(135deg, #0f3d2e 0%, #1b5e47 100%);
        color: #ffffff; border-radius: 14px; padding: 8px 16px;
        margin: 6px auto 2px auto; max-width: 480px;
    }
    .main-avatar {
        width: 46px; height: 46px; border-radius: 50%; object-fit: cover;
        border: 2px solid #a7f3d0; background: #ffffff;
        display: flex; align-items: center; justify-content: center; font-size: 22px; color: #0f3d2e;
    }
    .agent-node {
        border: 1.5px solid #cbd5e1; border-radius: 12px; padding: 8px;
        background: #ffffff; text-align: center; min-height: 122px; opacity: 1;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.05);
    }
    .agent-node.active {
        border: 2.5px solid #1b7f4b; background: #edf9f1; opacity: 1;
        box-shadow: 0 6px 16px rgba(27, 127, 75, 0.22);
    }
    .agent-avatar {
        width: 48px; height: 48px; border-radius: 50%; object-fit: cover;
        margin: 0 auto 6px auto; display: flex; align-items: center; justify-content: center;
        font-size: 22px; background: #f1f5f9; border: 2px solid #cbd5e1;
    }
    .tick-badge {
        display: inline-block; margin-top: 4px; padding: 2px 9px; border-radius: 999px;
        font-size: 11px; font-weight: 700; background: #1b7f4b; color: #ffffff;
    }
    .idle-badge {
        display: inline-block; margin-top: 4px; padding: 2px 9px; border-radius: 999px;
        font-size: 11px; background: #f1f5f9; color: #475569;
    }
    .chat-scroll-area {
        padding-bottom: 84px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

active_id = st.session_state.active_agent_id
active_agent = next((a for a in SPECIALIST_AGENTS if a["id"] == active_id), None)

main_img = match_agent_image("main", images, 0)
main_avatar_html = (
    f'<img class="main-avatar" src="{main_img}" alt="Main Agent"/>'
    if main_img
    else '<div class="main-avatar">🧠</div>'
)

main_status_text = (
    f"Attached To -> ✅ {active_agent['name']}"
    if active_agent
    else "Ready - Sawaal poochne par agent activate hoga"
)

if active_agent:
    ax = active_agent["x"]
    row_num = 1 if active_id in {"admissions", "library", "academics"} else 2
    svg_lines = [
        '<line x1="500" y1="0" x2="500" y2="24" stroke="#1b7f4b" stroke-width="3.5"/>',
        f'<line x1="500" y1="24" x2="{ax}" y2="24" stroke="#1b7f4b" stroke-width="3.5"/>',
        f'<line x1="{ax}" y1="24" x2="{ax}" y2="56" stroke="#1b7f4b" stroke-width="3.5"/>',
    ]
    if row_num == 2:
        svg_lines.append(
            '<text x="500" y="48" text-anchor="middle" font-size="12" fill="#1b7f4b" font-weight="700">Row 2 Active Link</text>'
        )
else:
    svg_lines = [
        '<line x1="500" y1="0" x2="500" y2="24" stroke="#cbd5e1" stroke-width="2" stroke-dasharray="6,4"/>',
        '<line x1="166" y1="24" x2="833" y2="24" stroke="#cbd5e1" stroke-width="2" stroke-dasharray="6,4"/>',
        '<line x1="166" y1="24" x2="166" y2="56" stroke="#cbd5e1" stroke-width="2" stroke-dasharray="6,4"/>',
        '<line x1="500" y1="24" x2="500" y2="56" stroke="#cbd5e1" stroke-width="2" stroke-dasharray="6,4"/>',
        '<line x1="833" y1="24" x2="833" y2="56" stroke="#cbd5e1" stroke-width="2" stroke-dasharray="6,4"/>',
    ]

cards_html = []
for idx, agent in enumerate(SPECIALIST_AGENTS):
    is_active = agent["id"] == active_id
    img_uri = match_agent_image(agent["id"], images, idx)
    avatar_html = (
        f'<img class="agent-avatar" src="{img_uri}" alt="{agent["name"]}"/>'
        if img_uri
        else f'<div class="agent-avatar">{agent["emoji"]}</div>'
    )
    badge_html = '<div class="tick-badge">✅ Active</div>' if is_active else '<div class="idle-badge">Ready</div>'
    cls = "agent-node active" if is_active else "agent-node"
    cards_html.append(
        f'<div class="{cls}">{avatar_html}<div style="font-weight:700;font-size:13px;">{agent["name"]}</div>{badge_html}</div>'
    )

row1_html = f'<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:8px;">{"".join(cards_html[:3])}</div>'
row2_html = f'<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;">{"".join(cards_html[3:])}</div>'

st.markdown(
    f"""
    <div class="sticky-hub-wrap">
        <div class="school-banner"><h1 class="school-title">🏫 Sultan Ul Uloom High School</h1></div>
        <div class="main-hub-compact">
            {main_avatar_html}
            <div style="text-align:left;">
                <div style="font-size:16px;font-weight:700;">Main Agent</div>
                <div style="font-size:12px;opacity:0.95;">{main_status_text}</div>
            </div>
        </div>
        <svg viewBox="0 0 1000 56" style="width:100%;height:38px;display:block;">{"".join(svg_lines)}</svg>
        {row1_html}
        {row2_html}
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Hub Status")
    st.write(f"**Active Agent:** {'✅ ' + active_agent['name'] if active_agent else 'None (Ready)'}")
    st.write(f"**Docs:** {len(docs)} | **Images:** {len(images)}")
    st.write(f"**API Key:** {'Configured' if api_key else 'Missing'}")
    st.write(f"**Contact:** {contact_info}")

    if st.button("🧹 Clear Chat", use_container_width=True):
        st.session_state.qa_history = []
        st.session_state.active_agent_id = None
        st.session_state.scroll_to_bottom = False
        st.rerun()

    if active_id == "principal":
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

_, top_bar_right = st.columns([8, 2])
with top_bar_right:
    if st.session_state.qa_history and st.button("🧹 Clear Chat", key="clear_chat_top", use_container_width=True):
        st.session_state.qa_history = []
        st.session_state.active_agent_id = None
        st.session_state.scroll_to_bottom = False
        st.rerun()

if active_id == "principal" and not st.session_state.staff_unlocked:
    st.info("Main Agent ne sawaal Principal & Staff se route kiya hai - sidebar mein PIN (2026) enter karein.")

st.markdown('<div class="chat-scroll-area">', unsafe_allow_html=True)
for item in st.session_state.qa_history:
    with st.chat_message("user"):
        st.markdown(item["question"])
    with st.chat_message("assistant"):
        st.caption(f"Main Agent -> ✅ {item['routed_to']}")
        st.markdown(item["answer"])
st.markdown('<div id="chat-bottom"></div></div>', unsafe_allow_html=True)

prompt = st.chat_input("Main Agent se sawaal poochein (kisi bhi agent ka topic)...")
if prompt:
    routed_id = route_question(prompt)
    st.session_state.active_agent_id = routed_id
    routed_agent = next(a for a in SPECIALIST_AGENTS if a["id"] == routed_id)

    with st.spinner("Main Agent searching documents..."):
        reply = ask_main_agent(prompt, routed_agent["name"], context_text, api_key, model_name)

    st.session_state.qa_history.append(
        {
            "question": prompt,
            "answer": reply,
            "routed_to": routed_agent["name"],
        }
    )
    st.session_state.scroll_to_bottom = True
    st.rerun()

if st.session_state.scroll_to_bottom:
    st.components.v1.html(
        """
        <script>
        const bottom = window.parent.document.getElementById("chat-bottom");
        if (bottom) {
            bottom.scrollIntoView({ behavior: "smooth", block: "end" });
        }
        </script>
        """,
        height=0,
    )
    st.session_state.scroll_to_bottom = False
