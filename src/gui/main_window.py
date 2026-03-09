"""
Main application window.

Layout:
┌─────────────────────────────────────────────────────────────┐
│ Menu bar                                                     │
├──────────────────────────┬──────────────────────────────────┤
│ [Toolbar: Load CSV, Run, │                                   │
│  Stop, Settings]         │                                   │
├──────────────────────────┤   Status Log Panel               │
│ Targets Table            │   (scrolling text log)           │
│ (with checkboxes,        │                                   │
│  status, domain, url)    │                                   │
│                          │                                   │
├──────────────────────────┴──────────────────────────────────┤
│ Progress bar   |  Status bar                                 │
└─────────────────────────────────────────────────────────────┘
"""
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, QTimer, Slot
from PySide6.QtGui import QAction, QColor, QFont, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStatusBar,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from src.config import AppConfig, TARGET_EMAIL
from src.csv_ingestion.csv_reader import ScrapingTarget, read_csv_file, read_targets_folder
from src.gui.targets_table import TargetsTable
from src.gui.settings_dialog import SettingsDialog
from src.scraper.scraper_worker import ScraperWorker


LOG_COLORS = {
    "INFO":    "#e0e0e0",
    "DEBUG":   "#888888",
    "WARNING": "#FFD700",
    "ERROR":   "#f44336",
    "SUCCESS": "#4CAF50",
}


