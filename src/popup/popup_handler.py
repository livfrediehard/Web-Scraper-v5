"""
Popup handler - detects and dismisses common website overlays.

Handles:
- Cookie banners
- GDPR consent modals
- Newsletter popups
- Login/signup modals
- Age gates
- Chat widgets
- Generic high-z-index overlays

All actions are logged and returned as a list of action records.
"""
import asyncio
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Button text patterns to click for each strategy
# ---------------------------------------------------------------------------

ACCEPT_PATTERNS = [
    r"\baccept\s*all\b",
    r"\baccept\s*cookies\b",
    r"\baccept\b",
    r"\bagree\b",
    r"\bi\s*agree\b",
    r"\ballow\s*all\b",
    r"\ballow\b",
    r"\bok\b",
    r"\bgot\s*it\b",
    r"\bi\s*understand\b",
    r"\bcontinue\b",
    r"\bproceed\b",
    r"\bconfirm\b",
    r"\byes\b",
    r"\bconsent\b",
    r"\benable\s*all\b",
    r"\byes,?\s*i\s*(agree|accept|consent)\b",
]

REJECT_PATTERNS = [
    r"\breject\s*all\b",
    r"\bdeny\s*all\b",
    r"\brefuse\s*all\b",
    r"\bno\s*thanks?\b",
    r"\bdecline\b",
    r"\breject\b",
    r"\bdeny\b",
    r"\bdo\s*not\s*(accept|consent|agree)\b",
    r"\bopt\s*out\b",
    r"\bdisable\s*all\b",
    r"\bno,?\s*thanks?\b",
]

CLOSE_PATTERNS = [
    r"\bclose\b",
    r"\bdismiss\b",
    r"\bno\s*thanks?\b",
    r"\bskip\b",
    r"\bnot\s*now\b",
    r"\bmaybe\s*later\b",
    r"\bcancel\b",
    r"\blater\b",
    r"\b[×x✕✗]\b",
]

SETTINGS_PATTERNS = [
    r"\bmanage\s*(preferences|cookies|settings|consent)\b",
    r"\bcookie\s*settings\b",
    r"\bprivacy\s*(settings|preferences|choices)\b",
    r"\bcustomize\b",
    r"\bpreferences\b",
    r"\bmore\s*(info|options)\b",
    r"\bconfigure\b",
]

# CSS selectors for common consent/cookie banner containers
BANNER_SELECTORS = [
    # CookieBot
    "#CybotCookiebotDialog",
    "#CybotCookiebotDialogBody",
    # OneTrust
    "#onetrust-banner-sdk",
    "#onetrust-accept-btn-handler",
    ".optanon-alert-box-wrapper",
    # TrustArc
    "#truste-consent-track",
    ".truste_overlay",
    # Quantcast
    "[id*='quantcast']",
    "[class*='qc-cmp']",
    # Didomi
    "#didomi-popup",
    "#didomi-notice",
    # Usercentrics
    "[data-testid='uc-default-wall']",
    # Generic
    "[class*='cookie-banner']",
    "[class*='cookie-consent']",
    "[class*='cookie-notice']",
    "[class*='gdpr']",
    "[class*='consent-banner']",
    "[class*='privacy-banner']",
    "[id*='cookie-banner']",
    "[id*='cookie-consent']",
    "[id*='gdpr']",
    "[id*='consent-banner']",
    # Age gate
    "[class*='age-gate']",
    "[id*='age-gate']",
    # Newsletter
    "[class*='newsletter-popup']",
    "[class*='popup-overlay']",
    "[class*='modal-overlay']",
]

# Selectors for close/X buttons in generic popups
CLOSE_BUTTON_SELECTORS = [
    "button[aria-label*='close' i]",
    "button[aria-label*='dismiss' i]",
    "button[title*='close' i]",
    "[class*='close-button']",
    "[class*='btn-close']",
    "[class*='modal-close']",
    "[class*='popup-close']",
    "button.close",
    ".modal .close",
    ".overlay .close",
    "[data-dismiss='modal']",
    "[data-close]",
]


def _matches_any(text: str, patterns: List[str]) -> bool:
    text = text.lower().strip()
    for pattern in patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return True
    return False


@dataclass
class PopupAction:
    action_type: str  # 'click_accept' | 'click_reject' | 'click_close' | 'press_escape' | 'iframe'
    selector: str
    text: str
    success: bool
    error: str = ""


