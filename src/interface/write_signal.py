from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from .signal_schema import Signal, validate_signal_json


def write_signal(payload: Dict[str, Any], output_dir: str) -> str:
    validate_signal_json(payload)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "signal.json"
    path.write_text(json.dumps(payload, indent=2))
    return str(path)

