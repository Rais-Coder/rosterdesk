"""Optional read-only browser walkthrough using an installed Playwright browser."""

import getpass
import json
import sys
import time
from pathlib import Path

from scripts.production_acceptance import FRONTEND

PAGES = (
    "Overview",
    "Roster Workspace",
    "Conflict Center",
    "Team and Pods",
    "Brands and Rules",
    "Leaves and Holidays",
)


def select_roster(page, target, *, timeout=120000):
    """Wait for the actual workspace, month, persisted revision and rendered roster."""
    from playwright.sync_api import expect

    workspace = page.locator(
        'xpath=//label[normalize-space(text()[1])="Workspace"]/select'
    )
    if target:
        expect(
            workspace.locator(f'option[value="{target["workspace_id"]}"]')
        ).to_have_count(1, timeout=timeout)
        workspace.select_option(target["workspace_id"])
    month = page.locator('xpath=//label[normalize-space(text()[1])="Month"]/input')
    if target:
        month.fill(target["month"])
        expect(month).to_have_value(target["month"])
    roster = page.locator(
        'xpath=//label[normalize-space(text()[1])="Roster version"]/select'
    )
    if target:
        expect(roster.locator(f'option[value="{target["roster_id"]}"]')).to_have_count(
            1, timeout=timeout
        )
        roster.select_option(target["roster_id"])
        expect(roster).to_have_value(target["roster_id"])
    else:
        expect(roster.locator('option[value]:not([value=""])').first).to_be_attached(
            timeout=timeout
        )
    page.get_by_role("button", name="Roster Workspace", exact=True).click()
    expect(page.locator(".roster-grid tbody tr").first).to_be_visible(timeout=timeout)


def verify_roster_view(page, tab, target, *, timeout=120000):
    from playwright.sync_api import expect

    page.get_by_role("button", name=tab, exact=True).click(timeout=timeout)
    expect(page.get_by_role("heading", name=f"{tab} roster", exact=True)).to_be_visible(
        timeout=timeout
    )
    grid = page.locator(".roster-grid")
    expect(grid.locator("tbody tr").first).to_be_visible(timeout=timeout)
    if target:
        expect(grid.locator("thead th")).to_have_count(target["days"] + 1)
        if tab in ("Company", "Pod", "Employee"):
            expect(grid.locator("tbody tr")).to_have_count(target["employees"])
            expect(grid.locator("tbody th").filter(has_text="E01")).to_have_count(1)
            if tab in ("Pod", "Employee"):
                select = page.get_by_label(f"{tab} filter")
                expect(
                    select.locator('option[value]:not([value=""])').first
                ).to_be_attached()
                select.select_option(
                    target["pod_id"] if tab == "Pod" else target["employee_id"]
                )
                expect(grid.locator("tbody tr")).to_have_count(8 if tab == "Pod" else 1)
                expect(grid.locator("tbody th").filter(has_text="E01")).to_have_count(1)
        else:
            expect(grid.locator("tbody tr")).to_have_count(
                target["brands"] if tab == "Brand" else target["processes"]
            )
            expect(grid.locator("tbody td").first).to_be_visible()


