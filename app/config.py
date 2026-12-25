"""LabelPrint persistent configuration and settings management."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
VERSION_FILE = BASE_DIR / "VERSION"
APP_VERSION = VERSION_FILE.read_text(encoding="utf-8").strip() if VERSION_FILE.exists() else "1.0.0"

DEFAULT_CONFIG_PATH = Path(os.environ.get("LABELPRINT_CONFIG_PATH", "/data/config.json"))


class CropProfile(BaseModel):
    """Saved custom crop preset with normalized coordinates (0.0 to 1.0)."""

    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    name: str = Field(..., min_length=1, max_length=60)
    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)
    width: float = Field(..., gt=0.0, le=1.0)
    height: float = Field(..., gt=0.0, le=1.0)
    rotation: Literal[0, 90, 180, 270] = 0


class AppSettings(BaseModel):
    """Application settings persisted in JSON."""

    zebra_ip: str = Field(default_factory=lambda: os.environ.get("ZEBRA_IP", "192.168.1.100"))
    zebra_port: int = Field(
        default_factory=lambda: int(os.environ.get("ZEBRA_PORT", "9100")),
        ge=1,
        le=65535,
    )
    dpi: Literal[203, 300] = Field(
        default_factory=lambda: 300 if os.environ.get("ZEBRA_DPI") == "300" else 203
    )
    print_method: Literal["zpl", "cups"] = Field(
        default_factory=lambda: "cups" if os.environ.get("PRINT_METHOD") == "cups" else "zpl"
    )
    cups_printer: str = Field(
        default_factory=lambda: os.environ.get("CUPS_PRINTER", "Zebra_LP2844")
    )
    default_threshold: int = Field(
        default_factory=lambda: int(os.environ.get("DEFAULT_THRESHOLD", "150")),
        ge=40,
        le=220,
    )
    default_bw_mode: Literal["threshold", "dither"] = "threshold"
    fit_mode: Literal["contain", "stretch"] = "contain"
    custom_profiles: list[CropProfile] = Field(default_factory=list)


def get_config_path() -> Path:
    """Resolve the active config file path, allowing runtime override via env var."""
    return Path(os.environ.get("LABELPRINT_CONFIG_PATH", str(DEFAULT_CONFIG_PATH)))


def load_settings() -> AppSettings:
    """Load settings from JSON file or return defaults seeded from environment."""
    config_path = get_config_path()
    if config_path.exists():
        try:
            raw = json.loads(config_path.read_text(encoding="utf-8"))
            return AppSettings.model_validate(raw)
        except Exception:
            # Fall back to defaults if config file is corrupted
            return AppSettings()
    return AppSettings()


def save_settings(settings: AppSettings) -> AppSettings:
    """Persist settings atomically to JSON file."""
    config_path = get_config_path()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = config_path.with_suffix(".tmp")
    tmp_path.write_text(
        settings.model_dump_json(indent=2),
        encoding="utf-8",
    )
    os.replace(tmp_path, config_path)
    return settings
