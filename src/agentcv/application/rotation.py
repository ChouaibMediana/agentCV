from __future__ import annotations

import json
from pathlib import Path

ROTATION_FILE = Path("data/output/search_rotation.json")

# Rotated each n8n run — fort focus banques / fintech (profil Karim)
IOS_QUERIES = [
    "développeur iOS banque",
    "Lead Mobile iOS banking",
    "iOS Swift fintech Paris",
    "freelance iOS banque",
    "ingénieur mobile iOS paiement",
    "mission iOS wallet Swift",
    "Senior iOS developer banking France",
    "développeur Swift mobile banking",
    "iOS engineer Société Générale",
    "Lead iOS fintech",
    "mobile iOS Xcode banque",
    "SwiftUI banking app",
    "consultant iOS paiement",
    "développeur iOS Swift",
    "Lead Mobile iOS",
    "freelance iOS Swift Paris",
    "ingénieur mobile iOS",
    "mission iOS SwiftUI",
    "iOS developer Lyon banque",
    "architecte mobile iOS fintech",
]

FRANCE_LOCATIONS = [
    ["France", "Paris"],
    ["France", "Lyon"],
    ["France", "Nantes"],
    ["France", "Bordeaux"],
    ["France", "Toulouse"],
    ["France", "Lille"],
    ["France", "Marseille"],
    ["France", "Remote France"],
    ["France", "Île-de-France"],
    ["France", "Guyancourt"],
]

# Priorité Banking / FinTech à chaque run (expérience bancaire Karim)
DISCOVERY_SECTOR_BATCHES = [
    ["Banking", "FinTech"],
    ["FinTech", "Banking", "Software Engineering"],
    ["Banking", "SaaS"],
    ["FinTech", "Startups Tech"],
    ["Banking", "Cloud"],
    ["Software Engineering", "FinTech", "Banking"],
]


def _load() -> dict:
    if ROTATION_FILE.exists():
        try:
            return json.loads(ROTATION_FILE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    return {
        "query_index": 0,
        "location_index": 0,
        "sector_index": 0,
        "company_offset": 0,
        "bank_offset": 0,
    }


def _save(state: dict) -> None:
    ROTATION_FILE.parent.mkdir(parents=True, exist_ok=True)
    ROTATION_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def next_search_batch(*, queries_per_run: int = 3) -> dict:
    """Advance rotation and return the batch for this run."""
    state = _load()
    q_idx = int(state.get("query_index", 0))
    l_idx = int(state.get("location_index", 0))
    s_idx = int(state.get("sector_index", 0))
    c_off = int(state.get("company_offset", 0))
    b_off = int(state.get("bank_offset", 0))

    queries = []
    for i in range(queries_per_run):
        queries.append(IOS_QUERIES[(q_idx + i) % len(IOS_QUERIES)])
    locations = FRANCE_LOCATIONS[l_idx % len(FRANCE_LOCATIONS)]
    sectors = DISCOVERY_SECTOR_BATCHES[s_idx % len(DISCOVERY_SECTOR_BATCHES)]

    state["query_index"] = (q_idx + queries_per_run) % len(IOS_QUERIES)
    state["location_index"] = (l_idx + 1) % len(FRANCE_LOCATIONS)
    state["sector_index"] = (s_idx + 1) % len(DISCOVERY_SECTOR_BATCHES)
    state["company_offset"] = c_off + 5
    state["bank_offset"] = b_off + 4
    _save(state)

    return {
        "queries": queries,
        "locations": locations,
        "sectors": sectors,
        "company_offset": c_off,
        "bank_offset": b_off,
        "rotation": state,
    }
