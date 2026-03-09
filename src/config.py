"""
Configuration management for the Web Scraper application.
"""
import json
import os
import platform
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Optional


def _default_chrome_exe() -> str:
    system = platform.system()
    if system == "Windows":
        candidates = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        ]
    elif system == "Darwin":
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        ]
    else:
        candidates = [
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium-browser",
        ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return ""


def _default_user_data_dir() -> str:
    system = platform.system()
    if system == "Windows":
        return os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\User Data")
    elif system == "Darwin":
        return os.path.expanduser("~/Library/Application Support/Google/Chrome")
    else:
        return os.path.expanduser("~/.config/google-chrome")


def _detect_profile_for_email(user_data_dir: str, email: str) -> str:
    """
    Scan Chrome profile directories looking for the one associated with the given email.
    Returns the profile directory name (e.g. 'Default', 'Profile 1', etc.) or 'Default'.
    """
    try:
        udd = Path(user_data_dir)
        if not udd.exists():
            return "Default"
        # Scan Local State for account info
        local_state_path = udd / "Local State"
        if local_state_path.exists():
            with open(local_state_path, encoding="utf-8", errors="ignore") as f:
                local_state = json.load(f)
            profile_info = (
                local_state.get("profile", {}).get("info_cache", {})
            )
            for profile_dir, info in profile_info.items():
                # Check gaia_name, user_name, or account emails
                user_name = info.get("user_name", "")
                gaia_name = info.get("gaia_name", "")
                if email.lower() in user_name.lower() or email.lower() in gaia_name.lower():
                    return profile_dir
                # Also check account list inside the profile
        # Fallback: scan individual Preferences files
        for profile_dir in udd.iterdir():
            if not profile_dir.is_dir():
                continue
            prefs_path = profile_dir / "Preferences"
            if not prefs_path.exists():
                continue
            try:
                with open(prefs_path, encoding="utf-8", errors="ignore") as f:
                    prefs = json.load(f)
                account_info = prefs.get("account_info", [])
                if isinstance(account_info, list):
                    for account in account_info:
                        if email.lower() in account.get("email", "").lower():
                            return profile_dir.name
                # Also check signin email
                signin = prefs.get("signin", {})
                if email.lower() in signin.get("allowed", "").lower():
                    return profile_dir.name
            except Exception:
                continue
    except Exception:
        pass
    return "Default"


TARGET_EMAIL = "tomtom2891@gmail.com"


@dataclass
class ChromeConfig:
    executable_path: str = field(default_factory=_default_chrome_exe)
    user_data_dir: str = field(default_factory=_default_user_data_dir)
    profile_directory: str = "Default"
    window_width: int = 1920
    window_height: int = 1080
    user_agent_override: str = ""

    def auto_detect_profile(self):
        """Try to auto-detect the Chrome profile for the target email."""
        detected = _detect_profile_for_email(self.user_data_dir, TARGET_EMAIL)
        if detected:
            self.profile_directory = detected
        return self.profile_directory


@dataclass
class ScraperConfig:
    output_dir: str = "output"
    targets_dir: str = "targets"
    capture_response_bodies: bool = False
    wait_after_load: float = 3.0
    page_timeout: int = 30000
    screenshot_viewport: bool = True
    screenshot_full_page: bool = True
    # 'disabled' | 'accept' | 'reject' | 'close'
    popup_handling: str = "close"
    network_idle_timeout: int = 5000
    proxy_server: str = ""
    log_public_ip: bool = False
    max_redirects: int = 10
    ssl_ignore_errors: bool = True


@dataclass
class AppConfig:
    chrome: ChromeConfig = field(default_factory=ChromeConfig)
    scraper: ScraperConfig = field(default_factory=ScraperConfig)

    def save(self, path: str = "config.json"):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)

    @classmethod
    def load(cls, path: str = "config.json") -> "AppConfig":
        if not os.path.exists(path):
            cfg = cls()
            # Auto-detect Chrome profile on first load
            cfg.chrome.auto_detect_profile()
            return cfg
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            config = cls()
            if "chrome" in data:
                chrome_data = data["chrome"]
                # Filter to only known fields
                valid_chrome_fields = {f for f in ChromeConfig.__dataclass_fields__}
                chrome_data = {k: v for k, v in chrome_data.items() if k in valid_chrome_fields}
                config.chrome = ChromeConfig(**chrome_data)
            if "scraper" in data:
                scraper_data = data["scraper"]
                valid_scraper_fields = {f for f in ScraperConfig.__dataclass_fields__}
                scraper_data = {k: v for k, v in scraper_data.items() if k in valid_scraper_fields}
                config.scraper = ScraperConfig(**scraper_data)
            return config
        except Exception:
            cfg = cls()
            cfg.chrome.auto_detect_profile()
            return cfg
