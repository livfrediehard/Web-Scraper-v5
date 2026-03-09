"""
Output manager - handles directory creation, metadata, and file paths.
"""
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


class OutputManager:
    """
    Manages the output directory structure for a single scraping run.

    Structure:
        output/
          example.com/
            2026-03-09_103000/
              har/
                example.com.har
              screenshots/
                homepage_viewport.png
                homepage_full.png
              consent/
                consent_banner.png
                consent_settings.png
              logs/
                run.log
                run.jsonl
                metadata.json
    """

    def __init__(self, base_output_dir: str, domain: str, timestamp: Optional[str] = None):
        self.base_output_dir = Path(base_output_dir)
        self.domain = domain
        self.timestamp = timestamp or datetime.now().strftime("%Y-%m-%d_%H%M%S")

        self.run_dir = self.base_output_dir / domain / self.timestamp
        self.har_dir = self.run_dir / "har"
        self.screenshots_dir = self.run_dir / "screenshots"
        self.consent_dir = self.run_dir / "consent"
        self.logs_dir = self.run_dir / "logs"

        # Metadata accumulator
        self._metadata: Dict[str, Any] = {
            "domain": domain,
            "timestamp": self.timestamp,
            "input_url": "",
            "final_url": "",
            "success": False,
            "error": None,
            "popup_actions": [],
            "consent_results": {},
            "har_path": None,
            "screenshot_paths": {},
            "timing": {},
            "public_ip": None,
        }

    def create_dirs(self):
        """Create all output subdirectories."""
        for d in [self.har_dir, self.screenshots_dir, self.consent_dir, self.logs_dir]:
            d.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ paths

    def har_path(self) -> Path:
        return self.har_dir / f"{self.domain}.har"

    def viewport_screenshot_path(self) -> Path:
        return self.screenshots_dir / "homepage_viewport.png"

    def full_screenshot_path(self) -> Path:
        return self.screenshots_dir / "homepage_full.png"

    def consent_banner_path(self, suffix: str = "") -> Path:
        name = f"consent_banner{suffix}.png"
        return self.consent_dir / name

    def consent_settings_path(self) -> Path:
        return self.consent_dir / "consent_settings.png"

    def consent_text_path(self) -> Path:
        return self.consent_dir / "consent_text.txt"

    def metadata_path(self) -> Path:
        return self.logs_dir / "metadata.json"

    def run_log_path(self) -> Path:
        return self.logs_dir / "run.log"

    def run_jsonl_path(self) -> Path:
        return self.logs_dir / "run.jsonl"

    # ---------------------------------------------------------------- metadata

    def set_input_url(self, url: str):
        self._metadata["input_url"] = url

    def set_final_url(self, url: str):
        self._metadata["final_url"] = url

    def set_success(self, success: bool):
        self._metadata["success"] = success

    def set_error(self, error: str):
        self._metadata["error"] = error

    def add_popup_action(self, action: Dict[str, Any]):
        self._metadata["popup_actions"].append(action)

    def set_consent_results(self, results: Dict[str, Any]):
        self._metadata["consent_results"] = results

    def set_timing(self, key: str, value: float):
        self._metadata["timing"][key] = value

    def set_public_ip(self, ip: str):
        self._metadata["public_ip"] = ip

    def record_har_saved(self, path: Path):
        self._metadata["har_path"] = str(path)

    def record_screenshot(self, name: str, path: Path):
        self._metadata["screenshot_paths"][name] = str(path)

    def save_metadata(self):
        """Persist the metadata JSON file."""
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        with open(self.metadata_path(), "w", encoding="utf-8") as f:
            json.dump(self._metadata, f, indent=2, ensure_ascii=False, default=str)

    def get_metadata(self) -> Dict[str, Any]:
        return dict(self._metadata)
