"""dialogs.py — Shared dialogs and workers for the Claude Job Agent GUI.

Exported:
    _CONFIG_PATH            — shared config file path
    _resume_json_to_text    — resume JSON → plain text helper
    PreferencesDialog       — API key / folder preferences
    ClaudeApiWorker         — QThread background API call
    ClaudeApiTesterDialog   — interactive Claude API tester dialog
"""

import json
import os
from pathlib import Path
from typing import Optional

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QLineEdit, QPushButton, QFileDialog, QDialogButtonBox,
    QGroupBox, QPlainTextEdit, QProgressBar, QMessageBox,
    QSplitter, QWidget,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal


_CONFIG_PATH = Path.home() / ".claude_job_agent_config.json"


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


# ── Claude API worker & tester dialog ─────────────────────────────────────────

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
        if hasattr(parent, "resume_text") and parent.resume_text:
            self._resume_text = parent.resume_text
        self._setup_ui()

    def _setup_ui(self):
        try:
            from matcher import MATCH_SYSTEM_PROMPT, MATCH_USER_TEMPLATE
        except ImportError:
            MATCH_SYSTEM_PROMPT, MATCH_USER_TEMPLATE = "", ""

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
