import streamlit as st
import pandas as pd
import numpy as np
import time
import uuid
import requests
import os
from datetime import datetime, date
import plotly.graph_objects as go
from dotenv import load_dotenv

load_dotenv()

# --- BACKEND CONFIG ---
# Reads from environment variable so it works on Streamlit Cloud / Render / Railway
BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")
LAPTOP_CODE = os.getenv("LAPTOP_CODE", "STUDENT_LAPTOP_01")
DEFAULT_USER_ID = os.getenv("DEFAULT_USER_ID", "00000000-0000-0000-0000-000000000001")


# ==============================
# BACKEND MEMORY API HELPERS
# ==============================
# These replace the old `from memorynvidia import memory_manager` calls.
# All state is now managed server-side via REST API.

def api_get_sessions():
    """Fetch all chat sessions from the backend."""
    try:
        res = requests.get(f"{BACKEND_URL}/api/memory/sessions", params={"user_id": DEFAULT_USER_ID}, timeout=10)
        return res.json().get("sessions", [])
    except Exception:
        return []

def api_create_session(session_id=None):
    """Create a new chat session on the backend."""
    try:
        payload = {"user_id": DEFAULT_USER_ID}
        if session_id:
            payload["session_id"] = session_id
        res = requests.post(f"{BACKEND_URL}/api/memory/sessions", json=payload, timeout=10)
        return res.json().get("session")
    except Exception:
        return None

def api_delete_session(session_id):
    """Delete a session from the backend."""
    try:
        requests.delete(f"{BACKEND_URL}/api/memory/sessions/{session_id}", timeout=10)
    except Exception:
        pass

def api_toggle_pin(session_id):
    """Toggle pin status on the backend."""
    try:
        requests.post(f"{BACKEND_URL}/api/memory/sessions/{session_id}/pin", timeout=10)
    except Exception:
        pass

def api_get_messages(session_id):
    """Fetch all messages for a session."""
    try:
        res = requests.get(f"{BACKEND_URL}/api/memory/sessions/{session_id}/messages", timeout=10)
        return res.json().get("messages", [])
    except Exception:
        return []

def api_add_turn(session_id, query, answer):
    """Add a user+assistant turn to the backend."""
    try:
        requests.post(
            f"{BACKEND_URL}/api/memory/sessions/{session_id}/turn",
            json={"query": query, "answer": answer},
            timeout=30
        )
    except Exception:
        pass

def api_rewrite_query(session_id, query):
    """Ask backend to rewrite a follow-up query."""
    try:
        res = requests.post(
            f"{BACKEND_URL}/api/memory/rewrite",
            json={"session_id": session_id, "query": query},
            timeout=15
        )
        return res.json().get("rewritten_query", query)
    except Exception:
        return query

def api_get_history_string(session_id):
    """Get formatted history string from backend."""
    try:
        res = requests.get(f"{BACKEND_URL}/api/memory/sessions/{session_id}/history", timeout=10)
        return res.json().get("history", "")
    except Exception:
        return ""

def api_get_user_stats():
    """Fetch aggregate user stats from Supabase via backend."""
    try:
        res = requests.get(f"{BACKEND_URL}/api/user/stats", params={"user_id": DEFAULT_USER_ID}, timeout=10)
        return res.json().get("stats", {})
    except Exception:
        return {}

def api_get_dd_history():
    """Fetch recent DD history from Supabase via backend."""
    try:
        res = requests.get(f"{BACKEND_URL}/api/user/dd_history", params={"user_id": DEFAULT_USER_ID, "limit": 15}, timeout=10)
        return res.json().get("history", [])
    except Exception:
        return []


# ==============================
# OSCE / DD API HELPERS
# ==============================

def api_fetch_case(system, difficulty):
    try:
        res = requests.post(f"{BACKEND_URL}/api/fetch_case", json={
            "system": system, "difficulty": difficulty,
            "played_cases": st.session_state.played_cases
        }, timeout=15)
        return res.json()
    except Exception as e:
        return {"error": str(e)}

def api_chat(case_item, prompt, workflow_state, case_chat_key, chat_history):
    try:
        res = requests.post(f"{BACKEND_URL}/api/chat", json={
            "case_item": case_item, "prompt": prompt,
            "workflow_state": workflow_state, "case_chat_key": case_chat_key,
            "chat_history": chat_history
        }, timeout=30)
        data = res.json()
        return data.get("reply", "Error communicating with patient."), data.get("workflow_state", workflow_state)
    except Exception as e:
        return f"Error: {e}", workflow_state

def api_exam_chat(case_item, prompt, workflow_state, case_chat_key):
    try:
        res = requests.post(f"{BACKEND_URL}/api/exam_chat", json={
            "case_item": case_item, "prompt": prompt,
            "workflow_state": workflow_state, "case_chat_key": case_chat_key
        }, timeout=30)
        data = res.json()
        return data.get("reply", "Error communicating."), data.get("workflow_state", workflow_state)
    except Exception as e:
        return f"Error: {e}", workflow_state

def api_grade_full_case(case_item, user_notes, exam_logs, revealed_vitals, ordered_tests, chat_transcript, exam_transcript):
    """Single batched grading call replacing 5 separate calls."""
    try:
        res = requests.post(f"{BACKEND_URL}/api/grade_full_case", json={
            "case_item": case_item,
            "user_notes": user_notes,
            "exam_logs": exam_logs,
            "revealed_vitals": revealed_vitals,
            "ordered_tests": ordered_tests,
            "user_id": DEFAULT_USER_ID,
            "system": st.session_state.get("selected_system", "unknown"),
            "difficulty": st.session_state.get("difficulty", "unknown"),
            "chat_transcript": chat_transcript,
            "exam_transcript": exam_transcript,
        }, timeout=120)
        return res.json()
    except Exception as e:
        return {"error": str(e), "overall_score": 0}

def api_save_dd(demographics, history, physical_exam, phase1_suggestions, phase1_latency, clinical_report, confidence_score, extracted_entities, phase2_latency):
    """Save DD session to Supabase via backend."""
    try:
        requests.post(f"{BACKEND_URL}/api/save_dd", json={
            "user_id": DEFAULT_USER_ID,
            "demographics": demographics,
            "history": history,
            "physical_exam": physical_exam,
            "phase1_suggestions": phase1_suggestions,
            "phase1_latency": phase1_latency,
            "clinical_report": clinical_report,
            "confidence_score": confidence_score,
            "extracted_entities": extracted_entities,
            "phase2_latency": phase2_latency,
        }, timeout=10)
    except Exception:
        pass


