"""
CSV ingestion module - reads and parses target CSV files.
"""
import csv
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse


@dataclass
class ScrapingTarget:
    """Represents a single scraping target parsed from CSV."""
    raw_value: str
    url: str
    domain: str
    wait_time: Optional[float] = None
    screenshot_type: Optional[str] = None  # 'viewport', 'full', 'both'
    vpn_profile: Optional[str] = None
    notes: Optional[str] = None
    row_index: int = 0

    # Runtime state (not from CSV)
    status: str = "pending"  # pending | running | success | failed | consent_found | popup_handled
    error_message: str = ""


def _normalize_url(value: str) -> str:
    """Normalize a raw domain/URL string to a full URL."""
    value = value.strip()
    if not value:
        return ""
    # If it already has a scheme, return as-is
    if value.startswith(("http://", "https://")):
        return value
    # Add https:// if it looks like a domain
    return "https://" + value


def _extract_domain(url: str) -> str:
    """Extract the hostname from a URL."""
    try:
        parsed = urlparse(url)
        domain = parsed.hostname or ""
        # Remove www. prefix for clean directory naming
        if domain.startswith("www."):
            domain = domain[4:]
        return domain
    except Exception:
        return url


# Recognized column name aliases
URL_COLUMNS = {"domain", "url", "site", "homepage", "website", "target"}
WAIT_COLUMNS = {"wait_time", "wait", "delay"}
SCREENSHOT_COLUMNS = {"screenshot_type", "screenshot", "capture"}
VPN_COLUMNS = {"vpn_profile", "vpn", "proxy"}
NOTES_COLUMNS = {"notes", "note", "comment", "comments"}


def _find_column(headers: List[str], aliases: set) -> Optional[int]:
    """Find the column index matching any alias (case-insensitive)."""
    for i, h in enumerate(headers):
        if h.strip().lower() in aliases:
            return i
    return None


def read_csv_file(filepath: str) -> List[ScrapingTarget]:
    """
    Read a CSV file and return a list of ScrapingTarget objects.
    Handles various column naming conventions.
    """
    targets = []
    filepath = Path(filepath)
    if not filepath.exists():
        raise FileNotFoundError(f"CSV file not found: {filepath}")

    with open(filepath, encoding="utf-8-sig", newline="") as f:
        # Try to detect dialect
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel

        reader = csv.reader(f, dialect)
        rows = list(reader)

    if not rows:
        return targets

    # Find header row
    headers = [h.strip().lower() for h in rows[0]]
    url_col = _find_column(headers, URL_COLUMNS)

    if url_col is None:
        # No header row - assume first column is URL
        data_rows = rows
        url_col = 0
        wait_col = None
        screenshot_col = None
        vpn_col = None
        notes_col = None
    else:
        data_rows = rows[1:]
        wait_col = _find_column(headers, WAIT_COLUMNS)
        screenshot_col = _find_column(headers, SCREENSHOT_COLUMNS)
        vpn_col = _find_column(headers, VPN_COLUMNS)
        notes_col = _find_column(headers, NOTES_COLUMNS)

    for i, row in enumerate(data_rows):
        if not row:
            continue
        raw_value = row[url_col].strip() if url_col < len(row) else ""
        if not raw_value or raw_value.startswith("#"):
            continue

        url = _normalize_url(raw_value)
        domain = _extract_domain(url)
        if not domain:
            continue

        wait_time = None
        if wait_col is not None and wait_col < len(row):
            try:
                wait_time = float(row[wait_col].strip())
            except (ValueError, AttributeError):
                pass

        screenshot_type = None
        if screenshot_col is not None and screenshot_col < len(row):
            screenshot_type = row[screenshot_col].strip() or None

        vpn_profile = None
        if vpn_col is not None and vpn_col < len(row):
            vpn_profile = row[vpn_col].strip() or None

        notes = None
        if notes_col is not None and notes_col < len(row):
            notes = row[notes_col].strip() or None

        targets.append(
            ScrapingTarget(
                raw_value=raw_value,
                url=url,
                domain=domain,
                wait_time=wait_time,
                screenshot_type=screenshot_type,
                vpn_profile=vpn_profile,
                notes=notes,
                row_index=i,
            )
        )

    return targets


def read_targets_folder(folder: str) -> List[ScrapingTarget]:
    """
    Read all CSV files from the targets folder and merge the results.
    """
    folder = Path(folder)
    if not folder.exists():
        folder.mkdir(parents=True, exist_ok=True)
        return []

    targets = []
    for csv_file in sorted(folder.glob("*.csv")):
        try:
            file_targets = read_csv_file(str(csv_file))
            targets.extend(file_targets)
        except Exception as e:
            # Log but continue
            print(f"Warning: Could not read {csv_file}: {e}")

    return targets
