from __future__ import annotations

from typing import Dict, List, Tuple

import pandas as pd

from .data_store import DataStore
from .nlu import parse_intent
from .utils import normalize_list, parse_date, overlaps, safe_lower
from .conflicts import detect_conflicts


class Agent:
    def __init__(self, store: DataStore):
        self.store = store

    def handle(self, message: str) -> Dict:
        intent = parse_intent(message)
        if intent.name == "help":
            return {"text": self._help_text()}
        if intent.name == "list_pilots":
            return self._list_pilots(intent.params)
        if intent.name == "list_drones":
            return self._list_drones(intent.params)
        if intent.name == "list_missions":
            return self._list_missions()
        if intent.name == "show_assignments":
            return self._show_assignments()
        if intent.name == "match_project":
            return self._match_project(intent.params.get("project_id"))
        if intent.name == "assign_project":
            return self._assign_project(intent.params)
        if intent.name == "update_pilot_status":
            return self._update_pilot_status(intent.params.get("pilot_id"), intent.params.get("status"))
        if intent.name == "update_drone_status":
            return self._update_drone_status(intent.params.get("drone_id"), intent.params.get("status"))
        if intent.name == "check_conflicts":
            return self._check_conflicts()
        if intent.name == "urgent_reassign":
            return self._urgent_reassign(intent.params.get("project_id"))
        if intent.name == "add_pilot":
            return self._add_pilot(intent.params)

        return {"text": "I did not understand that. Type 'help' for examples."}

    def _help_text(self) -> str:
        return (
            "Try:\n"
            "- 'list pilots available in Bangalore'\n"
            "- 'list drones in Mumbai'\n"
            "- 'list missions'\n"
            "- 'match project PRJ001'\n"
            "- 'assign project PRJ002'\n"
            "- 'urgent reassign PRJ002'\n"
            "- 'update pilot P003 status On Leave'\n"
            "- 'update drone D003 status Maintenance'\n"
            "- 'check conflicts'"
        )

    def _list_pilots(self, filters: Dict) -> Dict:
        pilots = self.store.load_pilots()
        if pilots.empty:
            return {"text": "No pilots found."}
        df = pilots.copy()
        if "location" in filters:
            df = df[df["location"].str.lower() == filters["location"].lower()]
        if "status" in filters:
            df = df[df["status"].str.lower() == filters["status"].lower()]
        if "skills" in filters:
            needed = set(filters["skills"])
            df = df[df["skills"].fillna("").apply(lambda x: needed.issubset(normalize_list(x)))]
        return {"text": f"Found {len(df)} pilots.", "tables": [("Pilots", df)]}

    def _list_drones(self, filters: Dict) -> Dict:
        drones = self.store.load_drones()
        if drones.empty:
            return {"text": "No drones found."}
        df = drones.copy()
        if "location" in filters:
            df = df[df["location"].str.lower() == filters["location"].lower()]
        if "status" in filters:
            df = df[df["status"].str.lower() == filters["status"].lower()]
        if "skills" in filters:
            needed = set(filters["skills"])
            df = df[df["capabilities"].fillna("").apply(lambda x: needed.issubset(normalize_list(x)))]
        return {"text": f"Found {len(df)} drones.", "tables": [("Drones", df)]}

    def _list_missions(self) -> Dict:
        missions = self.store.load_missions()
        if missions.empty:
            return {"text": "No missions found."}
        return {"text": f"Found {len(missions)} missions.", "tables": [("Missions", missions)]}

    def _show_assignments(self) -> Dict:
        assignments = self.store.load_assignments()
        if assignments.empty:
            return {"text": "No assignments yet."}
        return {"text": f"Found {len(assignments)} assignments.", "tables": [("Assignments", assignments)]}

    def _match_project(self, project_id: str | None) -> Dict:
        if not project_id:
            return {"text": "Provide a project id like PRJ001."}

        pilots = self.store.load_pilots()
        drones = self.store.load_drones()
        missions = self.store.load_missions()
        assignments = self.store.load_assignments()

        mission = missions[missions["project_id"].str.upper() == project_id.upper()]
        if mission.empty:
            return {"text": f"Project {project_id} not found."}
        mission = mission.iloc[0].to_dict()

        matches = self._find_candidates(mission, pilots, drones, assignments)
        if matches:
            pilot, drone = matches[0]
            return {
                "text": f"Best match: pilot {pilot['pilot_id']} and drone {drone['drone_id']}.",
                "tables": [("Pilot", pd.DataFrame([pilot])), ("Drone", pd.DataFrame([drone]))],
            }

        return {"text": "No conflict-free matches found. Try 'urgent reassign PRJxxx'."}

    def _assign_project(self, params: Dict) -> Dict:
        project_id = params.get("project_id")
        urgent = params.get("urgent", False)
        if not project_id:
            return {"text": "Provide a project id like PRJ001."}

        pilots = self.store.load_pilots()
        drones = self.store.load_drones()
        missions = self.store.load_missions()
        assignments = self.store.load_assignments()

        mission = missions[missions["project_id"].str.upper() == project_id.upper()]
        if mission.empty:
            return {"text": f"Project {project_id} not found."}
        mission = mission.iloc[0].to_dict()

        pilot_id = params.get("pilot_id")
        drone_id = params.get("drone_id")

        if pilot_id and drone_id:
            pilot = pilots[pilots["pilot_id"].str.upper() == pilot_id.upper()]
            drone = drones[drones["drone_id"].str.upper() == drone_id.upper()]
            if pilot.empty or drone.empty:
                return {"text": "Pilot or drone not found."}
            pilot = pilot.iloc[0].to_dict()
            drone = drone.iloc[0].to_dict()
            ok, reason = self._validate_assignment(mission, pilot, drone, assignments)
            if not ok:
                return {"text": f"Cannot assign: {reason}"}
            assignments = self._commit_assignment(mission, pilot, drone, assignments, pilots, drones)
            return {"text": f"Assigned {pilot['pilot_id']} and {drone['drone_id']} to {project_id}."}

        matches = self._find_candidates(mission, pilots, drones, assignments)
        if matches:
            pilot, drone = matches[0]
            assignments = self._commit_assignment(mission, pilot, drone, assignments, pilots, drones)
            return {"text": f"Assigned {pilot['pilot_id']} and {drone['drone_id']} to {project_id}."}

        if urgent or safe_lower(mission.get("priority", "")) == "urgent":
            return self._urgent_reassign(project_id)

        return {"text": "No conflict-free matches found. Try 'urgent reassign PRJxxx'."}

    def _update_pilot_status(self, pilot_id: str | None, status: str | None) -> Dict:
        if not pilot_id or not status:
            return {"text": "Provide pilot id and status, e.g., 'update pilot P001 status On Leave'."}
        pilots = self.store.load_pilots()
        mask = pilots["pilot_id"].str.upper() == pilot_id.upper()
        if not mask.any():
            return {"text": f"Pilot {pilot_id} not found."}
        pilots.loc[mask, "status"] = status
        self.store.save_pilots(pilots)
        return {"text": f"Updated {pilot_id} status to {status}."}

    def _update_drone_status(self, drone_id: str | None, status: str | None) -> Dict:
        if not drone_id or not status:
            return {"text": "Provide drone id and status, e.g., 'update drone D002 status Maintenance'."}
        drones = self.store.load_drones()
        mask = drones["drone_id"].str.upper() == drone_id.upper()
        if not mask.any():
            return {"text": f"Drone {drone_id} not found."}
        drones.loc[mask, "status"] = status
        self.store.save_drones(drones)
        return {"text": f"Updated {drone_id} status to {status}."}

    def _check_conflicts(self) -> Dict:
        pilots = self.store.load_pilots()
        drones = self.store.load_drones()
        missions = self.store.load_missions()
        assignments = self.store.load_assignments()
        conflicts = detect_conflicts(assignments, pilots, drones, missions)
        if not conflicts:
            return {"text": "No conflicts detected."}
        return {"text": f"Detected {len(conflicts)} conflicts.", "tables": [("Conflicts", pd.DataFrame(conflicts))]}

    def _add_pilot(self, params: Dict) -> Dict:
        pilot_id = params.get("pilot_id")
        name = params.get("name")
        if not pilot_id or not name:
            return {
                "text": (
                    "Provide at least pilot id and name. Example: "
                    "'add pilot P005 name Ravi skills Mapping certs DGCA location Bangalore'"
                )
            }
        pilots = self.store.load_pilots()
        if not pilots.empty and (pilots["pilot_id"].str.upper() == pilot_id.upper()).any():
            return {"text": f"Pilot {pilot_id} already exists."}

        new_row = {
            "pilot_id": pilot_id.upper(),
            "name": name,
            "skills": params.get("skills") or "",
            "certifications": params.get("certifications") or "",
            "location": params.get("location") or "",
            "status": params.get("status") or "Available",
            "current_assignment": "-",
            "available_from": params.get("available_from") or "",
        }

        if pilots.empty:
            pilots = pd.DataFrame([new_row])
        else:
            pilots = pd.concat([pilots, pd.DataFrame([new_row])], ignore_index=True)

        self.store.save_pilots(pilots)
        return {"text": f"Added pilot {pilot_id} ({name}).", "tables": [("Pilot", pd.DataFrame([new_row]))]}

    def _find_candidates(
        self,
        mission: Dict,
        pilots: pd.DataFrame,
        drones: pd.DataFrame,
        assignments: pd.DataFrame,
    ) -> List[Tuple[Dict, Dict]]:
        required_skills = normalize_list(mission.get("required_skills", ""))
        required_certs = normalize_list(mission.get("required_certs", ""))
        required_drone_caps = normalize_list(
            mission.get("required_drone_capabilities")
            or mission.get("required_capabilities", "")
        )
        mission_loc = safe_lower(mission.get("location", ""))
        start_dt = parse_date(mission.get("start_date"))
        end_dt = parse_date(mission.get("end_date"))

        pilot_candidates = []
        for _, pilot in pilots.iterrows():
            if safe_lower(pilot.get("status", "")) != "available":
                continue
            if mission_loc and safe_lower(pilot.get("location", "")) != mission_loc:
                continue
            pilot_skills = normalize_list(pilot.get("skills", ""))
            pilot_certs = normalize_list(pilot.get("certifications", ""))
            if required_skills and not required_skills.issubset(pilot_skills):
                continue
            if required_certs and not required_certs.issubset(pilot_certs):
                continue
            if not self._is_available(pilot.get("pilot_id"), start_dt, end_dt, assignments, "pilot"):
                continue
            pilot_candidates.append(pilot.to_dict())

        drone_candidates = []
        for _, drone in drones.iterrows():
            if safe_lower(drone.get("status", "")) != "available":
                continue
            if mission_loc and safe_lower(drone.get("location", "")) != mission_loc:
                continue
            capabilities = normalize_list(drone.get("capabilities", ""))
            if required_drone_caps and not required_drone_caps.issubset(capabilities):
                continue
            if not self._is_available(drone.get("drone_id"), start_dt, end_dt, assignments, "drone"):
                continue
            drone_candidates.append(drone.to_dict())

        matches: List[Tuple[Dict, Dict]] = []
        for pilot in pilot_candidates:
            for drone in drone_candidates:
                if safe_lower(pilot.get("location", "")) != safe_lower(drone.get("location", "")):
                    continue
                matches.append((pilot, drone))
        return matches

    def _is_available(
        self,
        entity_id: str,
        start_dt,
        end_dt,
        assignments: pd.DataFrame,
        kind: str,
    ) -> bool:
        if start_dt is None or end_dt is None:
            return True
        if assignments.empty:
            return True
        relevant = assignments[assignments[f"{kind}_id"] == entity_id]
        if relevant.empty:
            return True
        for _, row in relevant.iterrows():
            a_start = parse_date(row.get("start_date"))
            a_end = parse_date(row.get("end_date"))
            if a_start and a_end and overlaps(start_dt, end_dt, a_start, a_end):
                return False
        return True

    def _validate_assignment(
        self,
        mission: Dict,
        pilot: Dict,
        drone: Dict,
        assignments: pd.DataFrame,
    ) -> Tuple[bool, str]:
        start_dt = parse_date(mission.get("start_date"))
        end_dt = parse_date(mission.get("end_date"))
        if safe_lower(drone.get("status", "")) == "maintenance":
            return False, "drone is in maintenance"
        if safe_lower(pilot.get("status", "")) != "available":
            return False, "pilot is not available"
        if not self._is_available(pilot.get("pilot_id"), start_dt, end_dt, assignments, "pilot"):
            return False, "pilot has overlapping assignment"
        if not self._is_available(drone.get("drone_id"), start_dt, end_dt, assignments, "drone"):
            return False, "drone has overlapping assignment"
        required_skills = normalize_list(mission.get("required_skills", ""))
        required_certs = normalize_list(mission.get("required_certs", ""))
        required_drone_caps = normalize_list(
            mission.get("required_drone_capabilities")
            or mission.get("required_capabilities", "")
        )
        pilot_skills = normalize_list(pilot.get("skills", ""))
        pilot_certs = normalize_list(pilot.get("certifications", ""))
        if required_skills and not required_skills.issubset(pilot_skills):
            return False, "pilot lacks required skills"
        if required_certs and not required_certs.issubset(pilot_certs):
            return False, "pilot lacks required certifications"
        if safe_lower(pilot.get("location", "")) != safe_lower(mission.get("location", "")):
            return False, "pilot location mismatch"
        if safe_lower(drone.get("location", "")) != safe_lower(mission.get("location", "")):
            return False, "drone location mismatch"
        if safe_lower(drone.get("location", "")) != safe_lower(pilot.get("location", "")):
            return False, "pilot and drone location mismatch"
        capabilities = normalize_list(drone.get("capabilities", ""))
        if required_drone_caps and not required_drone_caps.issubset(capabilities):
            return False, "drone lacks required capabilities"
        return True, "ok"

    def _commit_assignment(
        self,
        mission: Dict,
        pilot: Dict,
        drone: Dict,
        assignments: pd.DataFrame,
        pilots: pd.DataFrame,
        drones: pd.DataFrame,
    ) -> pd.DataFrame:
        new_row = {
            "project_id": mission.get("project_id"),
            "pilot_id": pilot.get("pilot_id"),
            "drone_id": drone.get("drone_id"),
            "start_date": mission.get("start_date"),
            "end_date": mission.get("end_date"),
            "status": "Assigned",
            "priority": mission.get("priority"),
            "notes": "",
        }
        assignments = pd.concat([assignments, pd.DataFrame([new_row])], ignore_index=True)
        pilots.loc[pilots["pilot_id"] == pilot.get("pilot_id"), "status"] = "Assigned"
        pilots.loc[pilots["pilot_id"] == pilot.get("pilot_id"), "current_assignment"] = mission.get(
            "project_id"
        )
        drones.loc[drones["drone_id"] == drone.get("drone_id"), "status"] = "Assigned"
        drones.loc[drones["drone_id"] == drone.get("drone_id"), "current_assignment"] = mission.get(
            "project_id"
        )
        self.store.save_assignments(assignments)
        self.store.save_pilots(pilots)
        self.store.save_drones(drones)
        return assignments

    def _urgent_reassign(self, project_id: str | None) -> Dict:
        if not project_id:
            return {"text": "Provide a project id like PRJ001."}

        pilots = self.store.load_pilots()
        drones = self.store.load_drones()
        missions = self.store.load_missions()
        assignments = self.store.load_assignments()

        mission = missions[missions["project_id"].str.upper() == project_id.upper()]
        if mission.empty:
            return {"text": f"Project {project_id} not found."}
        mission = mission.iloc[0].to_dict()

        matches = self._find_candidates(mission, pilots, drones, assignments)
        if matches:
            pilot, drone = matches[0]
            self._commit_assignment(mission, pilot, drone, assignments, pilots, drones)
            return {"text": f"Assigned {pilot['pilot_id']} and {drone['drone_id']} to {project_id}."}

        # No free candidates: attempt reassign from lower priority
        candidate = self._find_reassignment_candidate(mission, pilots, drones, assignments, missions)
        if not candidate:
            return {"text": "No reassignment candidates found."}

        pilot, drone, bumped_project = candidate
        assignments.loc[
            assignments["project_id"] == bumped_project, "status"
        ] = "Reassigned"
        self._commit_assignment(mission, pilot, drone, assignments, pilots, drones)
        return {
            "text": (
                f"Urgent reassignment complete. Moved {pilot['pilot_id']} and {drone['drone_id']} "
                f"from {bumped_project} to {project_id}."
            )
        }

    def _find_reassignment_candidate(
        self,
        mission: Dict,
        pilots: pd.DataFrame,
        drones: pd.DataFrame,
        assignments: pd.DataFrame,
        missions: pd.DataFrame,
    ):
        priority_rank = {"urgent": 4, "high": 3, "standard": 2, "low": 1}
        mission_priority = safe_lower(mission.get("priority", "standard"))

        if assignments.empty:
            return None

        mission_map = missions.set_index("project_id").to_dict(orient="index") if not missions.empty else {}
        for _, row in assignments.iterrows():
            project_id = row.get("project_id")
            assigned_mission = mission_map.get(project_id, {})
            assigned_priority = safe_lower(assigned_mission.get("priority", "standard"))
            if priority_rank.get(assigned_priority, 2) >= priority_rank.get(mission_priority, 2):
                continue

            pilot = pilots[pilots["pilot_id"] == row.get("pilot_id")]
            drone = drones[drones["drone_id"] == row.get("drone_id")]
            if pilot.empty or drone.empty:
                continue
            pilot = pilot.iloc[0].to_dict()
            drone = drone.iloc[0].to_dict()

            ok, _ = self._validate_assignment(mission, pilot, drone, assignments)
            if ok:
                return pilot, drone, project_id
        return None