def walkthrough(
    report_dir: Path, record, credentials=None, target=None, mutation_target=None
):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        record("Browser walkthrough", "BLOCKED", detail="Playwright is not installed")
        return
    if not sys.stdin.isatty():
        record(
            "Browser walkthrough",
            "BLOCKED",
            detail="Private interactive terminal required",
        )
        return
    email, password = credentials or (
        getpass.getpass("Reviewer email: "),
        getpass.getpass("Reviewer password: "),
    )
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel="chrome", headless=True)
        except Exception:
            record(
                "Browser walkthrough", "BLOCKED", detail="Installed Chrome unavailable"
            )
            return
        try:
            for width, height in ((1440, 900), (768, 1024), (390, 844)):
                context = browser.new_context(
                    viewport={"width": width, "height": height}
                )
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda _: errors.append(True))
                try:
                    page.goto(FRONTEND, timeout=120000)
                    page.get_by_label("Email").fill(email)
                    page.get_by_label("Password").fill(password)
                    page.get_by_role("button", name="Sign in", exact=True).click()
                    page.get_by_role("button", name="Overview", exact=True).wait_for(
                        timeout=120000
                    )
                    select_roster(page, target)
                    for name in PAGES:
                        page.get_by_role("button", name=name, exact=True).click()
                        page.get_by_role("heading", name=name, exact=True).wait_for(
                            timeout=120000
                        )
                        if name == "Roster Workspace":
                            for tab in (
                                "Company",
                                "Pod",
                                "Brand",
                                "Process",
                                "Employee",
                            ):
                                start = time.perf_counter()
                                try:
                                    verify_roster_view(page, tab, target)
                                    record(
                                        f"{width}px {tab} navigation",
                                        "PASS",
                                        time.perf_counter() - start,
                                        "Rendered roster rows and dates verified",
                                    )
                                except Exception:
                                    record(
                                        f"{width}px {tab} navigation",
                                        "FAIL",
                                        time.perf_counter() - start,
                                        "Expected persisted roster grid or filters did not render",
                                    )
                        overflow = page.evaluate(
                            "document.documentElement.scrollWidth > innerWidth"
                        )
                        record(
                            f"{width}px {name} layout", "FAIL" if overflow else "PASS"
                        )
                    record(f"{width}px JavaScript errors", "FAIL" if errors else "PASS")
                    if width == 1440 and mutation_target:
                        browser_mutations(page, mutation_target, record)
                    # The screenshot is limited to the login screen after logout.
                    with page.expect_response(
                        lambda response: "/auth/v1/logout" in response.url,
                        timeout=30000,
                    ) as logout:
                        page.get_by_role("button", name="Sign out").click()
                    status = logout.value.status
                    page.get_by_label("Password").wait_for(timeout=30000)
                    page.reload(timeout=120000)
                    page.get_by_label("Password").wait_for(timeout=30000)
                    page.screenshot(path=str(report_dir / f"signed-out-{width}.png"))
                    record(
                        f"{width}px logout",
                        "PASS" if status in (200, 204) else "FAIL",
                        detail=f"HTTP {status}; signed-out state survived reload",
                    )
                except Exception:
                    record(
                        f"{width}px browser walkthrough",
                        "FAIL",
                        detail="Navigation or login assertion failed",
                    )
                finally:
                    context.close()
        finally:
            browser.close()


def public_walkthrough(report_dir: Path, record):
    """Exercise the public login page in a clean browser without any account."""
    import time

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        record("Public browser", "BLOCKED", detail="Playwright unavailable")
        return
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel="chrome", headless=True)
        except Exception:
            record("Public browser", "BLOCKED", detail="Installed Chrome unavailable")
            return
        try:
            for width, height in ((1440, 900), (768, 1024), (390, 844)):
                context = browser.new_context(
                    viewport={"width": width, "height": height}
                )
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda _: errors.append(True))
                failed = []
                page.on("requestfailed", lambda _: failed.append(True))
                start = time.perf_counter()
                try:
                    page.goto(FRONTEND, timeout=120000)
                    page.get_by_label("Email").wait_for(timeout=30000)
                    page.get_by_label("Password").wait_for()
                    button = page.get_by_role("button", name="Sign in", exact=True)
                    record(
                        f"Public {width}px login load",
                        "PASS" if button.is_enabled() else "FAIL",
                        time.perf_counter() - start,
                    )
                    record(
                        f"Public {width}px viewport",
                        "PASS"
                        if page.evaluate(
                            "document.documentElement.scrollWidth <= innerWidth"
                        )
                        else "FAIL",
                    )
                    page.keyboard.press("Tab")
                    record(
                        f"Public {width}px keyboard focus",
                        "PASS"
                        if page.evaluate("document.activeElement !== document.body")
                        else "FAIL",
                    )
                    record(
                        f"Public {width}px JS/network",
                        "FAIL" if errors or failed else "PASS",
                    )
                    page.screenshot(path=str(report_dir / f"public-login-{width}.png"))
                except Exception:
                    record(
                        f"Public {width}px browser",
                        "FAIL",
                        time.perf_counter() - start,
                        "Public login unavailable",
                    )
                finally:
                    context.close()
        finally:
            browser.close()


