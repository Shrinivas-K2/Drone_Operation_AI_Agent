from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Optional

from .utils import safe_lower


@dataclass
class Intent:
    name: str
    params: Dict


def _extract_id(pattern: str, text: str) -> Optional[str]:
    match = re.search(pattern, text, re.IGNORECASE)
    return match.group(0).upper() if match else None


def parse_intent(message: str) -> Intent:
    text = safe_lower(message)
    raw = message

    if any(word in text for word in ["help", "commands", "what can you do"]):
        return Intent("help", {})

    if "conflict" in text:
        return Intent("check_conflicts", {})

    if "assignment" in text and any(word in text for word in ["show", "list", "view"]):
        return Intent("show_assignments", {})

    if any(word in text for word in ["list pilots", "show pilots", "pilots available", "pilot roster"]):
        return Intent("list_pilots", _extract_filters(text))

    if any(word in text for word in ["list drones", "show drones", "drone inventory", "drones available"]):
        return Intent("list_drones", _extract_filters(text))

    if any(word in text for word in ["list missions", "show missions", "missions"]):
        return Intent("list_missions", {})

    if "add pilot" in text:
        pilot_id = _extract_id(r"p\d+", text)
        params = {
            "pilot_id": pilot_id,
            "name": _extract_field(raw, ["name"]),
            "skills": _extract_field(raw, ["skills"]),
            "certifications": _extract_field(raw, ["certs", "certifications"]),
            "location": _extract_field(raw, ["location"]),
            "status": _extract_field(raw, ["status"]),
            "available_from": _extract_field(raw, ["available_from", "available from"]),
        }
        return Intent("add_pilot", params)

    if "urgent" in text and any(word in text for word in ["reassign", "re-assignment", "reassignment"]):
        project_id = _extract_id(r"prj\d+", text)
        return Intent("urgent_reassign", {"project_id": project_id})

    if any(word in text for word in ["match", "find pilot", "find drone"]):
        project_id = _extract_id(r"prj\d+", text)
        return Intent("match_project", {"project_id": project_id})

    if any(word in text for word in ["assign", "allocation", "book"]):
        project_id = _extract_id(r"prj\d+", text)
        pilot_id = _extract_id(r"p\d+", text)
        drone_id = _extract_id(r"d\d+", text)
        params = {"project_id": project_id, "pilot_id": pilot_id, "drone_id": drone_id}
        if "urgent" in text:
            params["urgent"] = True
        return Intent("assign_project", params)

    if "update pilot" in text or ("pilot" in text and "status" in text and "update" in text):
        pilot_id = _extract_id(r"p\d+", text)
        status = _extract_status(text)
        return Intent("update_pilot_status", {"pilot_id": pilot_id, "status": status})

    if "update drone" in text or ("drone" in text and "status" in text and "update" in text):
        drone_id = _extract_id(r"d\d+", text)
        status = _extract_status(text)
        return Intent("update_drone_status", {"drone_id": drone_id, "status": status})

    return Intent("unknown", {"message": message})


def _extract_status(text: str) -> Optional[str]:
    if "available" in text:
        return "Available"
    if "on leave" in text:
        return "On Leave"
    if "unavailable" in text:
        return "Unavailable"
    if "maintenance" in text:
        return "Maintenance"
    if "assigned" in text:
        return "Assigned"
    return None


def _extract_filters(text: str) -> Dict:
    params: Dict = {}
    if "bangalore" in text:
        params["location"] = "Bangalore"
    if "mumbai" in text:
        params["location"] = "Mumbai"

    for skill in ["mapping", "survey", "inspection", "thermal", "lidar", "rgb", "night ops"]:
        if skill in text:
            params.setdefault("skills", []).append(skill)

    for status in ["available", "assigned", "on leave", "unavailable", "maintenance"]:
        if status in text:
            params["status"] = status.title() if status != "on leave" else "On Leave"

    return params


def _extract_field(message: str, field_names: list[str]) -> Optional[str]:
    # Capture text after a field label until the next label or end of line.
    labels = "|".join(re.escape(name) for name in field_names)
    pattern = rf"(?:^|\s)({labels})\s+(.+?)(?=\s+(name|skills|certs|certifications|location|status|available_from|available from)\s+|$)"
    match = re.search(pattern, message, re.IGNORECASE)
    if not match:
        return None
    return match.group(2).strip()
