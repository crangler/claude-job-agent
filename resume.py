"""Resume domain model."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import List


class SkillLevel(str, Enum):
    LEARNING = "learning"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


@dataclass
class Skill:
    name: str
    level: SkillLevel = SkillLevel.INTERMEDIATE

    def to_dict(self) -> dict:
        return {"name": self.name, "level": self.level.value}


@dataclass
class WorkPosition:
    company: str
    job_title: str
    start_date: str
    end_date: str
    description: str

    def to_dict(self) -> dict:
        return {
            "company": self.company,
            "job_title": self.job_title,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "description": self.description,
        }


@dataclass
class Project:
    name: str
    description: str
    skills: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "skills": list(self.skills),
        }


@dataclass
class Resume:
    fullname: str
    phone: str
    email: str
    summary: str
    skills: List[Skill] = field(default_factory=list)
    experience: List[WorkPosition] = field(default_factory=list)
    projects: List[Project] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "fullname": self.fullname,
            "phone": self.phone,
            "email": self.email,
            "summary": self.summary,
            "skills": [s.to_dict() for s in self.skills],
            "experience": [e.to_dict() for e in self.experience],
            "projects": [p.to_dict() for p in self.projects],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)