def candidate_csp(record):
    """Apply local candidate CSP in a clean browser context without modifying hosting."""
    import json
    import time

    from scripts.production_acceptance import BACKEND, PROJECT, ROOT

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        record("Candidate CSP browser", "BLOCKED", detail="Playwright unavailable")
        return
    configuration = json.loads((ROOT / "frontend/vercel.json").read_text())
    policy = next(
        header["value"]
        for rule in configuration["headers"]
        for header in rule["headers"]
        if header["key"] == "Content-Security-Policy"
    )
    with sync_playwright() as playwright:
        browser = None
        try:
            browser = playwright.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page()

            def replace_policy(route):
                response = route.fetch()
                route.fulfill(
                    response=response,
                    headers={**response.headers, "content-security-policy": policy},
                )

            page.route(FRONTEND + "/", replace_policy)
            start = time.perf_counter()
            page.goto(FRONTEND, timeout=120000)
            page.get_by_label("Email").wait_for(timeout=30000)
            record(
                "Candidate CSP public login",
                "PASS"
                if page.get_by_role("button", name="Sign in", exact=True).is_enabled()
                else "FAIL",
                time.perf_counter() - start,
            )
            for name, url in (
                ("Render health", BACKEND + "/health"),
                ("Supabase JWKS", PROJECT + "/auth/v1/.well-known/jwks.json"),
            ):
                start = time.perf_counter()
                try:
                    status = page.evaluate(
                        "(url) => fetch(url).then(r => r.status)", url
                    )
                    record(
                        f"Candidate CSP {name}",
                        "PASS" if status == 200 else "FAIL",
                        time.perf_counter() - start,
                        f"HTTP {status}",
                    )
                except Exception:
                    record(
                        f"Candidate CSP {name}",
                        "FAIL",
                        time.perf_counter() - start,
                        "Request blocked or unavailable",
                    )
        except Exception:
            record(
                "Candidate CSP browser",
                "BLOCKED",
                detail="Browser or login page unavailable",
            )
        finally:
            if browser:
                browser.close()


def choose_manual_edit(view):
    """Pick a persisted multi-allocation workday, preserving another allocation on that day."""
    entries = {entry["id"]: entry for entry in view["entries"]}
    allocations = {}
    for allocation in view["allocations"]:
        allocations.setdefault(allocation["roster_entry_id"], []).append(allocation)
    for entry_id, rows in allocations.items():
        if len(rows) > 1 and entries[entry_id]["work_status"] == "work":
            entry, allocation = entries[entry_id], rows[0]
            return dict(
                employee_code=entry["employee_code"],
                day=entry["date"],
                brand_process_id=allocation["brand_process_id"],
                shift_id=allocation["shift_id"],
            )
    raise ValueError(
        "No persisted multi-allocation employee day available for safe edit"
    )


