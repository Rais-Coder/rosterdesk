"""Central registration of all approved RosterDesk model classes; import has no database I/O."""

from .audit import AuditLog, Conflict
from .base import Base
from .calendar import Availability, CoverageRule, Holiday, Shift
from .clients import Brand, BrandProcess, Process
from .eligibility import Assignment, EmployeeSkill
from .organization import Employee, Pod
from .restrictions import BoundaryContext, EmployeePreference, LeaveRequest, WeeklyOffRule
from .rosters import Roster, RosterAllocation, RosterEntry, RosterInputSnapshot
from .workspace import Membership, Workspace

__all__ = [
    "Base",
    "Pod",
    "Employee",
    "Workspace",
    "Membership",
    "Brand",
    "Process",
    "BrandProcess",
    "EmployeeSkill",
    "Assignment",
    "Shift",
    "CoverageRule",
    "Holiday",
    "Availability",
    "LeaveRequest",
    "WeeklyOffRule",
    "EmployeePreference",
    "BoundaryContext",
    "Roster",
    "RosterInputSnapshot",
    "RosterEntry",
    "RosterAllocation",
    "Conflict",
    "AuditLog",
]
