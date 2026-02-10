# Drone Operations Coordinator Agent

Minimal, complete prototype of a drone ops coordinator agent with:
- Conversational interface (Streamlit chat)
- Pilot roster and drone fleet search
- Assignment matching and tracking
- Conflict detection
- Urgent reassignment logic
- Optional 2-way Google Sheets sync (pilot/drone sheets)

## Architecture
- `app.py`: Streamlit conversational UI.
- `core/agent.py`: Intent handling, matching, assignment, urgent reassignment.
- `core/data_store.py`: Local CSV or Google Sheets read/write.
- `core/conflicts.py`: Conflict detection.
- `data/`: Sample CSVs plus `assignments.csv`.

## Setup
1. Create a virtualenv.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run locally:
   ```bash
   streamlit run app.py
   ```

## Google Sheets 2-way Sync
1. Create a Google service account and download the JSON key.
2. Share each sheet with the service account email (Editor access).
3. Copy `.env.example` to `.env` and fill values:
   - `USE_GOOGLE_SHEETS=1`
   - `GOOGLE_SERVICE_ACCOUNT_JSON=...`
   - `PILOT_SHEET_ID`, `DRONE_SHEET_ID`, `MISSION_SHEET_ID`
   - `PILOT_SHEET_TAB`, `DRONE_SHEET_TAB`, `MISSION_SHEET_TAB`
4. Restart Streamlit.

Notes:
- Pilot status updates and drone status updates sync back to Sheets.
- Assignments are stored locally in `data/assignments.csv`.

## Example Commands
- `list pilots available in Bangalore`
- `list drones in Mumbai`
- `list missions`
- `match project PRJ001`
- `assign project PRJ002`
- `urgent reassign PRJ002`
- `update pilot P003 status On Leave`
- `update drone D003 status Maintenance`
- `check conflicts`

## Hosting
Any platform that runs Streamlit works (Streamlit Community Cloud, Render, Railway).
Set the environment variables in the platform settings.

## Decision Log
See `DECISION_LOG.md`.
