"""
Consent banner detector and evidence capture module.

Specifically detects cookie consent UIs and captures evidence:
- Screenshots of consent banners before interaction
- Cookie settings panel screenshots
- Text content extraction
- Button label enumeration
"""
import asyncio
import re
from pathlib import Path
from typing import Any, Dict, List, Optional


# -------------------------------------------------------------------------
# Detection keyword patterns
# -------------------------------------------------------------------------

CONSENT_TEXT_PATTERNS = [
    r"\baccept\b",
    r"\breject\b",
    r"\bcookie[s]?\b",
    r"\bmanage\s*preferences\b",
    r"\bprivacy\s*choices?\b",
    r"\btracking\b",
    r"\byour\s*privacy\b",
    r"\bconsent\b",
    r"\bgdpr\b",
    r"\bccpa\b",
    r"\bpersonal\s*data\b",
    r"\bdata\s*protection\b",
    r"\bwe\s*use\s*cookies\b",
    r"\bthis\s*site\s*uses?\s*cookies\b",
    r"\bcookies?\s*on\s*this\s*(site|website)\b",
    r"\bprivacy\s*notice\b",
    r"\bprivacy\s*policy\b",
]

SETTINGS_BUTTON_PATTERNS = [
    r"\bmanage\s*(preferences|cookies|settings|consent|options)\b",
    r"\bcookie\s*settings\b",
    r"\bprivacy\s*(settings|preferences|choices|center|manager)\b",
    r"\bcustomize\b",
    r"\bconfigure\b",
    r"\bmore\s*(info|options|details)\b",
    r"\blearn\s*more\b",
    r"\bpreferences\b",
]

# Known consent CMP selectors
CONSENT_SELECTORS = [
    # CookieBot
    "#CybotCookiebotDialog",
    # OneTrust
    "#onetrust-banner-sdk",
    "#onetrust-pc-sdk",
    # TrustArc
    "#truste-consent-track",
    ".truste_overlay",
    # Quantcast
    ".qc-cmp2-container",
    "[class*='qc-cmp']",
    # Didomi
    "#didomi-popup",
    "#didomi-notice",
    ".didomi-popup-container",
    # Usercentrics
    "[data-testid='uc-default-wall']",
    "uc-privacy-wall",
    # Cookielaw
    "#cookielaw-info-bar",
    ".cc-window",
    # Generic
    "[class*='cookie-banner']",
    "[class*='cookie-consent']",
    "[class*='cookie-notice']",
    "[class*='gdpr-banner']",
    "[class*='consent-banner']",
    "[class*='privacy-banner']",
    "[id*='cookie-banner']",
    "[id*='cookie-consent']",
    "[id*='gdpr']",
    "[id*='consent']",
    "[class*='cookie-bar']",
    "[id*='cookie-bar']",
    # Age verification
    "[class*='age-gate']",
    "[id*='age-gate']",
    "[class*='age-verification']",
]


def _matches_any(text: str, patterns: List[str]) -> bool:
    for pattern in patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return True
    return False


