"""
Targets table widget - displays and manages scraping targets.
"""
from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
)

from src.csv_ingestion.csv_reader import ScrapingTarget

# Column definitions
COLUMNS = [
    ("", 24),           # 0: checkbox
    ("#", 40),          # 1: row number
    ("Domain", 200),    # 2: domain
    ("URL", 320),       # 3: url
    ("Status", 120),    # 4: status
    ("Message", 280),   # 5: message
    ("Wait", 60),       # 6: wait_time
    ("Notes", 180),     # 7: notes
]

STATUS_COLORS = {
    "pending":       ("#888888", "#1e1e1e"),
    "running":       ("#FFD700", "#2a2a00"),
    "success":       ("#4CAF50", "#1a2a1a"),
    "consent_found": ("#2196F3", "#1a1a2a"),
    "popup_handled": ("#00BCD4", "#001a1a"),
    "failed":        ("#f44336", "#2a1a1a"),
}


class TargetsTable(QTableWidget):
    """
    Table widget that displays scraping targets with status tracking.
    """

    selection_changed = Signal(int)  # selected row count

    def __init__(self, parent=None):
        super().__init__(parent)
        self._targets: List[ScrapingTarget] = []
        self._setup_ui()

    def _setup_ui(self):
        self.setColumnCount(len(COLUMNS))
        headers = [col[0] for col in COLUMNS]
        self.setHorizontalHeaderLabels(headers)

        # Column widths
        for i, (_, width) in enumerate(COLUMNS):
            self.setColumnWidth(i, width)

        self.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)  # URL stretches
        self.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)  # Message stretches

        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setShowGrid(True)
        self.verticalHeader().hide()
        self.setWordWrap(False)

        self.itemSelectionChanged.connect(self._on_selection_changed)

    def load_targets(self, targets: List[ScrapingTarget]):
        """Load a list of targets into the table."""
        self._targets = targets
        self.setRowCount(0)
        self.setRowCount(len(targets))

        for row, target in enumerate(targets):
            target.row_index = row
            self._populate_row(row, target)

        self.resizeRowsToContents()

    def _populate_row(self, row: int, target: ScrapingTarget):
        """Fill a single table row with target data."""
        # Checkbox (col 0)
        chk = QTableWidgetItem()
        chk.setCheckState(Qt.Checked)
        chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        self.setItem(row, 0, chk)

        # Row number (col 1)
        self._set_cell(row, 1, str(row + 1), align=Qt.AlignCenter)

        # Domain (col 2)
        self._set_cell(row, 2, target.domain)

        # URL (col 3)
        self._set_cell(row, 3, target.url)

        # Status (col 4)
        self._set_status_cell(row, target.status)

        # Message (col 5)
        self._set_cell(row, 5, target.error_message or "")

        # Wait time (col 6)
        wait_text = str(target.wait_time) if target.wait_time is not None else ""
        self._set_cell(row, 6, wait_text, align=Qt.AlignCenter)

        # Notes (col 7)
        self._set_cell(row, 7, target.notes or "")

    def _set_cell(self, row: int, col: int, text: str, align: Qt.AlignmentFlag = Qt.AlignLeft | Qt.AlignVCenter):
        item = QTableWidgetItem(text)
        item.setTextAlignment(align)
        self.setItem(row, col, item)

    def _set_status_cell(self, row: int, status: str):
        item = QTableWidgetItem(status.replace("_", " ").title())
        item.setTextAlignment(Qt.AlignCenter)
        if status in STATUS_COLORS:
            fg, bg = STATUS_COLORS[status]
            item.setForeground(QColor(fg))
            item.setBackground(QColor(bg))
        font = QFont()
        font.setBold(True)
        item.setFont(font)
        self.setItem(row, 4, item)

    def update_target_status(self, row_index: int, status: str, message: str):
        """Update status and message for a given row."""
        if row_index < 0 or row_index >= len(self._targets):
            return
        self._targets[row_index].status = status
        self._targets[row_index].error_message = message
        self._set_status_cell(row_index, status)
        self._set_cell(row_index, 5, message)
        self.scrollToItem(self.item(row_index, 4))

    def get_checked_targets(self) -> List[ScrapingTarget]:
        """Return only targets whose checkbox is checked."""
        result = []
        for row in range(self.rowCount()):
            chk = self.item(row, 0)
            if chk and chk.checkState() == Qt.Checked:
                if row < len(self._targets):
                    result.append(self._targets[row])
        return result

    def get_selected_targets(self) -> List[ScrapingTarget]:
        """Return targets for the currently selected rows."""
        rows = set(idx.row() for idx in self.selectedIndexes())
        return [self._targets[r] for r in sorted(rows) if r < len(self._targets)]

    def get_all_targets(self) -> List[ScrapingTarget]:
        return list(self._targets)

    def reset_statuses(self):
        """Reset all target statuses to pending."""
        for row, target in enumerate(self._targets):
            target.status = "pending"
            target.error_message = ""
            self._set_status_cell(row, "pending")
            self._set_cell(row, 5, "")

    def select_all(self):
        for row in range(self.rowCount()):
            chk = self.item(row, 0)
            if chk:
                chk.setCheckState(Qt.Checked)

    def deselect_all(self):
        for row in range(self.rowCount()):
            chk = self.item(row, 0)
            if chk:
                chk.setCheckState(Qt.Unchecked)

    def _on_selection_changed(self):
        self.selection_changed.emit(len(self.selectedIndexes()))
