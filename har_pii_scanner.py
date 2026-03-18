#!/usr/bin/env python3
"""
HAR File PII Scanner
Scans HAR files (including in subfolders) for JWT tokens and extracts PII:
- Email addresses
- Names
- Phone numbers
Results are output to a timestamped CSV in the reports/ folder.
"""

import os
import sys
import json
import base64
import re
import csv
import glob
from datetime import datetime
from pathlib import Path

# Default directory to scan
DEFAULT_HAR_DIR = r"T:\Testing Sessions\Deathstar-Sessions"
REPORTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")

# Regex patterns
EMAIL_PATTERN = re.compile(r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}', re.IGNORECASE)
PHONE_PATTERN = re.compile(
    r'(?:\+?1[-.\s]?)?'                     # optional country code
    r'(?:\(?\d{3}\)?[-.\s]?)'               # area code
    r'\d{3}[-.\s]?\d{4}'                    # number
    r'(?!\d)'                                # not followed by more digits
)
# JWT pattern: three base64url segments separated by dots
JWT_PATTERN = re.compile(r'eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+')

# Common JWT claim keys that may contain names
NAME_KEYS = [
    'name', 'given_name', 'family_name', 'first_name', 'last_name',
    'full_name', 'displayName', 'display_name', 'preferred_username',
    'nickname', 'user_name', 'username', 'providerId',
]

# Keys that often hold email addresses
EMAIL_KEYS = [
    'email', 'e-mail', 'mail', 'emailAddress', 'email_address',
    'providerId', 'upn', 'preferred_username',
]


def decode_jwt_payload(token: str) -> dict | None:
    """Decode the payload (second segment) of a JWT without verification."""
    parts = token.split('.')
    if len(parts) != 3:
        return None
    try:
        payload = parts[1]
        # Add padding
        padding = 4 - len(payload) % 4
        if padding != 4:
            payload += '=' * padding
        decoded = base64.urlsafe_b64decode(payload)
        return json.loads(decoded)
    except Exception:
        return None


def extract_pii_from_claims(claims: dict) -> list[dict]:
    """Extract PII fields from JWT claims. Returns list of PII findings."""
    findings = []

    def search_value(value, path=""):
        """Recursively search values for PII."""
        if isinstance(value, dict):
            for k, v in value.items():
                search_value(v, f"{path}.{k}" if path else k)
        elif isinstance(value, list):
            for i, item in enumerate(value):
                search_value(item, f"{path}[{i}]")
        elif isinstance(value, str):
            # Check for emails
            emails = EMAIL_PATTERN.findall(value)
            for email in emails:
                findings.append({
                    'pii_type': 'email',
                    'value': email,
                    'claim_key': path,
                })

            # Check for phone numbers
            phones = PHONE_PATTERN.findall(value)
            for phone in phones:
                cleaned = phone.strip()
                if len(re.sub(r'\D', '', cleaned)) >= 10:
                    findings.append({
                        'pii_type': 'phone',
                        'value': cleaned,
                        'claim_key': path,
                    })

            # Check name-bearing keys
            key_lower = path.split('.')[-1].lower() if path else ""
            for nk in NAME_KEYS:
                if nk.lower() == key_lower:
                    # Only treat as name if it looks like a name (not an email or URL)
                    if not EMAIL_PATTERN.match(value) and '://' not in value:
                        findings.append({
                            'pii_type': 'name',
                            'value': value,
                            'claim_key': path,
                        })
                    break

    search_value(claims)
    return findings


def extract_pii_from_text(text: str) -> list[dict]:
    """Extract PII directly from raw text (non-token context)."""
    findings = []

    for email in EMAIL_PATTERN.findall(text):
        findings.append({
            'pii_type': 'email',
            'value': email,
            'claim_key': 'raw_text',
        })

    for phone in PHONE_PATTERN.findall(text):
        cleaned = phone.strip()
        if len(re.sub(r'\D', '', cleaned)) >= 10:
            findings.append({
                'pii_type': 'phone',
                'value': cleaned,
                'claim_key': 'raw_text',
            })

    return findings


