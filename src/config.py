from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _load_dotenv_if_available() -> None:
    """Load .env from project root/current working directory when python-dotenv is installed."""
    try:
        from dotenv import load_dotenv  # type: ignore
    except Exception:
        return
    # Load .env if present; do not override already-exported env vars.
    load_dotenv(override=False)


def load_config(config_path: str | Path = "config/app.json") -> dict[str, Any]:
    """Load app config from JSON (default) or YAML if available."""
    _load_dotenv_if_available()
    path = Path(config_path)
    if not path.exists():
        # Convenience fallback when default json/yaml name differs.
        alt_json = Path("config/app.json")
        alt_yaml = Path("config/app.yaml")
        if path.suffix == ".json" and alt_yaml.exists():
            path = alt_yaml
        elif path.suffix in {".yaml", ".yml"} and alt_json.exists():
            path = alt_json
        else:
            raise FileNotFoundError(f"Config file not found: {config_path}")

    if path.suffix.lower() == ".json":
        config = json.loads(path.read_text(encoding="utf-8"))
    elif path.suffix.lower() in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                "YAML config requires PyYAML. Install dependencies or use config/app.json."
            ) from exc
        with path.open("r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
    else:
        raise ValueError(f"Unsupported config format: {path.suffix}")

    if not isinstance(config, dict):
        raise ValueError("Invalid config format: expected a mapping/object")
    return config
