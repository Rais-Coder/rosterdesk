"""Initial frozen RosterDesk schema and history protection."""

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

revision = "20261218_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("input_revision", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column("rest_minutes", sa.SmallInteger(), server_default=sa.text("660"), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_workspaces_name_trimmed"),
        ),
        sa.CheckConstraint(
            "input_revision >= 1", name=op.f("ck_workspaces_input_revision_positive")
        ),
        sa.CheckConstraint(
            "is_demo = (expires_at IS NOT NULL)", name=op.f("ck_workspaces_demo_expiry")
        ),
        sa.CheckConstraint(
            "rest_minutes BETWEEN 0 AND 1440", name=op.f("ck_workspaces_rest_range")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_workspaces_positive_version")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspaces")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_workspaces_active_expires_at"),
        "workspaces",
        ["active", "expires_at"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "shifts",
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="Asia/Kolkata", nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_shifts_name_trimmed"),
        ),
        sa.CheckConstraint("timezone = 'Asia/Kolkata'", name=op.f("ck_shifts_timezone_valid")),
        sa.CheckConstraint(
            "timezone ~ '[^[:space:]]' AND timezone !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_shifts_timezone_trimmed"),
        ),
        sa.CheckConstraint("start_time <> end_time", name=op.f("ck_shifts_shift_duration")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_shifts_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_shifts_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shifts")),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_shifts_workspace_id_id")),
        sa.UniqueConstraint("workspace_id", "name", name=op.f("uq_shifts_workspace_id_name")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_shifts_workspace_id_active"),
        "shifts",
        ["workspace_id", "active"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "holidays",
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_holidays_name_trimmed"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_holidays_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_holidays_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_holidays")),
        sa.UniqueConstraint("workspace_id", "date", name=op.f("uq_holidays_workspace_id_date")),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_holidays_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_holidays_workspace_id_date"),
        "holidays",
        ["workspace_id", "date"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "processes",
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "code ~ '[^[:space:]]' AND code !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_processes_code_trimmed"),
        ),
        sa.CheckConstraint(
            "name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_processes_name_trimmed"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_processes_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_processes_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_processes")),
        sa.UniqueConstraint("workspace_id", "code", name=op.f("uq_processes_workspace_id_code")),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_processes_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_processes_workspace_id_active"),
        "processes",
        ["workspace_id", "active"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "pods",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("lead_employee_id", sa.UUID(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_pods_name_trimmed"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_pods_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_pods_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pods")),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_pods_workspace_id_id")),
        sa.UniqueConstraint("workspace_id", "name", name=op.f("uq_pods_workspace_id_name")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_pods_workspace_id_lead_employee_id"),
        "pods",
        ["workspace_id", "lead_employee_id"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "brands",
        sa.Column("pod_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_brands_name_trimmed"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_brands_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "pod_id"],
            ["rosterdesk.pods.workspace_id", "rosterdesk.pods.id"],
            name=op.f("fk_brands_workspace_id_pod_id_pods"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_brands_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brands")),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_brands_workspace_id_id")),
        sa.UniqueConstraint("workspace_id", "name", name=op.f("uq_brands_workspace_id_name")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_brands_workspace_id_pod_id_active"),
        "brands",
        ["workspace_id", "pod_id", "active"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "employees",
        sa.Column("pod_id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("capacity", sa.SmallInteger(), server_default=sa.text("100"), nullable=False),
        sa.Column(
            "max_weekly_days", sa.SmallInteger(), server_default=sa.text("6"), nullable=False
        ),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "holiday_work_allowed", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "comp_off_eligible", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "code ~ '[^[:space:]]' AND code !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_employees_code_trimmed"),
        ),
        sa.CheckConstraint(
            "name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_employees_name_trimmed"),
        ),
        sa.CheckConstraint("capacity BETWEEN 0 AND 100", name=op.f("ck_employees_capacity_range")),
        sa.CheckConstraint("max_weekly_days IN (5,6)", name=op.f("ck_employees_weekly_days")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_employees_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "pod_id"],
            ["rosterdesk.pods.workspace_id", "rosterdesk.pods.id"],
            name=op.f("fk_employees_workspace_id_pod_id_pods"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_employees_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_employees")),
        sa.UniqueConstraint("workspace_id", "code", name=op.f("uq_employees_workspace_id_code")),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_employees_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_employees_workspace_id_pod_id_active"),
        "employees",
        ["workspace_id", "pod_id", "active"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "availability",
        sa.Column("employee_id", sa.UUID(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("available_capacity", sa.SmallInteger(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "available_capacity BETWEEN 0 AND 100", name=op.f("ck_availability_capacity_range")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_availability_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "employee_id"],
            ["rosterdesk.employees.workspace_id", "rosterdesk.employees.id"],
            name=op.f("fk_availability_workspace_id_employee_id_employees"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_availability_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_availability")),
        sa.UniqueConstraint(
            "workspace_id",
            "employee_id",
            "date",
            name=op.f("uq_availability_workspace_id_employee_id_date"),
        ),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_availability_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_availability_workspace_id_date"),
        "availability",
        ["workspace_id", "date"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "brand_processes",
        sa.Column("brand_id", sa.UUID(), nullable=False),
        sa.Column("process_id", sa.UUID(), nullable=False),
        sa.Column("coverage_mode", sa.String(length=16), nullable=False),
        sa.Column(
            "min_allocation", sa.SmallInteger(), server_default=sa.text("20"), nullable=False
        ),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "coverage_mode <> 'dedicated' OR min_allocation = 100",
            name=op.f("ck_brand_processes_dedicated_allocation"),
        ),
        sa.CheckConstraint(
            "coverage_mode IN ('fractional','dedicated')",
            name=op.f("ck_brand_processes_coverage_mode_valid"),
        ),
        sa.CheckConstraint(
            "coverage_mode ~ '[^[:space:]]' AND coverage_mode !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_brand_processes_coverage_mode_trimmed"),
        ),
        sa.CheckConstraint(
            "min_allocation BETWEEN 1 AND 100", name=op.f("ck_brand_processes_min_allocation_range")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_brand_processes_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "brand_id"],
            ["rosterdesk.brands.workspace_id", "rosterdesk.brands.id"],
            name=op.f("fk_brand_processes_workspace_id_brand_id_brands"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "process_id"],
            ["rosterdesk.processes.workspace_id", "rosterdesk.processes.id"],
            name=op.f("fk_brand_processes_workspace_id_process_id_processes"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_brand_processes_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brand_processes")),
        sa.UniqueConstraint(
            "workspace_id",
            "brand_id",
            "process_id",
            name=op.f("uq_brand_processes_workspace_id_brand_id_process_id"),
        ),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_brand_processes_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_brand_processes_workspace_id_process_id"),
        "brand_processes",
        ["workspace_id", "process_id"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "employee_skills",
        sa.Column("employee_id", sa.UUID(), nullable=False),
        sa.Column("process_id", sa.UUID(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_employee_skills_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "employee_id"],
            ["rosterdesk.employees.workspace_id", "rosterdesk.employees.id"],
            name=op.f("fk_employee_skills_workspace_id_employee_id_employees"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "process_id"],
            ["rosterdesk.processes.workspace_id", "rosterdesk.processes.id"],
            name=op.f("fk_employee_skills_workspace_id_process_id_processes"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_employee_skills_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_employee_skills")),
        sa.UniqueConstraint(
            "workspace_id",
            "employee_id",
            "process_id",
            name=op.f("uq_employee_skills_workspace_id_employee_id_process_id"),
        ),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_employee_skills_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_employee_skills_workspace_id_process_id"),
        "employee_skills",
        ["workspace_id", "process_id"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "weekly_off_rules",
        sa.Column("employee_id", sa.UUID(), nullable=False),
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name=op.f("ck_weekly_off_rules_effective_dates"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_weekly_off_rules_positive_version")),
        sa.CheckConstraint(
            "weekday BETWEEN 0 AND 6", name=op.f("ck_weekly_off_rules_weekday_range")
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "employee_id"],
            ["rosterdesk.employees.workspace_id", "rosterdesk.employees.id"],
            name=op.f("fk_weekly_off_rules_workspace_id_employee_id_employees"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_weekly_off_rules_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_weekly_off_rules")),
        sa.UniqueConstraint(
            "workspace_id",
            "employee_id",
            "weekday",
            "effective_from",
            name=op.f("uq_weekly_off_rules_workspace_id_employee_id_weekday_effective_from"),
        ),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_weekly_off_rules_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_weekly_off_rules_workspace_id_employee_id_effective_from_effective_to"),
        "weekly_off_rules",
        ["workspace_id", "employee_id", "effective_from", "effective_to"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "employee_preferences",
        sa.Column("employee_id", sa.UUID(), nullable=False),
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name=op.f("ck_employee_preferences_effective_dates"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_employee_preferences_positive_version")),
        sa.CheckConstraint(
            "weekday BETWEEN 0 AND 6", name=op.f("ck_employee_preferences_weekday_range")
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "employee_id"],
            ["rosterdesk.employees.workspace_id", "rosterdesk.employees.id"],
            name=op.f("fk_employee_preferences_workspace_id_employee_id_employees"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_employee_preferences_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_employee_preferences")),
        sa.UniqueConstraint(
            "workspace_id",
            "employee_id",
            "weekday",
            "effective_from",
            name=op.f("uq_employee_preferences_workspace_id_employee_id_weekday_effective_from"),
        ),
        sa.UniqueConstraint(
            "workspace_id", "id", name=op.f("uq_employee_preferences_workspace_id_id")
        ),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_employee_preferences_workspace_id_employee_id_effective_from_effective_to"),
        "employee_preferences",
        ["workspace_id", "employee_id", "effective_from", "effective_to"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "boundary_context",
        sa.Column("employee_id", sa.UUID(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("state", sa.String(length=12), nullable=False),
        sa.Column("shift_id", sa.UUID(), nullable=True),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "(state = 'work' AND shift_id IS NOT NULL AND start_at IS NOT NULL "
            "AND end_at IS NOT NULL AND end_at > start_at) OR (state IN ('off','unknown') "
            "AND shift_id IS NULL AND start_at IS NULL AND end_at IS NULL)",
            name=op.f("ck_boundary_context_work_interval"),
        ),
        sa.CheckConstraint(
            "source IN ('fictional','confirmed')", name=op.f("ck_boundary_context_source_valid")
        ),
        sa.CheckConstraint(
            "source ~ '[^[:space:]]' AND source !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_boundary_context_source_trimmed"),
        ),
        sa.CheckConstraint(
            "state IN ('work','off','unknown')", name=op.f("ck_boundary_context_state_valid")
        ),
        sa.CheckConstraint(
            "state ~ '[^[:space:]]' AND state !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_boundary_context_state_trimmed"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_boundary_context_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "employee_id"],
            ["rosterdesk.employees.workspace_id", "rosterdesk.employees.id"],
            name=op.f("fk_boundary_context_workspace_id_employee_id_employees"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "shift_id"],
            ["rosterdesk.shifts.workspace_id", "rosterdesk.shifts.id"],
            name=op.f("fk_boundary_context_workspace_id_shift_id_shifts"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_boundary_context_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_boundary_context")),
        sa.UniqueConstraint(
            "workspace_id",
            "employee_id",
            "date",
            name=op.f("uq_boundary_context_workspace_id_employee_id_date"),
        ),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_boundary_context_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_boundary_context_workspace_id_date"),
        "boundary_context",
        ["workspace_id", "date"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_boundary_context_workspace_id_shift_id"),
        "boundary_context",
        ["workspace_id", "shift_id"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "memberships",
        sa.Column("auth_user_id", sa.UUID(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("employee_id", sa.UUID(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "role = 'ops_manager' OR employee_id IS NOT NULL",
            name=op.f("ck_memberships_employee_required"),
        ),
        sa.CheckConstraint(
            "role IN ('ops_manager','pod_lead','employee')", name=op.f("ck_memberships_role_valid")
        ),
        sa.CheckConstraint(
            "role ~ '[^[:space:]]' AND role !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_memberships_role_trimmed"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_memberships_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "employee_id"],
            ["rosterdesk.employees.workspace_id", "rosterdesk.employees.id"],
            name=op.f("fk_memberships_workspace_id_employee_id_employees"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_memberships_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_memberships")),
        sa.UniqueConstraint(
            "workspace_id", "auth_user_id", name=op.f("uq_memberships_workspace_id_auth_user_id")
        ),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_memberships_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_memberships_workspace_id_auth_user_id_active"),
        "memberships",
        ["workspace_id", "auth_user_id", "active"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        "uq_memberships_workspace_employee",
        "memberships",
        ["workspace_id", "employee_id"],
        unique=True,
        schema="rosterdesk",
        postgresql_where=sa.text("employee_id IS NOT NULL"),
    )
    op.create_table(
        "audit_logs",
        sa.Column("actor_id", sa.UUID(), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("entity_id", sa.UUID(), nullable=True),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("before", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column("after", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("request_id", sa.UUID(), nullable=False),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "action ~ '[^[:space:]]' AND action !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_audit_logs_action_trimmed"),
        ),
        sa.CheckConstraint(
            "after IS NULL OR jsonb_typeof(after) = 'object'",
            name=op.f("ck_audit_logs_after_object"),
        ),
        sa.CheckConstraint(
            "before IS NULL OR jsonb_typeof(before) = 'object'",
            name=op.f("ck_audit_logs_before_object"),
        ),
        sa.CheckConstraint(
            "entity_type ~ '[^[:space:]]' AND entity_type !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_audit_logs_entity_type_trimmed"),
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "actor_id"],
            ["rosterdesk.memberships.workspace_id", "rosterdesk.memberships.id"],
            name=op.f("fk_audit_logs_workspace_id_actor_id_memberships"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_audit_logs_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_audit_logs_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_audit_logs_workspace_id_actor_id"),
        "audit_logs",
        ["workspace_id", "actor_id"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_audit_logs_workspace_id_created_at"),
        "audit_logs",
        ["workspace_id", "created_at"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_audit_logs_workspace_id_entity_type_entity_id"),
        "audit_logs",
        ["workspace_id", "entity_type", "entity_id"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "coverage_rules",
        sa.Column("brand_process_id", sa.UUID(), nullable=False),
        sa.Column("shift_id", sa.UUID(), nullable=False),
        sa.Column("weekday_mask", sa.SmallInteger(), nullable=False),
        sa.Column("holiday_policy", sa.String(length=16), nullable=False),
        sa.Column("required_capacity", sa.Integer(), nullable=False),
        sa.Column("minimum_headcount", sa.Integer(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "holiday_policy IN ('include','exclude')",
            name=op.f("ck_coverage_rules_holiday_policy_valid"),
        ),
        sa.CheckConstraint(
            "holiday_policy ~ '[^[:space:]]' AND holiday_policy !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_coverage_rules_holiday_policy_trimmed"),
        ),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name=op.f("ck_coverage_rules_effective_dates"),
        ),
        sa.CheckConstraint(
            "minimum_headcount > 0", name=op.f("ck_coverage_rules_headcount_positive")
        ),
        sa.CheckConstraint(
            "required_capacity > 0", name=op.f("ck_coverage_rules_capacity_positive")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_coverage_rules_positive_version")),
        sa.CheckConstraint(
            "weekday_mask BETWEEN 1 AND 127", name=op.f("ck_coverage_rules_weekday_mask_range")
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "brand_process_id"],
            ["rosterdesk.brand_processes.workspace_id", "rosterdesk.brand_processes.id"],
            name=op.f("fk_coverage_rules_workspace_id_brand_process_id_brand_processes"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "shift_id"],
            ["rosterdesk.shifts.workspace_id", "rosterdesk.shifts.id"],
            name=op.f("fk_coverage_rules_workspace_id_shift_id_shifts"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_coverage_rules_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_coverage_rules")),
        sa.UniqueConstraint(
            "workspace_id",
            "brand_process_id",
            "shift_id",
            "effective_from",
            "weekday_mask",
            name=op.f(
                "uq_coverage_rules_workspace_id_brand_process_id_shift_id_"
                "effective_from_weekday_mask"
            ),
        ),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_coverage_rules_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f(
            "ix_coverage_rules_workspace_id_brand_process_id_shift_id_effective_from_effective_to"
        ),
        "coverage_rules",
        ["workspace_id", "brand_process_id", "shift_id", "effective_from", "effective_to"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_coverage_rules_workspace_id_shift_id"),
        "coverage_rules",
        ["workspace_id", "shift_id"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "assignments",
        sa.Column("employee_id", sa.UUID(), nullable=False),
        sa.Column("brand_process_id", sa.UUID(), nullable=False),
        sa.Column(
            "capacity_points", sa.SmallInteger(), server_default=sa.text("100"), nullable=False
        ),
        sa.Column("is_backup", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "capacity_points BETWEEN 1 AND 100", name=op.f("ck_assignments_capacity_range")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_assignments_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "brand_process_id"],
            ["rosterdesk.brand_processes.workspace_id", "rosterdesk.brand_processes.id"],
            name=op.f("fk_assignments_workspace_id_brand_process_id_brand_processes"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "employee_id"],
            ["rosterdesk.employees.workspace_id", "rosterdesk.employees.id"],
            name=op.f("fk_assignments_workspace_id_employee_id_employees"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_assignments_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assignments")),
        sa.UniqueConstraint(
            "workspace_id",
            "employee_id",
            "brand_process_id",
            name=op.f("uq_assignments_workspace_id_employee_id_brand_process_id"),
        ),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_assignments_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_assignments_workspace_id_brand_process_id_active"),
        "assignments",
        ["workspace_id", "brand_process_id", "active"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "leave_requests",
        sa.Column("employee_id", sa.UUID(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("type", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("decided_by", sa.UUID(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("comp_off_source_date", sa.Date(), nullable=True),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "reason ~ '[^[:space:]]' AND reason !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_leave_requests_reason_trimmed"),
        ),
        sa.CheckConstraint(
            "status IN ('pending','approved','rejected','cancelled')",
            name=op.f("ck_leave_requests_status_valid"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('approved','rejected') "
            "OR (decided_by IS NOT NULL AND decided_at IS NOT NULL)",
            name=op.f("ck_leave_requests_decision_required"),
        ),
        sa.CheckConstraint(
            "status ~ '[^[:space:]]' AND status !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_leave_requests_status_trimmed"),
        ),
        sa.CheckConstraint(
            "type <> 'comp_off' OR status <> 'approved' OR comp_off_source_date IS NOT NULL",
            name=op.f("ck_leave_requests_comp_off_source_required"),
        ),
        sa.CheckConstraint(
            "type IN ('leave','comp_off')", name=op.f("ck_leave_requests_type_valid")
        ),
        sa.CheckConstraint(
            "type ~ '[^[:space:]]' AND type !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_leave_requests_type_trimmed"),
        ),
        sa.CheckConstraint("start_date <= end_date", name=op.f("ck_leave_requests_leave_dates")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_leave_requests_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "decided_by"],
            ["rosterdesk.memberships.workspace_id", "rosterdesk.memberships.id"],
            name=op.f("fk_leave_requests_workspace_id_decided_by_memberships"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "employee_id"],
            ["rosterdesk.employees.workspace_id", "rosterdesk.employees.id"],
            name=op.f("fk_leave_requests_workspace_id_employee_id_employees"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_leave_requests_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_leave_requests")),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_leave_requests_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_leave_requests_workspace_id_decided_by"),
        "leave_requests",
        ["workspace_id", "decided_by"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_leave_requests_workspace_id_employee_id_start_date_end_date"),
        "leave_requests",
        ["workspace_id", "employee_id", "start_date", "end_date"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_leave_requests_workspace_id_status"),
        "leave_requests",
        ["workspace_id", "status"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "rosters",
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="draft", nullable=False),
        sa.Column("input_revision", sa.BigInteger(), nullable=False),
        sa.Column("solver_status", sa.String(length=16), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_by", sa.UUID(), nullable=True),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("coverage_stale", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("stale_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("previous_roster_id", sa.UUID(), nullable=True),
        sa.Column("revision_no", sa.Integer(), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "solver_status IS NULL OR solver_status IN "
            "('OPTIMAL','FEASIBLE','INFEASIBLE','UNKNOWN','MODEL_INVALID')",
            name=op.f("ck_rosters_solver_status_valid"),
        ),
        sa.CheckConstraint(
            "solver_status ~ '[^[:space:]]' AND solver_status !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_rosters_solver_status_trimmed"),
        ),
        sa.CheckConstraint(
            "status <> 'superseded' OR superseded_at IS NOT NULL",
            name=op.f("ck_rosters_superseded_time"),
        ),
        sa.CheckConstraint(
            "status IN ('draft','published','superseded','archived')",
            name=op.f("ck_rosters_status_valid"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('published','superseded') "
            "OR (published_at IS NOT NULL AND published_by IS NOT NULL)",
            name=op.f("ck_rosters_publication_required"),
        ),
        sa.CheckConstraint(
            "status ~ '[^[:space:]]' AND status !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_rosters_status_trimmed"),
        ),
        sa.CheckConstraint("EXTRACT(DAY FROM month) = 1", name=op.f("ck_rosters_month_first_day")),
        sa.CheckConstraint(
            "NOT coverage_stale OR stale_at IS NOT NULL", name=op.f("ck_rosters_stale_time")
        ),
        sa.CheckConstraint("input_revision >= 1", name=op.f("ck_rosters_input_revision_positive")),
        sa.CheckConstraint("revision_no >= 1", name=op.f("ck_rosters_revision_no_positive")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_rosters_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "previous_roster_id"],
            ["rosterdesk.rosters.workspace_id", "rosterdesk.rosters.id"],
            name=op.f("fk_rosters_workspace_id_previous_roster_id_rosters"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "published_by"],
            ["rosterdesk.memberships.workspace_id", "rosterdesk.memberships.id"],
            name=op.f("fk_rosters_workspace_id_published_by_memberships"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_rosters_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rosters")),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_rosters_workspace_id_id")),
        sa.UniqueConstraint(
            "workspace_id",
            "month",
            "revision_no",
            name=op.f("uq_rosters_workspace_id_month_revision_no"),
        ),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_rosters_workspace_id_month_status"),
        "rosters",
        ["workspace_id", "month", "status"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_rosters_workspace_id_previous_roster_id"),
        "rosters",
        ["workspace_id", "previous_roster_id"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_rosters_workspace_id_published_by"),
        "rosters",
        ["workspace_id", "published_by"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        "uq_rosters_active_published_month",
        "rosters",
        ["workspace_id", "month"],
        unique=True,
        schema="rosterdesk",
        postgresql_where=sa.text("status = 'published'"),
    )
    op.create_table(
        "conflicts",
        sa.Column("roster_id", sa.UUID(), nullable=False),
        sa.Column("date", sa.Date(), nullable=True),
        sa.Column("type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("details", postgresql.JSONB(none_as_null=True), nullable=False),
        sa.Column("employee_id", sa.UUID(), nullable=True),
        sa.Column("brand_process_id", sa.UUID(), nullable=True),
        sa.Column("shift_id", sa.UUID(), nullable=True),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "jsonb_typeof(details) = 'object'", name=op.f("ck_conflicts_details_object")
        ),
        sa.CheckConstraint(
            "severity IN ('critical','warning','info')", name=op.f("ck_conflicts_severity_valid")
        ),
        sa.CheckConstraint(
            "severity ~ '[^[:space:]]' AND severity !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_conflicts_severity_trimmed"),
        ),
        sa.CheckConstraint(
            "type ~ '[^[:space:]]' AND type !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_conflicts_type_trimmed"),
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "brand_process_id"],
            ["rosterdesk.brand_processes.workspace_id", "rosterdesk.brand_processes.id"],
            name=op.f("fk_conflicts_workspace_id_brand_process_id_brand_processes"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "employee_id"],
            ["rosterdesk.employees.workspace_id", "rosterdesk.employees.id"],
            name=op.f("fk_conflicts_workspace_id_employee_id_employees"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "roster_id"],
            ["rosterdesk.rosters.workspace_id", "rosterdesk.rosters.id"],
            name=op.f("fk_conflicts_workspace_id_roster_id_rosters"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "shift_id"],
            ["rosterdesk.shifts.workspace_id", "rosterdesk.shifts.id"],
            name=op.f("fk_conflicts_workspace_id_shift_id_shifts"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_conflicts_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conflicts")),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_conflicts_workspace_id_id")),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_conflicts_workspace_id_brand_process_id"),
        "conflicts",
        ["workspace_id", "brand_process_id"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_conflicts_workspace_id_employee_id"),
        "conflicts",
        ["workspace_id", "employee_id"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_conflicts_workspace_id_roster_id_severity_date"),
        "conflicts",
        ["workspace_id", "roster_id", "severity", "date"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_conflicts_workspace_id_shift_id"),
        "conflicts",
        ["workspace_id", "shift_id"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "roster_input_snapshots",
        sa.Column("roster_id", sa.UUID(), nullable=False),
        sa.Column("input_revision", sa.BigInteger(), nullable=False),
        sa.Column("snapshot_no", sa.Integer(), nullable=False),
        sa.Column("schema_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("purpose", sa.String(length=16), nullable=False),
        sa.Column("payload", postgresql.JSONB(none_as_null=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "jsonb_typeof(payload) = 'object'",
            name=op.f("ck_roster_input_snapshots_payload_object"),
        ),
        sa.CheckConstraint(
            "purpose IN ('generated','edited','published')",
            name=op.f("ck_roster_input_snapshots_purpose_valid"),
        ),
        sa.CheckConstraint(
            "purpose ~ '[^[:space:]]' AND purpose !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_roster_input_snapshots_purpose_trimmed"),
        ),
        sa.CheckConstraint(
            "input_revision >= 1", name=op.f("ck_roster_input_snapshots_input_revision_positive")
        ),
        sa.CheckConstraint(
            "schema_version >= 1", name=op.f("ck_roster_input_snapshots_schema_version_positive")
        ),
        sa.CheckConstraint(
            "snapshot_no >= 1", name=op.f("ck_roster_input_snapshots_snapshot_no_positive")
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "roster_id"],
            ["rosterdesk.rosters.workspace_id", "rosterdesk.rosters.id"],
            name=op.f("fk_roster_input_snapshots_workspace_id_roster_id_rosters"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_roster_input_snapshots_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roster_input_snapshots")),
        sa.UniqueConstraint(
            "workspace_id", "id", name=op.f("uq_roster_input_snapshots_workspace_id_id")
        ),
        sa.UniqueConstraint(
            "workspace_id",
            "roster_id",
            "snapshot_no",
            name=op.f("uq_roster_input_snapshots_workspace_id_roster_id_snapshot_no"),
        ),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_roster_input_snapshots_workspace_id_roster_id_input_revision"),
        "roster_input_snapshots",
        ["workspace_id", "roster_id", "input_revision"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        "uq_roster_input_snapshots_published",
        "roster_input_snapshots",
        ["workspace_id", "roster_id"],
        unique=True,
        schema="rosterdesk",
        postgresql_where=sa.text("purpose = 'published'"),
    )
    op.create_table(
        "roster_entries",
        sa.Column("roster_id", sa.UUID(), nullable=False),
        sa.Column("employee_id", sa.UUID(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("work_status", sa.String(length=16), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "work_status IN ('work','off','leave','comp_off','holiday','unavailable')",
            name=op.f("ck_roster_entries_work_status_valid"),
        ),
        sa.CheckConstraint(
            "work_status ~ '[^[:space:]]' AND work_status !~ '^[[:space:]]|[[:space:]]$'",
            name=op.f("ck_roster_entries_work_status_trimmed"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_roster_entries_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "employee_id"],
            ["rosterdesk.employees.workspace_id", "rosterdesk.employees.id"],
            name=op.f("fk_roster_entries_workspace_id_employee_id_employees"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "roster_id"],
            ["rosterdesk.rosters.workspace_id", "rosterdesk.rosters.id"],
            name=op.f("fk_roster_entries_workspace_id_roster_id_rosters"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_roster_entries_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roster_entries")),
        sa.UniqueConstraint("workspace_id", "id", name=op.f("uq_roster_entries_workspace_id_id")),
        sa.UniqueConstraint(
            "workspace_id",
            "roster_id",
            "employee_id",
            "date",
            name=op.f("uq_roster_entries_workspace_id_roster_id_employee_id_date"),
        ),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_roster_entries_workspace_id_employee_id_date"),
        "roster_entries",
        ["workspace_id", "employee_id", "date"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_roster_entries_workspace_id_roster_id_date"),
        "roster_entries",
        ["workspace_id", "roster_id", "date"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_table(
        "roster_allocations",
        sa.Column("roster_entry_id", sa.UUID(), nullable=False),
        sa.Column("brand_process_id", sa.UUID(), nullable=False),
        sa.Column("shift_id", sa.UUID(), nullable=False),
        sa.Column("capacity_points", sa.SmallInteger(), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "capacity_points BETWEEN 1 AND 100", name=op.f("ck_roster_allocations_capacity_range")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_roster_allocations_positive_version")),
        sa.ForeignKeyConstraint(
            ["workspace_id", "brand_process_id"],
            ["rosterdesk.brand_processes.workspace_id", "rosterdesk.brand_processes.id"],
            name=op.f("fk_roster_allocations_workspace_id_brand_process_id_brand_processes"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "roster_entry_id"],
            ["rosterdesk.roster_entries.workspace_id", "rosterdesk.roster_entries.id"],
            name=op.f("fk_roster_allocations_workspace_id_roster_entry_id_roster_entries"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "shift_id"],
            ["rosterdesk.shifts.workspace_id", "rosterdesk.shifts.id"],
            name=op.f("fk_roster_allocations_workspace_id_shift_id_shifts"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
            match="SIMPLE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["rosterdesk.workspaces.id"],
            name=op.f("fk_roster_allocations_workspace_id_workspaces"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roster_allocations")),
        sa.UniqueConstraint(
            "workspace_id", "id", name=op.f("uq_roster_allocations_workspace_id_id")
        ),
        sa.UniqueConstraint(
            "workspace_id",
            "roster_entry_id",
            "brand_process_id",
            "shift_id",
            name=op.f(
                "uq_roster_allocations_workspace_id_roster_entry_id_brand_process_id_shift_id"
            ),
        ),
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_roster_allocations_workspace_id_brand_process_id_shift_id"),
        "roster_allocations",
        ["workspace_id", "brand_process_id", "shift_id"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_index(
        op.f("ix_roster_allocations_workspace_id_shift_id"),
        "roster_allocations",
        ["workspace_id", "shift_id"],
        unique=False,
        schema="rosterdesk",
    )
    op.create_foreign_key(
        op.f("fk_pods_workspace_id_lead_employee_id_employees"),
        "pods",
        "employees",
        ["workspace_id", "lead_employee_id"],
        ["workspace_id", "id"],
        source_schema="rosterdesk",
        referent_schema="rosterdesk",
        onupdate="RESTRICT",
        ondelete="RESTRICT",
        use_alter=True,
        match="SIMPLE",
    )
    install_history_protection()
    grant_runtime_privileges()


def downgrade() -> None:
    raise RuntimeError("Destructive downgrade requires a separately approved disposable database")


def install_history_protection() -> None:
    op.execute("""
        CREATE FUNCTION rosterdesk.guard_roster_lifecycle() RETURNS trigger
        LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                IF OLD.status <> 'draft' THEN
                    RAISE EXCEPTION 'Protected roster cannot be deleted' USING ERRCODE = '23514';
                END IF;
                RETURN OLD;
            END IF;
            IF TG_OP = 'INSERT' THEN
                IF NEW.status IS DISTINCT FROM 'draft' OR NEW.published_at IS NOT NULL
                   OR NEW.published_by IS NOT NULL OR NEW.superseded_at IS NOT NULL
                   OR NEW.coverage_stale OR NEW.stale_at IS NOT NULL THEN
                    RAISE EXCEPTION 'Roster must begin as draft' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END IF;
            IF NEW.id IS DISTINCT FROM OLD.id
               OR NEW.workspace_id IS DISTINCT FROM OLD.workspace_id THEN
                RAISE EXCEPTION 'Roster identity is immutable' USING ERRCODE = '23514';
            END IF;
            IF OLD.status = 'draft' THEN
                IF NEW.status IN ('draft', 'archived') THEN
                    IF NEW.published_at IS NOT NULL OR NEW.published_by IS NOT NULL
                       OR NEW.superseded_at IS NOT NULL OR NEW.coverage_stale
                       OR NEW.stale_at IS NOT NULL THEN
                        RAISE EXCEPTION 'Invalid draft metadata' USING ERRCODE = '23514';
                    END IF;
                    IF NEW.status = 'archived' AND (
                        NEW.version <> OLD.version + 1 OR
                        (to_jsonb(NEW) - ARRAY['status','version','updated_at']) IS DISTINCT FROM
                        (to_jsonb(OLD) - ARRAY['status','version','updated_at'])
                    ) THEN
                        RAISE EXCEPTION 'Invalid archive transition' USING ERRCODE = '23514';
                    END IF;
                    RETURN NEW;
                ELSIF NEW.status = 'published' THEN
                    IF NEW.version <> OLD.version + 1 OR NEW.superseded_at IS NOT NULL
                       OR NEW.coverage_stale OR NEW.stale_at IS NOT NULL OR
                       (to_jsonb(NEW) - ARRAY['status','published_at','published_by',
                                              'input_revision',
                                              'version','updated_at']) IS DISTINCT FROM
                       (to_jsonb(OLD) - ARRAY['status','published_at','published_by',
                                              'input_revision',
                                              'version','updated_at']) THEN
                        RAISE EXCEPTION 'Invalid publication transition' USING ERRCODE = '23514';
                    END IF;
                    RETURN NEW;
                END IF;
            ELSIF OLD.status = 'published' AND NEW.status IN ('published', 'superseded') THEN
                IF NEW.version <> OLD.version + 1 OR
                   (to_jsonb(NEW) - ARRAY['status','superseded_at','coverage_stale','stale_at',
                                          'version','updated_at']) IS DISTINCT FROM
                   (to_jsonb(OLD) - ARRAY['status','superseded_at','coverage_stale','stale_at',
                                          'version','updated_at']) OR
                   (NEW.status = 'published'
                    AND NEW.superseded_at IS DISTINCT FROM OLD.superseded_at)
                   OR (NEW.status = 'superseded' AND NEW.superseded_at IS NULL)
                   OR (OLD.coverage_stale AND NOT NEW.coverage_stale)
                   OR (NOT NEW.coverage_stale AND NEW.stale_at IS NOT NULL) THEN
                    RAISE EXCEPTION 'Protected roster metadata' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'Invalid roster lifecycle transition' USING ERRCODE = '23514';
        END;
        $$;
    """)
    op.execute("""
        CREATE FUNCTION rosterdesk.guard_draft_content() RETURNS trigger
        LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog AS $$
        DECLARE
            row_data record;
            parent_id uuid;
            state text;
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                IF NEW.id IS DISTINCT FROM OLD.id
                   OR NEW.workspace_id IS DISTINCT FROM OLD.workspace_id THEN
                    RAISE EXCEPTION 'Roster content identity is immutable' USING ERRCODE = '23514';
                END IF;
                IF TG_TABLE_NAME = 'roster_allocations' THEN
                    IF NEW.roster_entry_id IS DISTINCT FROM OLD.roster_entry_id THEN
                        RAISE EXCEPTION 'Allocation parent is immutable' USING ERRCODE = '23514';
                    END IF;
                ELSIF NEW.roster_id IS DISTINCT FROM OLD.roster_id THEN
                    RAISE EXCEPTION 'Roster content parent is immutable' USING ERRCODE = '23514';
                END IF;
            END IF;
            IF TG_OP = 'DELETE' THEN row_data := OLD; ELSE row_data := NEW; END IF;
            IF TG_TABLE_NAME = 'roster_allocations' THEN
                SELECT e.roster_id INTO parent_id FROM rosterdesk.roster_entries e
                WHERE e.workspace_id = row_data.workspace_id AND e.id = row_data.roster_entry_id
                FOR UPDATE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Missing roster entry' USING ERRCODE = '23503';
                END IF;
            ELSE
                parent_id := row_data.roster_id;
            END IF;
            SELECT r.status INTO state FROM rosterdesk.rosters r
            WHERE r.workspace_id = row_data.workspace_id AND r.id = parent_id FOR UPDATE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Missing parent roster' USING ERRCODE = '23503';
            END IF;
            IF state <> 'draft' THEN
                RAISE EXCEPTION 'Roster content is protected' USING ERRCODE = '23514';
            END IF;
            RETURN row_data;
        END;
        $$;
    """)
    op.execute("""
        CREATE FUNCTION rosterdesk.guard_append_only_history() RETURNS trigger
        LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog AS $$
        DECLARE state text;
        BEGIN
            IF TG_OP <> 'INSERT' THEN
                RAISE EXCEPTION 'History is append-only' USING ERRCODE = '23514';
            END IF;
            SELECT r.status INTO state FROM rosterdesk.rosters r
            WHERE r.workspace_id = NEW.workspace_id AND r.id = NEW.roster_id FOR UPDATE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Missing parent roster' USING ERRCODE = '23503';
            END IF;
            IF state <> 'draft' AND NOT (state = 'published' AND NEW.purpose = 'published') THEN
                RAISE EXCEPTION 'Snapshot parent is protected' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("""
        CREATE FUNCTION rosterdesk.check_publication_snapshot() RETURNS trigger
        LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog AS $$
        DECLARE parent_id uuid; state text; has_snapshot boolean;
        BEGIN
            IF TG_TABLE_NAME = 'rosters' THEN parent_id := NEW.id;
            ELSE parent_id := NEW.roster_id; END IF;
            SELECT r.status INTO state FROM rosterdesk.rosters r
            WHERE r.workspace_id = NEW.workspace_id AND r.id = parent_id;
            IF NOT FOUND THEN RETURN NEW; END IF;
            SELECT EXISTS(SELECT 1 FROM rosterdesk.roster_input_snapshots s
                WHERE s.workspace_id = NEW.workspace_id AND s.roster_id = parent_id
                  AND s.purpose = 'published') INTO has_snapshot;
            IF (state IN ('published','superseded')) IS DISTINCT FROM has_snapshot THEN
                RAISE EXCEPTION 'Publication and validation snapshot must agree'
                    USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("""
        CREATE TRIGGER guard_roster_lifecycle BEFORE INSERT OR UPDATE OR DELETE
        ON rosterdesk.rosters
        FOR EACH ROW EXECUTE FUNCTION rosterdesk.guard_roster_lifecycle()
    """)
    for table in ("roster_entries", "roster_allocations", "conflicts"):
        op.execute(f"""
            CREATE TRIGGER guard_draft_content BEFORE INSERT OR UPDATE OR DELETE
            ON rosterdesk.{table}
            FOR EACH ROW EXECUTE FUNCTION rosterdesk.guard_draft_content()
        """)
    op.execute("""
        CREATE TRIGGER guard_snapshot_history BEFORE INSERT OR UPDATE OR DELETE
        ON rosterdesk.roster_input_snapshots
        FOR EACH ROW EXECUTE FUNCTION rosterdesk.guard_append_only_history()
    """)
    op.execute("""
        CREATE TRIGGER guard_audit_history BEFORE UPDATE OR DELETE ON rosterdesk.audit_logs
        FOR EACH ROW EXECUTE FUNCTION rosterdesk.guard_append_only_history()
    """)
    op.execute("""
        CREATE CONSTRAINT TRIGGER check_roster_publication_snapshot AFTER INSERT OR UPDATE
        ON rosterdesk.rosters DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION rosterdesk.check_publication_snapshot()
    """)
    op.execute("""
        CREATE CONSTRAINT TRIGGER check_snapshot_publication AFTER INSERT
        ON rosterdesk.roster_input_snapshots DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION rosterdesk.check_publication_snapshot()
    """)


# Frozen privilege matrix for this revision; workspace updates have column-specific grants.
RUNTIME_GRANTS = {
    "workspaces": "SELECT",
    "memberships": "SELECT",
    "pods": "SELECT, INSERT, UPDATE",
    "employees": "SELECT, INSERT, UPDATE",
    "brands": "SELECT, INSERT, UPDATE",
    "processes": "SELECT, INSERT, UPDATE",
    "brand_processes": "SELECT, INSERT, UPDATE",
    "employee_skills": "SELECT, INSERT, UPDATE",
    "assignments": "SELECT, INSERT, UPDATE",
    "shifts": "SELECT, INSERT, UPDATE",
    "coverage_rules": "SELECT, INSERT, UPDATE",
    "holidays": "SELECT, INSERT, UPDATE",
    "availability": "SELECT, INSERT, UPDATE",
    "leave_requests": "SELECT, INSERT, UPDATE",
    "weekly_off_rules": "SELECT, INSERT, UPDATE",
    "employee_preferences": "SELECT, INSERT, UPDATE",
    "boundary_context": "SELECT, INSERT, UPDATE",
    "rosters": "SELECT, INSERT, UPDATE",
    "roster_input_snapshots": "SELECT, INSERT",
    "roster_entries": "SELECT, INSERT, UPDATE",
    "roster_allocations": "SELECT, INSERT, UPDATE, DELETE",
    "conflicts": "SELECT, INSERT, DELETE",
    "audit_logs": "SELECT, INSERT",
}


def grant_runtime_privileges() -> None:
    environment = context.get_x_argument(as_dictionary=True).get("environment")
    runtime = {"development": "rosterdesk_app", "testing": "rosterdesk_test_app"}[environment]
    # All interpolated identifiers below are fixed literals in this frozen revision.
    op.execute(f"REVOKE ALL ON SCHEMA rosterdesk FROM PUBLIC, {runtime}")
    op.execute(f"GRANT USAGE ON SCHEMA rosterdesk TO {runtime}")
    for scope in ("", " IN SCHEMA rosterdesk"):
        op.execute(f"ALTER DEFAULT PRIVILEGES{scope} REVOKE ALL ON TABLES FROM PUBLIC, {runtime}")
        op.execute(
            f"ALTER DEFAULT PRIVILEGES{scope} REVOKE ALL ON FUNCTIONS FROM PUBLIC, {runtime}"
        )
    for table, privileges in RUNTIME_GRANTS.items():
        op.execute(f"REVOKE ALL ON TABLE rosterdesk.{table} FROM PUBLIC, {runtime}")
        op.execute(f"GRANT {privileges} ON TABLE rosterdesk.{table} TO {runtime}")
    op.execute(
        "GRANT UPDATE (name, rest_minutes, input_revision, version, updated_at) "
        f"ON rosterdesk.workspaces TO {runtime}"
    )
    op.execute(f"REVOKE ALL ON TABLE rosterdesk.alembic_version FROM PUBLIC, {runtime}")
    for function in (
        "guard_roster_lifecycle",
        "guard_draft_content",
        "guard_append_only_history",
        "check_publication_snapshot",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION rosterdesk.{function}() FROM PUBLIC, {runtime}")
