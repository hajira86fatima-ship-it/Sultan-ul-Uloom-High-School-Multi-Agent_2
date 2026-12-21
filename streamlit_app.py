import os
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
    page_title="Sultan Ul Uloom High School — Multi-Agent AI",
    page_icon="🏫",
    layout="wide",
)

SCHOOL_DIR_CANDIDATES = [
    Path("Sultan_ul_Uloom_High_School_Multi_Agent"),
    Path("sultan_ul_uloom_high_school_multi_agent"),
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
def load_school_docs() -> list[dict]:
    folder = find_school_dir()
    if folder is None:
        return []

    docs = []
    for file_path in sorted(folder.rglob("*")):
        if not file_path.is_file():
            continue
        suffix = file_path.suffix.lower()
        rel_name = str(file_path.relative_to(folder))

        if suffix == ".pdf":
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
    return docs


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


def ask_gemini(prompt: str, context: str, agent_role: str, api_key: str, model_name: str) -> str:
    if not api_key:
        return "GEMINI_API_KEY configured nahi hai. Streamlit Cloud -> Settings -> Secrets mein key add karein."
    if genai is None:
        return "google-genai package install nahi hua. requirements.txt mein google-genai check karein."

    client = genai.Client(api_key=api_key)
    system_instruction = (
        f"You are the {agent_role} for Sultan Ul Uloom High School. "
        "Answer clearly, concisely, and accurately using the provided school documents when relevant. "
        "Mention source filenames/pages if present. If something is not in the documents, state that clearly."
    )
    full_prompt = f"{system_instruction}\n\nDocuments:\n{context}\n\nQuestion:\n{prompt}"

    for candidate_model in [model_name, "gemini-2.5-flash", "gemini-2.0-flash"]:
        if not candidate_model:
            continue
        try:
            response = client.models.generate_content(
                model=candidate_model,
                contents=full_prompt,
            )
            text = getattr(response, "text", None)
            if text:
                return text
        except Exception:
            continue

    return "Model se response nahi aaya. API key ya model access check karein."


# --- Header ---
st.title("🏫 Sultan Ul Uloom High School — Multi-Agent AI")
st.caption("Admissions, Library, Academics & PIN-Protected Staff Desk")

api_key = get_secret("GEMINI_API_KEY")
model_name = get_secret("GEMINI_MODEL", "gemini-2.5-flash")
staff_pin = get_secret("STAFF_PIN", "2026")
contact_info = get_secret("SCHOOL_CONTACT", "Hyderabad, Telangana")

docs = load_school_docs()
context_text = build_context(docs)

# --- Sidebar ---
with st.sidebar:
    st.header("Agents & Status")
    agent = st.selectbox(
        "Select Agent",
        [
            "Admissions Agent",
            "Library Agent",
            "Academic & Syllabus Agent",
            "Principal & Staff Agent (PIN)",
        ],
    )
    st.markdown(f"**Docs loaded:** {len(docs)}")
    st.markdown(f"**API Key:** {'Configured' if api_key else 'Missing'}")
    st.markdown(f"**Contact:** {contact_info}")

    if docs:
        with st.expander("Loaded Files"):
            for d in docs:
                status = f"ERR: {d['error']}" if d["error"] else f"{len(d['text'])} chars"
                st.write(f"- `{d['name']}` ({status})")
    else:
        st.warning("Folder `Sultan_ul_Uloom_High_School_Multi_Agent` nahi mila ya khaali hai.")

# --- Main Area ---
if agent == "Principal & Staff Agent (PIN)":
    entered_pin = st.text_input("Enter Staff PIN", type="password")
    if entered_pin != staff_pin:
        st.info("Staff / Principal desk ke liye valid PIN enter karein.")
        st.stop()
    st.success("Staff access verified.")

if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

user_prompt = st.chat_input("Apna sawaal likhein (admissions, fees, library, rules)...")
if user_prompt:
    st.session_state.messages.append({"role": "user", "content": user_prompt})
    with st.chat_message("user"):
        st.markdown(user_prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            answer = ask_gemini(user_prompt, context_text, agent, api_key, model_name)
            st.markdown(answer)
    st.session_state.messages.append({"role": "assistant", "content": answer})