def scan_har_file(filepath: str) -> list[dict]:
    """Scan a single HAR file for JWTs and extract PII."""
    results = []

    try:
        with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
            content = f.read()
    except Exception as e:
        print(f"  [ERROR] Could not read {filepath}: {e}")
        return results

    # Try to parse as JSON first for structured scanning
    har_data = None
    try:
        har_data = json.loads(content)
    except json.JSONDecodeError:
        pass

    # Find all JWTs in the raw content
    tokens = set(JWT_PATTERN.findall(content))
    print(f"  Found {len(tokens)} JWT token(s)")

    seen_values = set()

    for token in tokens:
        claims = decode_jwt_payload(token)
        if not claims:
            continue

        pii_items = extract_pii_from_claims(claims)
        for item in pii_items:
            dedup_key = (item['pii_type'], item['value'])
            if dedup_key not in seen_values:
                seen_values.add(dedup_key)
                results.append({
                    'file': filepath,
                    'source': 'jwt_token',
                    'pii_type': item['pii_type'],
                    'value': item['value'],
                    'claim_key': item['claim_key'],
                    'token_preview': token[:50] + '...',
                })

    # Also scan raw text of request/response bodies for emails and phones
    raw_pii = extract_pii_from_text(content)
    for item in raw_pii:
        dedup_key = (item['pii_type'], item['value'])
        if dedup_key not in seen_values:
            seen_values.add(dedup_key)
            results.append({
                'file': filepath,
                'source': 'raw_text',
                'pii_type': item['pii_type'],
                'value': item['value'],
                'claim_key': item['claim_key'],
                'token_preview': '',
            })

    return results


def scan_directory(har_dir: str) -> list[dict]:
    """Recursively scan a directory for HAR files and extract PII."""
    all_results = []
    har_files = list(Path(har_dir).rglob('*.har'))

    if not har_files:
        print(f"No .har files found in {har_dir}")
        return all_results

    print(f"Found {len(har_files)} HAR file(s) in {har_dir}\n")

    for har_file in har_files:
        filepath = str(har_file)
        print(f"Scanning: {filepath}")
        results = scan_har_file(filepath)
        all_results.extend(results)
        if results:
            print(f"  -> {len(results)} PII item(s) found")
        else:
            print(f"  -> No PII found")

    return all_results


def write_csv_report(results: list[dict]) -> str:
    """Write results to a timestamped CSV in the reports folder."""
    os.makedirs(REPORTS_DIR, exist_ok=True)

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"pii_scan_{timestamp}.csv"
    filepath = os.path.join(REPORTS_DIR, filename)

    fieldnames = ['file', 'source', 'pii_type', 'value', 'claim_key', 'token_preview', 'scan_timestamp']

    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        scan_ts = datetime.now().isoformat()
        for row in results:
            row['scan_timestamp'] = scan_ts
            writer.writerow(row)

    return filepath


def main():
    har_dir = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_HAR_DIR

    if not os.path.isdir(har_dir):
        print(f"Error: Directory not found: {har_dir}")
        print(f"Usage: python {sys.argv[0]} [path_to_har_directory]")
        sys.exit(1)

    print(f"HAR PII Scanner")
    print(f"================")
    print(f"Scanning: {har_dir}")
    print(f"Looking for: emails, names, phone numbers")
    print()

    results = scan_directory(har_dir)

    print(f"\n{'='*50}")
    print(f"Total PII items found: {len(results)}")

    if results:
        report_path = write_csv_report(results)
        print(f"Report saved to: {report_path}")

        # Print summary by type
        from collections import Counter
        type_counts = Counter(r['pii_type'] for r in results)
        print(f"\nBreakdown:")
        for pii_type, count in type_counts.most_common():
            print(f"  {pii_type}: {count}")
    else:
        print("No PII found. No report generated.")


if __name__ == '__main__':
    main()
