from __future__ import annotations

from typing import List, Dict

import pandas as pd

from .utils import normalize_list, parse_date, overlaps, safe_lower


def detect_conflicts(
    assignments: pd.DataFrame,
    pilots: pd.DataFrame,
    drones: pd.DataFrame,
    missions: pd.DataFrame,
) -> List[Dict]:
    conflicts: List[Dict] = []
    if assignments.empty:
        return conflicts

    assignments = assignments.copy()
    assignments["start_dt"] = assignments["start_date"].apply(parse_date)
    assignments["end_dt"] = assignments["end_date"].apply(parse_date)

    mission_map = missions.set_index("project_id").to_dict(orient="index") if not missions.empty else {}
    pilot_map = pilots.set_index("pilot_id").to_dict(orient="index") if not pilots.empty else {}
    drone_map = drones.set_index("drone_id").to_dict(orient="index") if not drones.empty else {}

    # Overlapping pilot assignments
    for pilot_id, group in assignments.groupby("pilot_id"):
        rows = group.dropna(subset=["start_dt", "end_dt"]).to_dict(orient="records")
        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                a, b = rows[i], rows[j]
                if overlaps(a["start_dt"], a["end_dt"], b["start_dt"], b["end_dt"]):
                    conflicts.append(
                        {
                            "type": "pilot_double_book",
                            "pilot_id": pilot_id,
                            "project_a": a["project_id"],
                            "project_b": b["project_id"],
                        }
                    )

    # Overlapping drone assignments
    for drone_id, group in assignments.groupby("drone_id"):
        rows = group.dropna(subset=["start_dt", "end_dt"]).to_dict(orient="records")
        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                a, b = rows[i], rows[j]
                if overlaps(a["start_dt"], a["end_dt"], b["start_dt"], b["end_dt"]):
                    conflicts.append(
                        {
                            "type": "drone_double_book",
                            "drone_id": drone_id,
                            "project_a": a["project_id"],
                            "project_b": b["project_id"],
                        }
                    )

    # Skill/cert mismatch + maintenance + location mismatch
    for _, assignment in assignments.iterrows():
        project_id = assignment.get("project_id")
        pilot_id = assignment.get("pilot_id")
        drone_id = assignment.get("drone_id")

        mission = mission_map.get(project_id, {})
        pilot = pilot_map.get(pilot_id, {})
        drone = drone_map.get(drone_id, {})

        required_skills = normalize_list(mission.get("required_skills", ""))
        required_certs = normalize_list(mission.get("required_certs", ""))
        required_drone_caps = normalize_list(
            mission.get("required_drone_capabilities")
            or mission.get("required_capabilities", "")
        )
        pilot_skills = normalize_list(pilot.get("skills", ""))
        pilot_certs = normalize_list(pilot.get("certifications", ""))

        if required_skills and not required_skills.issubset(pilot_skills):
            conflicts.append(
                {
                    "type": "skill_mismatch",
                    "pilot_id": pilot_id,
                    "project_id": project_id,
                }
            )
        if required_certs and not required_certs.issubset(pilot_certs):
            conflicts.append(
                {
                    "type": "cert_mismatch",
                    "pilot_id": pilot_id,
                    "project_id": project_id,
                }
            )

        if safe_lower(drone.get("status", "")) == "maintenance":
            conflicts.append(
                {
                    "type": "drone_in_maintenance",
                    "drone_id": drone_id,
                    "project_id": project_id,
                }
            )

        if required_drone_caps:
            drone_caps = normalize_list(drone.get("capabilities", ""))
            if not required_drone_caps.issubset(drone_caps):
                conflicts.append(
                    {
                        "type": "drone_capability_mismatch",
                        "drone_id": drone_id,
                        "project_id": project_id,
                    }
                )

        pilot_loc = safe_lower(pilot.get("location", ""))
        drone_loc = safe_lower(drone.get("location", ""))
        mission_loc = safe_lower(mission.get("location", ""))
        if pilot_loc and mission_loc and pilot_loc != mission_loc:
            conflicts.append(
                {
                    "type": "pilot_location_mismatch",
                    "pilot_id": pilot_id,
                    "project_id": project_id,
                }
            )
        if drone_loc and mission_loc and drone_loc != mission_loc:
            conflicts.append(
                {
                    "type": "drone_location_mismatch",
                    "drone_id": drone_id,
                    "project_id": project_id,
                }
            )

        if pilot_loc and drone_loc and pilot_loc != drone_loc:
            conflicts.append(
                {
                    "type": "pilot_drone_location_mismatch",
                    "pilot_id": pilot_id,
                    "drone_id": drone_id,
                }
            )

    return conflicts
