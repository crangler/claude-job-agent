"""Job Editor Dialog — file-based CRUD UI for job.py Job objects."""

import json
import re
from pathlib import Path
from typing import Optional

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QSplitter, QLabel, QLineEdit,
    QPushButton, QPlainTextEdit, QComboBox, QFormLayout,
    QMessageBox, QDialogButtonBox, QFileDialog, QWidget, QScrollArea,
    QFrame,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction, QFont

from job import WorkType

_CONFIG_PATH = Path.home() / ".claude_job_agent_config.json"


def _jobs_folder() -> str:
    """Return the jobs folder from preferences, or empty string if unset."""
    try:
        cfg = json.loads(_CONFIG_PATH.read_text())
        return cfg.get("jobs_folder", "")
    except Exception:
        return ""


# ── Import text edit with context menu ────────────────────────────────────────

class ImportTextEdit(QPlainTextEdit):
    """Plain text editor that offers right-click actions to push selected
    text into job form fields."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.copy_to_job_desc_cb = None
        self.copy_to_company_desc_cb = None
        self.add_to_benefits_cb = None

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        selected = self.textCursor().selectedText().strip()
        if selected:
            menu.addSeparator()
            act_job = QAction("Copy to Job Description", self)
            act_job.triggered.connect(
                lambda: self.copy_to_job_desc_cb and self.copy_to_job_desc_cb(selected)
            )
            menu.addAction(act_job)

            act_company = QAction("Copy to Company Description", self)
            act_company.triggered.connect(
                lambda: self.copy_to_company_desc_cb and self.copy_to_company_desc_cb(selected)
            )
            menu.addAction(act_company)

            act_benefits = QAction("Add to Benefits", self)
            act_benefits.triggered.connect(
                lambda: self.add_to_benefits_cb and self.add_to_benefits_cb(selected)
            )
            menu.addAction(act_benefits)

        menu.exec(event.globalPos())


# ── Main dialog ───────────────────────────────────────────────────────────────

class JobEditorDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Job Editor")
        self.setMinimumSize(1100, 700)
        self._current_path: Optional[Path] = None
        self._setup_ui()

    # ── UI construction ───────────────────────────────────────────────────────

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(6)

        # ── Top toolbar ───────────────────────────────────────────────────────
        toolbar = QHBoxLayout()
        for label, slot in [
            ("New",      self._new),
            ("Open…",    self._open),
            ("Save",     self._save),
            ("Save As…", self._save_as),
            ("Delete",   self._delete),
        ]:
            btn = QPushButton(label)
            btn.setFixedWidth(84)
            btn.clicked.connect(slot)
            toolbar.addWidget(btn)
        toolbar.addStretch()
        self._path_lbl = QLabel("Untitled")
        self._path_lbl.setStyleSheet("color: #888; font-style: italic;")
        toolbar.addWidget(self._path_lbl)
        layout.addLayout(toolbar)

        # ── Main splitter ─────────────────────────────────────────────────────
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_form_panel())
        splitter.addWidget(self._build_import_panel())
        splitter.setSizes([480, 520])
        layout.addWidget(splitter, 1)

        # ── Close button ──────────────────────────────────────────────────────
        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _build_form_panel(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(6)

        title_lbl = QLabel("Job Details")
        title_lbl.setFont(QFont("", 11, QFont.Weight.Bold))
        layout.addWidget(title_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        form_host = QWidget()
        form = QFormLayout(form_host)
        form.setSpacing(8)
        form.setContentsMargins(0, 0, 4, 0)

        self._position_input = QLineEdit()
        self._position_input.setPlaceholderText("e.g. Software Engineer")
        form.addRow("Position *:", self._position_input)

        self._company_input = QLineEdit()
        self._company_input.setPlaceholderText("e.g. Acme Corp")
        form.addRow("Company *:", self._company_input)

        self._location_input = QLineEdit()
        self._location_input.setPlaceholderText("e.g. Toronto, ON")
        form.addRow("Location *:", self._location_input)

        self._salary_input = QLineEdit()
        self._salary_input.setPlaceholderText("e.g. $80,000 – $100,000")
        form.addRow("Salary:", self._salary_input)

        self._work_type_combo = QComboBox()
        for wt in WorkType:
            self._work_type_combo.addItem(wt.value.title(), wt)
        self._set_work_type(WorkType.IN_OFFICE)
        form.addRow("Work Type *:", self._work_type_combo)

        form.addRow(QLabel("Company Description:"))
        self._company_desc_input = QPlainTextEdit()
        self._company_desc_input.setPlaceholderText("Describe the company…")
        self._company_desc_input.setMinimumHeight(80)
        self._company_desc_input.setMaximumHeight(140)
        form.addRow(self._company_desc_input)

        form.addRow(QLabel("Job Description *:"))
        self._job_desc_input = QPlainTextEdit()
        self._job_desc_input.setPlaceholderText("Full job description…")
        self._job_desc_input.setMinimumHeight(140)
        form.addRow(self._job_desc_input)

        form.addRow(QLabel("Benefits (one per line):"))
        self._benefits_input = QPlainTextEdit()
        self._benefits_input.setPlaceholderText("Health insurance\n401k\nRemote work…")
        self._benefits_input.setMinimumHeight(80)
        self._benefits_input.setMaximumHeight(140)
        form.addRow(self._benefits_input)

        scroll.setWidget(form_host)
        layout.addWidget(scroll)
        return widget

    def _build_import_panel(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(6, 0, 0, 0)
        layout.setSpacing(4)

        title_lbl = QLabel("Import Raw Job Posting")
        title_lbl.setFont(QFont("", 11, QFont.Weight.Bold))
        layout.addWidget(title_lbl)

        hint = QLabel("Paste a job posting here. Select text, then right-click to copy it to a field.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #888; font-size: 11px;")
        layout.addWidget(hint)

        self._import_edit = ImportTextEdit()
        self._import_edit.setPlaceholderText("Paste raw job posting here…")
        self._import_edit.copy_to_job_desc_cb = self._copy_to_job_desc
        self._import_edit.copy_to_company_desc_cb = self._copy_to_company_desc
        self._import_edit.add_to_benefits_cb = self._add_to_benefits
        layout.addWidget(self._import_edit)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        remove_md_btn = QPushButton("Remove MD")
        remove_md_btn.setFixedWidth(90)
        remove_md_btn.setToolTip("Strip markdown syntax from the imported text")
        remove_md_btn.clicked.connect(self._strip_markdown)
        btn_row.addWidget(remove_md_btn)

        clear_btn = QPushButton("Clear")
        clear_btn.setFixedWidth(72)
        clear_btn.clicked.connect(self._import_edit.clear)
        btn_row.addWidget(clear_btn)

        layout.addLayout(btn_row)
        return widget

    # ── Context menu callbacks ─────────────────────────────────────────────────

    def _copy_to_job_desc(self, text: str):
        existing = self._job_desc_input.toPlainText()
        self._job_desc_input.setPlainText((existing + "\n" + text).strip())

    def _copy_to_company_desc(self, text: str):
        existing = self._company_desc_input.toPlainText()
        self._company_desc_input.setPlainText((existing + "\n" + text).strip())

    def _add_to_benefits(self, text: str):
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        existing = self._benefits_input.toPlainText().strip()
        combined = (existing + "\n" + "\n".join(lines)).strip()
        self._benefits_input.setPlainText(combined)

    def _strip_markdown(self):
        text = self._import_edit.toPlainText()
        if not text:
            return
        text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)
        text = re.sub(r'\*{1,3}|_{1,3}', '', text)
        text = re.sub(r'`+', '', text)
        text = re.sub(r'\[([^\]]+)\]\([^\)]*\)', r'\1', text)
        text = re.sub(r'!\[([^\]]*)\]\([^\)]*\)', r'\1', text)
        text = re.sub(r'^>\s?', '', text, flags=re.MULTILINE)
        text = re.sub(r'^[-*_]{3,}\s*$', '', text, flags=re.MULTILINE)
        text = re.sub(r'^(\s*)([-*+]|\d+\.)\s+', r'\1', text, flags=re.MULTILINE)
        text = re.sub(r'\\(.)', r'\1', text)
        text = re.sub(r'\n{3,}', '\n\n', text)
        self._import_edit.setPlainText(text.strip())

    # ── File operations ───────────────────────────────────────────────────────

    def _new(self):
        self._clear_form()
        self._current_path = None
        self._path_lbl.setText("Untitled")

    def _open(self):
        start_dir = _jobs_folder()
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Job", start_dir, "JSON Files (*.json)"
        )
        if not path:
            return
        try:
            self._load_file(Path(path))
        except Exception as exc:
            QMessageBox.critical(self, "Open Error", str(exc))

    def _save(self):
        if self._current_path:
            self._write_file(self._current_path)
        else:
            self._save_as()

    def _save_as(self):
        start_dir = _jobs_folder()
        position = self._position_input.text().strip()
        company = self._company_input.text().strip()
        default_name = ""
        if position and company:
            safe = re.sub(r'[^\w\s-]', '', f"{position} - {company}").strip()
            default_name = re.sub(r'\s+', '_', safe) + ".json"
        start_path = str(Path(start_dir) / default_name) if start_dir else default_name
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Job", start_path, "JSON Files (*.json)"
        )
        if not path:
            return
        self._write_file(Path(path))

    def _delete(self):
        if self._current_path is None or not self._current_path.exists():
            QMessageBox.information(self, "Delete", "No saved file to delete.")
            return
        answer = QMessageBox.question(
            self, "Delete Job",
            f"Permanently delete \"{self._current_path.name}\"?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._current_path.unlink()
            self._new()
        except Exception as exc:
            QMessageBox.critical(self, "Delete Error", str(exc))

    def _write_file(self, path: Path):
        position = self._position_input.text().strip()
        company = self._company_input.text().strip()
        location = self._location_input.text().strip()
        job_desc = self._job_desc_input.toPlainText().strip()

        missing = [
            name for name, val in [
                ("Position", position), ("Company", company),
                ("Location", location), ("Job Description", job_desc),
            ] if not val
        ]
        if missing:
            QMessageBox.warning(
                self, "Required Fields",
                "The following fields are required:\n• " + "\n• ".join(missing)
            )
            return

        work_type: WorkType = self._work_type_combo.currentData()
        benefits = [b.strip() for b in self._benefits_input.toPlainText().splitlines() if b.strip()]

        data = {
            "position": position,
            "company": company,
            "location": location,
            "job_description": job_desc,
            "work_type": work_type.value,
            "salary": self._salary_input.text().strip() or None,
            "company_description": self._company_desc_input.toPlainText().strip() or None,
            "benefits": benefits,
        }
        try:
            path.write_text(json.dumps(data, indent=2))
            self._current_path = path
            self._path_lbl.setText(path.name)
        except Exception as exc:
            QMessageBox.critical(self, "Save Error", str(exc))

    # ── Form helpers ──────────────────────────────────────────────────────────

    def _load_file(self, path: Path):
        data = json.loads(path.read_text())
        self._clear_form()

        self._position_input.setText(data.get("position", ""))
        self._company_input.setText(data.get("company", ""))
        self._location_input.setText(data.get("location", ""))
        self._salary_input.setText(data.get("salary") or "")
        self._job_desc_input.setPlainText(data.get("job_description", ""))
        self._company_desc_input.setPlainText(data.get("company_description") or "")
        self._benefits_input.setPlainText("\n".join(data.get("benefits", [])))

        wt_value = data.get("work_type", WorkType.IN_OFFICE.value)
        for i in range(self._work_type_combo.count()):
            if self._work_type_combo.itemData(i).value == wt_value:
                self._work_type_combo.setCurrentIndex(i)
                break

        self._current_path = path
        self._path_lbl.setText(path.name)

    def _clear_form(self):
        self._position_input.clear()
        self._company_input.clear()
        self._location_input.clear()
        self._salary_input.clear()
        self._company_desc_input.clear()
        self._job_desc_input.clear()
        self._benefits_input.clear()
        self._set_work_type(WorkType.IN_OFFICE)

    def populate_from_search_result(self, job: dict):
        """Pre-fill the form from a search-result dict (from scraper.py)."""
        self._clear_form()

        self._position_input.setText(job.get("title", ""))
        self._company_input.setText(job.get("company", ""))
        self._location_input.setText(job.get("location", ""))

        # Build a salary string from min/max/currency if available
        sal_min = job.get("salary_min", "").strip()
        sal_max = job.get("salary_max", "").strip()
        currency = job.get("salary_currency", "").strip()
        if sal_min or sal_max:
            parts = " – ".join(p for p in [sal_min, sal_max] if p)
            salary_str = f"{currency} {parts}".strip() if currency else parts
            self._salary_input.setText(salary_str)

        # Company description (populated by Indeed)
        company_desc = job.get("company_description", "").strip()
        if company_desc:
            self._company_desc_input.setPlainText(company_desc)

        # Infer work type from is_remote flag
        is_remote = str(job.get("is_remote", "")).lower() in ("true", "1", "yes")
        self._set_work_type(WorkType.REMOTE if is_remote else WorkType.IN_OFFICE)

        # Populate the import panel with the full description for copy/paste editing
        description = job.get("description", "")
        self._import_edit.setPlainText(description)

    def _set_work_type(self, wt: WorkType):
        for i in range(self._work_type_combo.count()):
            if self._work_type_combo.itemData(i) == wt:
                self._work_type_combo.setCurrentIndex(i)
                return