class ConsentDetector:
    """
    Detects cookie consent banners, captures evidence screenshots,
    and optionally navigates into cookie settings panels.
    """

    def __init__(self, page, output_dir: Path, logger=None):
        self._page = page
        self._output_dir = output_dir
        self._logger = logger
        self._results: Dict[str, Any] = {
            "status": "not_found",  # not_found | found | iframe_consent | settings_opened
            "banner_selector": None,
            "banner_text": "",
            "button_labels": [],
            "screenshots": [],
            "settings_opened": False,
            "in_iframe": False,
            "cmp_detected": None,
        }

    def _log(self, message: str):
        if self._logger:
            self._logger.info(f"[ConsentDetector] {message}")

    def get_results(self) -> Dict[str, Any]:
        return dict(self._results)

    async def detect_and_capture(self) -> Dict[str, Any]:
        """
        Main entry point: detect consent banner and capture evidence.
        Returns results dict.
        """
        self._log("Starting consent banner detection...")

        # 1. Try known selectors
        banner_element = await self._find_by_selectors()
        if banner_element:
            await self._capture_evidence(banner_element, source="selector")
            return self._results

        # 2. Try text-based detection
        banner_element = await self._find_by_text()
        if banner_element:
            await self._capture_evidence(banner_element, source="text_match")
            return self._results

        # 3. Try iframes
        iframe_found = await self._check_iframes()
        if iframe_found:
            return self._results

        # 4. Check for high z-index overlays with consent keywords
        await self._check_overlays()

        self._log(f"Detection complete: {self._results['status']}")
        return self._results

    async def _find_by_selectors(self) -> Optional[Any]:
        """Try known CSS selectors to find consent banner."""
        for selector in CONSENT_SELECTORS:
            try:
                element = await self._page.query_selector(selector)
                if element:
                    is_visible = await element.is_visible()
                    if is_visible:
                        self._log(f"Found consent banner via selector: {selector}")
                        self._results["banner_selector"] = selector
                        # Detect which CMP
                        if "cybotcookiebot" in selector.lower() or "CybotCookiebot" in selector:
                            self._results["cmp_detected"] = "CookieBot"
                        elif "onetrust" in selector.lower():
                            self._results["cmp_detected"] = "OneTrust"
                        elif "truste" in selector.lower():
                            self._results["cmp_detected"] = "TrustArc"
                        elif "qc-cmp" in selector.lower():
                            self._results["cmp_detected"] = "Quantcast"
                        elif "didomi" in selector.lower():
                            self._results["cmp_detected"] = "Didomi"
                        return element
            except Exception:
                continue
        return None

    async def _find_by_text(self) -> Optional[Any]:
        """Find consent banner by scanning page text content."""
        try:
            # Get all visible elements with substantial text
            result = await self._page.evaluate("""
                () => {
                    const elements = document.querySelectorAll(
                        'div[class], section[class], aside, dialog, [role="dialog"], ' +
                        '[role="alertdialog"], [aria-label*="cookie" i], [aria-label*="consent" i], ' +
                        '[aria-label*="privacy" i]'
                    );
                    const candidates = [];
                    for (const el of elements) {
                        const text = el.innerText || '';
                        if (text.length > 20 && text.length < 5000) {
                            const style = window.getComputedStyle(el);
                            if (style.display !== 'none' && style.visibility !== 'hidden') {
                                const rect = el.getBoundingClientRect();
                                if (rect.width > 100 && rect.height > 30) {
                                    candidates.push({
                                        selector: el.tagName + (el.id ? '#' + el.id : '') +
                                                  (el.className ? '.' + el.className.split(' ')[0] : ''),
                                        text: text.substring(0, 500),
                                        zIndex: parseInt(style.zIndex) || 0,
                                    });
                                }
                            }
                        }
                    }
                    return candidates.slice(0, 20);
                }
            """)

            if result:
                for candidate in result:
                    if _matches_any(candidate.get("text", ""), CONSENT_TEXT_PATTERNS):
                        self._log(f"Found consent banner via text match: {candidate['selector']}")
                        self._results["banner_selector"] = candidate["selector"]
                        self._results["banner_text"] = candidate["text"][:1000]
                        # Try to get the actual element
                        try:
                            element = await self._page.query_selector(
                                candidate["selector"].split(".")[0]
                            )
                            return element
                        except Exception:
                            return None
        except Exception as e:
            self._log(f"Text-based detection error: {e}")
        return None

    async def _check_iframes(self) -> bool:
        """Check iframes for consent content."""
        try:
            frames = self._page.frames
            for frame in frames[1:]:
                try:
                    frame_url = frame.url or ""
                    consent_frame_keywords = [
                        "consent", "cookie", "gdpr", "privacy", "cmp",
                        "cookiebot", "onetrust", "trustarc", "quantcast",
                        "didomi", "usercentrics",
                    ]
                    is_consent_frame = any(kw in frame_url.lower() for kw in consent_frame_keywords)

                    if not is_consent_frame:
                        # Check frame content
                        try:
                            text = await frame.evaluate("() => document.body?.innerText || ''")
                            if _matches_any(text[:1000], CONSENT_TEXT_PATTERNS):
                                is_consent_frame = True
                        except Exception:
                            pass

                    if is_consent_frame:
                        self._log(f"Found consent in iframe: {frame_url}")
                        self._results["status"] = "iframe_consent"
                        self._results["in_iframe"] = True
                        self._results["banner_selector"] = f"iframe:{frame_url}"
                        # Screenshot the full page to capture iframe
                        await self._screenshot_page(suffix="_iframe")
                        # Get button labels from iframe
                        await self._extract_buttons(frame)
                        return True
                except Exception:
                    continue
        except Exception:
            pass
        return False

    async def _check_overlays(self):
        """Check for high z-index fixed overlays with consent content."""
        try:
            result = await self._page.evaluate("""
                () => {
                    const elements = document.querySelectorAll('*');
                    const overlays = [];
                    for (const el of elements) {
                        const style = window.getComputedStyle(el);
                        const zIndex = parseInt(style.zIndex);
                        if (zIndex > 50 && (style.position === 'fixed' || style.position === 'sticky') &&
                            style.display !== 'none') {
                            const text = el.innerText?.substring(0, 200) || '';
                            overlays.push({ text, zIndex });
                        }
                    }
                    return overlays;
                }
            """)
            if result:
                for overlay in result:
                    if _matches_any(overlay.get("text", ""), CONSENT_TEXT_PATTERNS):
                        self._log(f"Found consent in fixed overlay (z-index: {overlay['zIndex']})")
                        self._results["status"] = "found"
                        await self._screenshot_page(suffix="_overlay")
                        return
        except Exception:
            pass

    async def _capture_evidence(self, element, source: str = ""):
        """Capture screenshots and text from the detected consent element."""
        self._results["status"] = "found"
        self._output_dir.mkdir(parents=True, exist_ok=True)

        # Extract text content and button labels
        try:
            text = await element.inner_text()
            self._results["banner_text"] = text[:2000]

            # Save text file
            text_path = self._output_dir / "consent_text.txt"
            with open(text_path, "w", encoding="utf-8") as f:
                f.write(f"Source: {source}\n")
                f.write(f"Selector: {self._results['banner_selector']}\n\n")
                f.write(text)
            self._log(f"Saved consent text to {text_path}")
        except Exception as e:
            self._log(f"Could not extract banner text: {e}")

        # Extract button labels
        await self._extract_buttons(element)

        # Screenshot the banner element
        await self._screenshot_element(element)

        # Screenshot the full page for context
        await self._screenshot_page()

        # Try to open cookie settings
        await self._try_open_settings(element)

    async def _extract_buttons(self, context):
        """Extract all button labels from the consent context."""
        try:
            buttons = await context.query_selector_all(
                "button, [role='button'], input[type='button'], input[type='submit'], a[href='#']"
            )
            labels = []
            for btn in buttons:
                try:
                    text = (await btn.inner_text()).strip()
                    if not text:
                        text = await btn.get_attribute("aria-label") or ""
                        text = text.strip()
                    if text:
                        labels.append(text)
                except Exception:
                    continue
            self._results["button_labels"] = labels
            self._log(f"Button labels: {labels}")
        except Exception as e:
            self._log(f"Could not extract button labels: {e}")

    async def _screenshot_element(self, element):
        """Take a screenshot of the consent banner element."""
        try:
            path = self._output_dir / "consent_banner.png"
            await element.screenshot(path=str(path))
            self._results["screenshots"].append(str(path))
            self._log(f"Saved consent banner screenshot: {path}")
        except Exception as e:
            self._log(f"Element screenshot failed, falling back to page screenshot: {e}")
            await self._screenshot_page()

    async def _screenshot_page(self, suffix: str = ""):
        """Take a full-page screenshot for consent evidence."""
        try:
            filename = f"consent_banner{suffix}.png"
            path = self._output_dir / filename
            await self._page.screenshot(path=str(path), full_page=False)
            self._results["screenshots"].append(str(path))
            self._log(f"Saved page screenshot: {path}")
        except Exception as e:
            self._log(f"Page screenshot failed: {e}")

    async def _try_open_settings(self, banner_element):
        """Attempt to open the cookie settings/preferences panel."""
        try:
            buttons = await banner_element.query_selector_all(
                "button, [role='button'], a"
            )
            for btn in buttons:
                try:
                    text = (await btn.inner_text()).strip().lower()
                    if _matches_any(text, SETTINGS_BUTTON_PATTERNS):
                        self._log(f"Attempting to open settings via: '{text}'")
                        await btn.click(timeout=3000)
                        await asyncio.sleep(1.0)

                        # Screenshot the settings panel
                        path = self._output_dir / "consent_settings.png"
                        await self._page.screenshot(path=str(path), full_page=False)
                        self._results["screenshots"].append(str(path))
                        self._results["settings_opened"] = True
                        self._results["status"] = "settings_opened"
                        self._log(f"Settings opened, saved screenshot: {path}")
                        return
                except Exception:
                    continue
        except Exception as e:
            self._log(f"Could not open settings: {e}")
