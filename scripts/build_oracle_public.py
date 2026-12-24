"""Build the public Oracle payload for the static site.

This script only emits derived/public-facing summaries. It does not publish
the private rankings CSV or player-level valuation inputs.
"""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path


SITE_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = SITE_ROOT / "data"
BOT_ROOT = SITE_ROOT.parent
RANKINGS_CSV = BOT_ROOT / "data" / "rankings_latest.csv"
BUILD_API_VERSION = 2


def load_json(name: str, data_dir: Path = DEFAULT_DATA_DIR) -> dict:
    return json.loads((data_dir / name).read_text(encoding="utf-8"))


def _csv_hash(path: Path | None = None) -> str | None:
    try:
        return hashlib.md5((path or RANKINGS_CSV).read_bytes()).hexdigest()
    except FileNotFoundError:
        return None


def load_oracle_anchor(data_dir: Path = DEFAULT_DATA_DIR) -> dict:
    try:
        return json.loads((data_dir / "oracle_anchor.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_oracle_anchor(teams: list[dict], data_dir: Path = DEFAULT_DATA_DIR, *, captured_at: str | None = None, rankings_csv: Path | None = None) -> None:
    anchor = {
        "captured_at": captured_at or datetime.now(timezone.utc).isoformat(),
        "rankings_csv_hash": _csv_hash(rankings_csv),
        "teams": [
            {"team": t["team"], "total_value": t["total_value"], "avg_age": t["avg_age"]}
            for t in teams
        ],
    }
    (data_dir / "oracle_anchor.json").write_text(json.dumps(anchor, indent=2) + "\n", encoding="utf-8")


def load_public_payload_anchor(output_path: Path) -> dict:
    try:
        payload = json.loads(output_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

    teams = []
    for row in payload.get("teams", []):
        team = row.get("team")
        total_value = row.get("total_value")
        avg_age = row.get("avg_age")
        if team is None or total_value is None or avg_age is None:
            continue
        teams.append({"team": team, "total_value": total_value, "avg_age": avg_age})
    if not teams:
        return {}
    return {
        "captured_at": payload.get("generated_at") or payload.get("generated"),
        "rankings_csv_hash": None,
        "teams": teams,
    }


def _should_update_anchor(anchor: dict, rankings_csv: Path | None = None) -> bool:
    return anchor.get("rankings_csv_hash") != _csv_hash(rankings_csv)


def _has_usable_scatter_move(move: dict | None) -> bool:
    return bool(
        move
        and move.get("previous_avg_age") is not None
        and move.get("previous_total_value") is not None
    )


def load_team_registry(data_dir: Path = DEFAULT_DATA_DIR) -> tuple[dict[str, str], dict[str, str]]:
    data = load_json("team_registry.json", data_dir)
    alias_to_display: dict[str, str] = {}
    display_to_key: dict[str, str] = {}
    for row in data.get("teams", []):
        display_name = row["display_name"]
        if not display_name.strip() or not row["team_key"].strip() or display_name in display_to_key:
            raise ValueError("Missing or duplicate franchise in team registry")
        display_to_key[display_name] = row["team_key"]
        for alias in (display_name, row["team_key"], *row.get("aliases", [])):
            key = alias.strip().casefold()
            if alias_to_display.setdefault(key, display_name) != display_name:
                raise ValueError("Ambiguous franchise alias in team registry")
    return alias_to_display, display_to_key


def load_live_team_values(alias_to_display: dict[str, str], display_to_key: dict[str, str], rankings_csv: Path | None = None) -> dict[str, dict]:
    rankings_csv = rankings_csv or RANKINGS_CSV
    if not rankings_csv.exists():
        raise FileNotFoundError(f"rankings_latest.csv not found at {rankings_csv}")

    accum: dict[str, dict] = {
        display_name: {"total_value": 0.0, "mlb_value": 0.0, "ages": []}
        for display_name in display_to_key
    }

    with rankings_csv.open(newline="", encoding="utf-8") as handle:
        rows = csv.DictReader(handle)
        for row in rows:
            owner = (row.get("Owned By") or "").strip()
            if not owner:
                continue
            level = (row.get("Level") or "").strip().upper()
            if level == "PICK":
                continue
            team_name = alias_to_display.get(owner.casefold())
            if not team_name:
                raise ValueError("Unrecognized owner in weekly player rankings")
            try:
                score = float(row.get("Score"))
            except (TypeError, ValueError):
                raise ValueError("Missing or invalid roster value in weekly player rankings") from None
            if not isfinite(score):
                raise ValueError("Non-finite roster value in weekly player rankings")
            positions = (row.get("Positions") or "").strip()
            is_mlb = level == "MLB" and bool(positions)

            accum[team_name]["total_value"] += score
            if is_mlb:
                accum[team_name]["mlb_value"] += score
                try:
                    age = float(row.get("Age") or 0)
                except (TypeError, ValueError):
                    age = 0.0
                if age > 0:
                    accum[team_name]["ages"].append(age)

    ranked = sorted(
        accum.items(),
        key=lambda item: (-item[1]["total_value"], item[0]),
    )

    result: dict[str, dict] = {}
    for idx, (team_name, values) in enumerate(ranked, start=1):
        total_value = round(values["total_value"], 1)
        mlb_value = round(values["mlb_value"], 1)
        avg_age = round(sum(values["ages"]) / len(values["ages"]), 1) if values["ages"] else 0.0
        if not all(map(isfinite, (total_value, mlb_value, avg_age))) or total_value <= 0 or avg_age <= 0:
            raise ValueError("Incomplete roster values for a registered team")
        result[team_name] = {
            "oracle_rank": idx,
            "total_value": total_value,
            "mlb_value": mlb_value,
            "farm_value": round(total_value - mlb_value, 1),
            "avg_age": avg_age,
        }
    return result


def derive_scatter_move(team: dict, previous_row: dict | None) -> dict:
    current_age = team["avg_age"]
    current_value = team["total_value"]
    previous_age = previous_row.get("avg_age") if previous_row else None
    previous_value = previous_row.get("total_value") if previous_row else None
    age_delta = round(current_age - previous_age, 2) if previous_age is not None else None
    value_delta = round(current_value - previous_value, 1) if previous_value is not None else None

    return {
        "previous_avg_age": previous_age,
        "previous_total_value": previous_value,
        "age_delta": age_delta,
        "value_delta": value_delta,
    }


def export_oracle_public(site_root: Path = SITE_ROOT, output_path: Path | None = None, *, source_data: Path | None = None) -> dict:
    data_dir = site_root / "data"
    output = output_path or (data_dir / "oracle_public.json")
    output.parent.mkdir(parents=True, exist_ok=True)

    standings = load_json("standings.json", data_dir)
    anchor = load_oracle_anchor(data_dir)
    if not anchor.get("teams"):
        anchor = load_public_payload_anchor(output)
    rankings_csv = source_data / "rankings_latest.csv" if source_data else RANKINGS_CSV
    alias_to_display, _display_to_key = load_team_registry(data_dir)
    value_input = load_live_team_values(alias_to_display, _display_to_key, rankings_csv)

    standings_by_team = {}
    for row in standings["teams"]:
        team = alias_to_display.get(row["team"].strip().casefold())
        if not team or team in standings_by_team:
            raise ValueError("Unknown or duplicate franchise in standings")
        standings_by_team[team] = row
    if not standings_by_team or standings_by_team.keys() != value_input.keys():
        raise ValueError("Incomplete standings for registered franchises")
    ranks = [row.get("rank") for row in standings_by_team.values()]
    if any(type(n) is not int for n in ranks) or sorted(ranks) != list(range(1, len(ranks) + 1)):
        raise ValueError("Invalid standings ranks for registered franchises")
    anchor_by_team = {
        alias_to_display.get(row["team"].strip().casefold()): row
        for row in anchor.get("teams", [])
    }
    snapshot = standings["generated"]
    season = int(snapshot[:4])
    teams: list[dict] = []
    for team_name, raw in sorted(value_input.items(), key=lambda item: item[1]["oracle_rank"]):
        standings_row = standings_by_team[team_name]

        team = {
            "team": team_name,
            "oracle_rank": raw["oracle_rank"],
            "standings_rank": standings_row["rank"],
            "total_value": raw["total_value"],
            "mlb_value": raw["mlb_value"],
            "farm_value": raw["farm_value"],
            "avg_age": raw["avg_age"],
            "farm_share": round(raw["farm_value"] / raw["total_value"], 4),
        }
        team["scatter_move"] = derive_scatter_move(team, anchor_by_team.get(team_name))
        teams.append(team)

    payload = {
        "generated": standings.get("generated"),
        "generated_at": standings.get("generated_at"),
        "season": season,
        "season_label": f"{season} Season",
        "week": standings.get("week"),
        "snapshot_date": snapshot,
        "sources": {
            "standings": standings.get("generated_at") or standings.get("generated"),
            "oracle_values": "data/rankings_latest.csv",
        },
        "notes": {
            "privacy": "Private rankings CSV remains unpublished. This payload contains only derived/public summaries.",
            "rosters": "Player values use weekly rankings and exclude draft picks.",
        },
        "teams": teams,
    }

    # When the rankings CSV hasn't changed this run, the anchor already holds
    # the current week's values (set on the first rankings run), so
    # derive_scatter_move returns zero deltas.  Preserve the scatter_move that
    # was computed on the actual rankings run instead of overwriting with zeros.
    if not _should_update_anchor(anchor, rankings_csv) and output.exists():
        try:
            old_payload = json.loads(output.read_text(encoding="utf-8"))
            previous = {t["team"]: t.get("scatter_move") for t in old_payload.get("teams", [])}
            for t in teams:
                move = previous.get(t["team"])
                if _has_usable_scatter_move(move):
                    t["scatter_move"] = derive_scatter_move(t, {
                        "avg_age": move["previous_avg_age"],
                        "total_value": move["previous_total_value"],
                    })
        except (json.JSONDecodeError, KeyError):
            pass

    output.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    if _should_update_anchor(anchor, rankings_csv):
        save_oracle_anchor(teams, data_dir, captured_at=payload.get("generated_at"), rankings_csv=rankings_csv)

    return payload


def main() -> None:
    export_oracle_public()


if __name__ == "__main__":
    main()
