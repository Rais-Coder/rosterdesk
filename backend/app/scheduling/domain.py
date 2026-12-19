"""Immutable scheduling facts and independently derived results."""

from dataclasses import dataclass
from datetime import date, datetime, time
from enum import StrEnum
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Employee:
    id: UUID
    capacity: int = 100
    max_weekly_days: int = 6
    holiday_work_allowed: bool = False


@dataclass(frozen=True, slots=True)
class BrandProcess:
    id: UUID
    brand_id: UUID
    process_id: UUID
    minimum: int
    dedicated: bool = False


@dataclass(frozen=True, slots=True)
class Shift:
    id: UUID
    start: time
    end: time


@dataclass(frozen=True, slots=True)
class Assignment:
    employee_id: UUID
    brand_process_id: UUID
    capacity: int
    backup: bool = False
    effective_from: date | None = None
    effective_to: date | None = None
    shift_ids: frozenset[UUID] | None = None


@dataclass(frozen=True, slots=True)
class Rule:
    brand_process_id: UUID
    shift_id: UUID
    effective_from: date
    effective_to: date | None
    weekday_mask: int
    include_holidays: bool
    capacity: int
    headcount: int


@dataclass(frozen=True, slots=True)
class Absence:
    employee_id: UUID
    start: date
    end: date
    approved: bool
    comp_off: bool = False


@dataclass(frozen=True, slots=True)
class DayCapacity:
    employee_id: UUID
    day: date
    capacity: int


@dataclass(frozen=True, slots=True)
class WeeklyOff:
    employee_id: UUID
    weekday: int
    start: date
    end: date | None
    preferred: bool = False


@dataclass(frozen=True, slots=True)
class Boundary:
    employee_id: UUID
    day: date
    state: str
    start: datetime | None = None
    end: datetime | None = None


@dataclass(frozen=True, slots=True)
class Slot:
    brand_process_id: UUID
    day: date
    shift_id: UUID
    capacity: int
    headcount: int

    @property
    def key(self) -> tuple[UUID, date, UUID]:
        return self.brand_process_id, self.day, self.shift_id


@dataclass(frozen=True, slots=True)
class Allocation:
    employee_id: UUID
    brand_process_id: UUID
    day: date
    shift_id: UUID
    points: int

    @property
    def slot_key(self) -> tuple[UUID, date, UUID]:
        return self.brand_process_id, self.day, self.shift_id


@dataclass(frozen=True, slots=True)
class Snapshot:
    workspace_id: UUID
    revision: int
    month: date
    employees: tuple[Employee, ...]
    brand_processes: tuple[BrandProcess, ...]
    shifts: tuple[Shift, ...]
    assignments: tuple[Assignment, ...]
    skills: frozenset[tuple[UUID, UUID]]
    rules: tuple[Rule, ...]
    holidays: frozenset[date] = frozenset()
    absences: tuple[Absence, ...] = ()
    availability: tuple[DayCapacity, ...] = ()
    weekly_offs: tuple[WeeklyOff, ...] = ()
    boundary: tuple[Boundary, ...] = ()
    rest_minutes: int = 660
    baseline: tuple[Allocation, ...] | None = None
    baseline_id: UUID | None = None
    baseline_version: int | None = None


class Code(StrEnum):
    INVALID_INPUT = "invalid_input"
    DUPLICATE_ALLOCATION = "duplicate_allocation"
    INELIGIBLE = "ineligible"
    CLOSED_SLOT = "closed_slot"
    CAPACITY = "capacity"
    MULTIPLE_SHIFTS = "multiple_shifts"
    REST = "rest"
    WEEKLY_LIMIT = "weekly_limit"
    UNKNOWN_BOUNDARY = "unknown_boundary"
    HEADCOUNT_SHORTAGE = "headcount_shortage"
    CAPACITY_SHORTAGE = "capacity_shortage"
    PREFERRED_OFF = "preferred_off"
    STALE_INPUT = "stale_input"


@dataclass(frozen=True, slots=True)
class Conflict:
    code: Code
    category: str
    severity: str
    explanation: str
    next_action: str
    day: date | None = None
    employee_id: UUID | None = None
    brand_process_id: UUID | None = None
    expected: int | None = None
    actual: int | None = None
    shift_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class Validation:
    conflicts: tuple[Conflict, ...]

    @property
    def hard_valid(self) -> bool:
        return all(c.category not in {"hard", "input"} for c in self.conflicts)

    @property
    def publishable(self) -> bool:
        return self.hard_valid and all(c.severity != "critical" for c in self.conflicts)


@dataclass(frozen=True, slots=True)
class Eligibility:
    minimum: int
    maximum: int
    backup: bool


@dataclass(frozen=True, slots=True)
class BackupCandidate:
    allocation: Allocation
    remaining_capacity: int
    covers_headcount: bool
