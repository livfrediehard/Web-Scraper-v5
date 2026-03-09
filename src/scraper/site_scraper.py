"""
Site scraper - core per-site scraping logic using Playwright + CDP.

Flow:
1. Launch Chrome with real user profile
2. Navigate to target URL
3. Detect consent banner, capture evidence
4. Handle popup/consent based on config
5. Capture homepage screenshot (viewport + full-page)
6. Save HAR file
7. Write metadata and logs
"""
import asyncio
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout

from src.config import AppConfig, ChromeConfig, ScraperConfig
from src.browser.har_capture import HarRecorder
from src.popup.popup_handler import PopupHandler
from src.consent.consent_detector import ConsentDetector
from src.output.output_manager import OutputManager
from src.logging_utils.logger import setup_run_logger, RunLogger


class SiteScraper:
    """
    Scrapes a single website: navigates, handles popups, captures
    screenshots, records HAR, writes metadata.
    """

    def __init__(
        self,
        config: AppConfig,
        output_manager: OutputManager,
        log_callback: Optional[Callable[[str, str], None]] = None,
    ):
        self._config = config
        self._om = output_manager
        self._log_callback = log_callback
        self._logger: Optional[RunLogger] = None
        self._stop_requested = False

    def request_stop(self):
        self._stop_requested = True

    def _check_stop(self):
        if self._stop_requested:
            raise InterruptedError("Scraping stopped by user request.")

    def _log(self, level: str, message: str):
        if self._logger:
            getattr(self._logger, level.lower(), self._logger.info)(message)
        if self._log_callback:
            self._log_callback(level.upper(), message)

    def _build_launch_args(self) -> list:
        chrome = self._config.chrome
        scraper = self._config.scraper
        args = [
            f"--profile-directory={chrome.profile_directory}",
            f"--window-size={chrome.window_width},{chrome.window_height}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-blink-features=AutomationControlled",
            "--disable-extensions-except=",
            "--flag-switches-begin",
            "--flag-switches-end",
        ]
        if scraper.proxy_server:
            args.append(f"--proxy-server={scraper.proxy_server}")
        if scraper.ssl_ignore_errors:
            args.append("--ignore-certificate-errors")
        return args

    async def scrape(self, url: str) -> Dict[str, Any]:
        """
        Main scraping entry point. Returns a results dict.
        """
        chrome = self._config.chrome
        scraper = self._config.scraper
        om = self._om

        # Setup output dirs and logger
        om.create_dirs()
        run_logger = setup_run_logger(om.logs_dir, om.domain)
        self._logger = RunLogger(run_logger, callback=self._log_callback)

        start_time = time.time()
        om.set_input_url(url)

        self._log("info", f"Starting scrape: {url}")
        self._log("info", f"Chrome profile: {chrome.user_data_dir} / {chrome.profile_directory}")

        try:
            result = await self._run_playwright(url)
            om.set_success(True)
            om.set_timing("total_seconds", round(time.time() - start_time, 2))
        except InterruptedError:
            self._log("warning", "Scrape stopped by user.")
            om.set_success(False)
            om.set_error("Stopped by user")
            result = {"success": False, "error": "stopped"}
        except Exception as e:
            self._log("error", f"Scrape failed: {e}")
            om.set_success(False)
            om.set_error(str(e))
            result = {"success": False, "error": str(e)}

        om.save_metadata()
        self._log("info", f"Run complete. Output: {om.run_dir}")
        return result

    async def _run_playwright(self, url: str) -> Dict[str, Any]:
        chrome = self._config.chrome
        scraper = self._config.scraper
        om = self._om

        # Determine Chrome executable
        exe = chrome.executable_path or None
        # If exe is empty string, pass None so Playwright uses channel default
        if exe == "":
            exe = None

        launch_args = self._build_launch_args()

        async with async_playwright() as p:
            self._log("info", "Launching Chrome with persistent context...")
            self._check_stop()

            # Use launch_persistent_context to load real Chrome profile
            # This is required to use cookies, extensions, login state
            context = await p.chromium.launch_persistent_context(
                user_data_dir=chrome.user_data_dir,
                channel="chrome" if exe is None else None,
                executable_path=exe,
                headless=False,
                args=launch_args,
                viewport={
                    "width": chrome.window_width,
                    "height": chrome.window_height,
                },
                ignore_https_errors=scraper.ssl_ignore_errors,
                java_script_enabled=True,
                bypass_csp=False,
                # HAR recording via Playwright's built-in (supplement to CDP)
                record_har_path=str(om.har_path()),
                record_har_omit_content=not scraper.capture_response_bodies,
                record_har_url_filter="**/*",
            )

            self._log("info", "Chrome launched successfully.")
            self._check_stop()

            try:
                # Use existing pages or open new one
                pages = context.pages
                page = pages[0] if pages else await context.new_page()

                # Override user agent if configured
                if chrome.user_agent_override:
                    await page.set_extra_http_headers(
                        {"User-Agent": chrome.user_agent_override}
                    )

                # Set up CDP-based HAR recorder for supplemental data
                har_recorder = HarRecorder(page, capture_bodies=scraper.capture_response_bodies)
                await har_recorder.start()
                self._log("info", "CDP HAR recorder started.")

                # Log public IP if enabled
                if scraper.log_public_ip:
                    await self._log_public_ip(page)

                # Navigate to URL
                self._log("info", f"Navigating to: {url}")
                self._check_stop()
                nav_start = time.time()

                try:
                    response = await page.goto(
                        url,
                        timeout=scraper.page_timeout,
                        wait_until="domcontentloaded",
                    )
                    om.set_timing("navigation_seconds", round(time.time() - nav_start, 2))

                    if response:
                        self._log("info", f"Navigation complete: HTTP {response.status} - {response.url}")
                        om.set_final_url(response.url)
                    else:
                        om.set_final_url(url)

                except PlaywrightTimeout:
                    self._log("warning", f"Page load timeout after {scraper.page_timeout}ms - continuing anyway")
                    om.set_final_url(page.url)
                except Exception as e:
                    self._log("warning", f"Navigation error: {e} - continuing anyway")
                    om.set_final_url(page.url)

                # Wait for network to settle
                self._log("info", "Waiting for network idle...")
                self._check_stop()
                try:
                    await page.wait_for_load_state(
                        "networkidle",
                        timeout=scraper.network_idle_timeout,
                    )
                except PlaywrightTimeout:
                    self._log("info", "Network idle timeout - proceeding")

                # Additional wait for dynamic content
                if scraper.wait_after_load > 0:
                    self._log("info", f"Additional wait: {scraper.wait_after_load}s")
                    await asyncio.sleep(scraper.wait_after_load)

                self._check_stop()

                # ── Step 1: Detect consent banner and capture evidence ──
                self._log("info", "Detecting consent banner...")
                consent_detector = ConsentDetector(
                    page,
                    output_dir=om.consent_dir,
                    logger=self._logger,
                )
                consent_results = await consent_detector.detect_and_capture()
                om.set_consent_results(consent_results)
                self._log(
                    "info",
                    f"Consent detection: {consent_results['status']} "
                    f"(CMP: {consent_results.get('cmp_detected', 'unknown')})"
                )

                self._check_stop()

                # ── Step 2: Handle popups / consent ──
                self._log("info", f"Handling popups (mode={scraper.popup_handling})...")
                popup_handler = PopupHandler(
                    page,
                    mode=scraper.popup_handling,
                    logger=self._logger,
                )
                popup_actions = await popup_handler.handle_all()
                om.add_popup_action({"actions": popup_actions})
                if popup_actions:
                    self._log("info", f"Popup handler took {len(popup_actions)} actions")
                    # Wait for any animation/navigation after popup dismissal
                    await asyncio.sleep(1.0)
                    try:
                        await page.wait_for_load_state("networkidle", timeout=3000)
                    except Exception:
                        pass

                self._check_stop()

                # ── Step 3: Capture homepage screenshot ──
                page_title = await page.title()
                final_url = page.url

                if scraper.screenshot_viewport:
                    self._log("info", "Capturing viewport screenshot...")
                    vp_path = om.viewport_screenshot_path()
                    await page.screenshot(
                        path=str(vp_path),
                        full_page=False,
                        type="png",
                    )
                    om.record_screenshot("viewport", vp_path)
                    self._log("info", f"Viewport screenshot saved: {vp_path}")

                if scraper.screenshot_full_page:
                    self._log("info", "Capturing full-page screenshot...")
                    full_path = om.full_screenshot_path()
                    await page.screenshot(
                        path=str(full_path),
                        full_page=True,
                        type="png",
                    )
                    om.record_screenshot("full_page", full_path)
                    self._log("info", f"Full-page screenshot saved: {full_path}")

                self._check_stop()

                # ── Step 4: Stop CDP recorder and save supplemental HAR ──
                self._log("info", "Saving CDP HAR data...")
                cdp_har_path = om.har_dir / f"{om.domain}_cdp.har"
                await har_recorder.save(
                    cdp_har_path,
                    page_url=final_url,
                    page_title=page_title,
                )
                await har_recorder.stop()
                self._log("info", f"CDP HAR saved: {cdp_har_path}")

            finally:
                # Close context - this triggers Playwright's built-in HAR save
                self._log("info", "Closing browser context (saving Playwright HAR)...")
                try:
                    await context.close()
                    om.record_har_saved(om.har_path())
                    self._log("info", f"Playwright HAR saved: {om.har_path()}")
                except Exception as e:
                    self._log("warning", f"Error closing context: {e}")

        return {
            "success": True,
            "url": url,
            "final_url": om.get_metadata().get("final_url", url),
            "consent_status": consent_results.get("status", "unknown"),
            "popup_actions_count": len(popup_actions),
            "har_path": str(om.har_path()),
            "screenshots": om.get_metadata().get("screenshot_paths", {}),
        }

    async def _log_public_ip(self, page):
        """Detect and log the current public IP address."""
        try:
            ip_result = await page.evaluate("""
                async () => {
                    try {
                        const resp = await fetch('https://api.ipify.org?format=json');
                        const data = await resp.json();
                        return data.ip;
                    } catch (e) {
                        return null;
                    }
                }
            """)
            if ip_result:
                self._log("info", f"Public IP: {ip_result}")
                self._om.set_public_ip(ip_result)
        except Exception as e:
            self._log("warning", f"Could not detect public IP: {e}")
