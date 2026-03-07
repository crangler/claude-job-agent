"""Resume Editor GUI — dialog for creating and editing Resume objects."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

from PyQt6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QMessageBox, QPlainTextEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)
from PyQt6.QtCore import Qt

from resume import Project, Resume, Skill, SkillLevel, WorkPosition


# ── Item edit dialogs ─────────────────────────────────────────────────────────

class SkillEditDialog(QDialog):
    def __init__(self, skill: Optional[Skill] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit Skill" if skill else "Add Skill")
        self.setMinimumWidth(320)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(8)

        self._name = QLineEdit(skill.name if skill else "")
        self._name.setPlaceholderText("e.g. Python")
        form.addRow("Skill Name:", self._name)

        self._level = QComboBox()
        for lvl in SkillLevel:
            self._level.addItem(lvl.value.capitalize(), lvl)
        if skill:
            idx = self._level.findData(skill.level)
            if idx >= 0:
                self._level.setCurrentIndex(idx)
        form.addRow("Level:", self._level)

        layout.addLayout(form)

        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btn_box.accepted.connect(self._validate_and_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

        self._name.setFocus()

    def _validate_and_accept(self):
        if not self._name.text().strip():
            self._name.setPlaceholderText("Skill name is required!")
            return
        self.accept()

    def result_skill(self) -> Skill:
        return Skill(name=self._name.text().strip(), level=self._level.currentData())


class WorkPositionEditDialog(QDialog):
    def __init__(self, pos: Optional[WorkPosition] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit Experience" if pos else "Add Experience")
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(8)

        self._company = QLineEdit(pos.company if pos else "")
        self._company.setPlaceholderText("e.g. Acme Corp")
        form.addRow("Company:", self._company)

        self._title = QLineEdit(pos.job_title if pos else "")
        self._title.setPlaceholderText("e.g. Software Engineer")
        form.addRow("Job Title:", self._title)

        date_row = QHBoxLayout()
        self._start = QLineEdit(pos.start_date if pos else "")
        self._start.setPlaceholderText("e.g. Jan 2022")
        self._end = QLineEdit(pos.end_date if pos else "")
        self._end.setPlaceholderText("e.g. Present")
        date_row.addWidget(self._start)
        date_row.addWidget(QLabel("→"))
        date_row.addWidget(self._end)
        form.addRow("Dates:", date_row)

        self._desc = QPlainTextEdit(pos.description if pos else "")
        self._desc.setPlaceholderText("Describe your role and key achievements…")
        self._desc.setFixedHeight(120)
        form.addRow("Description:", self._desc)

        layout.addLayout(form)

        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btn_box.accepted.connect(self._validate_and_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _validate_and_accept(self):
        if not self._company.text().strip() or not self._title.text().strip():
            QMessageBox.warning(self, "Required", "Company and Job Title are required.")
            return
        self.accept()

    def result_position(self) -> WorkPosition:
        return WorkPosition(
            company=self._company.text().strip(),
            job_title=self._title.text().strip(),
            start_date=self._start.text().strip(),
            end_date=self._end.text().strip(),
            description=self._desc.toPlainText().strip(),
        )


class ProjectEditDialog(QDialog):
    def __init__(self, project: Optional[Project] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit Project" if project else "Add Project")
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(8)

        self._name = QLineEdit(project.name if project else "")
        self._name.setPlaceholderText("e.g. Job Search Agent")
        form.addRow("Project Name:", self._name)

        self._desc = QPlainTextEdit(project.description if project else "")
        self._desc.setPlaceholderText("Describe the project and your contributions…")
        self._desc.setFixedHeight(100)
        form.addRow("Description:", self._desc)

        layout.addLayout(form)

        layout.addWidget(QLabel("Skills used:"))
        self._skills_list = QListWidget()
        self._skills_list.setMaximumHeight(110)
        if project:
            self._skills_list.addItems(project.skills)
        layout.addWidget(self._skills_list)

        add_row = QHBoxLayout()
        self._skill_input = QLineEdit()
        self._skill_input.setPlaceholderText("Type a skill and press Enter or Add")
        self._skill_input.returnPressed.connect(self._add_skill)
        add_skill_btn = QPushButton("Add")
        add_skill_btn.setFixedWidth(60)
        add_skill_btn.clicked.connect(self._add_skill)
        remove_skill_btn = QPushButton("Remove")
        remove_skill_btn.setFixedWidth(70)
        remove_skill_btn.clicked.connect(self._remove_skill)
        add_row.addWidget(self._skill_input)
        add_row.addWidget(add_skill_btn)
        add_row.addWidget(remove_skill_btn)
        layout.addLayout(add_row)

        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btn_box.accepted.connect(self._validate_and_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _add_skill(self):
        text = self._skill_input.text().strip()
        if text:
            self._skills_list.addItem(text)
            self._skill_input.clear()

    def _remove_skill(self):
        for item in self._skills_list.selectedItems():
            self._skills_list.takeItem(self._skills_list.row(item))

    def _validate_and_accept(self):
        if not self._name.text().strip():
            QMessageBox.warning(self, "Required", "Project name is required.")
            return
        self.accept()

    def result_project(self) -> Project:
        skills = [
            self._skills_list.item(i).text()
            for i in range(self._skills_list.count())
        ]
        return Project(
            name=self._name.text().strip(),
            description=self._desc.toPlainText().strip(),
            skills=skills,
        )


# ── Main editor dialog ────────────────────────────────────────────────────────

class ResumeEditorDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Resume Editor")
        self.setMinimumSize(720, 580)

        self._current_path: Optional[Path] = None
        self._skills_data: List[Skill] = []
        self._exp_data: List[WorkPosition] = []
        self._proj_data: List[Project] = []

        self._setup_ui()

    # ── UI construction ───────────────────────────────────────────────────────

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(6)

        # ── Top toolbar ───────────────────────────────────────────────────────
        toolbar = QHBoxLayout()
        for label, slot in [("New", self._new), ("Open…", self._open),
                             ("Save", self._save), ("Save As…", self._save_as)]:
            btn = QPushButton(label)
            btn.setFixedWidth(84)
            btn.clicked.connect(slot)
            toolbar.addWidget(btn)
        toolbar.addStretch()
        self._path_lbl = QLabel("Untitled")
        self._path_lbl.setStyleSheet("color: #888; font-style: italic;")
        toolbar.addWidget(self._path_lbl)
        layout.addLayout(toolbar)

        # ── Tabs ──────────────────────────────────────────────────────────────
        tabs = QTabWidget()
        tabs.addTab(self._build_info_tab(), "Info")
        tabs.addTab(self._build_skills_tab(), "Skills")
        tabs.addTab(self._build_experience_tab(), "Experience")
        tabs.addTab(self._build_projects_tab(), "Projects")
        layout.addWidget(tabs)

        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _build_info_tab(self) -> QWidget:
        widget = QWidget()
        form = QFormLayout(widget)
        form.setSpacing(10)
        form.setContentsMargins(12, 12, 12, 12)

        self._fullname = QLineEdit()
        self._fullname.setPlaceholderText("e.g. Jane Doe")
        form.addRow("Full Name:", self._fullname)

        self._phone = QLineEdit()
        self._phone.setPlaceholderText("e.g. +1 555-123-4567")
        form.addRow("Phone:", self._phone)

        self._email = QLineEdit()
        self._email.setPlaceholderText("e.g. jane@example.com")
        form.addRow("Email:", self._email)

        self._summary = QPlainTextEdit()
        self._summary.setPlaceholderText("Brief professional summary…")
        self._summary.setFixedHeight(150)
        form.addRow("Summary:", self._summary)

        return widget

    def _build_skills_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(8, 8, 8, 8)

        self._skills_table = QTableWidget(0, 2)
        self._skills_table.setHorizontalHeaderLabels(["Skill", "Level"])
        hh = self._skills_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self._skills_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._skills_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._skills_table.verticalHeader().setVisible(False)
        self._skills_table.cellDoubleClicked.connect(lambda *_: self._edit_skill())
        layout.addWidget(self._skills_table)

        layout.addLayout(self._crud_buttons(self._add_skill, self._edit_skill, self._remove_skill))
        return widget

    def _build_experience_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(8, 8, 8, 8)

        self._exp_table = QTableWidget(0, 4)
        self._exp_table.setHorizontalHeaderLabels(["Company", "Title", "Start", "End"])
        hh = self._exp_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self._exp_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._exp_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._exp_table.verticalHeader().setVisible(False)
        self._exp_table.cellDoubleClicked.connect(lambda *_: self._edit_experience())
        layout.addWidget(self._exp_table)

        layout.addLayout(self._crud_buttons(
            self._add_experience, self._edit_experience, self._remove_experience
        ))
        return widget

    def _build_projects_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(8, 8, 8, 8)

        self._proj_table = QTableWidget(0, 3)
        self._proj_table.setHorizontalHeaderLabels(["Name", "Description", "Skills"])
        hh = self._proj_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._proj_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._proj_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._proj_table.verticalHeader().setVisible(False)
        self._proj_table.cellDoubleClicked.connect(lambda *_: self._edit_project())
        layout.addWidget(self._proj_table)

        layout.addLayout(self._crud_buttons(
            self._add_project, self._edit_project, self._remove_project
        ))
        return widget

    @staticmethod
    def _crud_buttons(add_fn, edit_fn, remove_fn) -> QHBoxLayout:
        row = QHBoxLayout()
        for label, fn in [("Add", add_fn), ("Edit", edit_fn), ("Remove", remove_fn)]:
            btn = QPushButton(label)
            btn.setFixedWidth(80)
            btn.clicked.connect(fn)
            row.addWidget(btn)
        row.addStretch()
        return row

    # ── File operations ───────────────────────────────────────────────────────

    def _new(self):
        self._clear_form()
        self._current_path = None
        self._path_lbl.setText("Untitled")

    def _open(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Resume", "", "JSON Files (*.json)"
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
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Resume", "resume.json", "JSON Files (*.json)"
        )
        if not path:
            return
        self._write_file(Path(path))

    def _write_file(self, path: Path):
        try:
            path.write_text(self._collect_resume().to_json())
            self._current_path = path
            self._path_lbl.setText(path.name)
        except Exception as exc:
            QMessageBox.critical(self, "Save Error", str(exc))

    # ── Form helpers ──────────────────────────────────────────────────────────

    def _clear_form(self):
        self._fullname.clear()
        self._phone.clear()
        self._email.clear()
        self._summary.clear()
        self._skills_data.clear()
        self._exp_data.clear()
        self._proj_data.clear()
        self._skills_table.setRowCount(0)
        self._exp_table.setRowCount(0)
        self._proj_table.setRowCount(0)

    def _load_file(self, path: Path):
        data = json.loads(path.read_text())
        self._clear_form()

        self._fullname.setText(data.get("fullname", ""))
        self._phone.setText(data.get("phone", ""))
        self._email.setText(data.get("email", ""))
        self._summary.setPlainText(data.get("summary", ""))

        for s in data.get("skills", []):
            self._append_skill(Skill(
                name=s["name"],
                level=SkillLevel(s.get("level", "intermediate")),
            ))
        for e in data.get("experience", []):
            self._append_experience(WorkPosition(
                company=e["company"],
                job_title=e["job_title"],
                start_date=e.get("start_date", ""),
                end_date=e.get("end_date", ""),
                description=e.get("description", ""),
            ))
        for p in data.get("projects", []):
            self._append_project(Project(
                name=p["name"],
                description=p.get("description", ""),
                skills=p.get("skills", []),
            ))

        self._current_path = path
        self._path_lbl.setText(path.name)

    def _collect_resume(self) -> Resume:
        return Resume(
            fullname=self._fullname.text().strip(),
            phone=self._phone.text().strip(),
            email=self._email.text().strip(),
            summary=self._summary.toPlainText().strip(),
            skills=list(self._skills_data),
            experience=list(self._exp_data),
            projects=list(self._proj_data),
        )

    # ── Skills CRUD ───────────────────────────────────────────────────────────

    def _append_skill(self, skill: Skill):
        self._skills_data.append(skill)
        row = self._skills_table.rowCount()
        self._skills_table.insertRow(row)
        self._skills_table.setItem(row, 0, QTableWidgetItem(skill.name))
        lvl = QTableWidgetItem(skill.level.value.capitalize())
        lvl.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self._skills_table.setItem(row, 1, lvl)

    def _add_skill(self):
        dlg = SkillEditDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._append_skill(dlg.result_skill())

    def _edit_skill(self):
        row = self._skills_table.currentRow()
        if row < 0:
            return
        dlg = SkillEditDialog(self._skills_data[row], parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._skills_data[row] = dlg.result_skill()
            skill = self._skills_data[row]
            self._skills_table.item(row, 0).setText(skill.name)
            self._skills_table.item(row, 1).setText(skill.level.value.capitalize())

    def _remove_skill(self):
        row = self._skills_table.currentRow()
        if row < 0:
            return
        self._skills_table.removeRow(row)
        del self._skills_data[row]

    # ── Experience CRUD ───────────────────────────────────────────────────────

    def _append_experience(self, pos: WorkPosition):
        self._exp_data.append(pos)
        row = self._exp_table.rowCount()
        self._exp_table.insertRow(row)
        self._exp_table.setItem(row, 0, QTableWidgetItem(pos.company))
        self._exp_table.setItem(row, 1, QTableWidgetItem(pos.job_title))
        self._exp_table.setItem(row, 2, QTableWidgetItem(pos.start_date))
        self._exp_table.setItem(row, 3, QTableWidgetItem(pos.end_date))

    def _add_experience(self):
        dlg = WorkPositionEditDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._append_experience(dlg.result_position())

    def _edit_experience(self):
        row = self._exp_table.currentRow()
        if row < 0:
            return
        dlg = WorkPositionEditDialog(self._exp_data[row], parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._exp_data[row] = dlg.result_position()
            pos = self._exp_data[row]
            self._exp_table.item(row, 0).setText(pos.company)
            self._exp_table.item(row, 1).setText(pos.job_title)
            self._exp_table.item(row, 2).setText(pos.start_date)
            self._exp_table.item(row, 3).setText(pos.end_date)

    def _remove_experience(self):
        row = self._exp_table.currentRow()
        if row < 0:
            return
        self._exp_table.removeRow(row)
        del self._exp_data[row]

    # ── Projects CRUD ─────────────────────────────────────────────────────────

    def _append_project(self, project: Project):
        self._proj_data.append(project)
        row = self._proj_table.rowCount()
        self._proj_table.insertRow(row)
        self._proj_table.setItem(row, 0, QTableWidgetItem(project.name))
        self._proj_table.setItem(row, 1, QTableWidgetItem(project.description[:60]))
        self._proj_table.setItem(row, 2, QTableWidgetItem(", ".join(project.skills)))

    def _add_project(self):
        dlg = ProjectEditDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._append_project(dlg.result_project())

    def _edit_project(self):
        row = self._proj_table.currentRow()
        if row < 0:
            return
        dlg = ProjectEditDialog(self._proj_data[row], parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._proj_data[row] = dlg.result_project()
            proj = self._proj_data[row]
            self._proj_table.item(row, 0).setText(proj.name)
            self._proj_table.item(row, 1).setText(proj.description[:60])
            self._proj_table.item(row, 2).setText(", ".join(proj.skills))

    def _remove_project(self):
        row = self._proj_table.currentRow()
        if row < 0:
            return
        self._proj_table.removeRow(row)
        del self._proj_data[row]
