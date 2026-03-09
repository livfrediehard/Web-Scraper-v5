"""
Scraper worker - QThread that runs the async scraping pipeline
so the GUI stays responsive.
"""
import asyncio
import traceback
from datetime import datetime
from typing import List, Optional

from PySide6.QtCore import QThread, Signal

from src.config import AppConfig
from src.csv_ingestion.csv_reader import ScrapingTarget
from src.output.output_manager import OutputManager
from src.scraper.site_scraper import SiteScraper


class ScraperWorker(QThread):
    """
    Runs batch scraping in a background thread.

    Signals:
        progress_update(int, int)            current, total
        target_status(int, str, str)         row_index, status, message
        log_message(str, str)                level, message
        run_finished(int, int)               success_count, failure_count
    """

    progress_update = Signal(int, int)
    target_status = Signal(int, str, str)  # row_index, status, message
    log_message = Signal(str, str)         # level, message
    run_finished = Signal(int, int)        # success_count, failure_count

    def __init__(self, targets: List[ScrapingTarget], config: AppConfig, parent=None):
        super().__init__(parent)
        self._targets = targets
        self._config = config
        self._stop_requested = False
        self._current_scraper: Optional[SiteScraper] = None

    def request_stop(self):
        """Signal the worker to stop after the current site."""
        self._stop_requested = True
        if self._current_scraper:
            self._current_scraper.request_stop()

    def run(self):
        """QThread entry point - runs the async event loop."""
        try:
            asyncio.run(self._run_batch())
        except Exception as e:
            self.log_message.emit("ERROR", f"Worker crashed: {e}\n{traceback.format_exc()}")
            self.run_finished.emit(0, len(self._targets))

    async def _run_batch(self):
        """Process all targets sequentially."""
        total = len(self._targets)
        success_count = 0
        failure_count = 0

        self.log_message.emit("INFO", f"Starting batch: {total} targets")

        for i, target in enumerate(self._targets):
            if self._stop_requested:
                self.log_message.emit("INFO", "Batch stopped by user request.")
                break

            self.progress_update.emit(i, total)
            self.target_status.emit(target.row_index, "running", "Starting...")
            self.log_message.emit("INFO", f"[{i+1}/{total}] Processing: {target.url}")

            try:
                result = await self._scrape_target(target)
                if result.get("success"):
                    consent_status = result.get("consent_status", "unknown")
                    if consent_status in ("found", "settings_opened", "iframe_consent"):
                        status = "consent_found"
                    elif result.get("popup_actions_count", 0) > 0:
                        status = "popup_handled"
                    else:
                        status = "success"
                    msg = f"OK | consent={consent_status} | popups={result.get('popup_actions_count', 0)}"
                    self.target_status.emit(target.row_index, status, msg)
                    success_count += 1
                else:
                    error = result.get("error", "Unknown error")
                    self.target_status.emit(target.row_index, "failed", error)
                    failure_count += 1

            except Exception as e:
                error_msg = str(e)
                self.log_message.emit("ERROR", f"Target {target.url} failed: {error_msg}")
                self.target_status.emit(target.row_index, "failed", error_msg)
                failure_count += 1

        self.progress_update.emit(total, total)
        self.log_message.emit(
            "INFO",
            f"Batch complete: {success_count} succeeded, {failure_count} failed."
        )
        self.run_finished.emit(success_count, failure_count)

    async def _scrape_target(self, target: ScrapingTarget) -> dict:
        """Scrape a single target and return results dict."""
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        om = OutputManager(
            base_output_dir=self._config.scraper.output_dir,
            domain=target.domain,
            timestamp=timestamp,
        )

        def log_cb(level: str, message: str):
            self.log_message.emit(level, f"[{target.domain}] {message}")

        scraper = SiteScraper(
            config=self._config,
            output_manager=om,
            log_callback=log_cb,
        )
        self._current_scraper = scraper

        # Override wait time if specified in CSV
        if target.wait_time is not None:
            self._config.scraper.wait_after_load = target.wait_time

        try:
            result = await scraper.scrape(target.url)
        finally:
            self._current_scraper = None

        return result