class MainWindow(QMainWindow):
    """
    Primary application window for the Web Scraper desktop app.
    """

    def __init__(self, config: AppConfig, parent=None):
        super().__init__(parent)
        self._config = config
        self._worker: Optional[ScraperWorker] = None
        self._targets: List[ScrapingTarget] = []

        self.setWindowTitle("Chrome Web Scraper — HAR + Screenshots")
        self.setMinimumSize(1280, 750)
        self.resize(1440, 860)

        self._build_ui()
        self._build_menu()
        self._load_targets_folder()
        self._update_chrome_status()

    # ──────────────────────────────── UI BUILD ────────────────────────────

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.setSpacing(4)

        # Toolbar
        toolbar = self._build_toolbar()
        self.addToolBar(toolbar)

        # Chrome status banner
        self._chrome_status_label = QLabel()
        self._chrome_status_label.setWordWrap(True)
        self._chrome_status_label.setStyleSheet(
            "background: #1a1a2a; padding: 6px 8px; border-radius: 4px; color: #aaa;"
        )
        main_layout.addWidget(self._chrome_status_label)

        # Splitter: left=table, right=log
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(4)

        # Left: targets table
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(4)

        table_toolbar = self._build_table_toolbar()
        left_layout.addLayout(table_toolbar)

        self._targets_table = TargetsTable()
        left_layout.addWidget(self._targets_table)
        splitter.addWidget(left_widget)

        # Right: log panel
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(2)

        log_label = QLabel("Status Log")
        log_label.setStyleSheet("font-weight: bold; color: #ccc; padding: 2px;")
        right_layout.addWidget(log_label)

        self._log_panel = QTextEdit()
        self._log_panel.setReadOnly(True)
        self._log_panel.setFont(QFont("Consolas, Courier New, monospace", 9))
        self._log_panel.setStyleSheet(
            "background: #1e1e1e; color: #e0e0e0; border: 1px solid #444;"
        )
        right_layout.addWidget(self._log_panel)

        log_btn_row = QHBoxLayout()
        btn_clear_log = QPushButton("Clear Log")
        btn_clear_log.clicked.connect(self._log_panel.clear)
        btn_save_log = QPushButton("Save Log...")
        btn_save_log.clicked.connect(self._save_log)
        log_btn_row.addWidget(btn_clear_log)
        log_btn_row.addWidget(btn_save_log)
        log_btn_row.addStretch()
        right_layout.addLayout(log_btn_row)
        splitter.addWidget(right_widget)

        splitter.setSizes([820, 460])
        main_layout.addWidget(splitter)

        # Progress bar
        progress_row = QHBoxLayout()
        self._progress_label = QLabel("Ready")
        self._progress_label.setMinimumWidth(120)
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setTextVisible(True)
        self._progress_bar.setFixedHeight(20)
        progress_row.addWidget(self._progress_label)
        progress_row.addWidget(self._progress_bar)
        main_layout.addLayout(progress_row)

        # Status bar
        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._status_bar.showMessage("Ready — load a CSV to begin")

    def _build_toolbar(self) -> QToolBar:
        toolbar = QToolBar("Main Toolbar")
        toolbar.setMovable(False)
        toolbar.setStyleSheet("QToolBar { spacing: 6px; padding: 4px; }")

        # Load CSV
        self._btn_load = QPushButton("📂 Load CSV")
        self._btn_load.setToolTip("Load a CSV file from the targets folder")
        self._btn_load.clicked.connect(self._load_csv_file)
        toolbar.addWidget(self._btn_load)

        self._btn_reload = QPushButton("🔄 Reload Folder")
        self._btn_reload.setToolTip("Reload all CSVs from the targets folder")
        self._btn_reload.clicked.connect(self._load_targets_folder)
        toolbar.addWidget(self._btn_reload)

        toolbar.addSeparator()

        # Run buttons
        self._btn_run_all = QPushButton("▶ Run All")
        self._btn_run_all.setToolTip("Run all checked targets")
        self._btn_run_all.setStyleSheet("background: #2a5a2a; color: white; font-weight: bold; padding: 4px 12px;")
        self._btn_run_all.clicked.connect(self._run_all)
        toolbar.addWidget(self._btn_run_all)

        self._btn_run_selected = QPushButton("▶ Run Selected")
        self._btn_run_selected.setToolTip("Run only the highlighted/selected rows")
        self._btn_run_selected.setStyleSheet("background: #2a3a5a; color: white; padding: 4px 12px;")
        self._btn_run_selected.clicked.connect(self._run_selected)
        toolbar.addWidget(self._btn_run_selected)

        self._btn_stop = QPushButton("⏹ Stop")
        self._btn_stop.setToolTip("Stop after current site finishes")
        self._btn_stop.setStyleSheet("background: #5a2a2a; color: white; padding: 4px 12px;")
        self._btn_stop.setEnabled(False)
        self._btn_stop.clicked.connect(self._stop_run)
        toolbar.addWidget(self._btn_stop)

        toolbar.addSeparator()

        # Settings
        self._btn_settings = QPushButton("⚙ Settings")
        self._btn_settings.clicked.connect(self._open_settings)
        toolbar.addWidget(self._btn_settings)

        # Output dir
        self._btn_open_output = QPushButton("📁 Open Output")
        self._btn_open_output.setToolTip("Open the output directory in file explorer")
        self._btn_open_output.clicked.connect(self._open_output_dir)
        toolbar.addWidget(self._btn_open_output)

        toolbar.addSeparator()

        # Target count label
        self._target_count_label = QLabel("0 targets")
        self._target_count_label.setStyleSheet("color: #aaa; padding: 0 8px;")
        toolbar.addWidget(self._target_count_label)

        return toolbar

    def _build_table_toolbar(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(4)

        lbl = QLabel("Targets:")
        lbl.setStyleSheet("font-weight: bold; color: #ccc;")
        row.addWidget(lbl)

        btn_check_all = QPushButton("Check All")
        btn_check_all.setFixedHeight(24)
        btn_check_all.clicked.connect(self._targets_table.select_all if hasattr(self, '_targets_table') else lambda: None)
        row.addWidget(btn_check_all)

        btn_uncheck_all = QPushButton("Uncheck All")
        btn_uncheck_all.setFixedHeight(24)
        btn_uncheck_all.clicked.connect(self._targets_table.deselect_all if hasattr(self, '_targets_table') else lambda: None)
        row.addWidget(btn_uncheck_all)

        # Fix references after table is created
        def _make_check_all():
            btn_check_all.clicked.disconnect()
            btn_check_all.clicked.connect(self._targets_table.select_all)
            btn_uncheck_all.clicked.disconnect()
            btn_uncheck_all.clicked.connect(self._targets_table.deselect_all)

        QTimer.singleShot(100, _make_check_all)

        row.addStretch()
        return row

    def _build_menu(self):
        menubar = self.menuBar()

        # File menu
        file_menu = menubar.addMenu("File")
        action_load = QAction("Load CSV File...", self)
        action_load.triggered.connect(self._load_csv_file)
        file_menu.addAction(action_load)

        action_reload = QAction("Reload Targets Folder", self)
        action_reload.triggered.connect(self._load_targets_folder)
        file_menu.addAction(action_reload)

        file_menu.addSeparator()
        action_settings = QAction("Settings...", self)
        action_settings.triggered.connect(self._open_settings)
        file_menu.addAction(action_settings)

        file_menu.addSeparator()
        action_quit = QAction("Quit", self)
        action_quit.triggered.connect(self.close)
        file_menu.addAction(action_quit)

        # Run menu
        run_menu = menubar.addMenu("Run")
        action_run_all = QAction("Run All Checked", self)
        action_run_all.triggered.connect(self._run_all)
        run_menu.addAction(action_run_all)

        action_run_sel = QAction("Run Selected Rows", self)
        action_run_sel.triggered.connect(self._run_selected)
        run_menu.addAction(action_run_sel)

        action_stop = QAction("Stop", self)
        action_stop.triggered.connect(self._stop_run)
        run_menu.addAction(action_stop)

        # Help menu
        help_menu = menubar.addMenu("Help")
        action_about = QAction("About", self)
        action_about.triggered.connect(self._show_about)
        help_menu.addAction(action_about)

    # ──────────────────────────── Status ──────────────────────────────────

    def _update_chrome_status(self):
        c = self._config.chrome
        exe_ok = os.path.isfile(c.executable_path) if c.executable_path else False
        udd_ok = os.path.isdir(c.user_data_dir) if c.user_data_dir else False
        exe_icon = "✅" if exe_ok else "❌"
        udd_icon = "✅" if udd_ok else "⚠️"
        self._chrome_status_label.setText(
            f"Chrome executable: {exe_icon} <code>{c.executable_path or '(not set)'}</code>  │  "
            f"User Data: {udd_icon} <code>{c.user_data_dir}</code>  │  "
            f"Profile: <code>{c.profile_directory}</code>  │  "
            f"Target: <b>{TARGET_EMAIL}</b>"
        )

    # ──────────────────────────── CSV Loading ─────────────────────────────

    def _load_csv_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load CSV File", self._config.scraper.targets_dir, "CSV files (*.csv);;All files (*)"
        )
        if not path:
            return
        try:
            targets = read_csv_file(path)
            self._set_targets(targets)
            self._append_log("INFO", f"Loaded {len(targets)} targets from: {path}")
        except Exception as e:
            QMessageBox.warning(self, "Load Error", f"Could not read CSV:\n{e}")
            self._append_log("ERROR", f"Failed to load CSV: {e}")

    def _load_targets_folder(self):
        folder = self._config.scraper.targets_dir
        try:
            targets = read_targets_folder(folder)
            self._set_targets(targets)
            if targets:
                self._append_log("INFO", f"Loaded {len(targets)} targets from folder: {folder}")
            else:
                self._append_log("WARNING", f"No CSV targets found in: {folder}")
        except Exception as e:
            self._append_log("ERROR", f"Error reading targets folder: {e}")

    def _set_targets(self, targets: List[ScrapingTarget]):
        self._targets = targets
        self._targets_table.load_targets(targets)
        self._target_count_label.setText(f"{len(targets)} targets")
        self._status_bar.showMessage(f"{len(targets)} targets loaded")

    # ──────────────────────────── Run / Stop ──────────────────────────────

    def _run_targets(self, targets: List[ScrapingTarget]):
        if not targets:
            QMessageBox.information(self, "No Targets", "No targets selected to run.")
            return
        if self._worker and self._worker.isRunning():
            QMessageBox.warning(self, "Already Running", "A scraping run is already in progress.")
            return

        # Reset statuses for targets that will run
        for t in targets:
            t.status = "pending"
            t.error_message = ""

        self._targets_table.load_targets(self._targets)  # refresh display

        self._set_running_state(True)
        self._progress_bar.setRange(0, len(targets))
        self._progress_bar.setValue(0)
        self._append_log("INFO", f"Starting run: {len(targets)} targets")

        # Create output dir
        Path(self._config.scraper.output_dir).mkdir(parents=True, exist_ok=True)

        self._worker = ScraperWorker(targets, self._config, parent=self)
        self._worker.progress_update.connect(self._on_progress)
        self._worker.target_status.connect(self._on_target_status)
        self._worker.log_message.connect(self._on_log_message)
        self._worker.run_finished.connect(self._on_run_finished)
        self._worker.start()

    def _run_all(self):
        targets = self._targets_table.get_checked_targets()
        self._run_targets(targets)

    def _run_selected(self):
        targets = self._targets_table.get_selected_targets()
        if not targets:
            targets = self._targets_table.get_checked_targets()
        self._run_targets(targets)

    def _stop_run(self):
        if self._worker and self._worker.isRunning():
            self._append_log("WARNING", "Stop requested — finishing current site...")
            self._worker.request_stop()
            self._btn_stop.setEnabled(False)
            self._btn_stop.setText("Stopping...")

    def _set_running_state(self, running: bool):
        self._btn_run_all.setEnabled(not running)
        self._btn_run_selected.setEnabled(not running)
        self._btn_stop.setEnabled(running)
        self._btn_load.setEnabled(not running)
        self._btn_reload.setEnabled(not running)
        self._btn_settings.setEnabled(not running)
        if running:
            self._btn_stop.setText("⏹ Stop")
            self._progress_label.setText("Running...")
        else:
            self._progress_label.setText("Ready")

    # ──────────────────────────── Worker Slots ────────────────────────────

    @Slot(int, int)
    def _on_progress(self, current: int, total: int):
        self._progress_bar.setValue(current)
        self._progress_bar.setMaximum(max(total, 1))
        pct = int(current / total * 100) if total > 0 else 0
        self._progress_label.setText(f"{current}/{total} ({pct}%)")

    @Slot(int, str, str)
    def _on_target_status(self, row_index: int, status: str, message: str):
        self._targets_table.update_target_status(row_index, status, message)
        self._status_bar.showMessage(f"[{status}] {message}")

    @Slot(str, str)
    def _on_log_message(self, level: str, message: str):
        self._append_log(level, message)

    @Slot(int, int)
    def _on_run_finished(self, success_count: int, failure_count: int):
        total = success_count + failure_count
        self._set_running_state(False)
        self._progress_bar.setValue(self._progress_bar.maximum())
        summary = f"Run complete: {success_count}/{total} succeeded, {failure_count} failed."
        self._append_log("INFO" if failure_count == 0 else "WARNING", summary)
        self._status_bar.showMessage(summary)
        self._progress_label.setText("Done")

    # ──────────────────────────── Log Panel ───────────────────────────────

    def _append_log(self, level: str, message: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        color = LOG_COLORS.get(level.upper(), "#e0e0e0")
        html = (
            f'<span style="color:#666">[{timestamp}]</span> '
            f'<span style="color:{color}; font-weight: {"bold" if level in ("ERROR","WARNING") else "normal"}">'
            f'[{level}]</span> '
            f'<span style="color:{color}">{_escape_html(message)}</span>'
        )
        self._log_panel.append(html)
        cursor = self._log_panel.textCursor()
        cursor.movePosition(QTextCursor.End)
        self._log_panel.setTextCursor(cursor)

    def _save_log(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Log", "scraper_log.txt", "Text files (*.txt);;All files (*)"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self._log_panel.toPlainText())

    # ──────────────────────────── Settings ────────────────────────────────

    def _open_settings(self):
        dialog = SettingsDialog(self._config, parent=self)
        if dialog.exec():
            self._config.save()
            self._update_chrome_status()
            self._append_log("INFO", "Settings saved.")
            # Reload targets if targets dir changed
            self._load_targets_folder()

    # ──────────────────────────── Output Dir ──────────────────────────────

    def _open_output_dir(self):
        output_dir = Path(self._config.scraper.output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(str(output_dir))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(output_dir)])
            else:
                subprocess.Popen(["xdg-open", str(output_dir)])
        except Exception as e:
            self._append_log("ERROR", f"Could not open output dir: {e}")

    # ──────────────────────────── About ───────────────────────────────────

    def _show_about(self):
        QMessageBox.about(
            self,
            "About Chrome Web Scraper",
            "<h3>Chrome Web Scraper</h3>"
            "<p>A production-ready desktop web scraping application that captures "
            "websites using your real Chrome profile, generating HAR files and screenshots "
            "that closely mirror the Chrome DevTools workflow.</p>"
            f"<p><b>Target profile:</b> {TARGET_EMAIL}</p>"
            "<p>Built with Python + Playwright + PySide6.</p>",
        )

    # ──────────────────────────── Close ───────────────────────────────────

    def closeEvent(self, event):
        if self._worker and self._worker.isRunning():
            reply = QMessageBox.question(
                self,
                "Quit",
                "A scraping run is in progress. Stop and quit?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply == QMessageBox.No:
                event.ignore()
                return
            self._worker.request_stop()
            self._worker.wait(5000)
        self._config.save()
        event.accept()


def _escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
