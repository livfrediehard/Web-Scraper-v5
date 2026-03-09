# Chrome Web Scraper — Desktop HAR + Screenshot Tool

A production-ready Windows desktop application that captures websites using your real Google Chrome profile, generating HAR files and screenshots that closely mirror the Chrome DevTools "Export HAR" workflow.

---

## Features

| Feature | Details |
|---|---|
| **Real Chrome profile** | Uses your existing Chrome profile with cookies, extensions, login state |
| **HAR capture** | Dual-mode: Playwright built-in + CDP raw network events |
| **Screenshots** | Viewport + full-page PNG captures |
| **Consent detection** | Detects 8+ CMP platforms, captures banner screenshots |
| **Popup handling** | Accept / Reject / Close / Disabled modes |
| **CSV batch** | Reads all CSVs from `targets/` folder |
| **Dark theme GUI** | PySide6 desktop app with status log, progress bar |
| **Structured output** | Per-domain/timestamp folders with HAR, screenshots, metadata JSON |
| **VPN-ready** | Proxy server config field included in settings |

---

## Quick Start (Windows)

### 1. Install Python 3.11+

Download from [python.org](https://www.python.org/downloads/) — make sure to check **Add Python to PATH**.

### 2. Create virtual environment

```cmd
cd Web-Scraper-v5
python -m venv .venv
.venv\Scripts\activate
```

### 3. Install dependencies

```cmd
pip install -r requirements.txt
```

### 4. Install Playwright browser (Chrome)

```cmd
playwright install chrome
```

> **Note:** This installs a Playwright-managed Chrome. To use your *existing* Chrome installation, set the executable path in Settings.

### 5. Run the application

```cmd
python main.py
```

---

## Pointing to Your Chrome Profile (tomtom2891@gmail.com)

On first launch, the app auto-detects Chrome paths. To configure manually:

1. Click **⚙ Settings** in the toolbar
2. Go to the **Chrome Profile** tab
3. Set:

| Field | Typical Windows value |
|---|---|
| **Executable path** | `C:\Program Files\Google\Chrome\Application\chrome.exe` |
| **User Data Dir** | `C:\Users\<YourName>\AppData\Local\Google\Chrome\User Data` |
| **Profile directory** | `Default` or `Profile 1` (click **Auto-detect** to find it) |

### Finding your Chrome profile directory

1. Open Chrome, go to `chrome://version/`
2. Look at **Profile Path** — the last folder name (e.g., `Default`, `Profile 1`) is your profile directory

### Auto-detect button

The **Auto-detect** button in Settings scans your Chrome profiles looking for the account `tomtom2891@gmail.com` and sets the profile directory automatically.

> ⚠️ **Important:** Close Chrome before running the scraper. Chrome can only run one instance per profile at a time.

---

## Usage

### Loading targets

1. Place CSV files in the `targets/` folder (see format below)
2. Click **🔄 Reload Folder** to load them
3. Or click **📂 Load CSV** to pick a specific file

### Running

| Button | Action |
|---|---|
| **▶ Run All** | Runs all checked rows |
| **▶ Run Selected** | Runs highlighted rows only |
| **⏹ Stop** | Stops after current site finishes |

### Status indicators

| Status | Meaning |
|---|---|
| `Pending` | Not yet processed |
| `Running` | Currently scraping |
| `Success` | Completed without issues |
| `Consent Found` | Consent banner detected and captured |
| `Popup Handled` | Popup dismissed |
| `Failed` | Error occurred |

---

## CSV Format

```csv
domain,wait_time,screenshot_type,notes
example.com,3,both,Basic test
bbc.com,4,both,News site with cookie consent
https://custom.com/path,5,viewport,Custom URL with path
```

### Supported column names

| Purpose | Accepted names |
|---|---|
| URL/domain | `domain`, `url`, `site`, `homepage`, `website`, `target` |
| Wait time (seconds) | `wait_time`, `wait`, `delay` |
| Screenshot type | `screenshot_type`, `screenshot`, `capture` |
| VPN profile | `vpn_profile`, `vpn`, `proxy` |
| Notes | `notes`, `note`, `comment` |

- `wait_time`: seconds to wait after page load (overrides Settings value)
- `screenshot_type`: `viewport`, `full`, or `both`
- URLs without `https://` are auto-prefixed

---

## Output Structure

```
output/
  example.com/
    2026-03-09_103000/
      har/
        example.com.har          ← Playwright built-in HAR (primary)
        example.com_cdp.har      ← CDP supplemental HAR (raw network events)
      screenshots/
        homepage_viewport.png    ← Viewport screenshot
        homepage_full.png        ← Full-page screenshot
      consent/
        consent_banner.png       ← Screenshot BEFORE interaction
        consent_settings.png     ← Cookie settings panel (if opened)
        consent_text.txt         ← Extracted banner text + button labels
      logs/
        run.log                  ← Human-readable log
        run.jsonl                ← Structured JSON log (one entry per line)
        metadata.json            ← Full run metadata
```

### metadata.json fields

```json
{
  "domain": "example.com",
  "timestamp": "2026-03-09_103000",
  "input_url": "https://example.com",
  "final_url": "https://www.example.com/",
  "success": true,
  "error": null,
  "popup_actions": [...],
  "consent_results": {
    "status": "found",
    "banner_selector": "#cookie-banner",
    "cmp_detected": "OneTrust",
    "button_labels": ["Accept All", "Manage Preferences", "Reject All"],
    "screenshots": ["..."],
    "settings_opened": false
  },
  "har_path": "output/example.com/.../har/example.com.har",
  "screenshot_paths": {
    "viewport": "...",
    "full_page": "..."
  },
  "timing": {
    "navigation_seconds": 2.1,
    "total_seconds": 8.4
  },
  "public_ip": null
}
```

---

## HAR Fidelity vs Chrome DevTools Export

| Aspect | Chrome DevTools HAR | This Tool |
|---|---|---|
| Request headers | ✅ Full | ✅ Full (via CDP extra info) |
| Response headers | ✅ Full | ✅ Full (via CDP extra info) |
| Cookies | ✅ Full | ✅ Full |
| POST bodies | ✅ | ✅ |
| Response bodies | ✅ (when "Include content" selected) | ✅ (optional, toggle in Settings) |
| Timing (DNS/TCP/SSL/TTFB) | ✅ | ✅ (from CDP timing events) |
| Redirect chains | ✅ | ✅ |
| WebSocket frames | ✅ | ⚠️ Partial (events captured, frames not) |
| HTTP/2 push | ✅ | ⚠️ Partial |
| Service worker requests | ✅ | ⚠️ May miss some |
| Browser cache hits | ✅ | ✅ |

**Two HAR files are produced per run:**

1. `example.com.har` — Playwright's built-in HAR recorder (reliable, well-structured)
2. `example.com_cdp.har` — Raw CDP network events (more detail, supplemental)

For most analysis purposes, the Playwright HAR is the primary file. The CDP HAR provides supplemental timing and header data.

**Known limitation:** Because the scraper uses your real Chrome profile via `launch_persistent_context`, each site requires a fresh Chrome launch. This is by design — it ensures the session is clean and the HAR is complete for that site.

---

## Popup / Consent Handling

### Detection strategy

1. **Known CMP selectors** — CookieBot, OneTrust, TrustArc, Quantcast, Didomi, Usercentrics, etc.
2. **Text pattern matching** — Scans page text for consent keywords
3. **Iframe detection** — Checks consent iframe URLs and content
4. **Fixed overlay detection** — High z-index fixed/sticky elements

### Interaction modes (Settings → Popup/Consent tab)

| Mode | Behavior |
|---|---|
| `Close` (default) | Clicks Close/Dismiss/No thanks/Skip buttons |
| `Accept` | Clicks Accept/Agree/Allow buttons |
| `Reject` | Clicks Reject/Deny/Opt-out buttons |
| `Disabled` | No interaction — banner stays visible in screenshots |

### Evidence capture

Before any interaction, the tool:
1. Screenshots the consent banner element
2. Extracts all button labels
3. Saves the banner text to `consent_text.txt`
4. Optionally opens the cookie settings panel and screenshots it

---

## VPN / California IP — Future Integration

The networking layer is designed for VPN/proxy integration:

1. **Proxy field** (Settings → Network/VPN tab): Enter any HTTPS or SOCKS5 proxy
2. The proxy is passed to Chrome via `--proxy-server` launch arg
3. All browser traffic routes through the proxy

**Future roadmap:**
- VPN provider API integration (Mullvad, NordVPN, ExpressVPN)
- California region profile (CA geo-targeting)
- IP verification before each scrape
- Automatic VPN rotation between batches
- Authenticated proxy support

---

## Troubleshooting

### Chrome won't launch

- Close all Chrome windows before running
- Verify the User Data Dir path is correct (`chrome://version/` in Chrome → Profile Path)
- Check the executable path in Settings

### Profile not found / wrong account

- Run Settings → Chrome Profile → **Auto-detect**
- Or manually check `chrome://version/` for the Profile Path

### HAR file is empty or small

- Increase **Wait after load** in Settings (try 5-10s for slow sites)
- Increase **Network idle timeout** to 10000ms
- Some sites heavily use Service Workers — CDP HAR may be more complete

### Popup not handled

- Try switching popup mode to `Accept` or `Reject`
- Check `consent_text.txt` for the actual button labels found
- The consent detection patterns can be extended in `src/consent/consent_detector.py`

### SSL errors

- Enable **Ignore SSL certificate errors** in Settings → Scraper tab

---

## Project Structure

```
Web-Scraper-v5/
├── main.py                        # Entry point
├── requirements.txt
├── README.md
├── config.json                    # Auto-generated on first run
├── targets/
│   └── sample_targets.csv
├── output/                        # Created at runtime
└── src/
    ├── config.py                  # AppConfig, ChromeConfig, ScraperConfig
    ├── gui/
    │   ├── main_window.py         # Main application window
    │   ├── settings_dialog.py     # Settings dialog
    │   └── targets_table.py       # CSV targets table widget
    ├── browser/
    │   └── har_capture.py         # CDP-based HAR recorder
    ├── scraper/
    │   ├── site_scraper.py        # Per-site scraping logic
    │   └── scraper_worker.py      # QThread batch runner
    ├── popup/
    │   └── popup_handler.py       # Popup detection + dismissal
    ├── consent/
    │   └── consent_detector.py    # Consent banner detection + evidence
    ├── csv_ingestion/
    │   └── csv_reader.py          # CSV parsing
    ├── output/
    │   └── output_manager.py      # Output directory management
    └── logging_utils/
        └── logger.py              # Structured + human logging
```

---

## Development Notes

### Adding new consent banner patterns

Edit `src/consent/consent_detector.py`:

```python
# Add to CONSENT_TEXT_PATTERNS
CONSENT_TEXT_PATTERNS = [
    ...
    r"\byour\s*new\s*pattern\b",
]

# Add to CONSENT_SELECTORS
CONSENT_SELECTORS = [
    ...
    "#new-cmp-selector",
]
```

### Adding new popup button patterns

Edit `src/popup/popup_handler.py`:

```python
ACCEPT_PATTERNS = [
    ...
    r"\byour\s*new\s*accept\s*pattern\b",
]
```

### Extending CSV columns

Add new column aliases to `src/csv_ingestion/csv_reader.py` in the `*_COLUMNS` sets, then handle them in the `ScrapingTarget` dataclass.

---

## License

MIT License
