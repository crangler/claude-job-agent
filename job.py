from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class WorkType(Enum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    IN_OFFICE = "in office"


@dataclass
class Job:
    position: str
    company: str
    location: str
    job_description: str
    work_type: WorkType = WorkType.IN_OFFICE
    salary: Optional[str] = None
    company_description: Optional[str] = None
    benefits: list[str] = field(default_factory=list)
