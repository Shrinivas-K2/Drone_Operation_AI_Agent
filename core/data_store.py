from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

import pandas as pd
import json
from dotenv import load_dotenv

try:
    import gspread
    from gspread.exceptions import WorksheetNotFound
    from google.oauth2.service_account import Credentials
except Exception:
    gspread = None
    WorksheetNotFound = None
    Credentials = None


@dataclass
class SheetConfig:
    use_google: bool
    pilot_sheet_id: str
    pilot_tab: str
    drone_sheet_id: str
    drone_tab: str
    mission_sheet_id: str
    mission_tab: str
    service_account_json: str


class DataStore:
    def __init__(self, base_dir: str):
        load_dotenv()
        self.base_dir = base_dir
        self.data_dir = os.path.join(base_dir, "data")
        self.config = self._load_config()
        self._gc = None

    def _load_config(self) -> SheetConfig:
        use_google = os.getenv("USE_GOOGLE_SHEETS", "0") == "1"
        return SheetConfig(
            use_google=use_google,
            pilot_sheet_id=os.getenv("PILOT_SHEET_ID", "").strip(),
            pilot_tab=os.getenv("PILOT_SHEET_TAB", "Pilots").strip(),
            drone_sheet_id=os.getenv("DRONE_SHEET_ID", "").strip(),
            drone_tab=os.getenv("DRONE_SHEET_TAB", "Drones").strip(),
            mission_sheet_id=os.getenv("MISSION_SHEET_ID", "").strip(),
            mission_tab=os.getenv("MISSION_SHEET_TAB", "Missions").strip(),
            service_account_json=os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip(),
        )

    def _client(self):
        if not self.config.use_google:
            return None
        if gspread is None or Credentials is None:
            raise RuntimeError("gspread/google-auth not installed.")
        if not self._gc:
            scopes = [
                "https://www.googleapis.com/auth/spreadsheets",
                "https://www.googleapis.com/auth/drive",
            ]
            sa = (self.config.service_account_json or "").strip()
            if sa.startswith("{"):
                info = json.loads(sa)
                creds = Credentials.from_service_account_info(info, scopes=scopes)
            else:
                creds = Credentials.from_service_account_file(sa, scopes=scopes)
            self._gc = gspread.authorize(creds)
        return self._gc

    def _open_worksheet(self, sheet_id: str, tab: str):
        client = self._client()
        spreadsheet = client.open_by_key(sheet_id)
        try:
            return spreadsheet.worksheet(tab)
        except WorksheetNotFound:
            normalized = tab.strip().lower()
            for ws in spreadsheet.worksheets():
                if ws.title.strip().lower() == normalized:
                    return ws
            available = ", ".join(ws.title for ws in spreadsheet.worksheets())
            raise WorksheetNotFound(
                f"Worksheet '{tab}' not found. Available tabs: {available}"
            )

    def _sheet_df(self, sheet_id: str, tab: str) -> pd.DataFrame:
        if not sheet_id:
            raise RuntimeError("Missing sheet ID.")
        worksheet = self._open_worksheet(sheet_id, tab)
        values = worksheet.get_all_values()
        if not values:
            return pd.DataFrame()
        headers = values[0]
        rows = values[1:]
        return pd.DataFrame(rows, columns=headers)

    def _update_sheet_df(self, sheet_id: str, tab: str, df: pd.DataFrame) -> None:
        worksheet = self._open_worksheet(sheet_id, tab)
        clean = df.fillna("").astype(str)
        values = [clean.columns.tolist()] + clean.values.tolist()
        worksheet.update(values)

    def _csv_path(self, name: str) -> str:
        return os.path.join(self.data_dir, name)

    def _load_csv(self, filename: str) -> pd.DataFrame:
        path = self._csv_path(filename)
        if not os.path.exists(path):
            return pd.DataFrame()
        return pd.read_csv(path)

    def _save_csv(self, filename: str, df: pd.DataFrame) -> None:
        path = self._csv_path(filename)
        df.to_csv(path, index=False)

    def load_pilots(self) -> pd.DataFrame:
        if self.config.use_google:
            return self._sheet_df(self.config.pilot_sheet_id, self.config.pilot_tab)
        return self._load_csv("pilot_roster.csv")

    def save_pilots(self, df: pd.DataFrame) -> None:
        if self.config.use_google:
            self._update_sheet_df(self.config.pilot_sheet_id, self.config.pilot_tab, df)
        else:
            self._save_csv("pilot_roster.csv", df)

    def load_drones(self) -> pd.DataFrame:
        if self.config.use_google:
            return self._sheet_df(self.config.drone_sheet_id, self.config.drone_tab)
        return self._load_csv("drone_fleet.csv")

    def save_drones(self, df: pd.DataFrame) -> None:
        if self.config.use_google:
            self._update_sheet_df(self.config.drone_sheet_id, self.config.drone_tab, df)
        else:
            self._save_csv("drone_fleet.csv", df)

    def load_missions(self) -> pd.DataFrame:
        if self.config.use_google:
            return self._sheet_df(self.config.mission_sheet_id, self.config.mission_tab)
        return self._load_csv("missions.csv")

    def load_assignments(self) -> pd.DataFrame:
        path = self._csv_path("assignments.csv")
        if not os.path.exists(path):
            df = pd.DataFrame(
                columns=[
                    "project_id",
                    "pilot_id",
                    "drone_id",
                    "start_date",
                    "end_date",
                    "status",
                    "priority",
                    "notes",
                ]
            )
            df.to_csv(path, index=False)
            return df
        return pd.read_csv(path)

    def save_assignments(self, df: pd.DataFrame) -> None:
        self._save_csv("assignments.csv", df)