# ==============================
# PAGE CONFIGURATION
# ==============================
st.set_page_config(
    page_title="ClinIQ",
    page_icon="🫀",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==============================
# GLOBAL CSS
# ==============================
st.markdown("""
<style>
    /* Main Background */
    [data-testid="stAppViewContainer"] {
        background: radial-gradient(circle at top right, #1e293b, #0f172a, #020617);
        color: white;
    }
    
    /* Sidebar Style */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0b3f33, #0f172a);
        border-right: 1px solid rgba(148, 163, 184, 0.2);
    }

    section[data-testid="stSidebar"] > div {
        background:
            radial-gradient(circle at 100% 0%, rgba(14, 165, 233, 0.22), transparent 42%),
            radial-gradient(circle at 0% 20%, rgba(20, 184, 166, 0.2), transparent 42%);
    }

    section[data-testid="stSidebar"] .block-container {
        padding-top: 1rem;
    }

    .sidebar-brand {
        background: rgba(255, 255, 255, 0.07);
        backdrop-filter: blur(12px);
        border: 1px solid rgba(255, 255, 255, 0.18);
        border-radius: 14px;
        padding: 12px 14px;
        margin-bottom: 14px;
        box-shadow: 0 10px 24px rgba(2, 6, 23, 0.34);
    }

    .sidebar-brand-title {
        font-size: 1.05rem;
        font-weight: 700;
        color: #e0f2fe;
        letter-spacing: 0.25px;
    }

    .sidebar-brand-sub {
        margin-top: 3px;
        font-size: 0.8rem;
        color: #99f6e4;
    }

    section[data-testid="stSidebar"] .stButton > button {
        border-radius: 12px;
        border: 1px solid rgba(255, 255, 255, 0.16);
        background: rgba(255, 255, 255, 0.06);
        color: #f8fafc;
        box-shadow: 0 6px 14px rgba(0, 0, 0, 0.22);
        transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
    }

    section[data-testid="stSidebar"] .stButton > button:hover {
        border-color: rgba(14, 165, 233, 0.55);
        box-shadow: 0 10px 18px rgba(2, 6, 23, 0.35);
        transform: translateY(-1px);
    }

    section[data-testid="stSidebar"] .stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #14b8a6, #0ea5e9);
        border-color: rgba(255, 255, 255, 0.25);
        font-weight: 700;
    }

    /* User Profile Card */
    .user-profile {
        background: linear-gradient(135deg, rgba(20, 184, 166, 0.85), rgba(37, 99, 235, 0.85));
        padding: 15px;
        border-radius: 12px;
        margin-bottom: 20px;
        border: 1px solid rgba(255, 255, 255, 0.2);
        box-shadow: 0 8px 18px rgba(2, 6, 23, 0.34);
    }

    /* Glass Cards */
    .glass {
        background: rgba(255, 255, 255, 0.05);
        backdrop-filter: blur(15px);
        border-radius: 15px;
        padding: 20px;
        border: 1px solid rgba(255, 255, 255, 0.1);
        margin-bottom: 20px;
    }

    /* History Container Hover */
    .history-item {
        padding: 2px;
        border-radius: 8px;
        transition: 0.3s;
    }
    .history-item:hover {
        background: rgba(255, 255, 255, 0.1);
    }

    /* Chat Watermark */
    .watermark {
        position: fixed;
        top: 45%;
        left: 55%;
        transform: translate(-50%, -50%);
        text-align: center;
        opacity: 0.2;
        pointer-events: none;
        z-index: 0;
    }

    /* Chat Bubble Alignment */
    [data-testid="stChatMessage"]:nth-child(even) {
        flex-direction: row-reverse !important;
        text-align: right !important;
    }
    
    .floating-ama-container {
        position: fixed;
        bottom: 20px;
        right: 20px;
        top: 40px;
        z-index: 999;
    }
    
    .ama-button {
        width: 60px;
        height: 60px;
        border-radius: 50%;
        background: linear-gradient(135deg, #6366f1, #a855f7);
        display: flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 4px 15px rgba(0,0,0,0.4);
        cursor: pointer;
        border: 2px solid rgba(255,255,255,0.2);
        transition: transform 0.3s ease;
    }
    
    .ama-button:hover {
        transform: scale(1.1);
    }
    
    /* Clinical Card Container */
    .clinical-card {
        border-radius: 12px;
        background-color: #ffffff;
        padding: 25px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.05);
        margin-bottom: 20px;
        border: 1px solid #e9ecef;
    }
    .section-header {
        color: #1f4e79; background-color: #e9ecef; padding: 10px;
        border-radius: 5px; margin-bottom: 15px; font-weight: bold;
    }
    table { width: 100%; border-collapse: collapse; margin: 10px 0; }
    th { 
    background-color: #f1f3f5; 
    color: #000000;
    text-align: left; 
    padding: 10px; 
    }
    td { padding: 10px; border-bottom: 1px solid #eee; }
</style>
""", unsafe_allow_html=True)

# ==============================
# SESSION STATE
# ==============================
if "session_id" not in st.session_state:
    st.session_state.session_id = None
if "active_page" not in st.session_state:
    st.session_state.active_page = "ChatAI"
if "show_ama" not in st.session_state:
    st.session_state.show_ama = False
if "selected_system" not in st.session_state:
    st.session_state.selected_system = None
if "in_case" not in st.session_state:
    st.session_state.in_case = False
if "ai_busy" not in st.session_state:
    st.session_state.ai_busy = False
if "difficulty" not in st.session_state:
    st.session_state.difficulty = "Medium"
if 'history_analysis' not in st.session_state:
    st.session_state.history_analysis = None
if 'p1_latency' not in st.session_state:
    st.session_state.p1_latency = 0.0
if 'p2_latency' not in st.session_state:
    st.session_state.p2_latency = 0.0
if 'final_result' not in st.session_state:
    st.session_state.final_result = None
if "selected_case" not in st.session_state:
    st.session_state.selected_case = None
if "osce_case_messages" not in st.session_state:
    st.session_state.osce_case_messages = {}
if "osce_exam_messages" not in st.session_state:
    st.session_state.osce_exam_messages = {}
if "case_active_panel" not in st.session_state:
    st.session_state.case_active_panel = "History"
if "played_cases" not in st.session_state:
    st.session_state.played_cases = []
if "workflow_state" not in st.session_state:
    st.session_state.workflow_state = None
if "ama_messages" not in st.session_state:
    st.session_state.ama_messages = []
if "failover_active" not in st.session_state:
    st.session_state.failover_active = False

# Load sessions from backend on first run
if "initialized" not in st.session_state:
    sessions = api_get_sessions()
    # Find an empty session or create one
    empty_sid = None
    for s in sessions:
        # A session with no title change is "empty"
        if s.get("title") == "New Consultation":
            empty_sid = s.get("id")
            break
    
    if empty_sid:
        st.session_state.session_id = empty_sid
    else:
        new_id = str(uuid.uuid4())
        api_create_session(new_id)
        st.session_state.session_id = new_id
    
    st.session_state.initialized = True


# ==============================
# HELPER: CIRCULAR PROGRESS
# ==============================
def render_circle_progress(label, percent, color="#14b8a6"):
    size = 110
    return f"""
    <div style="text-align:center; padding:5px;">
        <svg width="{size}" height="{size}" viewBox="0 0 36 36">
            <path stroke="#334155" stroke-width="3" fill="none" d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"/>
            <path stroke="{color}" stroke-width="3" stroke-dasharray="{percent}, 100" stroke-linecap="round" fill="none" d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"/>
            <text x="18" y="20.5" text-anchor="middle" font-family="sans-serif" font-size="7" font-weight="700" fill="white">{percent}%</text>
        </svg>
        <div style="margin-top:5px; font-size:11px; color:#cbd5e1;">{label}</div>
    </div>
    """


# ==============================
# FLOATING AMA
# ==============================
def floating_ama():
    _, col_btn = st.columns([8, 1])
    
    with col_btn:
        with st.popover("💡 AMA...", use_container_width=True):
            st.markdown("### 🤖 Clinical Assistant")
            st.caption("Ask about protocols, red flags, or guidelines.")
            
            ama_container = st.container(height=300)
            
            for m in st.session_state.ama_messages:
                ama_container.chat_message(m["role"]).write(m["content"])
            
            if p := st.chat_input("Ask a medical doubt...", key="ama_input_active"):
                st.session_state.ama_messages.append({"role": "user", "content": p})
                
                ama_session_id = f"{st.session_state.session_id}"
                api_url = f"{BACKEND_URL}/{LAPTOP_CODE}/ama/{ama_session_id}"
                
                try:
                    payload = {
                        "question": f"ACT AS A CLINICAL SUPERVISOR. Provide a concise, protocol-based answer to: {p}",
                        "history_summary": "",
                        "force_local": st.session_state.failover_active
                    }
                    
                    response = requests.post(api_url, json=payload, timeout=30)
                    answer = response.json().get("answer", "I'm having trouble connecting to the clinical engine.")
                    
                    st.session_state.ama_messages.append({"role": "assistant", "content": answer})
                    st.rerun()
                    
                except Exception as e:
                    st.error(f"AMA Error: {e}")


def navigate_to(page_name):
    st.session_state.active_page = page_name


def get_date_category(timestamp_str):
    """Parse ISO timestamp string from Supabase."""
    try:
        if isinstance(timestamp_str, (int, float)):
            msg_date = datetime.fromtimestamp(timestamp_str).date()
        else:
            # Parse ISO 8601 string and convert to local timezone
            parsed = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
            msg_date = parsed.astimezone().date()
    except Exception:
        return "Previous Days"
    
    today = date.today()
    delta = (today - msg_date).days
    
    if delta == 0: return "Today"
    if delta == 1: return "Yesterday"
    return "Previous Days"


def render_session_row(sid, data):
    col_title, col_pin, col_del = st.sidebar.columns([0.65, 0.17, 0.17])
    
    title = data.get('title', 'New Consultation')
    
    with col_title:
        is_active = st.session_state.get("session_id") == sid
        display_title = title if len(title) < 20 else title[:17] + "..."
        
        if st.button(display_title, key=f"sel_{sid}", use_container_width=True, 
                     type="primary" if is_active else "secondary"):
            st.session_state.session_id = sid
            st.session_state.ama_messages = []
            st.rerun()
            
    with col_pin:
        pin_label = "📌" if data.get("pinned") else "📍"
        if st.button(pin_label, key=f"pin_{sid}", help="Pin Chat"):
            api_toggle_pin(sid)
            st.rerun()
            
    with col_del:
        if st.button("🗑️", key=f"del_{sid}", help="Delete Chat"):
            api_delete_session(sid)
            if st.session_state.get("session_id") == sid:
                st.session_state.session_id = None
            st.rerun()


def reset_clinical_case():
    keys_to_reset = [
        'history_analysis', 'final_result', 'p1_latency', 'p2_latency',
        'hpi_input', 'pmh_input', 'meds_input', 'sh_input', 'fh_input',
        'bp_input', 'hr_input', 'temp_input', 'rr_input'
    ]
    for key in keys_to_reset:
        if key in st.session_state:
            st.session_state[key] = None if "latency" not in key else 0.0
    st.rerun()


# ==============================
# SIDEBAR
# ==============================
with st.sidebar:
    st.markdown("## ClinIQ AI")
    st.markdown(f"""<div class="user-profile">
                <small>User Profile</small><br>
                <b>Dr. Praveen</b><br>
                <small>Senior Registrar</small>
                </div>
                """, unsafe_allow_html=True)

    # 1. Page Navigation
    chat_type = "primary" if st.session_state.active_page == "ChatAI" else "secondary"
    if st.button("💬 AI Chatbox", use_container_width=True, type=chat_type):
        st.session_state.active_page = "ChatAI"
        st.rerun()

    if st.button("🔍 Diagnostic Synthesis (DD)", use_container_width=True, type="primary" if st.session_state.active_page == "DD" else "secondary"):
        st.session_state.active_page = "DD"
        st.rerun()

    osce_type = "primary" if st.session_state.active_page == "OSCE" else "secondary"
    if st.button("🩺 OSCE Training", use_container_width=True, type=osce_type):
        st.session_state.active_page = "OSCE"
        st.rerun()

    st.divider()

    # ==============================
    # MODE-SPECIFIC SIDEBAR CONTENT
    # ==============================
    
    if st.session_state.active_page == "ChatAI":
        st.subheader("Consultations")

        if st.button("➕ New Consultation", use_container_width=True):
            new_id = str(uuid.uuid4())
            api_create_session(new_id)
            st.session_state.session_id = new_id
            st.session_state.ama_messages = [] 
            st.rerun()

        # Load sessions from backend
        all_sessions = api_get_sessions()
        pinned_sessions = [s for s in all_sessions if s.get("pinned")]
        unpinned_sessions = [s for s in all_sessions if not s.get("pinned")]

        if pinned_sessions:
            st.caption("PINNED")
            for s in pinned_sessions:
                render_session_row(s["id"], s)

        current_group = None
        for s in unpinned_sessions:
            session_group = get_date_category(s.get("updated_at", s.get("created_at", "")))
            if session_group != current_group:
                st.caption(session_group)
                current_group = session_group
            render_session_row(s["id"], s)

        st.divider()
        st.session_state.failover_active = st.toggle("Local Failover Mode", value=st.session_state.get("failover_active", False))

    elif st.session_state.active_page == "OSCE":
        st.subheader("OSCE Training")
        
        if st.button("📊 Dashboard", use_container_width=True, type="primary" if not st.session_state.in_case else "secondary"):
            st.session_state.in_case = False
            st.session_state.selected_system = None
            st.rerun()
            
        if st.button("🏆 Global Leaderboard", use_container_width=True,
                     type="primary" if st.session_state.get("osce_subpage") == "Leaderboard" else "secondary"):
            st.session_state.osce_subpage = "Leaderboard"
            st.rerun()

        if st.button("📈 Performance Analytics", use_container_width=True,
                     type="primary" if st.session_state.get("osce_subpage") == "Analytics" else "secondary"):
            st.session_state.osce_subpage = "Analytics"
            st.rerun()
            
        st.divider()
        st.info("💡 Tip: Complete 3 Cardiology cases to unlock the 'Senior Registrar' badge.")

    else:
        # DD Sidebar
        if st.button("🔄 Start New Case", use_container_width=True, type="primary"):
            clinical_keys = [
                "age_in", "gender_in", "hpi_in", "pmh_in", "meds_in", "sh_in", "fh_in",
                "bp_in", "hr_in", "temp_in", "rr_in", "cv_in", "resp_in", "abd_in", "neuro_in",
                "history_analysis", "final_result", "p1_latency", "p2_latency"
            ]
            for key in clinical_keys:
                if key in st.session_state:
                    if "_in" in key:
                        st.session_state[key] = "" if "age" not in key else 0
                    else:
                        st.session_state[key] = None
            st.rerun()

        st.divider()
        st.subheader("📚 Past DD Cases")
        
        dd_history = api_get_dd_history()
        if not dd_history:
            st.caption("No past cases found. They will appear here once saved.")
        else:
            for past_dd in dd_history:
                # Use HPI snippet as title
                hpi_full = past_dd.get("history", {}).get("hpi", "Unknown Case")
                title = hpi_full[:25] + "..." if len(hpi_full) > 25 else hpi_full
                ts = get_date_category(past_dd.get("created_at", ""))
                
                if st.button(f"{title}\n({ts})", key=f"dd_{past_dd['id']}", use_container_width=True):
                    # Load the past case into session state
                    st.session_state["age_in"] = past_dd.get("demographics", {}).get("age", 0)
                    st.session_state["gender_in"] = past_dd.get("demographics", {}).get("gender", "Male")
                    st.session_state["hpi_in"] = past_dd.get("history", {}).get("hpi", "")
                    st.session_state["pmh_in"] = past_dd.get("history", {}).get("pmh", "")
                    st.session_state["meds_in"] = past_dd.get("history", {}).get("meds", "")
                    st.session_state["sh_in"] = past_dd.get("history", {}).get("social", "")
                    st.session_state["fh_in"] = past_dd.get("history", {}).get("family", "")
                    
                    st.session_state["bp_in"] = past_dd.get("physical_exam", {}).get("vitals", {}).get("bp", "")
                    st.session_state["hr_in"] = past_dd.get("physical_exam", {}).get("vitals", {}).get("hr", "")
                    st.session_state["temp_in"] = past_dd.get("physical_exam", {}).get("vitals", {}).get("temp", "")
                    st.session_state["rr_in"] = past_dd.get("physical_exam", {}).get("vitals", {}).get("rr", "")
                    
                    st.session_state["cv_in"] = past_dd.get("physical_exam", {}).get("findings", {}).get("cv", "")
                    st.session_state["resp_in"] = past_dd.get("physical_exam", {}).get("findings", {}).get("resp", "")
                    st.session_state["abd_in"] = past_dd.get("physical_exam", {}).get("findings", {}).get("abd", "")
                    st.session_state["neuro_in"] = past_dd.get("physical_exam", {}).get("findings", {}).get("neuro", "")
                    
                    st.session_state["history_analysis"] = past_dd.get("phase1_suggestions")
                    st.session_state["p1_latency"] = past_dd.get("phase1_latency", 0)
                    
                    # Reconstruct final result object
                    if past_dd.get("clinical_report"):
                        st.session_state["final_result"] = {
                            "clinical_report": past_dd.get("clinical_report"),
                            "confidence_score": past_dd.get("confidence_score", 0),
                            "extracted_entities": past_dd.get("extracted_entities", [])
                        }
                        st.session_state["p2_latency"] = past_dd.get("phase2_latency", 0)
                    else:
                        st.session_state["final_result"] = None
                        
                    st.rerun()

        st.divider()
        st.caption("UKM Clinical Decision Support Research")


# ==============================
# PAGE: CHAT
# ==============================
def render_chat():
    # Fetch messages from backend
    messages = api_get_messages(st.session_state.session_id) if st.session_state.session_id else []
    
    # Fetch session title
    sessions = api_get_sessions()
    current_title = "New Consultation"
    for s in sessions:
        if s.get("id") == st.session_state.session_id:
            current_title = s.get("title", "New Consultation")
            break

    st.title(f"🩺 {current_title}")

    if not messages:
        st.markdown(f"""
            <div class="watermark">
                <h2 style="margin:0;">Clinical Assistant Intelligent Decision Support</h2>
                <p style="font-size: 1.2rem;">Hi Dr Praveen, how may I help you today?</p>
            </div>
        """, unsafe_allow_html=True)

    # Display History
    for msg in messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # Chat Input
    if prompt := st.chat_input("How can I help you today?"):
        st.chat_message("user").markdown(prompt)
        
        with st.chat_message("assistant"):
            with st.spinner("Analyzing..."):
                # Query rewriting now happens on the backend
                standalone_query = api_rewrite_query(st.session_state.session_id, prompt)
                history_str = api_get_history_string(st.session_state.session_id)
                
                api_url = f"{BACKEND_URL}/{LAPTOP_CODE}/chat/{st.session_state.session_id}"
                try:
                    payload = {
                        "question": standalone_query,
                        "history_summary": history_str,
                        "force_local": st.session_state.failover_active
                    }
                    response = requests.post(api_url, json=payload, timeout=60)
                    answer = response.json().get("answer", "Error: No response from engine.")
                    
                    # Typing animation
                    placeholder = st.empty()
                    typed = ""
                    sentences = answer.split(". ")
                    if len(sentences) > 2:
                        slow_part = ". ".join(sentences[:1]) + ". "
                        fast_part = ". ".join(sentences[1:])
                    else:
                        slow_part = answer
                        fast_part = ""

                    for char in slow_part:
                        typed += char
                        placeholder.markdown(typed + "▌")
                        time.sleep(0.005)

                    if fast_part:
                        words = fast_part.split(" ")
                        chunk_size = 4
                        for i in range(0, len(words), chunk_size):
                            chunk = " ".join(words[i:i + chunk_size])
                            typed += chunk + " "
                            placeholder.markdown(typed + "▌")
                            time.sleep(0.015)

                    placeholder.markdown(typed)
                    
                    # Save turn to backend (Supabase)
                    api_add_turn(st.session_state.session_id, prompt, answer)
                    
                    st.rerun()
                    
                except Exception as e:
                    st.error(f"Connection Error: {e}")


# ==============================
# PAGE: OSCE DASHBOARD
# ==============================

def render_dashboard():
    st.markdown('<div class="glass" style="margin-top:40px;"><h1>Welcome back, Dr. Praveen</h1><p>Continue your OSCE training journey</p></div>', unsafe_allow_html=True)
    
    # Fetch real stats from Supabase
    stats = api_get_user_stats()
    total = stats.get("total_cases", 0)
    avg = stats.get("avg_score", 0)
    
    c1, c2, c3, c4 = st.columns(4)
    m_list = [
        ("Total Sessions", str(total), ""), 
        ("Clinical Score", f"{avg}%", ""), 
        ("Current Rank", "Registrar", ""), 
        ("Current Streak", "—", "")
    ]
    for col, (lab, val, det) in zip([c1, c2, c3, c4], m_list):
        col.metric(lab, val, det if det else None)

    st.markdown('<div class="glass" style="margin-top:20px;">', unsafe_allow_html=True)
    st.subheader("Clinical Competency Overview")
    
    gauges = [
        ("Overall", int(avg) if avg else 0, "#14b8a6"), 
        ("History", int(stats.get("avg_history", 0)), "#10b981"), 
        ("Diagnosis", int(stats.get("avg_ddx", 0)), "#06b6d4"), 
        ("Exam", int(stats.get("avg_exam", 0)), "#0ea5e9"), 
        ("Management", int(stats.get("avg_mgmt", 0)), "#0891b2")
    ]
    
    g_cols = st.columns([1.5, 1, 1, 1, 1])
    for col, (lab, val, colr) in zip(g_cols, gauges):
        with col: st.markdown(render_circle_progress(lab, val, colr), unsafe_allow_html=True)
    
    st.markdown('</div>', unsafe_allow_html=True)

    # System Selection Grid
    st.subheader("Select Medical System")
    systems = {
        "Cardiology": "❤️", "Respiratory": "🫁", "Neurology": "🧠", 
        "Gastro": "🩺", "Orthopedics": "🦴", "Dermatology": "🧴"
    }
    sys_items = list(systems.items())
    
    for i in range(0, len(sys_items), 3):
        cols = st.columns(3)
        for j in range(3):
            if i + j < len(sys_items):
                name, icon = sys_items[i+j]
                with cols[j]:
                    st.markdown(f"""
                        <div class="glass" style="text-align: center; background: linear-gradient(135deg, #0ea5e9, #2563eb); margin-bottom: 0px; padding: 20px;">
                            <div style="font-size: 40px;">{icon}</div>
                            <h3 style="color: white;">{name}</h3>
                        </div>""", unsafe_allow_html=True)
                    if st.button(f"Enter {name} System", key=f"btn_{name}", use_container_width=True):
                        st.session_state.selected_system = name
                        st.rerun()


def render_osce():
    if st.session_state.get("in_case", False):
        workflow = st.session_state.get("workflow_state", {})
        if workflow.get("exam_submitted", False):
            render_feedback_dashboard()
        else:
            render_case_simulation()
    elif st.session_state.get("selected_system"):
        render_system_detail()
    else:
        render_dashboard()


def render_system_detail():
    sys = st.session_state.selected_system
    st.button("⬅ Back", on_click=lambda: setattr(st.session_state, 'selected_system', None))
    
    st.title(f"{sys} System Detail")
    
    c1, c2 = st.columns(2)
    with c1:
        st.markdown('<div class="glass"><h3>Skills breakdown</h3>', unsafe_allow_html=True)
        skills = {"History taking": 85, "Diagnosis accuracy": 70, "Clinical reasoning": 75, "Management": 80}
        for s, v in skills.items():
            st.write(f"{s}: {v}%")
            st.progress(v/100)
        st.markdown('</div>', unsafe_allow_html=True)
    
    with c2:
        st.markdown('<div class="glass" style="text-align:center;">', unsafe_allow_html=True)
        st.markdown(render_circle_progress("System Mastery", 78, "#10b981"), unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

    st.markdown('<div class="glass" style="text-align:center;"><h3>Start New Case Simulation</h3>', unsafe_allow_html=True)

    def start_case(diff):
        st.session_state.difficulty = diff
        result = api_fetch_case(st.session_state.selected_system, diff)
        
        if "error" in result:
            st.error(result["error"])
        else:
            cItem = result["case_item"]
            st.session_state.selected_case = cItem
            st.session_state.played_cases.append(cItem["id"])
            
            wf = {
                "phase": "history", 
                "revealed_history_fields": [], 
                "exam_unlocked": False, 
                "revealed_vitals": [],
                "ordered_tests": [],
                "investigation_results": {},
                "waste_penalty": 0,
                "history_graded": False,
                "history_score": 0,
                "history_feedback": "",
                "exam_graded": False,
                "exam_score": 0,
                "exam_feedback": "",
                "labs_graded": False,
                "labs_score": 0,
                "labs_feedback": "",
                "ddx_graded": False,
                "ddx_score": 0,
                "ddx_feedback": "",
                "mgmt_graded": False,
                "mgmt_score": 0,
                "mgmt_feedback": "",
                "exam_revealed_all": False,
                "exam_submitted": False,
                "user_notes": {
                    "cc": "", "hpi": "", "pmhx": "", "social": "", "family": "",
                    "pe": "", "labs": "", "ddx": "",
                    "dx": "", "mgmt": ""
                }
            }
            st.session_state.workflow_state = wf
            
            chk = f"osce_case_{cItem['id']}_{int(time.time())}"
            st.session_state.osce_case_messages[chk] = [
                {"role": "assistant", "content": "Hello Doctor."}
            ]
            st.session_state.case_chat_key = chk
            st.session_state.in_case = True
            st.rerun()

    d1, d2, d3 = st.columns(3)
    if d1.button("🟢 Easy", use_container_width=True): start_case("easy")
    if d2.button("🟡 Medium", use_container_width=True): start_case("medium")
    if d3.button("🔴 Hard", use_container_width=True): start_case("hard")
    st.markdown('</div>', unsafe_allow_html=True)

    st.markdown("### Disease Breakdown")
    st.table(pd.DataFrame({"Disease": ["ACS", "Heart Failure", "Pericarditis"], "Accuracy": ["88%", "72%", "65%"], "Status": ["Strong", "Moderate", "Weak"]}))


# ==============================
# PAGE: CASE SIMULATION
# ==============================
def render_case_simulation():
    cItem = st.session_state.selected_case
    wf = st.session_state.workflow_state
    chk = st.session_state.case_chat_key
    
    st.button("⬅ End Exam Early", on_click=lambda: st.session_state.update(in_case=False))
    st.title(f"Simulation: {cItem['difficulty']} {st.session_state.selected_system}")
    st.caption(f"Patient ID: {cItem['id']} | Age: {cItem.get('age','')} | Gender: {cItem.get('gender','')}")
    
    col_chat, col_notes = st.columns([1, 1])
    
    with col_chat:
        st.markdown("### Talk to the Patient")
        with st.container(height=500, border=True):
            for msg in st.session_state.osce_case_messages[chk]:
                st.chat_message(msg["role"]).write(msg["content"])
        
        if not wf.get("exam_unlocked", False):
            if prompt := st.chat_input("Speak to patient (e.g., 'What brings you in today?')"):
                st.session_state.osce_case_messages[chk].append({"role": "user", "content": prompt})
                recent_history = st.session_state.osce_case_messages[chk][-6:-1]
                reply, updated_wf = api_chat(cItem, prompt, wf, chk, recent_history)
                st.session_state.workflow_state = updated_wf
                st.session_state.osce_case_messages[chk].append({"role": "assistant", "content": reply})
                st.rerun()
        else:
            st.chat_input("Patient history chat frozen. Use the Physical Exam tab.", disabled=True)

    with col_notes:
        st.markdown("### Clinical Notes")
        panels = ["History", "Differential Diagnosis", "Physical Exam", "Investigations", "Diagnosis & Mgmt"]
        active = st.radio("Section", panels, horizontal=True)
            
        if active == "History":
            st.markdown("Log patient history here. Your accuracy and completeness will be graded.")
            wf["user_notes"]["cc"] = st.text_area("Chief Complaint", value=wf["user_notes"]["cc"], height=68)
            wf["user_notes"]["hpi"] = st.text_area("History of Presenting Illness (HPI)", value=wf["user_notes"]["hpi"], height=100)
            wf["user_notes"]["pmhx"] = st.text_area("Past Medical / Surgical History", value=wf["user_notes"]["pmhx"])
            wf["user_notes"]["social"] = st.text_area("Social History", value=wf["user_notes"]["social"])
            wf["user_notes"]["family"] = st.text_area("Family History", value=wf["user_notes"]["family"])
            
        elif active == "Differential Diagnosis":
            st.markdown("### Differential Diagnosis")
            st.info("List at least 3 possible diagnoses based on the history.")
            wf["user_notes"]["ddx"] = st.text_area("Differential Diagnosis (List at least 3)", value=wf["user_notes"]["ddx"], height=100)
            
        elif active == "Physical Exam":
            st.markdown("### Physical Examination")
            st.info("Log your physical exam findings here.")
            wf["user_notes"]["pe"] = st.text_area("Physical Exam Findings", value=wf["user_notes"]["pe"], height=100)
            
            if not wf.get("exam_unlocked", False):
                wf["exam_unlocked"] = True
                if chk not in st.session_state.osce_exam_messages:
                    st.session_state.osce_exam_messages[chk] = []
                st.rerun()
            
            if wf.get("exam_unlocked", False):
                st.success("Physical Exam Active. History chat is frozen.")
                with st.container(height=300, border=True):
                    for msg in st.session_state.osce_exam_messages.get(chk, []):
                        st.chat_message(msg["role"]).write(msg["content"])
                
                exam_prompt = st.chat_input("Examine patient (e.g. 'check blood pressure')", key="exam_input")
                if exam_prompt:
                    st.session_state.osce_exam_messages[chk].append({"role": "user", "content": exam_prompt})
                    reply, updated_wf = api_exam_chat(cItem, exam_prompt, wf, chk)
                    st.session_state.workflow_state = updated_wf
                    st.session_state.osce_exam_messages[chk].append({"role": "assistant", "content": reply})
                    st.rerun()

                if st.button("Reveal All Physical Exams (Ends Exam Phase)", type="primary"):
                    wf["exam_revealed_all"] = True
                    st.rerun()
                
                if wf.get("exam_revealed_all", False):
                    st.markdown("### All Physical Exam Findings")
                    pe_vitals = cItem.get("structuredData", {}).get("physicalExam", {}).get("vitals", {})
                    for k, v in pe_vitals.items(): st.write(f"**{k.upper()}:** {v}")
                    
                    findings = cItem.get("structuredData", {}).get("physicalExam", {}).get("findings", [])
                    st.markdown("**Other Findings:**")
                    for f in findings: st.write(f"- {f}")
            
        elif active == "Investigations":
            st.markdown("### Order Investigations")
            choices = ["ECG", "Troponin", "BNP", "CXR", "Brain MRI", "CT Aortogram", "CBC", "BMP"]
            selected_tests = st.multiselect("Select tests to order", options=choices)
            if st.button("Order Selected Tests"):
                for t in selected_tests:
                    if t not in wf["ordered_tests"]:
                        wf["ordered_tests"].append(t)
                    inv = cItem.get("structuredData", {}).get("investigations", {})
                    t_lower = t.lower()
                    result_text = "Not specified for this case."
                    if t_lower == "ecg": result_text = inv.get("ecg", result_text)
                    elif t_lower == "cxr": result_text = inv.get("cxr", result_text)
                    elif t_lower == "ct aortogram": result_text = inv.get("imaging", result_text)
                    else:
                        labs = inv.get("labs", {})
                        for lk, lv in labs.items():
                            if lk.lower() in t_lower or t_lower in lk.lower():
                                result_text = lv
                                break
                    wf["investigation_results"][t] = result_text
            if wf["investigation_results"]:
                st.markdown("**Results:**")
                for k,v in wf["investigation_results"].items():
                    st.write(f"**{k}**: {v}")
            
            st.markdown("### Lab & Imaging Notes")
            wf["user_notes"]["labs"] = st.text_area("Enter key findings from investigations", value=wf["user_notes"]["labs"], height=100)
                    
        elif active == "Diagnosis & Mgmt":
            st.markdown("Provide your definitive diagnosis and finalized management plan.")
            wf["user_notes"]["dx"] = st.text_input("Definitive / Primary Diagnosis", value=wf["user_notes"]["dx"])
            wf["user_notes"]["mgmt"] = st.text_area("Management Plan", value=wf["user_notes"]["mgmt"], height=150)
            
            if st.button("Submit Final Answer & Finish Exam", type="primary", disabled=wf.get("exam_submitted", False)):
                with st.spinner("Grading Case... (This may take a moment)"):
                    # BATCHED: Single API call replaces 5 separate calls
                    results = api_grade_full_case(
                        case_item=cItem,
                        user_notes=wf["user_notes"],
                        exam_logs=st.session_state.osce_exam_messages.get(chk, []),
                        revealed_vitals=wf.get("revealed_vitals", []),
                        ordered_tests=wf.get("ordered_tests", []),
                        chat_transcript=st.session_state.osce_case_messages.get(chk, []),
                        exam_transcript=st.session_state.osce_exam_messages.get(chk, []),
                    )
                    
                    wf["history_score"] = results.get("history_score", 0)
                    wf["history_feedback"] = results.get("history_feedback", "")
                    wf["exam_score"] = results.get("exam_score", 0)
                    wf["exam_feedback"] = results.get("exam_feedback", "")
                    wf["labs_score"] = results.get("labs_score", 0)
                    wf["labs_feedback"] = results.get("labs_feedback", "")
                    wf["ddx_score"] = results.get("ddx_score", 0)
                    wf["ddx_feedback"] = results.get("ddx_feedback", "")
                    wf["mgmt_score"] = results.get("mgmt_score", 0)
                    wf["mgmt_feedback"] = results.get("mgmt_feedback", "")
                    
                    wf["history_graded"] = True
                    wf["exam_graded"] = True
                    wf["labs_graded"] = True
                    wf["ddx_graded"] = True
                    wf["mgmt_graded"] = True
                    wf["exam_submitted"] = True
                    st.rerun()


def render_feedback_dashboard():
    wf = st.session_state.workflow_state
    
    st.title("📊 Clinical Exam Feedback")
    
    total = (wf["history_score"] + wf["exam_score"] + wf["labs_score"] + wf["ddx_score"] + wf["mgmt_score"]) / 5.0
    
    fig = go.Figure(go.Indicator(
        mode = "gauge+number",
        value = total,
        title = {'text': "Final Case Average"},
        number = {'suffix': "%", 'font': {'size': 60}},
        gauge = {
            'axis': {'range': [None, 100], 'tickwidth': 1, 'tickcolor': "white"},
            'bar': {'color': "rgba(46, 204, 113, 0.8)" if total >= 70 else "rgba(231, 76, 60, 0.8)"},
            'bgcolor': "rgba(255,255,255,0.1)",
            'borderwidth': 2,
            'bordercolor': "gray",
            'steps': [
                {'range': [0, 50], 'color': 'rgba(231, 76, 60, 0.3)'},
                {'range': [50, 75], 'color': 'rgba(241, 196, 15, 0.3)'},
                {'range': [75, 100], 'color': 'rgba(46, 204, 113, 0.3)'}
            ]
        }
    ))
    
    fig.update_layout(height=400, margin=dict(l=20, r=20, t=50, b=20), paper_bgcolor="rgba(0,0,0,0)", font={'color': "white"})
    st.plotly_chart(fig, use_container_width=True)
    
    st.markdown("### Detailed Section Breakdown")
    
    col_hist, col_pe = st.columns(2)
    with col_hist:
        st.markdown(f"#### 📝 History (Score: {wf['history_score']}/100)")
        st.info(wf.get("history_feedback", "No feedback available."))
        
    with col_pe:
        st.markdown(f"#### 🩺 Physical Exam (Score: {wf['exam_score']}/100)")
        st.info(wf.get("exam_feedback", "No physical exam feedback provided."))

    st.markdown("---")
    
    col_labs, col_ddx = st.columns(2)
    with col_labs:
        st.markdown(f"#### 🔬 Investigations (Score: {wf['labs_score']}/100)")
        st.info(wf.get("labs_feedback", "No lab feedback provided."))
        
    with col_ddx:
        st.markdown(f"#### ⚖️ Differential Diagnosis (Score: {wf['ddx_score']}/100)")
        st.info(wf.get("ddx_feedback", "No differential diagnosis feedback provided."))

    st.markdown("---")
    
    st.markdown(f"#### 💊 Management (Score: {wf['mgmt_score']}/100)")
    st.info(wf.get("mgmt_feedback", "No management feedback provided."))
    
    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("⬅ Finish & Return to Dashboard", type="primary", use_container_width=True):
        st.session_state.in_case = False
        st.session_state.selected_system = None
        st.rerun()


def render_dd():
    st.title("Clinical Diagnostic Synthesis")
    tab1, tab2 = st.tabs(["📋 Phase 1: History Take", "🩺 Phase 2: Physical Examination"])

    with tab1:
        st.markdown("<div class='section-header'>SECTION I: PATIENT HISTORY</div>", unsafe_allow_html=True)
        col1, col2 = st.columns(2)
        with col1:
            age = st.number_input("Age", min_value=0, max_value=120, value=0, key="age_in")
            gender = st.selectbox("Gender", ["Male", "Female"], key="gender_in")
            hpi = st.text_area("History of Present Illness (HPI)", placeholder="Current complaints...", height=150, key="hpi_in")
        with col2:
            pmh = st.text_area("Past Medical History (PMH)", placeholder="Diabetes, HTN...", height=70, key="pmh_in")
            meds = st.text_area("Medications & Allergies", placeholder="Current drugs...", height=70, key="meds_in")

        with st.expander("Additional History (Social & Family)", True):
            s1, s2 = st.columns(2)
            sh = s1.text_area("Social History", key="sh_in")
            fh = s2.text_area("Family History", key="fh_in")

        st.divider()
        
        if st.button("🔍 ANALYZE HISTORY & SUGGEST EXAMS"):
            if not hpi.strip():
                st.error("HPI is required.")
            else:
                with st.spinner("Synthesizing History"):
                    hist_payload = {
                        "demographics": {"age": age, "gender": gender},
                        "history": {"hpi": hpi, "pmh": pmh, "meds": meds, "social": sh, "family": fh}
                    }
                    try:
                        start_time = time.time()
                        res = requests.post(f"{BACKEND_URL}/suggest-exam", json=hist_payload)
                        st.session_state.p1_latency = time.time() - start_time
                        st.session_state.history_analysis = res.json()
                    except Exception as e:
                        st.error(f"Error: {e}")

        if st.session_state.history_analysis:
            st.markdown("---")
            st.markdown("### 📋 Preliminary Clinical Assessment")
            
            with st.container(border=True):
                st.markdown(f"""
                    <div style="border-left: 5px solid #007bff; padding-left: 15px;">
                        {st.session_state.history_analysis}
                    </div>
                    """, unsafe_allow_html=True)
                
                if st.session_state.p1_latency > 0:
                    st.divider()
                    st.caption(f"⏱️ Clinical Synthesis Latency: {st.session_state.p1_latency:.2f}s")

    with tab2:
        st.markdown("<div class='section-header'>SECTION II: PHYSICAL EXAMINATION</div>", unsafe_allow_html=True)
        
        v1, v2, v3, v4 = st.columns(4)
        bp = v1.text_input("BP (mmHg)", key="bp_in")
        hr = v2.text_input("HR (bpm)", key="hr_in")
        temp = v3.text_input("Temp (°C)", key="temp_in")
        rr = v4.text_input("RR (bpm)", key="rr_in")

        exam_col1, exam_col2 = st.columns(2)
        with exam_col1:
            cv_exam = st.text_area("Cardiovascular Exam", height=100, key="cv_in")
            resp_exam = st.text_area("Respiratory Exam", height=100, key="resp_in")
        with exam_col2:
            abd_exam = st.text_area("Abdominal Exam", height=100, key="abd_in")
            neuro_exam = st.text_area("Neurological / Other", height=100, key="neuro_in")

        st.divider()

        full_payload = {
            "demographics": {"age": age, "gender": gender},
            "history": {"hpi": hpi, "pmh": pmh, "meds": meds, "social": sh, "family": fh},
            "physical_exam": {
                "vitals": {"bp": bp, "hr": hr, "temp": temp, "rr": rr},
                "findings": {"cv": cv_exam, "resp": resp_exam, "abd": abd_exam, "neuro": neuro_exam}
            }
        }

        if st.button("🚀 GENERATE FINAL CLINICAL SYNTHESIS"):
            with st.spinner("Synthesizing Full Case..."):
                try:
                    start_p2 = time.time()
                    response = requests.post(f"{BACKEND_URL}/diagnose", json=full_payload, timeout=120)
                    st.session_state.p2_latency = time.time() - start_p2
                    st.session_state.final_result = response.json()
                    
                    # Save DD to Supabase
                    res = st.session_state.final_result
                    api_save_dd(
                        demographics=full_payload["demographics"],
                        history=full_payload["history"],
                        physical_exam=full_payload["physical_exam"],
                        phase1_suggestions=str(st.session_state.history_analysis) if st.session_state.history_analysis else None,
                        phase1_latency=st.session_state.p1_latency,
                        clinical_report=res.get("clinical_report", ""),
                        confidence_score=res.get("confidence_score", 0),
                        extracted_entities=res.get("extracted_entities", []),
                        phase2_latency=st.session_state.p2_latency,
                    )
                except Exception as e:
                    st.error(f"Backend Error: {e}")

        if st.session_state.final_result:
            res = st.session_state.final_result
            st.markdown("---")
            st.markdown("### 📝 Final Clinical Report")
            
            with st.container(border=True):
                st.markdown("""
                    <style>
                        .report-box table {
                            width: 100%;
                            border: 1px solid #dee2e6;
                            border-collapse: collapse;
                            color: black !important;
                            margin: 15px 0;
                        }
                        .report-box th {
                            background-color: #f8f9fa !important;
                            color: black !important;
                            border: 1px solid #dee2e6;
                            padding: 8px;
                        }
                        .report-box td {
                            border: 1px solid #dee2e6;
                            padding: 8px;
                            color: #212529 !important;
                        }
                    </style>
                """, unsafe_allow_html=True)

                st.markdown(f'<div class="report-box" style="border-left: 5px solid #007bff; padding-left: 15px;">', unsafe_allow_html=True)
                st.markdown(res.get('clinical_report', ''))
                st.markdown('</div>', unsafe_allow_html=True)
                
                st.divider()
                m1, m2 = st.columns(2)
                m1.metric("System Confidence", f"{res.get('confidence_score')}%")
                m2.metric("Inference Latency", f"{st.session_state.p2_latency:.2f}s")


# ==============================
# ROUTER
# ==============================
if st.session_state.active_page == "ChatAI":
    render_chat()
elif st.session_state.active_page == "OSCE":
    render_osce()
else:
    render_dd()
