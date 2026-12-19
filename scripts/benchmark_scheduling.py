"""Run one deterministic scheduling benchmark in an isolated process."""

import argparse
import ctypes
import json
import sys
from ctypes import wintypes
from dataclasses import replace
from uuid import uuid5

from backend.app.scheduling.optimizer import solve
from backend.app.scheduling.snapshot import snapshot_from_rows
from backend.app.seed_data import FIXTURE_KINDS, MONTH_START, build_fixture


def scaled(snapshot, count):
    extras = []
    assignments = list(snapshot.assignments)
    skills = set(snapshot.skills)
    boundary = list(snapshot.boundary)
    offs = list(snapshot.weekly_offs)
    absences = list(snapshot.absences)
    availability = list(snapshot.availability)
    for index in range(count - len(snapshot.employees)):
        original = snapshot.employees[index % len(snapshot.employees)]
        ident = uuid5(snapshot.workspace_id, f"scaled/{index}")
        extras.append(replace(original, id=ident))
        assignments.extend(
            replace(a, employee_id=ident)
            for a in snapshot.assignments
            if a.employee_id == original.id
        )
        skills.update((ident, p) for e, p in snapshot.skills if e == original.id)
        boundary.extend(
            replace(b, employee_id=ident)
            for b in snapshot.boundary
            if b.employee_id == original.id
        )
        offs.extend(
            replace(o, employee_id=ident)
            for o in snapshot.weekly_offs
            if o.employee_id == original.id
        )
        absences.extend(
            replace(a, employee_id=ident)
            for a in snapshot.absences
            if a.employee_id == original.id
        )
        availability.extend(
            replace(a, employee_id=ident)
            for a in snapshot.availability
            if a.employee_id == original.id
        )
    return replace(
        snapshot,
        employees=(*snapshot.employees, *extras),
        assignments=tuple(assignments),
        skills=frozenset(skills),
        boundary=tuple(boundary),
        weekly_offs=tuple(offs),
        absences=tuple(absences),
        availability=tuple(availability),
    )


def peak_rss_mib():
    if sys.platform == "win32":

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("page_fault_count", wintypes.DWORD),
            ] + [
                (name, ctypes.c_size_t)
                for name in (
                    "peak_working_set",
                    "working_set",
                    "quota_peak_paged",
                    "quota_paged",
                    "quota_peak_nonpaged",
                    "quota_nonpaged",
                    "pagefile",
                    "peak_pagefile",
                )
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        get_info = ctypes.windll.psapi.GetProcessMemoryInfo
        get_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        if get_info(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return round(counters.peak_working_set / 1024**2, 2)
        return None
    import resource

    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(value / (1024**2 if sys.platform == "darwin" else 1024), 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--employees", type=int, choices=(32, 64, 100), required=True)
    parser.add_argument("--fixture", choices=FIXTURE_KINDS, default="intended-feasible")
    args = parser.parse_args()
    fixture = build_fixture(args.fixture)
    snapshot = scaled(
        snapshot_from_rows(fixture.workspace_id, MONTH_START, fixture.rows),
        args.employees,
    )
    result = solve(snapshot)
    print(
        json.dumps(
            dict(
                fixture=args.fixture,
                employees=args.employees,
                status=result.status,
                proven=result.proven,
                objectives=result.objectives,
                elapsed=round(result.elapsed, 3),
                validation_seconds=round(result.validation_seconds, 3),
                optimization_seconds=round(result.optimization_seconds, 3),
                variables=result.variables,
                constraints=result.constraints,
                peak_rss_mib=peak_rss_mib(),
                hard_valid=result.validation.hard_valid if result.validation else None,
                publishable=result.validation.publishable
                if result.validation
                else None,
            )
        )
    )


if __name__ == "__main__":
    main()
