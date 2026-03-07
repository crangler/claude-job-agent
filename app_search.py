"""
app_search.py — PyQt6 job search UI using scraper.py
"""

import sys
import os
import json
from pathlib import Path
from typing import List, Dict, Optional

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QGroupBox, QLabel, QLineEdit, QSpinBox, QCheckBox,
    QComboBox, QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QSplitter, QTextBrowser, QMessageBox, QFileDialog, QDialog, QMenu,
    QFormLayout, QProgressBar, QPlainTextEdit, QDialogButtonBox,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QUrl
from PyQt6.QtGui import QDesktopServices, QAction

try:
    import markdown as md_lib
    MARKDOWN_AVAILABLE = True
except ImportError:
    MARKDOWN_AVAILABLE = False

from scraper import search_jobs
from job_editor import JobEditorDialog

DEFAULT_PARAMS_PATH = Path(__file__).parent / "default_params.json"
_CONFIG_PATH = Path.home() / ".claude_job_agent_config.json"

# Columns displayed in the results table (description shown separately)
RESULT_COLUMNS = [
    ("title",                  "Title"),
    ("company",                "Company"),
    ("location",               "Location"),
    ("site",                   "Site"),
    ("job_type",               "Job Type"),
    ("is_remote",              "Remote"),
    ("job_level",              "Level"),
    ("job_function",           "Function"),
    ("company_industry",       "Industry"),
    ("company_employees_label","Employees"),
    ("company_revenue_label",  "Revenue"),
    ("salary_min",             "Sal. Min"),
    ("salary_max",             "Sal. Max"),
    ("salary_currency",        "Currency"),
    ("salary_interval",        "Interval"),
    ("salary_source",          "Sal. Source"),
    ("date_posted",            "Date Posted"),
    ("emails",                 "Emails"),
    ("job_url",                "Job URL"),
    ("company_url",            "Company URL"),
]


def _resume_json_to_text(data: dict) -> str:
    """Convert a resume JSON dict (from resume_editor) to plain text for prompt templates."""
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
    for exp in data.get("experience", []):
        header = exp.get("job_title", "")
        if exp.get("company"):
            header += f" — {exp['company']}"
        dates = " | ".join(filter(None, [exp.get("start_date"), exp.get("end_date")]))
        if dates:
            header += f" ({dates})"
        lines.append(header)
        if exp.get("description"):
            lines.append(exp["description"])
        lines.append("")
    for proj in data.get("projects", []):
        lines.append(proj.get("name", ""))
        if proj.get("description"):
            lines.append(proj["description"])
        if proj.get("skills"):
            lines.append("Skills: " + ", ".join(proj["skills"]))
        lines.append("")
    return "\n".join(lines).strip()


# ── Preferences dialog ─────────────────────────────────────────────────────────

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


# ── Claude API tester dialog ───────────────────────────────────────────────────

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


class ClaudeApiTesterDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Claude API Tester")
        self.setMinimumSize(960, 700)
        self._resume_text: Optional[str] = None
        self._setup_ui()

    def _setup_ui(self):
        from matcher import MATCH_SYSTEM_PROMPT, MATCH_USER_TEMPLATE

        layout = QVBoxLayout(self)
        layout.setSpacing(6)

        io_row = QHBoxLayout()
        save_btn = QPushButton("Save Prompts…")
        save_btn.clicked.connect(self._save_prompts)
        load_btn = QPushButton("Load Prompts…")
        load_btn.clicked.connect(self._load_prompts)
        io_row.addWidget(save_btn)
        io_row.addWidget(load_btn)
        io_row.addStretch()
        layout.addLayout(io_row)

        splitter = QSplitter(Qt.Orientation.Horizontal)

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

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(4, 0, 0, 0)
        right_layout.setSpacing(6)

        resume_box = QGroupBox("Resume")
        resume_row = QHBoxLayout(resume_box)
        self._resume_lbl = QLabel("No resume selected")
        self._resume_lbl.setWordWrap(True)
        browse_resume_btn = QPushButton("Browse JSON…")
        browse_resume_btn.clicked.connect(self._browse_resume)
        resume_row.addWidget(self._resume_lbl, 1)
        resume_row.addWidget(browse_resume_btn)
        right_layout.addWidget(resume_box)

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

        model_row = QHBoxLayout()
        self._model_input = QLineEdit("claude-sonnet-4-6")
        self._run_btn = QPushButton("Send")
        self._run_btn.setFixedWidth(80)
        self._run_btn.clicked.connect(self._run)
        model_row.addWidget(QLabel("Model:"))
        model_row.addWidget(self._model_input)
        model_row.addWidget(self._run_btn)
        right_layout.addLayout(model_row)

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

    def _save_prompts(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Prompts", "prompts.json", "JSON Files (*.json)"
        )
        if not path:
            return
        Path(path).write_text(json.dumps({
            "system_prompt": self._system_prompt.toPlainText(),
            "user_template": self._user_template.toPlainText(),
        }, indent=2))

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

    def _browse_resume(self):
        start_dir = ""
        try:
            start_dir = json.loads(_CONFIG_PATH.read_text()).get("resume_folder", "")
        except Exception:
            pass
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Resume JSON", start_dir, "JSON Files (*.json)"
        )
        if not path:
            return
        try:
            self._resume_text = _resume_json_to_text(json.loads(Path(path).read_text()))
            self._resume_lbl.setText(f"✓ {Path(path).name} ({len(self._resume_text):,} chars)")
        except Exception as exc:
            QMessageBox.warning(self, "Resume Error", str(exc))

    def _browse_job(self):
        start_dir = ""
        try:
            start_dir = json.loads(_CONFIG_PATH.read_text()).get("jobs_folder", "")
        except Exception:
            pass
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Job JSON", start_dir, "JSON Files (*.json)"
        )
        if not path:
            return
        try:
            self._job_data = json.loads(Path(path).read_text())
            label = f"✓ {Path(path).name}"
            position = self._job_data.get("position", "")
            company = self._job_data.get("company", "")
            if position and company:
                label += f"  ({position} @ {company})"
            self._job_lbl.setText(label)
        except Exception as exc:
            QMessageBox.warning(self, "Job Error", str(exc))

    def _get_job_fields(self):
        return (
            self._job_data.get("position", ""),
            self._job_data.get("company", ""),
            self._job_data.get("location", ""),
            self._job_data.get("job_description", ""),
        )

    def _build_system_and_user(self):
        system = self._system_prompt.toPlainText()
        template = self._user_template.toPlainText()
        title, company, location, description = self._get_job_fields()
        try:
            user = template.format(
                resume=self._resume_text or "",
                title=title, company=company,
                location=location, description=description,
            )
        except KeyError:
            user = template
        return system, user

    def _build_prompt(self):
        system, user = self._build_system_and_user()
        self._prompt_preview.setPlainText(f"[SYSTEM]\n{system}\n\n[USER]\n{user}")
        self._char_count_lbl.setText(f"Chars: {len(system) + len(user):,}")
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
            self._token_count_lbl.setText("Tokens: error")
            QMessageBox.warning(self, "Count Tokens Error", str(exc))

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
            system=system, user=user,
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


class SearchWorker(QThread):
    results_ready = pyqtSignal(list)
    error_occurred = pyqtSignal(str)

    def __init__(self, kwargs: dict):
        super().__init__()
        self.kwargs = kwargs

    def run(self):
        try:
            jobs = search_jobs(**self.kwargs)
            self.results_ready.emit(jobs)
        except Exception as e:
            self.error_occurred.emit(str(e))


class JobSearchApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Job Search")
        self.setMinimumSize(1400, 850)
        self._jobs: List[Dict] = []
        self._worker = None
        self._build_ui()
        self._build_menu()
        self._auto_load_default_params()

    # ------------------------------------------------------------------
    # Menu bar
    # ------------------------------------------------------------------

    def _build_menu(self):
        mb = self.menuBar()

        # File menu
        file_menu = mb.addMenu("File")

        open_action = QAction("Open…", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self._on_file_open)
        file_menu.addAction(open_action)

        save_action = QAction("Save…", self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self._on_file_save)
        file_menu.addAction(save_action)

        file_menu.addSeparator()

        save_params_action = QAction("Save Parameters…", self)
        save_params_action.triggered.connect(self._on_params_save)
        file_menu.addAction(save_params_action)

        load_params_action = QAction("Load Parameters…", self)
        load_params_action.triggered.connect(self._on_params_load)
        file_menu.addAction(load_params_action)

        file_menu.addSeparator()

        save_default_action = QAction("Save as Default Parameters", self)
        save_default_action.triggered.connect(self._on_params_save_default)
        file_menu.addAction(save_default_action)

        self._load_default_action = QAction("Load Default Parameters", self)
        self._load_default_action.triggered.connect(self._on_params_load_default)
        self._load_default_action.setEnabled(DEFAULT_PARAMS_PATH.exists())
        file_menu.addAction(self._load_default_action)

        # Tools menu
        tools_menu = mb.addMenu("Tools")

        api_tester_action = QAction("Claude API Tester", self)
        api_tester_action.triggered.connect(self._open_api_tester)
        tools_menu.addAction(api_tester_action)

        resume_action = QAction("Create Resume", self)
        resume_action.triggered.connect(self._open_resume_editor)
        tools_menu.addAction(resume_action)

        create_job_action = QAction("Create Job", self)
        create_job_action.triggered.connect(self._open_job_editor_empty)
        tools_menu.addAction(create_job_action)

        # Edit menu
        edit_menu = mb.addMenu("Edit")

        prefs_action = QAction("Preferences", self)
        prefs_action.triggered.connect(self._open_preferences)
        edit_menu.addAction(prefs_action)

        # About menu
        about_menu = mb.addMenu("About")

        jobspy_action = QAction("Python-Jobspy", self)
        jobspy_action.triggered.connect(self._on_about_jobspy)
        about_menu.addAction(jobspy_action)

        app_action = QAction("About Job Search", self)
        app_action.triggered.connect(self._on_about_app)
        about_menu.addAction(app_action)

    # ------------------------------------------------------------------
    # File menu handlers
    # ------------------------------------------------------------------

    # Keys that must be present in every job dict for a valid save file
    _JOB_KEYS = {key for key, _ in RESULT_COLUMNS} | {"description"}

    def _on_file_save(self) -> bool:
        """Save current results to a user-chosen file. Returns True on success."""
        if not self._jobs:
            QMessageBox.information(self, "Save", "No results to save.")
            return False
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Results", "", "JSON Files (*.json)"
        )
        if not path:
            return False
        if not path.endswith(".json"):
            path += ".json"
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self._jobs, f, ensure_ascii=False, indent=2)
            self.status_label.setText(f"Saved {len(self._jobs)} job(s) to {path}")
            return True
        except Exception as e:
            QMessageBox.critical(self, "Save Error", str(e))
            return False

    def _on_clear_results(self):
        """Prompt to save, then clear the results table and description panel."""
        if not self._jobs:
            return  # Nothing to clear

        reply = QMessageBox.question(
            self,
            "Clear Results",
            "Save results before clearing?",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
            | QMessageBox.StandardButton.Cancel,
        )
        if reply == QMessageBox.StandardButton.Cancel:
            return
        if reply == QMessageBox.StandardButton.Yes:
            saved = self._on_file_save()
            if not saved:
                return  # User cancelled the save dialog or an error occurred

        self._jobs = []
        self.table.setRowCount(0)
        self.desc_browser.clear()
        self.status_label.setText("Results cleared.")

    def _on_file_open(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Results", "", "JSON Files (*.json)"
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            QMessageBox.critical(self, "Open Error", f"Could not read file:\n{e}")
            return

        # Validate structure
        if not isinstance(data, list) or not data:
            QMessageBox.warning(self, "Invalid File", "File must contain a non-empty JSON array.")
            return
        missing = []
        for i, item in enumerate(data):
            if not isinstance(item, dict):
                QMessageBox.warning(self, "Invalid File", f"Item {i} is not an object.")
                return
            absent = self._JOB_KEYS - item.keys()
            if absent:
                missing.append((i, absent))
        if missing:
            sample = ", ".join(sorted(missing[0][1]))
            QMessageBox.warning(
                self,
                "Invalid File",
                f"Item {missing[0][0]} is missing required keys: {sample}\n"
                f"({len(missing)} item(s) affected)",
            )
            return

        self._on_results(data)
        self.status_label.setText(f"Loaded {len(data)} job(s) from {path}")

    # ------------------------------------------------------------------
    # About menu handlers
    # ------------------------------------------------------------------

    def _on_about_jobspy(self):
        QDesktopServices.openUrl(QUrl("https://pypi.org/project/python-jobspy/"))

    def _on_about_app(self):
        about_md = """\
# Job Search

A desktop application for searching job listings across multiple job boards,
built with **PyQt6** and powered by the [python-jobspy](https://pypi.org/project/python-jobspy/) library.

[View on GitHub](https://github.com/crangler/claude-job-agent)

## Features

- Search **LinkedIn**, **Indeed**, **Glassdoor**, **ZipRecruiter**, and **Google Jobs**
  simultaneously without individual API keys.
- Full control over all search parameters: location, distance, job type, remote filter,
  salary data, easy-apply filter, and more.
- Results displayed in a sortable table with all available fields.
- Job descriptions rendered as **Markdown** or **HTML** in a side panel.
- **Save** search results to JSON and **re-open** them later without re-scraping.

## Usage

1. Enter **Keywords** and **Location** (required).
2. Select the job sites and adjust any additional filters.
3. Click **Search Jobs** or press **Enter**.
4. Click a row to read the full description on the right.
5. Use **File → Save** to export results, **File → Open** to reload them.

## Dependencies

| Package | Purpose |
|---------|---------|
| `python-jobspy` | Job board scraping |
| `PyQt6` | Desktop UI framework |
| `markdown` | Markdown → HTML rendering (optional) |
"""
        dlg = QDialog(self)
        dlg.setWindowTitle("About Job Search")
        dlg.setMinimumSize(560, 480)
        layout = QVBoxLayout(dlg)

        browser = QTextBrowser()
        browser.setOpenLinks(False)
        browser.anchorClicked.connect(
            lambda url: QDesktopServices.openUrl(QUrl(url.toString()))
        )
        if MARKDOWN_AVAILABLE:
            browser.setHtml(md_lib.markdown(about_md, extensions=["extra", "tables"]))
        else:
            browser.setPlainText(about_md)
        layout.addWidget(browser)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(dlg.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)

        dlg.exec()

    # ------------------------------------------------------------------
    # Search parameters — save / load helpers
    # ------------------------------------------------------------------

    def _params_to_dict(self) -> dict:
        """Collect all current form values into a serialisable dict."""
        return {
            "keywords": self.keywords_edit.text(),
            "location": self.location_edit.text(),
            "country": self.country_edit.text(),
            "distance": self.distance_spin.value(),
            "sites": [s for s, cb in self.site_checks.items() if cb.isChecked()],
            "results_wanted": self.results_spin.value(),
            "hours_old": self.hours_spin.value(),
            "job_type": self.job_type_combo.currentText(),
            "description_format": self.desc_format_combo.currentText(),
            "is_remote": self.is_remote_check.isChecked(),
            "easy_apply": self.easy_apply_combo.currentText(),
            "linkedin_fetch_description": self.linkedin_fetch_check.isChecked(),
            "google_search_term": self.google_term_edit.text(),
            "user_agent": self.user_agent_edit.text(),
            "proxies": self.proxies_edit.text(),
        }

    def _apply_params(self, data: dict):
        """Populate all form widgets from a params dict, ignoring unknown keys."""
        if "keywords" in data:
            self.keywords_edit.setText(str(data["keywords"]))
        if "location" in data:
            self.location_edit.setText(str(data["location"]))
        if "country" in data:
            self.country_edit.setText(str(data["country"]))
        if "distance" in data:
            self.distance_spin.setValue(int(data["distance"]))
        if "sites" in data:
            checked = set(data["sites"])
            for site, cb in self.site_checks.items():
                cb.setChecked(site in checked)
        if "results_wanted" in data:
            self.results_spin.setValue(int(data["results_wanted"]))
        if "hours_old" in data:
            self.hours_spin.setValue(int(data["hours_old"]))
        if "job_type" in data:
            idx = self.job_type_combo.findText(str(data["job_type"]))
            if idx >= 0:
                self.job_type_combo.setCurrentIndex(idx)
        if "description_format" in data:
            idx = self.desc_format_combo.findText(str(data["description_format"]))
            if idx >= 0:
                self.desc_format_combo.setCurrentIndex(idx)
        if "is_remote" in data:
            self.is_remote_check.setChecked(bool(data["is_remote"]))
        if "easy_apply" in data:
            idx = self.easy_apply_combo.findText(str(data["easy_apply"]))
            if idx >= 0:
                self.easy_apply_combo.setCurrentIndex(idx)
        if "linkedin_fetch_description" in data:
            self.linkedin_fetch_check.setChecked(bool(data["linkedin_fetch_description"]))
        if "google_search_term" in data:
            self.google_term_edit.setText(str(data["google_search_term"]))
        if "user_agent" in data:
            self.user_agent_edit.setText(str(data["user_agent"]))
        if "proxies" in data:
            self.proxies_edit.setText(str(data["proxies"]))

    def _write_params(self, path: Path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self._params_to_dict(), f, ensure_ascii=False, indent=2)

    def _read_params(self, path: Path) -> dict:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    # ------------------------------------------------------------------
    # Parameters menu handlers
    # ------------------------------------------------------------------

    def _on_params_save(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Parameters", "", "JSON Files (*.json)"
        )
        if not path:
            return
        if not path.endswith(".json"):
            path += ".json"
        try:
            self._write_params(Path(path))
            self.status_label.setText(f"Parameters saved to {path}")
        except Exception as e:
            QMessageBox.critical(self, "Save Parameters Error", str(e))

    def _on_params_load(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Parameters", "", "JSON Files (*.json)"
        )
        if not path:
            return
        try:
            data = self._read_params(Path(path))
            self._apply_params(data)
            self.status_label.setText(f"Parameters loaded from {path}")
        except Exception as e:
            QMessageBox.critical(self, "Load Parameters Error", str(e))

    def _on_params_save_default(self):
        try:
            self._write_params(DEFAULT_PARAMS_PATH)
            self._load_default_action.setEnabled(True)
            self.status_label.setText(f"Default parameters saved to {DEFAULT_PARAMS_PATH}")
        except Exception as e:
            QMessageBox.critical(self, "Save Default Error", str(e))

    def _on_params_load_default(self):
        try:
            data = self._read_params(DEFAULT_PARAMS_PATH)
            self._apply_params(data)
            self.status_label.setText("Default parameters loaded.")
        except Exception as e:
            QMessageBox.critical(self, "Load Default Error", str(e))

    def _auto_load_default_params(self):
        """Silently apply default parameters on startup if the file exists."""
        if DEFAULT_PARAMS_PATH.exists():
            try:
                self._apply_params(self._read_params(DEFAULT_PARAMS_PATH))
                self.status_label.setText("Default parameters loaded.")
            except Exception:
                pass  # Don't interrupt startup for a bad defaults file

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        root.addWidget(self._build_form())
        root.addLayout(self._build_action_row())
        root.addWidget(self._build_results_splitter(), stretch=1)

    def _build_form(self) -> QGroupBox:
        group = QGroupBox("Search Parameters")
        group.setMaximumWidth(600)
        g = QGridLayout(group)
        g.setSpacing(6)

        row = 0

        # --- Row 0: keywords, location ---
        g.addWidget(QLabel("Keywords*:"), row, 0)
        self.keywords_edit = QLineEdit()
        self.keywords_edit.setPlaceholderText("e.g. software engineer")
        self.keywords_edit.returnPressed.connect(self._on_search)
        g.addWidget(self.keywords_edit, row, 1,1,3)

        row += 1

        g.addWidget(QLabel("Location*:"), row, 0)
        self.location_edit = QLineEdit()
        self.location_edit.setPlaceholderText("e.g. Toronto, ON")
        self.location_edit.returnPressed.connect(self._on_search)
        g.addWidget(self.location_edit, row, 1,1,2)

        row += 1

        # --- Row 1: country, distance ---
        g.addWidget(QLabel("Country (Indeed):"), row, 0)
        self.country_edit = QLineEdit("Canada")
        g.addWidget(self.country_edit, row, 1)

        g.addWidget(QLabel("Distance (miles):"), row, 2)
        self.distance_spin = QSpinBox()
        self.distance_spin.setRange(0, 500)
        self.distance_spin.setValue(50)
        g.addWidget(self.distance_spin, row, 3)

        row += 1

        # --- Row 2: sites (checkboxes) ---
        g.addWidget(QLabel("Sites:"), row, 0)
        sites_widget = QWidget()
        sl = QHBoxLayout(sites_widget)
        sl.setContentsMargins(0, 0, 0, 0)
        self.site_checks: Dict[str, QCheckBox] = {}
        # removed bayt and bdjobs
        for site in ["linkedin", "indeed", "glassdoor", "zip_recruiter", "google"]:
            cb = QCheckBox(site)
            cb.setChecked(site in ("linkedin", "indeed", "glassdoor"))
            sl.addWidget(cb)
            self.site_checks[site] = cb
        sl.addStretch()
        g.addWidget(sites_widget, row, 1, 1, 3)

        row += 1

        # --- Row 3: results_wanted, hours_old ---
        g.addWidget(QLabel("Results per site:"), row, 0)
        self.results_spin = QSpinBox()
        self.results_spin.setRange(1, 1000)
        self.results_spin.setValue(20)
        g.addWidget(self.results_spin, row, 1)

        g.addWidget(QLabel("Max hours old:"), row, 2)
        self.hours_spin = QSpinBox()
        self.hours_spin.setRange(1, 8760)
        self.hours_spin.setValue(72)
        g.addWidget(self.hours_spin, row, 3)

        row += 1

        # --- Row 4: job_type, description_format ---
        g.addWidget(QLabel("Job Type:"), row, 0)
        self.job_type_combo = QComboBox()
        self.job_type_combo.addItems(["(any)", "fulltime", "parttime", "internship", "contract"])
        g.addWidget(self.job_type_combo, row, 1)

        g.addWidget(QLabel("Description Format:"), row, 2)
        self.desc_format_combo = QComboBox()
        self.desc_format_combo.addItems(["markdown", "html"])
        self.desc_format_combo.currentTextChanged.connect(self._refresh_description)
        g.addWidget(self.desc_format_combo, row, 3)

        row += 1

        # --- Row 5: is_remote, easy_apply, linkedin_fetch_description ---
        self.is_remote_check = QCheckBox("Remote Only")
        g.addWidget(self.is_remote_check, row, 0)

        g.addWidget(QLabel("Easy Apply:"), row, 1)
        self.easy_apply_combo = QComboBox()
        self.easy_apply_combo.addItems(["(any)", "Yes", "No"])
        g.addWidget(self.easy_apply_combo, row, 2)

        self.linkedin_fetch_check = QCheckBox("LinkedIn Fetch Description (slower)")
        self.linkedin_fetch_check.setChecked(True)
        g.addWidget(self.linkedin_fetch_check, row, 3)

        row += 1

        # --- Row 6: google_search_term ---
        g.addWidget(QLabel("Google Search Term:"), row, 0)
        self.google_term_edit = QLineEdit()
        self.google_term_edit.setPlaceholderText("Only used when Google is a selected site")
        g.addWidget(self.google_term_edit, row, 1, 1, 3)

        row += 1

        # --- Row 7: user_agent ---
        g.addWidget(QLabel("User Agent:"), row, 0)
        self.user_agent_edit = QLineEdit()
        self.user_agent_edit.setPlaceholderText("Optional: override default user agent")
        g.addWidget(self.user_agent_edit, row, 1, 1, 3)

        row += 1

        # --- Row 8: proxies ---
        g.addWidget(QLabel("Proxies:"), row, 0)
        self.proxies_edit = QLineEdit()
        self.proxies_edit.setPlaceholderText("Comma-separated: user:pass@host:port, localhost")
        g.addWidget(self.proxies_edit, row, 1, 1, 3)

        return group

    def _build_action_row(self) -> QHBoxLayout:
        layout = QHBoxLayout()

        self.clear_btn = QPushButton("Clear Results")
        self.clear_btn.setFixedHeight(34)
        self.clear_btn.clicked.connect(self._on_clear_results)
        layout.addWidget(self.clear_btn)

        self.search_btn = QPushButton("Search Jobs")
        self.search_btn.setFixedHeight(34)
        self.search_btn.clicked.connect(self._on_search)
        layout.addWidget(self.search_btn)

        self.status_label = QLabel("Ready.")
        layout.addWidget(self.status_label)
        layout.addStretch()

        return layout

    def _build_results_splitter(self) -> QSplitter:
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Results table
        self.table = QTableWidget()
        self.table.setColumnCount(len(RESULT_COLUMNS))
        self.table.setHorizontalHeaderLabels([col[1] for col in RESULT_COLUMNS])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.selectionModel().currentRowChanged.connect(self._on_row_changed)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_table_context_menu)
        splitter.addWidget(self.table)

        # Description panel
        self.desc_browser = QTextBrowser()
        self.desc_browser.setOpenLinks(False)
        self.desc_browser.anchorClicked.connect(
            lambda url: QDesktopServices.openUrl(QUrl(url.toString()))
        )
        self.desc_browser.setMinimumWidth(380)
        self.desc_browser.setPlaceholderText("Select a job to view its description.")
        splitter.addWidget(self.desc_browser)

        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 1)

        return splitter

    # ------------------------------------------------------------------
    # Search logic
    # ------------------------------------------------------------------

    def _on_search(self):
        keywords = self.keywords_edit.text().strip()
        location = self.location_edit.text().strip()
        if not keywords or not location:
            QMessageBox.warning(self, "Missing Fields", "Keywords and Location are required.")
            return

        sites = [s for s, cb in self.site_checks.items() if cb.isChecked()]
        if not sites:
            QMessageBox.warning(self, "No Sites Selected", "Select at least one job site.")
            return

        kwargs = dict(
            keywords=keywords,
            country=self.country_edit.text().strip() or "Canada",
            location=location,
            sites=sites,
            results_wanted=self.results_spin.value(),
            hours_old=self.hours_spin.value(),
            is_remote=self.is_remote_check.isChecked(),
            linkedin_fetch_description=self.linkedin_fetch_check.isChecked(),
            distance=self.distance_spin.value(),
            description_format=self.desc_format_combo.currentText(),
        )

        job_type = self.job_type_combo.currentText()
        if job_type != "(any)":
            kwargs["job_type"] = job_type

        easy_apply = self.easy_apply_combo.currentText()
        if easy_apply == "Yes":
            kwargs["easy_apply"] = True
        elif easy_apply == "No":
            kwargs["easy_apply"] = False

        google_term = self.google_term_edit.text().strip()
        if google_term:
            kwargs["google_search_term"] = google_term

        user_agent = self.user_agent_edit.text().strip()
        if user_agent:
            kwargs["user_agent"] = user_agent

        proxies_raw = self.proxies_edit.text().strip()
        if proxies_raw:
            kwargs["proxies"] = [p.strip() for p in proxies_raw.split(",") if p.strip()]

        self.search_btn.setEnabled(False)
        self.status_label.setText("Searching...")
        self.table.setRowCount(0)
        self.desc_browser.clear()
        self._jobs = []

        self._worker = SearchWorker(kwargs)
        self._worker.results_ready.connect(self._on_results)
        self._worker.error_occurred.connect(self._on_error)
        self._worker.start()

    def _on_results(self, jobs: List[Dict]):
        self._jobs = jobs
        self.table.setRowCount(len(jobs))
        for r, job in enumerate(jobs):
            for c, (key, _) in enumerate(RESULT_COLUMNS):
                self.table.setItem(r, c, QTableWidgetItem(job.get(key, "")))
        self.search_btn.setEnabled(True)
        self.status_label.setText(f"Found {len(jobs)} job(s).")
        if jobs:
            self.table.selectRow(0)

    def _on_error(self, msg: str):
        self.search_btn.setEnabled(True)
        self.status_label.setText("Error.")
        QMessageBox.critical(self, "Search Error", msg)

    # ------------------------------------------------------------------
    # Table context menu
    # ------------------------------------------------------------------

    def _on_table_context_menu(self, pos):
        row = self.table.rowAt(pos.y())
        if row < 0 or row >= len(self._jobs):
            return

        job = self._jobs[row]
        self.table.selectRow(row)

        menu = QMenu(self)

        open_action = QAction("Open Job Posting", self)
        job_url = job.get("job_url", "").strip()
        open_action.setEnabled(bool(job_url))
        open_action.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(job_url)))
        menu.addAction(open_action)

        save_action = QAction("Save Job", self)
        save_action.triggered.connect(lambda: self._open_job_editor(job))
        menu.addAction(save_action)

        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _open_job_editor(self, job: Dict):
        dlg = JobEditorDialog(self)
        dlg.populate_from_search_result(job)
        dlg.exec()

    def _open_job_editor_empty(self):
        JobEditorDialog(self).exec()

    def _open_resume_editor(self):
        from resume_editor import ResumeEditorDialog
        ResumeEditorDialog(self).exec()

    def _open_api_tester(self):
        ClaudeApiTesterDialog(self).exec()

    def _open_preferences(self):
        PreferencesDialog(self).exec()

    # ------------------------------------------------------------------
    # Description panel
    # ------------------------------------------------------------------

    def _on_row_changed(self, current, _previous):
        row = current.row()
        if row < 0 or row >= len(self._jobs):
            self.desc_browser.clear()
            return
        self._render_description(self._jobs[row])

    def _refresh_description(self):
        """Re-render when the format combo changes."""
        rows = self.table.selectionModel().selectedRows()
        if rows and rows[0].row() < len(self._jobs):
            self._render_description(self._jobs[rows[0].row()])

    def _render_description(self, job: Dict):
        desc = job.get("description", "")
        fmt = self.desc_format_combo.currentText()

        header = (
            f"<h2>{job.get('title', '')}</h2>"
            f"<p><b>{job.get('company', '')}</b> &mdash; {job.get('location', '')}</p>"
            f"<hr>"
        )

        if fmt == "html":
            body = desc if desc else "<i>No description available.</i>"
        else:
            if MARKDOWN_AVAILABLE and desc:
                body = md_lib.markdown(desc, extensions=["extra", "nl2br"])
            elif desc:
                body = desc.replace("\n", "<br>")
            else:
                body = "<i>No description available.</i>"

        self.desc_browser.setHtml(header + body)


def main():
    app = QApplication(sys.argv)
    window = JobSearchApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