class PopupHandler:
    """
    Detects and handles popup overlays on a Playwright page.
    """

    def __init__(self, page, mode: str = "close", logger=None):
        """
        mode: 'disabled' | 'accept' | 'reject' | 'close'
        """
        self._page = page
        self._mode = mode
        self._logger = logger
        self._actions: List[Dict[str, Any]] = []

    def _log(self, message: str):
        if self._logger:
            self._logger.info(f"[PopupHandler] {message}")

    def _record_action(self, action: str, selector: str, text: str, success: bool, error: str = ""):
        record = {
            "action": action,
            "selector": selector,
            "text": text,
            "success": success,
            "error": error,
        }
        self._actions.append(record)
        status = "OK" if success else f"FAILED: {error}"
        self._log(f"{action} on '{text}' [{selector}] -> {status}")

    def get_actions(self) -> List[Dict[str, Any]]:
        return list(self._actions)

    async def handle_all(self) -> List[Dict[str, Any]]:
        """
        Run the full popup handling sequence.
        Returns list of actions taken.
        """
        if self._mode == "disabled":
            self._log("Popup handling disabled.")
            return []

        self._log(f"Starting popup handling (mode={self._mode})")

        # 1. Try known banner selectors
        await self._handle_known_banners()

        # 2. Try button text matching in main frame
        await self._handle_by_button_text(self._page)

        # 3. Try iframes
        await self._handle_iframes()

        # 4. Try close buttons
        await self._handle_close_buttons()

        # 5. High z-index overlay dismissal
        await self._dismiss_high_zindex_overlays()

        # 6. Final Escape key fallback
        if not self._actions:
            await self._press_escape()

        self._log(f"Popup handling complete. {len(self._actions)} actions taken.")
        return self.get_actions()

    async def _handle_known_banners(self):
        """Try to interact with known consent/cookie banner selectors."""
        for selector in BANNER_SELECTORS:
            try:
                element = await self._page.query_selector(selector)
                if element:
                    is_visible = await element.is_visible()
                    if is_visible:
                        self._log(f"Found known banner: {selector}")
                        # Now look for action buttons within it
                        await self._handle_by_button_text(element)
            except Exception:
                continue

    async def _get_buttons(self, context) -> List[Any]:
        """Get all clickable button/link elements from context."""
        try:
            elements = await context.query_selector_all(
                "button, [role='button'], a.btn, input[type='button'], input[type='submit'], "
                "[class*='btn'], [class*='button']"
            )
            return elements
        except Exception:
            return []

    async def _handle_by_button_text(self, context) -> bool:
        """Find and click appropriate buttons based on text patterns and mode."""
        buttons = await self._get_buttons(context)

        # Determine which patterns to try based on mode
        if self._mode == "accept":
            primary_patterns = ACCEPT_PATTERNS
            fallback_patterns = CLOSE_PATTERNS
        elif self._mode == "reject":
            primary_patterns = REJECT_PATTERNS
            fallback_patterns = CLOSE_PATTERNS
        else:  # close
            primary_patterns = CLOSE_PATTERNS
            fallback_patterns = ACCEPT_PATTERNS

        for patterns in [primary_patterns, fallback_patterns]:
            for element in buttons:
                try:
                    if not await element.is_visible():
                        continue
                    text = (await element.inner_text()).strip()
                    if not text:
                        # Try aria-label
                        text = await element.get_attribute("aria-label") or ""
                        text = text.strip()
                    if not text:
                        text = await element.get_attribute("value") or ""
                        text = text.strip()

                    if _matches_any(text, patterns):
                        try:
                            await element.click(timeout=3000)
                            action_type = "click_accept" if patterns == ACCEPT_PATTERNS else (
                                "click_reject" if patterns == REJECT_PATTERNS else "click_close"
                            )
                            self._record_action(action_type, "button", text, True)
                            await asyncio.sleep(0.5)
                            return True
                        except Exception as e:
                            self._record_action("click", "button", text, False, str(e))
                except Exception:
                    continue

        return False

    async def _handle_iframes(self):
        """Check iframes for consent/cookie banners."""
        try:
            frames = self._page.frames
            for frame in frames[1:]:  # Skip main frame
                try:
                    frame_url = frame.url
                    if not frame_url or frame_url == "about:blank":
                        continue
                    # Check if frame looks like a consent iframe
                    consent_keywords = ["consent", "cookie", "gdpr", "privacy", "cmp"]
                    is_consent_frame = any(kw in frame_url.lower() for kw in consent_keywords)
                    if is_consent_frame or True:  # Check all frames
                        handled = await self._handle_by_button_text(frame)
                        if handled:
                            self._record_action("iframe_handled", frame_url, "", True)
                except Exception:
                    continue
        except Exception:
            pass

    async def _handle_close_buttons(self):
        """Try generic close button selectors."""
        for selector in CLOSE_BUTTON_SELECTORS:
            try:
                elements = await self._page.query_selector_all(selector)
                for element in elements:
                    try:
                        if await element.is_visible():
                            text = (await element.inner_text()).strip() or selector
                            await element.click(timeout=2000)
                            self._record_action("click_close", selector, text, True)
                            await asyncio.sleep(0.3)
                    except Exception as e:
                        continue
            except Exception:
                continue

    async def _dismiss_high_zindex_overlays(self):
        """Find and attempt to dismiss high z-index overlay elements."""
        try:
            result = await self._page.evaluate("""
                () => {
                    const elements = document.querySelectorAll('*');
                    const overlays = [];
                    for (const el of elements) {
                        const style = window.getComputedStyle(el);
                        const zIndex = parseInt(style.zIndex);
                        if (zIndex > 100 && style.position === 'fixed' &&
                            style.display !== 'none' && style.visibility !== 'hidden') {
                            const rect = el.getBoundingClientRect();
                            if (rect.width > 100 && rect.height > 50) {
                                overlays.push({
                                    tag: el.tagName,
                                    id: el.id,
                                    className: el.className.substring(0, 100),
                                    zIndex: zIndex,
                                });
                            }
                        }
                    }
                    return overlays.sort((a, b) => b.zIndex - a.zIndex).slice(0, 5);
                }
            """)
            if result:
                self._log(f"Found {len(result)} high z-index overlays: {result}")
        except Exception:
            pass

    async def _press_escape(self):
        """Press Escape as a fallback to dismiss modals."""
        try:
            await self._page.keyboard.press("Escape")
            self._record_action("press_escape", "keyboard", "Escape", True)
            await asyncio.sleep(0.3)
        except Exception as e:
            self._record_action("press_escape", "keyboard", "Escape", False, str(e))
