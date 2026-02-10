# Decision Log

## Assumptions
- Google Sheets are the source of truth for pilots, drones, and missions when enabled.
- Assignments are tracked in a local CSV to keep Sheets integration minimal.
- Pilot availability is inferred from `status=Available` and no overlapping assignments.
- Mission requirements apply to both pilot skills/certs and drone capabilities.

## Trade-offs
- Used Streamlit for fast delivery and hosting simplicity.
- Implemented lightweight rule-based intent parsing instead of a full LLM pipeline.
- Stored assignments locally to avoid extra spreadsheet complexity.

## Urgent Reassignments Interpretation
Urgent reassignment means:
- If no conflict-free pilot/drone exists for a mission marked `priority=Urgent` (or the user explicitly requests urgent reassignment), the agent will reassign a pilot/drone pair from a lower-priority overlapping mission.
- The bumped assignment is marked as `Reassigned` in `assignments.csv`.

## With More Time
- Add explicit confirmation flows before reassigning.
- Add schedule visualization and multi-day capacity planning.
- Add full bi-directional assignment sync to Sheets.
