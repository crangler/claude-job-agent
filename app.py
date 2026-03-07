#!/usr/bin/env python3
"""PyQt6 GUI for the Claude Job Agent."""

import json
import os
import sys
from pathlib import Path
from typing import List, Dict, Optional

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QLabel, QLineEdit, QPushButton, QCheckBox, QSpinBox,
    QTableWidget, QTableWidgetItem, QTextBrowser, QFileDialog,
    QGroupBox, QFormLayout, QProgressBar, QStatusBar, QHeaderView,
    QScrollArea, QFrame, QTabWidget, QDialog, QDialogButtonBox,
    QPlainTextEdit, QMessageBox, QComboBox,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QAction

from scraper import search_jobs
from matcher import match_jobs_to_resume
from resume_parser import extract_resume_text


_CONFIG_PATH = Path.home() / ".claude_job_agent_config.json"


# ── Preferences dialog ────────────────────────────────────────────────────────

class PreferencesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(8)

        self._api_key_input = QLineEdit()
        self._api_key_input.setPlaceholderText("sk-ant-…")
        self._api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Anthropic API Key:", self._api_key_input)

        self._output_dir_input = QLineEdit("results")
        browse_btn = QPushButton("Browse…")
        browse_btn.setFixedWidth(72)
        browse_btn.clicked.connect(self._browse_output)
        dir_row = QHBoxLayout()
        dir_row.addWidget(self._output_dir_input)
        dir_row.addWidget(browse_btn)
        form.addRow("Default Output Folder:", dir_row)

        self._resume_folder_input = QLineEdit()
        self._resume_folder_input.setPlaceholderText("Folder where resumes are stored")
        browse_resume_btn = QPushButton("Browse…")
        browse_resume_btn.setFixedWidth(72)
        browse_resume_btn.clicked.connect(self._browse_resume_folder)
        resume_folder_row = QHBoxLayout()
        resume_folder_row.addWidget(self._resume_folder_input)
        resume_folder_row.addWidget(browse_resume_btn)
        form.addRow("Resume Folder:", resume_folder_row)

        self._jobs_folder_input = QLineEdit()
        self._jobs_folder_input.setPlaceholderText("Folder where job files are stored")
        browse_jobs_btn = QPushButton("Browse…")
        browse_jobs_btn.setFixedWidth(72)
        browse_jobs_btn.clicked.connect(self._browse_jobs_folder)
        jobs_folder_row = QHBoxLayout()
        jobs_folder_row.addWidget(self._jobs_folder_input)
        jobs_folder_row.addWidget(browse_jobs_btn)
        form.addRow("Jobs Folder:", jobs_folder_row)

        layout.addLayout(form)

        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btn_box.accepted.connect(self._save_and_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

        self._load()

    def _browse_output(self):
        path = QFileDialog.getExistingDirectory(self, "Select Default Output Folder")
        if path:
            self._output_dir_input.setText(path)

    def _browse_resume_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Select Resume Folder")
        if path:
            self._resume_folder_input.setText(path)

    def _browse_jobs_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Select Jobs Folder")
        if path:
            self._jobs_folder_input.setText(path)

    def _load(self):
        if _CONFIG_PATH.exists():
            try:
                cfg = json.loads(_CONFIG_PATH.read_text())
                self._api_key_input.setText(cfg.get("api_key", ""))
                self._output_dir_input.setText(cfg.get("output_dir", "results"))
                self._resume_folder_input.setText(cfg.get("resume_folder", ""))
                self._jobs_folder_input.setText(cfg.get("jobs_folder", ""))
            except Exception:
                pass

    def _save_and_accept(self):
        cfg = {
            "api_key": self._api_key_input.text().strip(),
            "output_dir": self._output_dir_input.text().strip() or "results",
            "resume_folder": self._resume_folder_input.text().strip(),
            "jobs_folder": self._jobs_folder_input.text().strip(),
        }
        _CONFIG_PATH.write_text(json.dumps(cfg, indent=2))
        if cfg["api_key"]:
            os.environ["ANTHROPIC_API_KEY"] = cfg["api_key"]
        self.accept()


# ── Claude API tester dialog ──────────────────────────────────────────────────

class ClaudeApiTesterDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Claude API Tester")
        self.setMinimumSize(960, 700)

        self._resume_text: Optional[str] = None

        if hasattr(parent, "resume_text") and parent.resume_text:
            self._resume_text = parent.resume_text

        self._setup_ui()

    def _setup_ui(self):
        from matcher import MATCH_SYSTEM_PROMPT, MATCH_USER_TEMPLATE

        layout = QVBoxLayout(self)
        layout.setSpacing(6)

        # ── Save / Load row ───────────────────────────────────────────────────
        io_row = QHBoxLayout()
        save_btn = QPushButton("Save Prompts…")
        save_btn.clicked.connect(self._save_prompts)
        load_btn = QPushButton("Load Prompts…")
        load_btn.clicked.connect(self._load_prompts)
        io_row.addWidget(save_btn)
        io_row.addWidget(load_btn)
        io_row.addStretch()
        layout.addLayout(io_row)

        # ── Main splitter: left = prompts, right = data + preview + response ──
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left panel ── System Prompt + User Template
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 4, 0)
        left_layout.setSpacing(4)

        left_layout.addWidget(QLabel("System Prompt:"))
        self._system_prompt = QPlainTextEdit()
        self._system_prompt.setPlainText(MATCH_SYSTEM_PROMPT)
        left_layout.addWidget(self._system_prompt, 2)

        left_layout.addWidget(QLabel("User Template:"))
        self._user_template = QPlainTextEdit()
        self._user_template.setPlainText(MATCH_USER_TEMPLATE)
        self._user_template.setPlaceholderText(
            "Use {resume}, {title}, {company}, {location}, {description} as placeholders."
        )
        left_layout.addWidget(self._user_template, 3)

        splitter.addWidget(left)

        # Right panel ── data selection + preview + response
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(4, 0, 0, 0)
        right_layout.setSpacing(6)

        # Resume box
        resume_box = QGroupBox("Resume")
        resume_row = QHBoxLayout(resume_box)
        self._resume_lbl = QLabel(
            f"✓ Loaded from main window ({len(self._resume_text):,} chars)"
            if self._resume_text else "No resume selected"
        )
        self._resume_lbl.setWordWrap(True)
        browse_resume_btn = QPushButton("Browse JSON…")
        browse_resume_btn.clicked.connect(self._browse_resume)
        resume_row.addWidget(self._resume_lbl, 1)
        resume_row.addWidget(browse_resume_btn)
        right_layout.addWidget(resume_box)

        # Job box
        job_box = QGroupBox("Job")
        job_row = QHBoxLayout(job_box)
        self._job_lbl = QLabel("No job selected")
        self._job_lbl.setWordWrap(True)
        browse_job_btn = QPushButton("Browse JSON…")
        browse_job_btn.clicked.connect(self._browse_job)
        job_row.addWidget(self._job_lbl, 1)
        job_row.addWidget(browse_job_btn)
        self._job_data: dict = {}
        right_layout.addWidget(job_box)

        # Preview box
        preview_box = QGroupBox("Final Prompt Preview")
        preview_layout = QVBoxLayout(preview_box)
        preview_layout.setSpacing(4)

        counts_row = QHBoxLayout()
        self._char_count_lbl = QLabel("Chars: —")
        self._token_count_lbl = QLabel("Tokens: —")
        build_btn = QPushButton("Build Prompt")
        build_btn.clicked.connect(self._build_prompt)
        count_tokens_btn = QPushButton("Count Tokens")
        count_tokens_btn.clicked.connect(self._count_tokens)
        counts_row.addWidget(self._char_count_lbl)
        counts_row.addWidget(self._token_count_lbl)
        counts_row.addStretch()
        counts_row.addWidget(build_btn)
        counts_row.addWidget(count_tokens_btn)
        preview_layout.addLayout(counts_row)

        self._prompt_preview = QPlainTextEdit()
        self._prompt_preview.setReadOnly(True)
        self._prompt_preview.setFixedHeight(130)
        preview_layout.addWidget(self._prompt_preview)

        right_layout.addWidget(preview_box)

        # Model + Send row
        model_row = QHBoxLayout()
        self._model_input = QLineEdit("claude-sonnet-4-6")
        self._run_btn = QPushButton("Send")
        self._run_btn.setFixedWidth(80)
        self._run_btn.clicked.connect(self._run)
        model_row.addWidget(QLabel("Model:"))
        model_row.addWidget(self._model_input)
        model_row.addWidget(self._run_btn)
        right_layout.addLayout(model_row)

        # Status row
        status_row = QHBoxLayout()
        self._api_progress = QProgressBar()
        self._api_progress.setRange(0, 0)
        self._api_progress.setFixedHeight(14)
        self._api_progress.setVisible(False)
        self._api_status_lbl = QLabel("")
        self._api_status_lbl.setStyleSheet("font-style: italic; color: #888;")
        status_row.addWidget(self._api_progress)
        status_row.addWidget(self._api_status_lbl, 1)
        right_layout.addLayout(status_row)

        # Response
        right_layout.addWidget(QLabel("Response:"))
        self._response = QPlainTextEdit()
        self._response.setReadOnly(True)
        right_layout.addWidget(self._response, 1)

        splitter.addWidget(right)
        splitter.setSizes([480, 480])
        layout.addWidget(splitter, 1)

        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    # ── Prompt save / load ────────────────────────────────────────────────────

    def _save_prompts(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Prompts", "prompts.json", "JSON Files (*.json)"
        )
        if not path:
            return
        data = {
            "system_prompt": self._system_prompt.toPlainText(),
            "user_template": self._user_template.toPlainText(),
        }
        Path(path).write_text(json.dumps(data, indent=2))

    def _load_prompts(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Prompts", "", "JSON Files (*.json)"
        )
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text())
            if "system_prompt" in data:
                self._system_prompt.setPlainText(data["system_prompt"])
            if "user_template" in data:
                self._user_template.setPlainText(data["user_template"])
        except Exception as exc:
            QMessageBox.warning(self, "Load Error", str(exc))

    # ── Resume / job selection ────────────────────────────────────────────────

    def _browse_resume(self):
        start_dir = ""
        try:
            cfg = json.loads(_CONFIG_PATH.read_text())
            start_dir = cfg.get("resume_folder", "")
        except Exception:
            pass
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Resume JSON", start_dir, "JSON Files (*.json)"
        )
        if not path:
            return
        try:
            self._resume_text = _resume_json_to_text(json.loads(Path(path).read_text()))
            name = Path(path).name
            self._resume_lbl.setText(f"✓ {name} ({len(self._resume_text):,} chars)")
        except Exception as exc:
            QMessageBox.warning(self, "Resume Error", str(exc))

    def _browse_job(self):
        start_dir = ""
        try:
            cfg = json.loads(_CONFIG_PATH.read_text())
            start_dir = cfg.get("jobs_folder", "")
        except Exception:
            pass
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Job JSON", start_dir, "JSON Files (*.json)"
        )
        if not path:
            return
        try:
            self._job_data = json.loads(Path(path).read_text())
            name = Path(path).name
            position = self._job_data.get("position", "")
            company = self._job_data.get("company", "")
            label = f"✓ {name}"
            if position and company:
                label += f"  ({position} @ {company})"
            self._job_lbl.setText(label)
        except Exception as exc:
            QMessageBox.warning(self, "Job Error", str(exc))

    def _get_job_fields(self):
        """Return (title, company, location, description) from loaded job file."""
        return (
            self._job_data.get("position", ""),
            self._job_data.get("company", ""),
            self._job_data.get("location", ""),
            self._job_data.get("job_description", ""),
        )

    # ── Prompt building ───────────────────────────────────────────────────────

    def _build_system_and_user(self):
        """Return (system_text, user_text) with variables substituted."""
        system = self._system_prompt.toPlainText()
        template = self._user_template.toPlainText()
        title, company, location, description = self._get_job_fields()
        resume = self._resume_text or ""
        try:
            user = template.format(
                resume=resume,
                title=title,
                company=company,
                location=location,
                description=description,
            )
        except KeyError:
            user = template
        return system, user

    def _build_prompt(self):
        """Build, display, and measure the final prompt."""
        system, user = self._build_system_and_user()
        combined = f"[SYSTEM]\n{system}\n\n[USER]\n{user}"
        self._prompt_preview.setPlainText(combined)
        total_chars = len(system) + len(user)
        self._char_count_lbl.setText(f"Chars: {total_chars:,}")
        self._token_count_lbl.setText("Tokens: —")
        return system, user

    def _count_tokens(self):
        system, user = self._build_prompt()
        if not user.strip():
            return
        try:
            import anthropic
            client = anthropic.Anthropic()
            resp = client.messages.count_tokens(
                model=self._model_input.text().strip() or "claude-sonnet-4-6",
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            self._token_count_lbl.setText(f"Tokens: {resp.input_tokens:,}")
        except Exception as exc:
            self._token_count_lbl.setText(f"Tokens: error")
            QMessageBox.warning(self, "Count Tokens Error", str(exc))

    # ── Send ─────────────────────────────────────────────────────────────────

    def _run(self):
        system, user = self._build_prompt()
        if not user.strip():
            return
        self._run_btn.setEnabled(False)
        self._response.clear()
        self._api_progress.setVisible(True)
        self._api_status_lbl.setStyleSheet("font-style: italic; color: #888;")
        self._api_status_lbl.setText("Sending request…")

        self._api_worker = ClaudeApiWorker(
            model=self._model_input.text().strip() or "claude-sonnet-4-6",
            system=system,
            user=user,
        )
        self._api_worker.finished.connect(self._on_api_response)
        self._api_worker.error.connect(self._on_api_error)
        self._api_worker.start()

    def _on_api_response(self, text: str):
        self._response.setPlainText(text)
        self._api_progress.setVisible(False)
        self._api_status_lbl.setStyleSheet("font-style: italic; color: #22c55e;")
        self._api_status_lbl.setText("Response received.")
        self._run_btn.setEnabled(True)

    def _on_api_error(self, msg: str):
        self._response.setPlainText(f"Error: {msg}")
        self._api_progress.setVisible(False)
        self._api_status_lbl.setStyleSheet("font-style: italic; color: #ef4444;")
        self._api_status_lbl.setText(f"Error: {msg}")
        self._run_btn.setEnabled(True)


# ── Background workers ────────────────────────────────────────────────────────

class ClaudeApiWorker(QThread):
    finished = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, model: str, system: str, user: str):
        super().__init__()
        self.model = model
        self.system = system
        self.user = user

    def run(self):
        try:
            import anthropic
            client = anthropic.Anthropic()
            kwargs: dict = {
                "model": self.model,
                "max_tokens": 1024,
                "messages": [{"role": "user", "content": self.user}],
            }
            if self.system.strip():
                kwargs["system"] = self.system
            msg = client.messages.create(**kwargs)
            self.finished.emit(msg.content[0].text)
        except Exception as exc:
            self.error.emit(str(exc))


