"""Strict request models for scheduling resource mutations."""

from datetime import date, time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
Points = Annotated[int, Field(strict=True, ge=0, le=100)]
PositivePoints = Annotated[int, Field(strict=True, ge=1, le=100)]
Version = Annotated[int, Field(strict=True, ge=1)]
Demand = Annotated[int, Field(strict=True, ge=1, le=10000)]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Named(Request):
    name: Text
    active: StrictBool = True


class Pod(Named):
    lead_employee_id: UUID | None = None


class Employee(Named):
    pod_id: UUID
    code: Code
    capacity: Points = 100
    max_weekly_days: Annotated[int, Field(strict=True, ge=5, le=6)] = 6
    holiday_work_allowed: StrictBool = False
    comp_off_eligible: StrictBool = False


class Brand(Named):
    pod_id: UUID


class Process(Named):
    code: Code


class BrandProcess(Request):
    brand_id: UUID
    process_id: UUID
    coverage_mode: Literal["dedicated", "fractional"]
    min_allocation: PositivePoints
    active: StrictBool = True


class Assignment(Request):
    employee_id: UUID
    brand_process_id: UUID
    capacity_points: PositivePoints
    is_backup: StrictBool = False
    active: StrictBool = True


class Skill(Request):
    employee_id: UUID
    process_id: UUID
    active: StrictBool = True


class Shift(Named):
    start_time: time
    end_time: time


class CoverageRule(Request):
    brand_process_id: UUID
    shift_id: UUID
    weekday_mask: Annotated[int, Field(strict=True, ge=1, le=127)]
    holiday_policy: Literal["include", "exclude"]
    required_capacity: Demand
    minimum_headcount: Demand
    effective_from: date
    effective_to: date | None = None
    active: StrictBool = True


class Holiday(Named):
    date: date


class Availability(Request):
    employee_id: UUID
    date: date
    available_capacity: Points
    active: StrictBool = True


class WeeklyOff(Request):
    employee_id: UUID
    weekday: Annotated[int, Field(strict=True, ge=0, le=6)]
    effective_from: date
    effective_to: date | None = None
    active: StrictBool = True


class Leave(Request):
    employee_id: UUID
    start_date: date
    end_date: date
    type: Literal["leave", "comp_off"] = "leave"
    reason: Annotated[str, StringConstraints(max_length=500)] | None = None
    comp_off_source_date: date | None = None


class Decision(Request):
    expected_version: Version
    status: Literal["approved", "rejected", "cancelled"]


class Generate(Request):
    month: date
    baseline_id: UUID | None = None


class VersionRequest(Request):
    expected_version: Version


class AllocationEdit(Request):
    brand_process_id: UUID
    shift_id: UUID
    capacity_points: PositivePoints


class EntryEdit(VersionRequest):
    employee_id: UUID
    date: date
    allocations: Annotated[list[AllocationEdit], Field(max_length=50)]


class BackupRequest(Request):
    brand_process_id: UUID
    date: date
    shift_id: UUID


RESOURCES = {
    "pods": Pod,
    "employees": Employee,
    "brands": Brand,
    "processes": Process,
    "brand_processes": BrandProcess,
    "assignments": Assignment,
    "employee_skills": Skill,
    "shifts": Shift,
    "coverage_rules": CoverageRule,
    "holidays": Holiday,
    "availability": Availability,
    "weekly_off_rules": WeeklyOff,
    "employee_preferences": WeeklyOff,
}
