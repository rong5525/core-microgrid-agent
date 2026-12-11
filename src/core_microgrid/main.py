from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .db import Database
from .paths import app_root, ensure_runtime
from .server import build_state, serve
from .simulation import Scenario, simulate_day
from .community import CommunityScenario, simulate_community


def load_config(root: Path) -> dict:
    path = root / "config/app.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"host": "127.0.0.1", "port": 8765}


def self_check(root: Path) -> int:
    ensure_runtime(root)
    state = build_state(root, load_config(root))
    result = simulate_day(Scenario())["summary"]
    community = simulate_community(CommunityScenario(), state.registry.archetypes)["summary"]
    checks = {
        "database": state.db.path.exists(), "surrogate": bool(state.registry.bundle), "pattern_profile": bool(state.registry.profile),
        "physics_simulation": result["daily_grid_import_kwh"] >= 0 and result["unserved_energy_kwh"] >= 0,
        "community_surrogate": bool(state.registry.community_bundle),
        "community_physics": community["grid_import_kwh"] >= 0 and community["unserved_energy_kwh"] >= 0,
        "public_pattern_atlas": bool(state.registry.archetype_summary),
        "actual_simulink_policy_evidence": bool(state.registry.simulink_policy_evidence),
        "llm_optional": state.llm.status(),
    }
    print(json.dumps(checks, indent=2, ensure_ascii=False))
    return 0 if all(v for k, v in checks.items() if k not in ("llm_optional",)) else 1


def main() -> int:
    parser = argparse.ArgumentParser(prog="COREMicrogridAgent")
    parser.add_argument("--create-admin", action="store_true")
    parser.add_argument("--username", default=os.getenv("CORE_ADMIN_USERNAME", ""))
    parser.add_argument("--password", default=os.getenv("CORE_ADMIN_PASSWORD", ""))
    parser.add_argument("--self-check", action="store_true")
    args = parser.parse_args()
    root = app_root()
    ensure_runtime(root)
    if args.create_admin:
        if not args.username or not args.password:
            print("Provide --username and --password or CORE_ADMIN_USERNAME/CORE_ADMIN_PASSWORD.", file=sys.stderr)
            return 2
        Database(root / "runtime/app.db").bootstrap_admin(args.username, args.password)
        print(f"Administrator {args.username!r} created. Public setup is disabled.")
        return 0
    if args.self_check:
        return self_check(root)
    serve(root, load_config(root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