class SearchWorker(QThread):
    jobs_found = pyqtSignal(list)
    error = pyqtSignal(str)
    status = pyqtSignal(str)

    def __init__(self, params: dict):
        super().__init__()
        self.params = params

    def run(self):
        try:
            self.status.emit("Searching for jobs…")
            jobs = search_jobs(**self.params)
            self.jobs_found.emit(jobs)
        except Exception as exc:
            self.error.emit(str(exc))


class MatchWorker(QThread):
    matched = pyqtSignal(list)
    error = pyqtSignal(str)
    status = pyqtSignal(str)

    def __init__(self, jobs: list, resume_text: str):
        super().__init__()
        self.jobs = jobs
        self.resume_text = resume_text

    def run(self):
        try:
            self.status.emit("Matching jobs to resume via Claude…")
            result = match_jobs_to_resume(self.jobs, self.resume_text)
            self.matched.emit(result)
        except Exception as exc:
            self.error.emit(str(exc))


# ── Main window ───────────────────────────────────────────────────────────────

class JobAgentApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.jobs: List[Dict] = []
        self.resume_text: Optional[str] = None
        self._pending_match_indices: List[int] = []
        self._setup_ui()
        self._load_prefs()

    # ── UI construction ───────────────────────────────────────────────────────

    def _setup_ui(self):
        self.setWindowTitle("Claude Job Agent")
        self.setMinimumSize(1200, 720)
        self._setup_menu()

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(splitter)

        splitter.addWidget(self._build_params_panel())
        splitter.addWidget(self._build_results_panel())
        splitter.addWidget(self._build_detail_panel())
        splitter.setSizes([270, 480, 440])

        # Status bar
        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._progress = QProgressBar()
        self._progress.setMaximumWidth(180)
        self._progress.setVisible(False)
        self._status_bar.addPermanentWidget(self._progress)
        self._status_bar.showMessage("Ready")

    def _build_params_panel(self) -> QWidget:
        outer = QWidget()
        outer.setMaximumWidth(290)
        layout = QVBoxLayout(outer)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(8)

        lbl = QLabel("Search Parameters")
        lbl.setFont(QFont("", 11, QFont.Weight.Bold))
        layout.addWidget(lbl)

        # Scrollable form
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        form_host = QWidget()
        form = QFormLayout(form_host)
        form.setSpacing(6)
        form.setContentsMargins(0, 0, 0, 0)

        self._kw_input = QLineEdit("Solutions Consultant")
        self._kw_input.setPlaceholderText("e.g. Solutions Consultant")
        form.addRow("Keywords:", self._kw_input)

        self._loc_input = QLineEdit("Glencairn, ON")
        form.addRow("Location:", self._loc_input)

        self._is_remote_chk = QCheckBox("Remote positions only")
        form.addRow("", self._is_remote_chk)

        self._country_input = QLineEdit("Canada")
        form.addRow("Country:", self._country_input)

        # Sites
        sites_box = QGroupBox("Job Sites")
        sl = QVBoxLayout(sites_box)
        sl.setSpacing(2)
        self._chk_linkedin = QCheckBox("LinkedIn")
        self._chk_linkedin.setChecked(True)
        self._chk_indeed = QCheckBox("Indeed")
        self._chk_indeed.setChecked(True)
        self._chk_glassdoor = QCheckBox("Glassdoor")
        self._chk_glassdoor.setChecked(True)
        self._chk_zip = QCheckBox("ZipRecruiter")
        self._chk_google = QCheckBox("Google Jobs")
        for chk in (self._chk_linkedin, self._chk_indeed,
                    self._chk_glassdoor, self._chk_zip, self._chk_google):
            sl.addWidget(chk)
        form.addRow(sites_box)

        self._results_spin = QSpinBox()
        self._results_spin.setRange(1, 100)
        self._results_spin.setValue(20)
        form.addRow("Results:", self._results_spin)

        self._hours_spin = QSpinBox()
        self._hours_spin.setRange(1, 720)
        self._hours_spin.setValue(72)
        form.addRow("Max age (hrs):", self._hours_spin)

        scroll.setWidget(form_host)
        layout.addWidget(scroll)

        # Action buttons
        self._search_btn = QPushButton("Search Jobs")
        self._search_btn.setMinimumHeight(34)
        self._search_btn.clicked.connect(self._run_search)
        layout.addWidget(self._search_btn)

        # Resume picker
        resume_box = QGroupBox("Resume (for AI matching)")
        rl = QVBoxLayout(resume_box)
        self._resume_lbl = QLabel("No resume selected")
        self._resume_lbl.setWordWrap(True)
        browse_btn = QPushButton("Browse PDF…")
        browse_btn.clicked.connect(self._browse_resume)
        rl.addWidget(self._resume_lbl)
        rl.addWidget(browse_btn)
        layout.addWidget(resume_box)

        # Action buttons
        self._match_btn = QPushButton("Match with Resume (AI)")
        self._match_btn.setMinimumHeight(34)
        self._match_btn.setEnabled(False)
        self._match_btn.clicked.connect(self._run_match)
        layout.addWidget(self._match_btn)

        return outer

    def _build_results_panel(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(4)

        header = QHBoxLayout()
        lbl = QLabel("Results")
        lbl.setFont(QFont("", 11, QFont.Weight.Bold))
        self._count_lbl = QLabel("0 jobs")
        self._toggle_all_btn = QPushButton("Deselect All")
        self._toggle_all_btn.setFixedWidth(100)
        self._toggle_all_btn.setEnabled(False)
        self._toggle_all_btn.clicked.connect(self._toggle_all_checks)
        header.addWidget(lbl)
        header.addStretch()
        header.addWidget(self._toggle_all_btn)
        header.addWidget(self._count_lbl)
        layout.addLayout(header)

        self._table = QTableWidget()
        self._table.setColumnCount(6)
        self._table.setHorizontalHeaderLabels(["", "Score", "Title", "Company", "Location", "Site"])
        hh = self._table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)  # checkbox
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)  # score
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)           # title
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)  # company
        hh.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)  # location
        hh.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)  # site
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        self._table.itemSelectionChanged.connect(self._on_selection_changed)
        layout.addWidget(self._table)

        return widget

    def _build_detail_panel(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        lbl = QLabel("Job Details")
        lbl.setFont(QFont("", 11, QFont.Weight.Bold))
        layout.addWidget(lbl)

        self._tabs = QTabWidget()

        self._desc_browser = QTextBrowser()
        self._desc_browser.setOpenExternalLinks(True)
        self._tabs.addTab(self._desc_browser, "Description")

        self._match_browser = QTextBrowser()
        self._match_browser.setOpenExternalLinks(True)
        self._tabs.addTab(self._match_browser, "Match Analysis")

        layout.addWidget(self._tabs)
        return widget

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _selected_sites(self) -> List[str]:
        mapping = [
            (self._chk_linkedin,  "linkedin"),
            (self._chk_indeed,    "indeed"),
            (self._chk_glassdoor, "glassdoor"),
            (self._chk_zip,       "zip_recruiter"),
            (self._chk_google,    "google"),
        ]
        return [site for chk, site in mapping if chk.isChecked()]

    def _set_busy(self, busy: bool):
        self._search_btn.setEnabled(not busy)
        self._match_btn.setEnabled(not busy and bool(self.resume_text and self.jobs))
        self._progress.setVisible(busy)
        if busy:
            self._progress.setRange(0, 0)  # indeterminate

    def _show_status(self, msg: str):
        self._status_bar.showMessage(msg)

    # ── Menu bar ──────────────────────────────────────────────────────────────

    def _setup_menu(self):
        menubar = self.menuBar()

        file_menu = menubar.addMenu("File")
        save_action = QAction("Save", self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self._save)
        file_menu.addAction(save_action)

        tools_menu = menubar.addMenu("Tools")
        api_tester_action = QAction("Claude API Tester", self)
        api_tester_action.triggered.connect(self._open_api_tester)
        tools_menu.addAction(api_tester_action)

        resume_action = QAction("Create Resume", self)
        resume_action.triggered.connect(self._open_resume_editor)
        tools_menu.addAction(resume_action)

        create_job_action = QAction("Create Job", self)
        create_job_action.triggered.connect(self._open_job_editor)
        tools_menu.addAction(create_job_action)

        edit_menu = menubar.addMenu("Edit")
        prefs_action = QAction("Preferences", self)
        prefs_action.triggered.connect(self._open_preferences)
        edit_menu.addAction(prefs_action)

    def _load_prefs(self):
        if _CONFIG_PATH.exists():
            try:
                cfg = json.loads(_CONFIG_PATH.read_text())
                if cfg.get("api_key"):
                    os.environ.setdefault("ANTHROPIC_API_KEY", cfg["api_key"])
            except Exception:
                pass

    def _save(self):
        if not self.jobs:
            QMessageBox.information(self, "Save", "No jobs to save yet.")
            return
        output_dir = QFileDialog.getExistingDirectory(self, "Select Output Folder", "results")
        if not output_dir:
            return
        try:
            from output import save_results
            output_path = save_results(self.jobs, [], output_dir)
            QMessageBox.information(self, "Saved", f"Results saved to:\n{output_path}")
        except Exception as exc:
            QMessageBox.critical(self, "Save Error", str(exc))

    def _open_api_tester(self):
        ClaudeApiTesterDialog(self).exec()

    def _open_resume_editor(self):
        from resume_editor import ResumeEditorDialog
        ResumeEditorDialog(self).exec()

    def _open_job_editor(self):
        from job_editor import JobEditorDialog
        JobEditorDialog(self).exec()

    def _open_preferences(self):
        PreferencesDialog(self).exec()

    # ── Resume ────────────────────────────────────────────────────────────────

    def _browse_resume(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Resume PDF", "", "PDF Files (*.pdf)"
        )
        if not path:
            return
        try:
            self.resume_text = extract_resume_text(path)
            name = path.rsplit("/", 1)[-1]
            self._resume_lbl.setText(f"\u2713 {name}")
            self._show_status(f"Resume loaded — {len(self.resume_text):,} characters")
            if self.jobs:
                self._match_btn.setEnabled(True)
        except Exception as exc:
            self._resume_lbl.setText("Error loading resume")
            self._show_status(f"Resume error: {exc}")

    # ── Search ────────────────────────────────────────────────────────────────

    def _run_search(self):
        keywords = self._kw_input.text().strip()
        if not keywords:
            self._show_status("Please enter search keywords.")
            return
        sites = self._selected_sites()
        if not sites:
            self._show_status("Please select at least one job site.")
            return

        params = {
            "keywords": keywords,
            "location": self._loc_input.text().strip() or "Glencairn, ON",
            "country": self._country_input.text().strip() or "Canada",
            "sites": sites,
            "results_wanted": self._results_spin.value(),
            "hours_old": self._hours_spin.value(),
            "is_remote": self._is_remote_chk.isChecked(),
            #"linkedin_fetch_description":True,
            "proxies":["208.195.175.46:65095", "208.195.175.45:65095", "localhost"],
        }

        self._set_busy(True)
        self._search_worker = SearchWorker(params)
        self._search_worker.jobs_found.connect(self._on_jobs_found)
        self._search_worker.error.connect(self._on_search_error)
        self._search_worker.status.connect(self._show_status)
        self._search_worker.start()

    def _on_jobs_found(self, jobs: List[Dict]):
        self.jobs = jobs
        self._populate_table(jobs)
        self._set_busy(False)
        self._count_lbl.setText(f"{len(jobs)} jobs")
        self._show_status(f"Found {len(jobs)} jobs.")

    def _on_search_error(self, msg: str):
        self._set_busy(False)
        self._show_status(f"Search error: {msg}")

    # ── AI Matching ───────────────────────────────────────────────────────────

    def _run_match(self):
        if not self.jobs or not self.resume_text:
            return

        self._pending_match_indices = []
        for row in range(self._table.rowCount()):
            chk_item = self._table.item(row, 0)
            if chk_item and chk_item.checkState() == Qt.CheckState.Checked:
                job_idx = chk_item.data(Qt.ItemDataRole.UserRole)
                if job_idx is not None:
                    self._pending_match_indices.append(job_idx)

        if not self._pending_match_indices:
            self._show_status("No jobs selected — check rows to include in matching.")
            return

        jobs_to_match = [self.jobs[i] for i in self._pending_match_indices]
        self._set_busy(True)
        self._match_worker = MatchWorker(jobs_to_match, self.resume_text)
        self._match_worker.matched.connect(self._on_matched)
        self._match_worker.error.connect(self._on_match_error)
        self._match_worker.status.connect(self._show_status)
        self._match_worker.start()

    def _on_matched(self, matched_jobs: List[Dict]):
        for matched_job, original_idx in zip(matched_jobs, self._pending_match_indices):
            self.jobs[original_idx] = matched_job
        self._populate_table(self.jobs)
        self._set_busy(False)
        n = len(matched_jobs)
        self._show_status(f"Matched {n} job{'s' if n != 1 else ''} to resume.")

    def _on_match_error(self, msg: str):
        self._set_busy(False)
        self._show_status(f"Match error: {msg}")

    # ── Select / deselect all ─────────────────────────────────────────────────

    def _toggle_all_checks(self):
        any_unchecked = any(
            self._table.item(row, 0).checkState() == Qt.CheckState.Unchecked
            for row in range(self._table.rowCount())
            if self._table.item(row, 0)
        )
        target = Qt.CheckState.Checked if any_unchecked else Qt.CheckState.Unchecked
        for row in range(self._table.rowCount()):
            chk_item = self._table.item(row, 0)
            if chk_item:
                chk_item.setCheckState(target)
        self._update_toggle_btn_label()

    def _update_toggle_btn_label(self):
        all_checked = all(
            self._table.item(row, 0).checkState() == Qt.CheckState.Checked
            for row in range(self._table.rowCount())
            if self._table.item(row, 0)
        )
        self._toggle_all_btn.setText("Deselect All" if all_checked else "Select All")

    # ── Table population ──────────────────────────────────────────────────────

    def _populate_table(self, jobs: List[Dict]):
        # Sort: scored jobs by score desc, then unscored alphabetically
        scored = sorted(
            [(i, j) for i, j in enumerate(jobs) if isinstance(j.get("match_score"), int)],
            key=lambda x: x[1]["match_score"], reverse=True,
        )
        unscored = [(i, j) for i, j in enumerate(jobs) if not isinstance(j.get("match_score"), int)]
        ordered = scored + unscored

        self._table.setRowCount(0)
        for job_idx, job in ordered:
            row = self._table.rowCount()
            self._table.insertRow(row)

            # Col 0: checkbox — stores job index for all later lookups
            chk_item = QTableWidgetItem()
            chk_item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            chk_item.setCheckState(Qt.CheckState.Checked)
            chk_item.setData(Qt.ItemDataRole.UserRole, job_idx)
            self._table.setItem(row, 0, chk_item)

            # Col 1: score
            score = job.get("match_score")
            score_item = QTableWidgetItem(str(score) if isinstance(score, int) else "—")
            score_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if isinstance(score, int):
                if score >= 75:
                    score_item.setForeground(QColor("#22c55e"))
                elif score >= 50:
                    score_item.setForeground(QColor("#eab308"))
                else:
                    score_item.setForeground(QColor("#ef4444"))
            self._table.setItem(row, 1, score_item)

            self._table.setItem(row, 2, QTableWidgetItem(job.get("title", "")))
            self._table.setItem(row, 3, QTableWidgetItem(job.get("company", "")))
            self._table.setItem(row, 4, QTableWidgetItem(job.get("location", "")))
            self._table.setItem(row, 5, QTableWidgetItem(job.get("site", "")))

        self._toggle_all_btn.setEnabled(self._table.rowCount() > 0)
        self._update_toggle_btn_label()

    # ── Detail panel ──────────────────────────────────────────────────────────

    def _on_selection_changed(self):
        row = self._table.currentRow()
        if row < 0:
            return
        chk_item = self._table.item(row, 0)
        if chk_item is None:
            return
        job_idx = chk_item.data(Qt.ItemDataRole.UserRole)
        if job_idx is not None and 0 <= job_idx < len(self.jobs):
            job = self.jobs[job_idx]
            self._render_description_tab(job)
            self._render_match_tab(job)

    def _job_header_html(self, job: Dict) -> str:
        """Shared job header (title, company, meta, salary, link) as HTML."""
        parts: List[str] = []
        title = job.get("title", "Unknown Title")
        company = job.get("company", "Unknown Company")
        parts.append(f"<h2 style='margin-bottom:2px'>{_esc(title)}</h2>")
        parts.append(f"<h3 style='margin-top:0;color:#888'>{_esc(company)}</h3>")

        chips = []
        if job.get("location"):
            chips.append(f"&#128205; {_esc(job['location'])}")
        if job.get("job_type"):
            chips.append(f"&#128188; {_esc(job['job_type'])}")
        if job.get("site"):
            chips.append(f"&#128279; {_esc(job['site'])}")
        if job.get("date_posted"):
            chips.append(f"&#128197; {_esc(job['date_posted'])}")
        if chips:
            parts.append("<p style='color:#555'>" + " &nbsp;|&nbsp; ".join(chips) + "</p>")

        sal_min = job.get("salary_min", "")
        sal_max = job.get("salary_max", "")
        sal_cur = job.get("salary_currency", "")
        if sal_min or sal_max:
            parts.append(f"<p><b>Salary:</b> {_esc(sal_cur)} {_esc(sal_min)}–{_esc(sal_max)}</p>")

        url = job.get("job_url", "")
        if url:
            parts.append(f'<p><a href="{url}">Apply / View Posting &#8594;</a></p>')

        parts.append("<hr/>")
        return "".join(parts)

    def _render_description_tab(self, job: Dict):
        """Tab 1: header as HTML, then job description rendered as markdown."""
        self._desc_browser.setHtml(self._job_header_html(job))

        desc = job.get("description", "").strip() or "No description available."
        # Append description as markdown via a second document pass.
        # QTextBrowser supports setMarkdown but we need the header too, so we
        # append the markdown text into the existing HTML document via cursor.
        cursor = self._desc_browser.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self._desc_browser.setTextCursor(cursor)

        # Insert the description as markdown into a fresh browser below the header.
        # Simplest reliable approach: render markdown to HTML ourselves so we can
        # concatenate it with the header HTML in a single setHtml call.
        self._desc_browser.setHtml(self._job_header_html(job) + _md_to_html(desc))

    def _render_match_tab(self, job: Dict):
        """Tab 2: AI match analysis, or a prompt to run matching."""
        parts: List[str] = []
        parts.append(self._job_header_html(job))

        score = job.get("match_score")
        if not isinstance(score, int):
            parts.append(
                "<p style='color:#888'><em>No match data yet. "
                "Load a resume and click <b>Match with Resume (AI)</b>.</em></p>"
            )
            self._match_browser.setHtml("".join(parts))
            return

        rec = job.get("recommendation", "")
        summary = job.get("match_summary", "")
        color = "#22c55e" if score >= 75 else "#eab308" if score >= 50 else "#ef4444"

        parts.append(
            f"<p style='font-size:1.1em'><b>Match Score:</b> "
            f"<span style='color:{color};font-size:1.4em'><b>{score}%</b></span>"
            + (f" &mdash; <em>{_esc(rec)}</em>" if rec else "")
            + "</p>"
        )
        if summary:
            parts.append(f"<p><em>{_esc(summary)}</em></p>")
        parts.append("<hr/>")

        strengths = job.get("strengths", [])
        if strengths:
            parts.append("<h3>Strengths</h3><ul>")
            for s in strengths:
                parts.append(f"<li>{_esc(s)}</li>")
            parts.append("</ul>")

        gaps = job.get("gaps", [])
        if gaps:
            parts.append("<h3>Gaps</h3><ul>")
            for g in gaps:
                parts.append(f"<li>{_esc(g)}</li>")
            parts.append("</ul>")

        self._match_browser.setHtml("".join(parts))


# ── Utility ───────────────────────────────────────────────────────────────────

def _resume_json_to_text(data: dict) -> str:
    """Convert a resume JSON dict (from resume_editor) to a plain-text string
    suitable for use in prompt templates."""
    lines = []

    if data.get("fullname"):
        lines.append(data["fullname"])
    for key in ("phone", "email"):
        if data.get(key):
            lines.append(data[key])
    if lines:
        lines.append("")

    if data.get("summary"):
        lines += ["SUMMARY", data["summary"], ""]

    skills = data.get("skills", [])
    if skills:
        lines.append("SKILLS")
        lines.append(", ".join(
            f"{s['name']} ({s.get('level', '')})" if s.get("level") else s["name"]
            for s in skills
        ))
        lines.append("")

    experience = data.get("experience", [])
    if experience:
        lines.append("EXPERIENCE")
        for pos in experience:
            header = pos.get("job_title", "")
            if pos.get("company"):
                header += f" — {pos['company']}"
            dates = " | ".join(filter(None, [pos.get("start_date"), pos.get("end_date")]))
            if dates:
                header += f" ({dates})"
            lines.append(header)
            if pos.get("description"):
                lines.append(pos["description"])
            lines.append("")

    projects = data.get("projects", [])
    if projects:
        lines.append("PROJECTS")
        for proj in projects:
            lines.append(proj.get("name", ""))
            if proj.get("description"):
                lines.append(proj["description"])
            if proj.get("skills"):
                lines.append("Skills: " + ", ".join(proj["skills"]))
            lines.append("")

    return "\n".join(lines).strip()


def _esc(text: str) -> str:
    """Minimal HTML escaping for display text."""
    return (text
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;"))


def _md_to_html(text: str) -> str:
    """Convert markdown text to an HTML fragment.

    Uses the `markdown` library when available; falls back to escaped
    pre-wrap text so the function is always safe to call.
    """
    try:
        import markdown as _md
        return _md.markdown(text, extensions=["nl2br"])
    except ImportError:
        return "<p style='white-space:pre-wrap'>" + _esc(text) + "</p>"


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = JobAgentApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
