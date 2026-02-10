from __future__ import annotations

import os
from datetime import datetime

import streamlit as st

from core.agent import Agent
from core.conflicts import detect_conflicts
from core.data_store import DataStore
from core.utils import parse_date, safe_lower


st.set_page_config(page_title="Drone Ops Coordinator Agent", layout="wide")

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;600;700&display=swap');
    html, body, [class*="css"]  { font-family: 'Space Grotesk', sans-serif; }
    .stApp {
        background: radial-gradient(1200px 800px at 15% 10%, #1a2330 0%, #0b0f16 45%, #0b0f16 100%);
        color: #e6edf5;
    }
    .hero {
        padding: 24px 28px;
        border-radius: 16px;
        background: linear-gradient(135deg, rgba(29,78,216,0.20), rgba(15,23,42,0.2));
        border: 1px solid rgba(148,163,184,0.15);
        margin-bottom: 18px;
    }
    .hero h1 {
        margin: 0 0 6px 0;
        font-size: 32px;
        font-weight: 700;
    }
    .hero p {
        margin: 0;
        color: #cbd5e1;
    }
    .metric-card {
        padding: 14px 16px;
        border-radius: 12px;
        border: 1px solid rgba(148,163,184,0.2);
        background: rgba(15,23,42,0.6);
        margin-bottom: 10px;
    }
    .metric-card .label {
        color: #94a3b8;
        font-size: 12px;
        letter-spacing: 0.06em;
        text-transform: uppercase;
    }
    .metric-card .value {
        font-size: 24px;
        font-weight: 700;
        color: #e2e8f0;
    }
    .sidebar-card {
        padding: 12px 14px;
        border-radius: 12px;
        border: 1px solid rgba(148,163,184,0.2);
        background: rgba(15,23,42,0.6);
        margin-bottom: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

base_dir = os.path.dirname(os.path.abspath(__file__))
store = DataStore(base_dir)
agent = Agent(store)

if "history" not in st.session_state:
    st.session_state.history = []

if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None

def _handle_prompt(message: str) -> None:
    st.session_state.history.append({"role": "user", "content": message})
    response = agent.handle(message)
    st.session_state.history.append(
        {"role": "assistant", "content": response.get("text", ""), "tables": response.get("tables", [])}
    )

pilots = store.load_pilots()
drones = store.load_drones()
missions = store.load_missions()
assignments = store.load_assignments()
conflicts = detect_conflicts(assignments, pilots, drones, missions)

today = datetime.utcnow().date()
active_missions = 0
if not missions.empty:
    for _, row in missions.iterrows():
        start_dt = parse_date(row.get("start_date"))
        end_dt = parse_date(row.get("end_date"))
        if start_dt and end_dt and start_dt.date() <= today <= end_dt.date():
            active_missions += 1

available_pilots = 0 if pilots.empty else (pilots["status"].str.lower() == "available").sum()
available_drones = 0 if drones.empty else (drones["status"].str.lower() == "available").sum()
active_assignments = 0 if assignments.empty else len(assignments[assignments["status"] == "Assigned"])

with st.sidebar:
    st.markdown("### Control Center")
    st.markdown(
        f"""
        <div class="sidebar-card">
            <div><strong>Data Source</strong></div>
            <div>{'Google Sheets' if store.config.use_google else 'Local CSVs'}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="sidebar-card">
            <div><strong>Sync Status</strong></div>
            <div>2-way pilot/drone updates enabled.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="sidebar-card">
            <div><strong>Quick Actions</strong></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("List Missions", use_container_width=True):
        st.session_state.pending_prompt = "list missions"
    if st.button("Check Conflicts", use_container_width=True):
        st.session_state.pending_prompt = "check conflicts"
    if st.button("Urgent Reassign (PRJ002)", use_container_width=True):
        st.session_state.pending_prompt = "urgent reassign PRJ002"
    if st.button("Clear Chat", use_container_width=True):
        st.session_state.history = []

st.markdown(
    """
    <div class="hero">
        <h1>Drone Operations Coordinator Agent</h1>
        <p>Mission-control chat with real-time roster, fleet, and assignment visibility.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

chat_col, panel_col = st.columns([0.62, 0.38], gap="large")

with chat_col:
    st.subheader("Ops Chat")
    for entry in st.session_state.history:
        with st.chat_message(entry["role"]):
            st.write(entry["content"])
            for title, table in entry.get("tables", []):
                st.subheader(title)
                st.dataframe(table, use_container_width=True)

    prompt = st.chat_input("Ask about pilots, drones, assignments, or conflicts...")
    if prompt:
        _handle_prompt(prompt)

    if st.session_state.pending_prompt:
        _handle_prompt(st.session_state.pending_prompt)
        st.session_state.pending_prompt = None

with panel_col:
    st.subheader("Live Metrics")
    metric_cols = st.columns(2)
    with metric_cols[0]:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="label">Available Pilots</div>
                <div class="value">{available_pilots}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with metric_cols[1]:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="label">Available Drones</div>
                <div class="value">{available_drones}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    metric_cols = st.columns(2)
    with metric_cols[0]:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="label">Active Missions</div>
                <div class="value">{active_missions}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with metric_cols[1]:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="label">Conflicts</div>
                <div class="value">{len(conflicts)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.subheader("Data Panels")
    tabs = st.tabs(["Pilots", "Drones", "Missions", "Assignments", "Conflicts"])
    with tabs[0]:
        st.dataframe(pilots, use_container_width=True)
    with tabs[1]:
        st.dataframe(drones, use_container_width=True)
    with tabs[2]:
        st.dataframe(missions, use_container_width=True)
    with tabs[3]:
        st.dataframe(assignments, use_container_width=True)
    with tabs[4]:
        st.dataframe(conflicts, use_container_width=True)
