"""
Chrome Web Scraper — Desktop Application Entry Point

Usage:
    python main.py

Requirements:
    pip install -r requirements.txt
    playwright install chrome  (or: playwright install --with-deps chromium)
"""
import sys
import logging
from pathlib import Path

# Ensure src/ is on the path when running from the project root
sys.path.insert(0, str(Path(__file__).parent))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette, QColor

from src.config import AppConfig
from src.gui.main_window import MainWindow
from src.logging_utils.logger import configure_app_logging


def apply_dark_theme(app: QApplication):
    """Apply a clean dark theme to the application."""
    app.setStyle("Fusion")
    palette = QPalette()

    dark_bg = QColor(30, 30, 30)
    mid_bg = QColor(45, 45, 45)
    light_bg = QColor(60, 60, 60)
    text_color = QColor(220, 220, 220)
    highlight = QColor(70, 130, 180)
    highlight_text = QColor(255, 255, 255)
    disabled_text = QColor(120, 120, 120)
    border_color = QColor(80, 80, 80)

    palette.setColor(QPalette.Window, dark_bg)
    palette.setColor(QPalette.WindowText, text_color)
    palette.setColor(QPalette.Base, QColor(20, 20, 20))
    palette.setColor(QPalette.AlternateBase, mid_bg)
    palette.setColor(QPalette.ToolTipBase, mid_bg)
    palette.setColor(QPalette.ToolTipText, text_color)
    palette.setColor(QPalette.Text, text_color)
    palette.setColor(QPalette.Button, mid_bg)
    palette.setColor(QPalette.ButtonText, text_color)
    palette.setColor(QPalette.BrightText, QColor(255, 80, 80))
    palette.setColor(QPalette.Link, highlight)
    palette.setColor(QPalette.Highlight, highlight)
    palette.setColor(QPalette.HighlightedText, highlight_text)

    palette.setColor(QPalette.Disabled, QPalette.Text, disabled_text)
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, disabled_text)
    palette.setColor(QPalette.Disabled, QPalette.Highlight, light_bg)

    app.setPalette(palette)

    app.setStyleSheet("""
        QMainWindow {
            background-color: #1e1e1e;
        }
        QToolBar {
            background-color: #2a2a2a;
            border-bottom: 1px solid #444;
            padding: 4px;
            spacing: 4px;
        }
        QPushButton {
            background-color: #3a3a3a;
            border: 1px solid #555;
            border-radius: 4px;
            padding: 4px 10px;
            color: #ddd;
        }
        QPushButton:hover {
            background-color: #4a4a4a;
            border-color: #888;
        }
        QPushButton:pressed {
            background-color: #2a2a2a;
        }
        QPushButton:disabled {
            background-color: #2a2a2a;
            color: #555;
        }
        QTableWidget {
            background-color: #1e1e1e;
            gridline-color: #333;
            color: #ddd;
            selection-background-color: #1a3a5a;
            selection-color: #fff;
        }
        QTableWidget::item {
            padding: 3px;
        }
        QHeaderView::section {
            background-color: #2a2a2a;
            color: #ccc;
            padding: 4px;
            border: 1px solid #444;
            font-weight: bold;
        }
        QTabWidget::pane {
            border: 1px solid #444;
            background-color: #252525;
        }
        QTabBar::tab {
            background-color: #2a2a2a;
            color: #ccc;
            padding: 6px 16px;
            border: 1px solid #444;
            border-bottom: none;
            border-top-left-radius: 4px;
            border-top-right-radius: 4px;
        }
        QTabBar::tab:selected {
            background-color: #3a3a3a;
            color: #fff;
        }
        QGroupBox {
            border: 1px solid #444;
            border-radius: 4px;
            margin-top: 8px;
            padding: 8px;
            font-weight: bold;
            color: #ccc;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            left: 8px;
            padding: 0 4px;
        }
        QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
            background-color: #2a2a2a;
            border: 1px solid #555;
            border-radius: 3px;
            padding: 4px;
            color: #ddd;
        }
        QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
            border-color: #4a90d9;
        }
        QProgressBar {
            background-color: #2a2a2a;
            border: 1px solid #444;
            border-radius: 4px;
            text-align: center;
            color: #ddd;
        }
        QProgressBar::chunk {
            background-color: #2a6099;
            border-radius: 3px;
        }
        QScrollBar:vertical {
            background: #2a2a2a;
            width: 12px;
        }
        QScrollBar::handle:vertical {
            background: #555;
            border-radius: 4px;
            min-height: 20px;
        }
        QScrollBar::handle:vertical:hover {
            background: #777;
        }
        QSplitter::handle {
            background-color: #444;
        }
        QStatusBar {
            background-color: #1a1a1a;
            color: #999;
            border-top: 1px solid #333;
        }
        QMenuBar {
            background-color: #2a2a2a;
            color: #ccc;
        }
        QMenuBar::item:selected {
            background-color: #3a3a3a;
        }
        QMenu {
            background-color: #2a2a2a;
            color: #ccc;
            border: 1px solid #444;
        }
        QMenu::item:selected {
            background-color: #1a3a5a;
        }
        QCheckBox {
            color: #ddd;
        }
        QLabel {
            color: #ddd;
        }
    """)


def main():
    configure_app_logging(logging.INFO)

    # Create targets folder if it doesn't exist
    Path("targets").mkdir(exist_ok=True)
    Path("output").mkdir(exist_ok=True)

    # Load or create configuration
    config = AppConfig.load("config.json")

    app = QApplication(sys.argv)
    app.setApplicationName("Chrome Web Scraper")
    app.setOrganizationName("WebScraper")

    apply_dark_theme(app)

    window = MainWindow(config)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
