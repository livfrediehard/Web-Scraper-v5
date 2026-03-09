"""
Settings dialog - configure Chrome profile, scraper behavior, popup handling.
"""
import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.config import AppConfig, TARGET_EMAIL


class SettingsDialog(QDialog):
    """
    Multi-tab settings dialog for Chrome profile and scraper configuration.
    """

    def __init__(self, config: AppConfig, parent=None):
        super().__init__(parent)
        self._config = config
        self.setWindowTitle("Settings")
        self.setMinimumWidth(620)
        self.setModal(True)
        self._build_ui()
        self._load_values()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        self._tabs = QTabWidget()
        self._tabs.addTab(self._build_chrome_tab(), "Chrome Profile")
        self._tabs.addTab(self._build_scraper_tab(), "Scraper")
        self._tabs.addTab(self._build_popup_tab(), "Popup / Consent")
        self._tabs.addTab(self._build_network_tab(), "Network / VPN")
        layout.addWidget(self._tabs)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    # ─────────────────────────── Chrome tab ───────────────────────────────

    def _build_chrome_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        note = QLabel(
            f"<b>Target profile:</b> {TARGET_EMAIL}<br>"
            "Configure paths to use your real Chrome profile with its cookies and login state."
        )
        note.setWordWrap(True)
        note.setStyleSheet("background: #2a2a00; padding: 8px; border-radius: 4px;")
        layout.addWidget(note)

        grp = QGroupBox("Chrome Executable")
        form = QFormLayout(grp)
        self._exe_edit = QLineEdit()
        self._exe_edit.setPlaceholderText(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        exe_row = QHBoxLayout()
        exe_row.addWidget(self._exe_edit)
        btn_exe = QPushButton("Browse...")
        btn_exe.clicked.connect(self._browse_exe)
        exe_row.addWidget(btn_exe)
        form.addRow("Executable path:", exe_row)
        layout.addWidget(grp)

        grp2 = QGroupBox("Chrome User Data")
        form2 = QFormLayout(grp2)

        self._udd_edit = QLineEdit()
        self._udd_edit.setPlaceholderText(r"%LOCALAPPDATA%\Google\Chrome\User Data")
        udd_row = QHBoxLayout()
        udd_row.addWidget(self._udd_edit)
        btn_udd = QPushButton("Browse...")
        btn_udd.clicked.connect(self._browse_udd)
        udd_row.addWidget(btn_udd)
        form2.addRow("User Data Dir:", udd_row)

        self._profile_edit = QLineEdit()
        self._profile_edit.setPlaceholderText("Default  or  Profile 1  or  Profile 2 ...")
        profile_row = QHBoxLayout()
        profile_row.addWidget(self._profile_edit)
        btn_detect = QPushButton("Auto-detect")
        btn_detect.setToolTip(f"Scan profiles to find the one for {TARGET_EMAIL}")
        btn_detect.clicked.connect(self._auto_detect_profile)
        profile_row.addWidget(btn_detect)
        form2.addRow("Profile directory:", profile_row)

        self._detected_label = QLabel("")
        self._detected_label.setStyleSheet("color: #4CAF50;")
        form2.addRow("", self._detected_label)

        layout.addWidget(grp2)

        grp3 = QGroupBox("Window Size")
        form3 = QFormLayout(grp3)
        size_row = QHBoxLayout()
        self._width_spin = QSpinBox()
        self._width_spin.setRange(800, 7680)
        self._width_spin.setSingleStep(80)
        self._height_spin = QSpinBox()
        self._height_spin.setRange(600, 4320)
        self._height_spin.setSingleStep(80)
        size_row.addWidget(QLabel("Width:"))
        size_row.addWidget(self._width_spin)
        size_row.addWidget(QLabel("Height:"))
        size_row.addWidget(self._height_spin)
        size_row.addStretch()
        form3.addRow("Dimensions:", size_row)

        self._ua_edit = QLineEdit()
        self._ua_edit.setPlaceholderText("Leave empty to use Chrome's default User-Agent")
        form3.addRow("User-Agent override:", self._ua_edit)
        layout.addWidget(grp3)

        layout.addStretch()
        return widget

    # ─────────────────────────── Scraper tab ──────────────────────────────

    def _build_scraper_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        grp = QGroupBox("Output")
        form = QFormLayout(grp)
        self._output_edit = QLineEdit()
        out_row = QHBoxLayout()
        out_row.addWidget(self._output_edit)
        btn_out = QPushButton("Browse...")
        btn_out.clicked.connect(self._browse_output)
        out_row.addWidget(btn_out)
        form.addRow("Output directory:", out_row)

        self._targets_edit = QLineEdit()
        tgt_row = QHBoxLayout()
        tgt_row.addWidget(self._targets_edit)
        btn_tgt = QPushButton("Browse...")
        btn_tgt.clicked.connect(self._browse_targets)
        tgt_row.addWidget(btn_tgt)
        form.addRow("Targets directory:", tgt_row)
        layout.addWidget(grp)

        grp2 = QGroupBox("Timing")
        form2 = QFormLayout(grp2)
        self._wait_spin = QDoubleSpinBox()
        self._wait_spin.setRange(0, 60)
        self._wait_spin.setSingleStep(0.5)
        self._wait_spin.setSuffix(" s")
        form2.addRow("Wait after load:", self._wait_spin)

        self._timeout_spin = QSpinBox()
        self._timeout_spin.setRange(5000, 120000)
        self._timeout_spin.setSingleStep(5000)
        self._timeout_spin.setSuffix(" ms")
        form2.addRow("Page timeout:", self._timeout_spin)

        self._idle_spin = QSpinBox()
        self._idle_spin.setRange(1000, 30000)
        self._idle_spin.setSingleStep(1000)
        self._idle_spin.setSuffix(" ms")
        form2.addRow("Network idle timeout:", self._idle_spin)
        layout.addWidget(grp2)

        grp3 = QGroupBox("Screenshots")
        form3 = QFormLayout(grp3)
        self._vp_chk = QCheckBox("Capture viewport screenshot")
        self._full_chk = QCheckBox("Capture full-page screenshot")
        form3.addRow(self._vp_chk)
        form3.addRow(self._full_chk)
        layout.addWidget(grp3)

        grp4 = QGroupBox("HAR")
        form4 = QFormLayout(grp4)
        self._bodies_chk = QCheckBox("Capture response bodies (increases file size)")
        form4.addRow(self._bodies_chk)
        layout.addWidget(grp4)

        grp5 = QGroupBox("Other")
        form5 = QFormLayout(grp5)
        self._ssl_chk = QCheckBox("Ignore SSL certificate errors")
        self._ip_chk = QCheckBox("Log public IP on each run")
        form5.addRow(self._ssl_chk)
        form5.addRow(self._ip_chk)
        layout.addWidget(grp5)

        layout.addStretch()
        return widget

    # ─────────────────────────── Popup tab ────────────────────────────────

    def _build_popup_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        grp = QGroupBox("Popup / Consent Handling")
        form = QFormLayout(grp)

        self._popup_combo = QComboBox()
        self._popup_combo.addItem("Close overlays only", "close")
        self._popup_combo.addItem("Accept consent / cookies", "accept")
        self._popup_combo.addItem("Reject / deny cookies", "reject")
        self._popup_combo.addItem("Disabled (do nothing)", "disabled")
        form.addRow("Popup handling mode:", self._popup_combo)

        note = QLabel(
            "<b>Close:</b> clicks Close/Dismiss/No thanks buttons.<br>"
            "<b>Accept:</b> clicks Accept/Agree/Allow buttons.<br>"
            "<b>Reject:</b> clicks Reject/Deny/Opt-out buttons.<br>"
            "<b>Disabled:</b> no interaction with popups."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #aaa; padding: 4px;")
        form.addRow(note)

        layout.addWidget(grp)
        layout.addStretch()
        return widget

    # ─────────────────────────── Network tab ──────────────────────────────

    def _build_network_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        grp = QGroupBox("Proxy / VPN (future)")
        form = QFormLayout(grp)

        note = QLabel(
            "VPN / proxy support is designed into the architecture but not yet activated.<br>"
            "To route traffic via proxy, enter a proxy server address below.<br>"
            "Format: <code>http://host:port</code> or <code>socks5://host:port</code>"
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #aaa; padding: 4px;")
        form.addRow(note)

        self._proxy_edit = QLineEdit()
        self._proxy_edit.setPlaceholderText("e.g. http://proxy.example.com:8080")
        form.addRow("Proxy server:", self._proxy_edit)

        layout.addWidget(grp)
        layout.addStretch()
        return widget

    # ──────────────────────────── helpers ─────────────────────────────────

    def _browse_exe(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Chrome Executable", "", "Executables (*.exe);;All files (*)"
        )
        if path:
            self._exe_edit.setText(path)

    def _browse_udd(self):
        path = QFileDialog.getExistingDirectory(self, "Chrome User Data Directory")
        if path:
            self._udd_edit.setText(path)

    def _browse_output(self):
        path = QFileDialog.getExistingDirectory(self, "Output Directory")
        if path:
            self._output_edit.setText(path)

    def _browse_targets(self):
        path = QFileDialog.getExistingDirectory(self, "Targets Directory")
        if path:
            self._targets_edit.setText(path)

    def _auto_detect_profile(self):
        from src.config import _detect_profile_for_email
        udd = self._udd_edit.text().strip()
        if not udd:
            self._detected_label.setText("Please set User Data Dir first.")
            self._detected_label.setStyleSheet("color: #f44336;")
            return
        detected = _detect_profile_for_email(udd, TARGET_EMAIL)
        if detected:
            self._profile_edit.setText(detected)
            self._detected_label.setText(f"Detected: '{detected}' for {TARGET_EMAIL}")
            self._detected_label.setStyleSheet("color: #4CAF50;")
        else:
            self._detected_label.setText(f"Could not detect profile for {TARGET_EMAIL}. Using 'Default'.")
            self._detected_label.setStyleSheet("color: #FF9800;")

    def _load_values(self):
        c = self._config.chrome
        s = self._config.scraper

        self._exe_edit.setText(c.executable_path)
        self._udd_edit.setText(c.user_data_dir)
        self._profile_edit.setText(c.profile_directory)
        self._width_spin.setValue(c.window_width)
        self._height_spin.setValue(c.window_height)
        self._ua_edit.setText(c.user_agent_override)

        self._output_edit.setText(s.output_dir)
        self._targets_edit.setText(s.targets_dir)
        self._wait_spin.setValue(s.wait_after_load)
        self._timeout_spin.setValue(s.page_timeout)
        self._idle_spin.setValue(s.network_idle_timeout)
        self._vp_chk.setChecked(s.screenshot_viewport)
        self._full_chk.setChecked(s.screenshot_full_page)
        self._bodies_chk.setChecked(s.capture_response_bodies)
        self._ssl_chk.setChecked(s.ssl_ignore_errors)
        self._ip_chk.setChecked(s.log_public_ip)

        idx = self._popup_combo.findData(s.popup_handling)
        if idx >= 0:
            self._popup_combo.setCurrentIndex(idx)

        self._proxy_edit.setText(s.proxy_server)

    def _save_and_accept(self):
        c = self._config.chrome
        s = self._config.scraper

        c.executable_path = self._exe_edit.text().strip()
        c.user_data_dir = self._udd_edit.text().strip()
        c.profile_directory = self._profile_edit.text().strip() or "Default"
        c.window_width = self._width_spin.value()
        c.window_height = self._height_spin.value()
        c.user_agent_override = self._ua_edit.text().strip()

        s.output_dir = self._output_edit.text().strip() or "output"
        s.targets_dir = self._targets_edit.text().strip() or "targets"
        s.wait_after_load = self._wait_spin.value()
        s.page_timeout = self._timeout_spin.value()
        s.network_idle_timeout = self._idle_spin.value()
        s.screenshot_viewport = self._vp_chk.isChecked()
        s.screenshot_full_page = self._full_chk.isChecked()
        s.capture_response_bodies = self._bodies_chk.isChecked()
        s.ssl_ignore_errors = self._ssl_chk.isChecked()
        s.log_public_ip = self._ip_chk.isChecked()
        s.popup_handling = self._popup_combo.currentData()
        s.proxy_server = self._proxy_edit.text().strip()

        self.accept()