def browser_mutations(page, target, record, *, timeout=120000):
    """Mutate only the explicitly selected isolated QA draft and fictional resources."""
    from playwright.sync_api import expect

    select_roster(page, target, timeout=timeout)
    prefix = f"/api/v1/workspaces/{target['workspace_id']}"
    grid = page.locator(".roster-grid")
    # Preserve an existing workday and remove only one of its multiple allocations.
    edit_target = target["manual_edit"]
    row = grid.locator("tbody tr").filter(
        has=page.locator("th.sticky-col").filter(has_text=edit_target["employee_code"])
    )
    expect(row).to_have_count(1)
    row.locator("td").nth(int(edit_target["day"][-2:]) - 1).get_by_role(
        "button"
    ).click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_role("heading", name="Roster entry")).to_be_visible()
    forms = dialog.locator(".allocation-form")
    allocation_index = next(
        i
        for i in range(forms.count())
        if forms.nth(i).locator("select").nth(0).input_value()
        == edit_target["brand_process_id"]
        and forms.nth(i).locator("select").nth(1).input_value()
        == edit_target["shift_id"]
    )
    forms.nth(allocation_index).get_by_role("button", name="Remove", exact=True).click()
    start = time.perf_counter()
    with page.expect_response(
        lambda r: (
            r.request.method == "POST"
            and r.url.endswith(prefix + f"/rosters/{target['roster_id']}/edit")
        ),
        timeout=timeout,
    ) as response:
        dialog.get_by_role("button", name="Save and validate").click()
    if response.value.status != 200:
        record(
            "Browser manual draft edit",
            "FAIL",
            time.perf_counter() - start,
            f"HTTP {response.value.status}",
        )
        raise RuntimeError("Browser manual edit failed")
    expect(dialog).to_have_count(0, timeout=timeout)
    record(
        "Browser manual draft edit",
        "PASS",
        time.perf_counter() - start,
        "HTTP 200; dialog closed after persisted edit",
    )

    def fill_fields(form, fields):
        for label, value in fields.items():
            field = form.locator(
                f"xpath=.//label[normalize-space(text()[1])={json.dumps(label)}]"
            ).locator("input, select")
            tag = field.evaluate("element => element.tagName")
            if tag == "SELECT":
                field.select_option(str(value))
            elif isinstance(value, bool):
                field.set_checked(value)
            else:
                field.fill(str(value))

    def add(page_name, tab, resource, fields, search):
        page.get_by_role("button", name=page_name, exact=True).click()
        page.get_by_role("button", name=tab, exact=True).click()
        page.get_by_role(
            "button",
            name="Add request" if resource == "leave_requests" else "Add record",
            exact=True,
        ).click()
        form = page.get_by_role("dialog")
        fill_fields(form, fields)
        start = time.perf_counter()
        with page.expect_response(
            lambda r: (
                r.request.method == "POST" and r.url.endswith(prefix + "/" + resource)
            ),
            timeout=timeout,
        ) as result:
            form.get_by_role("button", name="Save", exact=True).click()
        if result.value.status != 200:
            record(
                f"Browser create {resource}",
                "FAIL",
                time.perf_counter() - start,
                f"HTTP {result.value.status}",
            )
            raise RuntimeError("QA browser resource creation failed")
        created = result.value.json()["resource"]
        expect(form).to_have_count(0, timeout=timeout)
        page.get_by_label("Search", exact=True).fill(search)
        row = page.locator(".panel tbody tr").filter(has_text=search)
        expect(row.first).to_be_visible(timeout=timeout)
        record(
            f"Browser create/read {resource}",
            "PASS",
            time.perf_counter() - start,
            "HTTP 200 and persisted catalog row visible",
        )
        return created

    pod = add(
        "Team and Pods", "Pods", "pods", {"Name": "QA Browser Pod"}, "QA Browser Pod"
    )
    employee = add(
        "Team and Pods",
        "Employees",
        "employees",
        {"Name": "QA Browser Employee", "Code": "QA-BROWSER", "Pod": pod["id"]},
        "QA Browser Employee",
    )
    brand = add(
        "Brands and Rules",
        "Brands",
        "brands",
        {"Name": "QA Browser Brand", "Pod": pod["id"]},
        "QA Browser Brand",
    )
    process = add(
        "Brands and Rules",
        "Processes",
        "processes",
        {"Name": "QA Browser Process", "Code": "QABR"},
        "QA Browser Process",
    )
    bp = add(
        "Brands and Rules",
        "Brand processes",
        "brand_processes",
        {"Brand": brand["id"], "Process": process["id"]},
        "QA Browser Brand",
    )
    add(
        "Team and Pods",
        "Employee skills",
        "employee_skills",
        {"Employee": employee["id"], "Process": process["id"]},
        "QA Browser Employee",
    )
    add(
        "Leaves and Holidays",
        "Availability",
        "availability",
        {"Employee": employee["id"], "Date": "2027-01-14", "Available points": 80},
        "QA Browser Employee",
    )
    assignment = add(
        "Brands and Rules",
        "Assignments",
        "assignments",
        {
            "Employee": employee["id"],
            "Brand / process": bp["id"],
            "Capacity points": 20,
        },
        "QA Browser Employee",
    )
    coverage = add(
        "Brands and Rules",
        "Coverage rules",
        "coverage_rules",
        {
            "Brand / process": bp["id"],
            "Shift": target["shift_id"],
            "From": "2027-01-01",
            "To": "2027-01-31",
            "Required points": 20,
        },
        "QA Browser Brand",
    )
    off = add(
        "Team and Pods",
        "Weekly off rules",
        "weekly_off_rules",
        {
            "Employee": employee["id"],
            "Weekday (Mon=0)": 6,
            "From": "2027-01-01",
            "To": "2027-01-31",
        },
        "QA Browser Employee",
    )
    holiday = add(
        "Leaves and Holidays",
        "Holidays",
        "holidays",
        {"Name": "QA Browser Holiday", "Date": "2027-01-12"},
        "QA Browser Holiday",
    )
    leave = add(
        "Leaves and Holidays",
        "Leave requests",
        "leave_requests",
        {
            "Employee": employee["id"],
            "From": "2027-01-13",
            "To": "2027-01-13",
            "Reason": "QA browser leave",
        },
        "QA browser leave",
    )
    with page.expect_response(
        lambda r: (
            r.request.method == "POST"
            and r.url.endswith(prefix + f"/leave_requests/{leave['id']}/decision")
        ),
        timeout=timeout,
    ) as approved:
        page.locator(".panel tbody tr").filter(has_text="QA browser leave").get_by_role(
            "button", name="Approve"
        ).click()
    expect(
        page.locator(".panel tbody tr").filter(has_text="QA browser leave")
    ).to_contain_text("Approved", timeout=timeout)
    record(
        "Browser leave approval",
        "PASS" if approved.value.status == 200 else "FAIL",
        detail=f"HTTP {approved.value.status}",
    )

    def edit(
        page_name,
        tab,
        resource,
        row,
        search,
        fields,
        expected,
        visible,
        *,
        invalid=False,
    ):
        page.get_by_role("button", name=page_name, exact=True).click()
        page.get_by_role("button", name=tab, exact=True).click()
        page.get_by_label("Search", exact=True).fill(search)
        page.locator(".panel tbody tr").filter(has_text=search).get_by_role(
            "button", name="Edit", exact=True
        ).click()
        form = page.get_by_role("dialog")
        fill_fields(form, fields)
        start = time.perf_counter()
        with page.expect_response(
            lambda r: (
                r.request.method == "PUT"
                and prefix + f"/{resource}/{row['id']}?" in r.url
            ),
            timeout=timeout,
        ) as updated:
            form.get_by_role("button", name="Save", exact=True).click()
        if invalid:
            expect(form.get_by_role("alert")).to_be_visible(timeout=timeout)
            record(
                f"Browser {resource} invalid input",
                "PASS" if updated.value.status == 422 else "FAIL",
                time.perf_counter() - start,
                f"HTTP {updated.value.status}; safe alert",
            )
            form.get_by_role("button", name="Close", exact=True).click()
            return row
        if updated.value.status != 200:
            record(
                f"Browser update {resource}",
                "FAIL",
                time.perf_counter() - start,
                f"HTTP {updated.value.status}",
            )
            raise RuntimeError("QA browser update failed")
        actual = updated.value.json()["resource"]
        if actual["version"] != row["version"] + 1 or any(
            actual[key] != value for key, value in expected.items()
        ):
            raise RuntimeError("QA browser mutation response mismatch")
        expect(form).to_have_count(0, timeout=timeout)
        page.get_by_label("Search", exact=True).fill(visible)
        expect(
            page.locator(".panel tbody tr").filter(has_text=visible).first
        ).to_be_visible(timeout=timeout)
        record(
            f"Browser update {resource}",
            "PASS",
            time.perf_counter() - start,
            "HTTP 200; incremented version and displayed record",
        )
        return actual

    edit(
        "Team and Pods",
        "Employees",
        "employees",
        employee,
        "QA Browser Employee",
        {"Daily points": 101},
        {},
        "QA Browser Employee",
        invalid=True,
    )
    edit(
        "Team and Pods",
        "Pods",
        "pods",
        pod,
        "QA Browser Pod",
        {"Name": "QA Browser Pod Edited"},
        {"name": "QA Browser Pod Edited"},
        "QA Browser Pod Edited",
    )
    edit(
        "Team and Pods",
        "Employees",
        "employees",
        employee,
        "QA Browser Employee",
        {"Name": "QA Browser Employee Edited"},
        {"name": "QA Browser Employee Edited"},
        "QA Browser Employee Edited",
    )
    edit(
        "Brands and Rules",
        "Brands",
        "brands",
        brand,
        "QA Browser Brand",
        {"Name": "QA Browser Brand Edited"},
        {"name": "QA Browser Brand Edited"},
        "QA Browser Brand Edited",
    )
    edit(
        "Brands and Rules",
        "Processes",
        "processes",
        process,
        "QA Browser Process",
        {"Name": "QA Browser Process Edited"},
        {"name": "QA Browser Process Edited"},
        "QA Browser Process Edited",
    )
    edit(
        "Brands and Rules",
        "Brand processes",
        "brand_processes",
        bp,
        "QA Browser Brand Edited",
        {"Minimum points": 25},
        {"min_allocation": 25},
        "QA Browser Brand Edited",
    )
    edit(
        "Brands and Rules",
        "Assignments",
        "assignments",
        assignment,
        "QA Browser Employee Edited",
        {"Capacity points": 25, "Active": False},
        {"capacity_points": 25, "active": False},
        "QA Browser Employee Edited",
    )
    edit(
        "Brands and Rules",
        "Coverage rules",
        "coverage_rules",
        coverage,
        "QA Browser Brand Edited",
        {"Required points": 25, "Active": False},
        {"required_capacity": 25, "active": False},
        "QA Browser Brand Edited",
    )
    edit(
        "Team and Pods",
        "Weekly off rules",
        "weekly_off_rules",
        off,
        "QA Browser Employee Edited",
        {"Weekday (Mon=0)": 5},
        {"weekday": 5},
        "QA Browser Employee Edited",
    )
    edit(
        "Leaves and Holidays",
        "Holidays",
        "holidays",
        holiday,
        "QA Browser Holiday",
        {"Name": "QA Browser Holiday Edited"},
        {"name": "QA Browser Holiday Edited"},
        "QA Browser Holiday Edited",
    )
