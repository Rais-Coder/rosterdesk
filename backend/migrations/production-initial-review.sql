BEGIN;

SET LOCAL search_path = pg_catalog;
DO $$ BEGIN
    IF current_database() <> 'postgres'
       OR current_user <> 'rosterdesk_migrator'
       OR session_user <> 'rosterdesk_migrator'
       OR current_setting('server_version_num')::integer < 170000
       OR NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'auth')
       OR NOT EXISTS (
           SELECT 1 FROM pg_namespace n, pg_roles m, pg_roles r
           WHERE n.nspname = 'rosterdesk'
             AND m.rolname = 'rosterdesk_migrator' AND r.rolname = 'rosterdesk_app'
             AND n.nspowner = m.oid AND n.nspowner <> r.oid
             AND m.rolcanlogin AND r.rolcanlogin
             AND NOT (m.rolsuper OR m.rolcreaterole OR m.rolcreatedb OR m.rolreplication OR m.rolbypassrls)
             AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls)
             AND has_schema_privilege(r.oid,n.oid,'USAGE')
             AND NOT has_schema_privilege(r.oid,n.oid,'CREATE')
             AND NOT EXISTS (SELECT 1 FROM pg_auth_members a WHERE a.member IN (m.oid,r.oid))
             AND NOT EXISTS (SELECT 1 FROM pg_database d WHERE d.datdba = r.oid)
             AND NOT EXISTS (SELECT 1 FROM pg_namespace other WHERE other.nspowner = r.oid)
             AND NOT EXISTS (SELECT 1 FROM pg_default_acl d WHERE d.defaclrole = m.oid)
       )
       OR has_schema_privilege('anon','rosterdesk','USAGE')
       OR has_schema_privilege('authenticated','rosterdesk','USAGE')
       OR has_schema_privilege('service_role','rosterdesk','USAGE')
    THEN RAISE EXCEPTION 'Production migration identity or private schema preflight failed'; END IF;
    PERFORM pg_advisory_xact_lock(20261218, 1);
    IF EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='rosterdesk')
       OR EXISTS (SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='rosterdesk')
       OR EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname='rosterdesk')
    THEN RAISE EXCEPTION 'Production initial migration requires empty private schema'; END IF;
END; $$;

CREATE TABLE rosterdesk.alembic_version (
    version_num VARCHAR(32) NOT NULL,
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 20261218_01

CREATE TABLE rosterdesk.workspaces (
    name VARCHAR(120) NOT NULL,
    is_demo BOOLEAN DEFAULT false NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE,
    input_revision BIGINT DEFAULT 1 NOT NULL,
    rest_minutes SMALLINT DEFAULT 660 NOT NULL,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_workspaces PRIMARY KEY (id),
    CONSTRAINT ck_workspaces_name_trimmed CHECK (name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_workspaces_input_revision_positive CHECK (input_revision >= 1),
    CONSTRAINT ck_workspaces_demo_expiry CHECK (is_demo = (expires_at IS NOT NULL)),
    CONSTRAINT ck_workspaces_rest_range CHECK (rest_minutes BETWEEN 0 AND 1440),
    CONSTRAINT ck_workspaces_positive_version CHECK (version >= 1)
);

CREATE INDEX ix_workspaces_active_expires_at ON rosterdesk.workspaces (active, expires_at);

CREATE TABLE rosterdesk.shifts (
    name VARCHAR(80) NOT NULL,
    start_time TIME WITHOUT TIME ZONE NOT NULL,
    end_time TIME WITHOUT TIME ZONE NOT NULL,
    timezone VARCHAR(64) DEFAULT 'Asia/Kolkata' NOT NULL,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_shifts PRIMARY KEY (id),
    CONSTRAINT ck_shifts_name_trimmed CHECK (name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_shifts_timezone_valid CHECK (timezone = 'Asia/Kolkata'),
    CONSTRAINT ck_shifts_timezone_trimmed CHECK (timezone ~ '[^[:space:]]' AND timezone !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_shifts_shift_duration CHECK (start_time <> end_time),
    CONSTRAINT ck_shifts_positive_version CHECK (version >= 1),
    CONSTRAINT fk_shifts_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_shifts_workspace_id_id UNIQUE (workspace_id, id),
    CONSTRAINT uq_shifts_workspace_id_name UNIQUE (workspace_id, name)
);

CREATE INDEX ix_shifts_workspace_id_active ON rosterdesk.shifts (workspace_id, active);

CREATE TABLE rosterdesk.holidays (
    date DATE NOT NULL,
    name VARCHAR(120) NOT NULL,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_holidays PRIMARY KEY (id),
    CONSTRAINT ck_holidays_name_trimmed CHECK (name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_holidays_positive_version CHECK (version >= 1),
    CONSTRAINT fk_holidays_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_holidays_workspace_id_date UNIQUE (workspace_id, date),
    CONSTRAINT uq_holidays_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_holidays_workspace_id_date ON rosterdesk.holidays (workspace_id, date);

CREATE TABLE rosterdesk.processes (
    code VARCHAR(32) NOT NULL,
    name VARCHAR(120) NOT NULL,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_processes PRIMARY KEY (id),
    CONSTRAINT ck_processes_code_trimmed CHECK (code ~ '[^[:space:]]' AND code !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_processes_name_trimmed CHECK (name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_processes_positive_version CHECK (version >= 1),
    CONSTRAINT fk_processes_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_processes_workspace_id_code UNIQUE (workspace_id, code),
    CONSTRAINT uq_processes_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_processes_workspace_id_active ON rosterdesk.processes (workspace_id, active);

CREATE TABLE rosterdesk.pods (
    name VARCHAR(120) NOT NULL,
    lead_employee_id UUID,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_pods PRIMARY KEY (id),
    CONSTRAINT ck_pods_name_trimmed CHECK (name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_pods_positive_version CHECK (version >= 1),
    CONSTRAINT fk_pods_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_pods_workspace_id_id UNIQUE (workspace_id, id),
    CONSTRAINT uq_pods_workspace_id_name UNIQUE (workspace_id, name)
);

CREATE INDEX ix_pods_workspace_id_lead_employee_id ON rosterdesk.pods (workspace_id, lead_employee_id);

CREATE TABLE rosterdesk.brands (
    pod_id UUID NOT NULL,
    name VARCHAR(120) NOT NULL,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_brands PRIMARY KEY (id),
    CONSTRAINT ck_brands_name_trimmed CHECK (name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_brands_positive_version CHECK (version >= 1),
    CONSTRAINT fk_brands_workspace_id_pod_id_pods FOREIGN KEY(workspace_id, pod_id) REFERENCES rosterdesk.pods (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_brands_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_brands_workspace_id_id UNIQUE (workspace_id, id),
    CONSTRAINT uq_brands_workspace_id_name UNIQUE (workspace_id, name)
);

CREATE INDEX ix_brands_workspace_id_pod_id_active ON rosterdesk.brands (workspace_id, pod_id, active);

CREATE TABLE rosterdesk.employees (
    pod_id UUID NOT NULL,
    code VARCHAR(32) NOT NULL,
    name VARCHAR(120) NOT NULL,
    capacity SMALLINT DEFAULT 100 NOT NULL,
    max_weekly_days SMALLINT DEFAULT 6 NOT NULL,
    active BOOLEAN DEFAULT true NOT NULL,
    holiday_work_allowed BOOLEAN DEFAULT false NOT NULL,
    comp_off_eligible BOOLEAN DEFAULT false NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_employees PRIMARY KEY (id),
    CONSTRAINT ck_employees_code_trimmed CHECK (code ~ '[^[:space:]]' AND code !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_employees_name_trimmed CHECK (name ~ '[^[:space:]]' AND name !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_employees_capacity_range CHECK (capacity BETWEEN 0 AND 100),
    CONSTRAINT ck_employees_weekly_days CHECK (max_weekly_days IN (5,6)),
    CONSTRAINT ck_employees_positive_version CHECK (version >= 1),
    CONSTRAINT fk_employees_workspace_id_pod_id_pods FOREIGN KEY(workspace_id, pod_id) REFERENCES rosterdesk.pods (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_employees_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_employees_workspace_id_code UNIQUE (workspace_id, code),
    CONSTRAINT uq_employees_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_employees_workspace_id_pod_id_active ON rosterdesk.employees (workspace_id, pod_id, active);

CREATE TABLE rosterdesk.availability (
    employee_id UUID NOT NULL,
    date DATE NOT NULL,
    available_capacity SMALLINT NOT NULL,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_availability PRIMARY KEY (id),
    CONSTRAINT ck_availability_capacity_range CHECK (available_capacity BETWEEN 0 AND 100),
    CONSTRAINT ck_availability_positive_version CHECK (version >= 1),
    CONSTRAINT fk_availability_workspace_id_employee_id_employees FOREIGN KEY(workspace_id, employee_id) REFERENCES rosterdesk.employees (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_availability_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_availability_workspace_id_employee_id_date UNIQUE (workspace_id, employee_id, date),
    CONSTRAINT uq_availability_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_availability_workspace_id_date ON rosterdesk.availability (workspace_id, date);

CREATE TABLE rosterdesk.brand_processes (
    brand_id UUID NOT NULL,
    process_id UUID NOT NULL,
    coverage_mode VARCHAR(16) NOT NULL,
    min_allocation SMALLINT DEFAULT 20 NOT NULL,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_brand_processes PRIMARY KEY (id),
    CONSTRAINT ck_brand_processes_dedicated_allocation CHECK (coverage_mode <> 'dedicated' OR min_allocation = 100),
    CONSTRAINT ck_brand_processes_coverage_mode_valid CHECK (coverage_mode IN ('fractional','dedicated')),
    CONSTRAINT ck_brand_processes_coverage_mode_trimmed CHECK (coverage_mode ~ '[^[:space:]]' AND coverage_mode !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_brand_processes_min_allocation_range CHECK (min_allocation BETWEEN 1 AND 100),
    CONSTRAINT ck_brand_processes_positive_version CHECK (version >= 1),
    CONSTRAINT fk_brand_processes_workspace_id_brand_id_brands FOREIGN KEY(workspace_id, brand_id) REFERENCES rosterdesk.brands (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_brand_processes_workspace_id_process_id_processes FOREIGN KEY(workspace_id, process_id) REFERENCES rosterdesk.processes (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_brand_processes_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_brand_processes_workspace_id_brand_id_process_id UNIQUE (workspace_id, brand_id, process_id),
    CONSTRAINT uq_brand_processes_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_brand_processes_workspace_id_process_id ON rosterdesk.brand_processes (workspace_id, process_id);

CREATE TABLE rosterdesk.employee_skills (
    employee_id UUID NOT NULL,
    process_id UUID NOT NULL,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_employee_skills PRIMARY KEY (id),
    CONSTRAINT ck_employee_skills_positive_version CHECK (version >= 1),
    CONSTRAINT fk_employee_skills_workspace_id_employee_id_employees FOREIGN KEY(workspace_id, employee_id) REFERENCES rosterdesk.employees (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_employee_skills_workspace_id_process_id_processes FOREIGN KEY(workspace_id, process_id) REFERENCES rosterdesk.processes (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_employee_skills_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_employee_skills_workspace_id_employee_id_process_id UNIQUE (workspace_id, employee_id, process_id),
    CONSTRAINT uq_employee_skills_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_employee_skills_workspace_id_process_id ON rosterdesk.employee_skills (workspace_id, process_id);

CREATE TABLE rosterdesk.weekly_off_rules (
    employee_id UUID NOT NULL,
    weekday SMALLINT NOT NULL,
    effective_from DATE NOT NULL,
    effective_to DATE,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_weekly_off_rules PRIMARY KEY (id),
    CONSTRAINT ck_weekly_off_rules_effective_dates CHECK (effective_to IS NULL OR effective_to >= effective_from),
    CONSTRAINT ck_weekly_off_rules_positive_version CHECK (version >= 1),
    CONSTRAINT ck_weekly_off_rules_weekday_range CHECK (weekday BETWEEN 0 AND 6),
    CONSTRAINT fk_weekly_off_rules_workspace_id_employee_id_employees FOREIGN KEY(workspace_id, employee_id) REFERENCES rosterdesk.employees (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_weekly_off_rules_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_weekly_off_rules_workspace_id_employee_id_weekday_ef_1c1c UNIQUE (workspace_id, employee_id, weekday, effective_from),
    CONSTRAINT uq_weekly_off_rules_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_weekly_off_rules_workspace_id_employee_id_effective__2a0c ON rosterdesk.weekly_off_rules (workspace_id, employee_id, effective_from, effective_to);

CREATE TABLE rosterdesk.employee_preferences (
    employee_id UUID NOT NULL,
    weekday SMALLINT NOT NULL,
    effective_from DATE NOT NULL,
    effective_to DATE,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_employee_preferences PRIMARY KEY (id),
    CONSTRAINT ck_employee_preferences_effective_dates CHECK (effective_to IS NULL OR effective_to >= effective_from),
    CONSTRAINT ck_employee_preferences_positive_version CHECK (version >= 1),
    CONSTRAINT ck_employee_preferences_weekday_range CHECK (weekday BETWEEN 0 AND 6),
    CONSTRAINT fk_employee_preferences_workspace_id_employee_id_employees FOREIGN KEY(workspace_id, employee_id) REFERENCES rosterdesk.employees (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_employee_preferences_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_employee_preferences_workspace_id_employee_id_weekda_d468 UNIQUE (workspace_id, employee_id, weekday, effective_from),
    CONSTRAINT uq_employee_preferences_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_employee_preferences_workspace_id_employee_id_effect_f3a9 ON rosterdesk.employee_preferences (workspace_id, employee_id, effective_from, effective_to);

CREATE TABLE rosterdesk.boundary_context (
    employee_id UUID NOT NULL,
    date DATE NOT NULL,
    state VARCHAR(12) NOT NULL,
    shift_id UUID,
    start_at TIMESTAMP WITH TIME ZONE,
    end_at TIMESTAMP WITH TIME ZONE,
    source VARCHAR(16) NOT NULL,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_boundary_context PRIMARY KEY (id),
    CONSTRAINT ck_boundary_context_work_interval CHECK ((state = 'work' AND shift_id IS NOT NULL AND start_at IS NOT NULL AND end_at IS NOT NULL AND end_at > start_at) OR (state IN ('off','unknown') AND shift_id IS NULL AND start_at IS NULL AND end_at IS NULL)),
    CONSTRAINT ck_boundary_context_source_valid CHECK (source IN ('fictional','confirmed')),
    CONSTRAINT ck_boundary_context_source_trimmed CHECK (source ~ '[^[:space:]]' AND source !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_boundary_context_state_valid CHECK (state IN ('work','off','unknown')),
    CONSTRAINT ck_boundary_context_state_trimmed CHECK (state ~ '[^[:space:]]' AND state !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_boundary_context_positive_version CHECK (version >= 1),
    CONSTRAINT fk_boundary_context_workspace_id_employee_id_employees FOREIGN KEY(workspace_id, employee_id) REFERENCES rosterdesk.employees (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_boundary_context_workspace_id_shift_id_shifts FOREIGN KEY(workspace_id, shift_id) REFERENCES rosterdesk.shifts (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_boundary_context_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_boundary_context_workspace_id_employee_id_date UNIQUE (workspace_id, employee_id, date),
    CONSTRAINT uq_boundary_context_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_boundary_context_workspace_id_date ON rosterdesk.boundary_context (workspace_id, date);

CREATE INDEX ix_boundary_context_workspace_id_shift_id ON rosterdesk.boundary_context (workspace_id, shift_id);

CREATE TABLE rosterdesk.memberships (
    auth_user_id UUID NOT NULL,
    role VARCHAR(20) NOT NULL,
    employee_id UUID,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_memberships PRIMARY KEY (id),
    CONSTRAINT ck_memberships_employee_required CHECK (role = 'ops_manager' OR employee_id IS NOT NULL),
    CONSTRAINT ck_memberships_role_valid CHECK (role IN ('ops_manager','pod_lead','employee')),
    CONSTRAINT ck_memberships_role_trimmed CHECK (role ~ '[^[:space:]]' AND role !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_memberships_positive_version CHECK (version >= 1),
    CONSTRAINT fk_memberships_workspace_id_employee_id_employees FOREIGN KEY(workspace_id, employee_id) REFERENCES rosterdesk.employees (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_memberships_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_memberships_workspace_id_auth_user_id UNIQUE (workspace_id, auth_user_id),
    CONSTRAINT uq_memberships_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_memberships_workspace_id_auth_user_id_active ON rosterdesk.memberships (workspace_id, auth_user_id, active);

CREATE UNIQUE INDEX uq_memberships_workspace_employee ON rosterdesk.memberships (workspace_id, employee_id) WHERE employee_id IS NOT NULL;

CREATE TABLE rosterdesk.audit_logs (
    actor_id UUID,
    action VARCHAR(80) NOT NULL,
    entity_id UUID,
    entity_type VARCHAR(64) NOT NULL,
    before JSONB,
    after JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    request_id UUID NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_audit_logs PRIMARY KEY (id),
    CONSTRAINT ck_audit_logs_action_trimmed CHECK (action ~ '[^[:space:]]' AND action !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_audit_logs_after_object CHECK (after IS NULL OR jsonb_typeof(after) = 'object'),
    CONSTRAINT ck_audit_logs_before_object CHECK (before IS NULL OR jsonb_typeof(before) = 'object'),
    CONSTRAINT ck_audit_logs_entity_type_trimmed CHECK (entity_type ~ '[^[:space:]]' AND entity_type !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT fk_audit_logs_workspace_id_actor_id_memberships FOREIGN KEY(workspace_id, actor_id) REFERENCES rosterdesk.memberships (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_audit_logs_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_audit_logs_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_audit_logs_workspace_id_actor_id ON rosterdesk.audit_logs (workspace_id, actor_id);

CREATE INDEX ix_audit_logs_workspace_id_created_at ON rosterdesk.audit_logs (workspace_id, created_at);

CREATE INDEX ix_audit_logs_workspace_id_entity_type_entity_id ON rosterdesk.audit_logs (workspace_id, entity_type, entity_id);

CREATE TABLE rosterdesk.coverage_rules (
    brand_process_id UUID NOT NULL,
    shift_id UUID NOT NULL,
    weekday_mask SMALLINT NOT NULL,
    holiday_policy VARCHAR(16) NOT NULL,
    required_capacity INTEGER NOT NULL,
    minimum_headcount INTEGER NOT NULL,
    effective_from DATE NOT NULL,
    effective_to DATE,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_coverage_rules PRIMARY KEY (id),
    CONSTRAINT ck_coverage_rules_holiday_policy_valid CHECK (holiday_policy IN ('include','exclude')),
    CONSTRAINT ck_coverage_rules_holiday_policy_trimmed CHECK (holiday_policy ~ '[^[:space:]]' AND holiday_policy !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_coverage_rules_effective_dates CHECK (effective_to IS NULL OR effective_to >= effective_from),
    CONSTRAINT ck_coverage_rules_headcount_positive CHECK (minimum_headcount > 0),
    CONSTRAINT ck_coverage_rules_capacity_positive CHECK (required_capacity > 0),
    CONSTRAINT ck_coverage_rules_positive_version CHECK (version >= 1),
    CONSTRAINT ck_coverage_rules_weekday_mask_range CHECK (weekday_mask BETWEEN 1 AND 127),
    CONSTRAINT fk_coverage_rules_workspace_id_brand_process_id_brand_processes FOREIGN KEY(workspace_id, brand_process_id) REFERENCES rosterdesk.brand_processes (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_coverage_rules_workspace_id_shift_id_shifts FOREIGN KEY(workspace_id, shift_id) REFERENCES rosterdesk.shifts (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_coverage_rules_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_coverage_rules_workspace_id_brand_process_id_shift_i_c9bc UNIQUE (workspace_id, brand_process_id, shift_id, effective_from, weekday_mask),
    CONSTRAINT uq_coverage_rules_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_coverage_rules_workspace_id_brand_process_id_shift_i_8600 ON rosterdesk.coverage_rules (workspace_id, brand_process_id, shift_id, effective_from, effective_to);

CREATE INDEX ix_coverage_rules_workspace_id_shift_id ON rosterdesk.coverage_rules (workspace_id, shift_id);

CREATE TABLE rosterdesk.assignments (
    employee_id UUID NOT NULL,
    brand_process_id UUID NOT NULL,
    capacity_points SMALLINT DEFAULT 100 NOT NULL,
    is_backup BOOLEAN DEFAULT false NOT NULL,
    active BOOLEAN DEFAULT true NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_assignments PRIMARY KEY (id),
    CONSTRAINT ck_assignments_capacity_range CHECK (capacity_points BETWEEN 1 AND 100),
    CONSTRAINT ck_assignments_positive_version CHECK (version >= 1),
    CONSTRAINT fk_assignments_workspace_id_brand_process_id_brand_processes FOREIGN KEY(workspace_id, brand_process_id) REFERENCES rosterdesk.brand_processes (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_assignments_workspace_id_employee_id_employees FOREIGN KEY(workspace_id, employee_id) REFERENCES rosterdesk.employees (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_assignments_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_assignments_workspace_id_employee_id_brand_process_id UNIQUE (workspace_id, employee_id, brand_process_id),
    CONSTRAINT uq_assignments_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_assignments_workspace_id_brand_process_id_active ON rosterdesk.assignments (workspace_id, brand_process_id, active);

CREATE TABLE rosterdesk.leave_requests (
    employee_id UUID NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    type VARCHAR(16) NOT NULL,
    status VARCHAR(16) DEFAULT 'pending' NOT NULL,
    decided_by UUID,
    decided_at TIMESTAMP WITH TIME ZONE,
    reason VARCHAR(500),
    comp_off_source_date DATE,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_leave_requests PRIMARY KEY (id),
    CONSTRAINT ck_leave_requests_reason_trimmed CHECK (reason ~ '[^[:space:]]' AND reason !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_leave_requests_status_valid CHECK (status IN ('pending','approved','rejected','cancelled')),
    CONSTRAINT ck_leave_requests_decision_required CHECK (status NOT IN ('approved','rejected') OR (decided_by IS NOT NULL AND decided_at IS NOT NULL)),
    CONSTRAINT ck_leave_requests_status_trimmed CHECK (status ~ '[^[:space:]]' AND status !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_leave_requests_comp_off_source_required CHECK (type <> 'comp_off' OR status <> 'approved' OR comp_off_source_date IS NOT NULL),
    CONSTRAINT ck_leave_requests_type_valid CHECK (type IN ('leave','comp_off')),
    CONSTRAINT ck_leave_requests_type_trimmed CHECK (type ~ '[^[:space:]]' AND type !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_leave_requests_leave_dates CHECK (start_date <= end_date),
    CONSTRAINT ck_leave_requests_positive_version CHECK (version >= 1),
    CONSTRAINT fk_leave_requests_workspace_id_decided_by_memberships FOREIGN KEY(workspace_id, decided_by) REFERENCES rosterdesk.memberships (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_leave_requests_workspace_id_employee_id_employees FOREIGN KEY(workspace_id, employee_id) REFERENCES rosterdesk.employees (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_leave_requests_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_leave_requests_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_leave_requests_workspace_id_decided_by ON rosterdesk.leave_requests (workspace_id, decided_by);

CREATE INDEX ix_leave_requests_workspace_id_employee_id_start_date_end_date ON rosterdesk.leave_requests (workspace_id, employee_id, start_date, end_date);

CREATE INDEX ix_leave_requests_workspace_id_status ON rosterdesk.leave_requests (workspace_id, status);

CREATE TABLE rosterdesk.rosters (
    month DATE NOT NULL,
    status VARCHAR(16) DEFAULT 'draft' NOT NULL,
    input_revision BIGINT NOT NULL,
    solver_status VARCHAR(16),
    published_at TIMESTAMP WITH TIME ZONE,
    published_by UUID,
    superseded_at TIMESTAMP WITH TIME ZONE,
    coverage_stale BOOLEAN DEFAULT false NOT NULL,
    stale_at TIMESTAMP WITH TIME ZONE,
    previous_roster_id UUID,
    revision_no INTEGER NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_rosters PRIMARY KEY (id),
    CONSTRAINT ck_rosters_solver_status_valid CHECK (solver_status IS NULL OR solver_status IN ('OPTIMAL','FEASIBLE','INFEASIBLE','UNKNOWN','MODEL_INVALID')),
    CONSTRAINT ck_rosters_solver_status_trimmed CHECK (solver_status ~ '[^[:space:]]' AND solver_status !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_rosters_superseded_time CHECK (status <> 'superseded' OR superseded_at IS NOT NULL),
    CONSTRAINT ck_rosters_status_valid CHECK (status IN ('draft','published','superseded','archived')),
    CONSTRAINT ck_rosters_publication_required CHECK (status NOT IN ('published','superseded') OR (published_at IS NOT NULL AND published_by IS NOT NULL)),
    CONSTRAINT ck_rosters_status_trimmed CHECK (status ~ '[^[:space:]]' AND status !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_rosters_month_first_day CHECK (EXTRACT(DAY FROM month) = 1),
    CONSTRAINT ck_rosters_stale_time CHECK (NOT coverage_stale OR stale_at IS NOT NULL),
    CONSTRAINT ck_rosters_input_revision_positive CHECK (input_revision >= 1),
    CONSTRAINT ck_rosters_revision_no_positive CHECK (revision_no >= 1),
    CONSTRAINT ck_rosters_positive_version CHECK (version >= 1),
    CONSTRAINT fk_rosters_workspace_id_previous_roster_id_rosters FOREIGN KEY(workspace_id, previous_roster_id) REFERENCES rosterdesk.rosters (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_rosters_workspace_id_published_by_memberships FOREIGN KEY(workspace_id, published_by) REFERENCES rosterdesk.memberships (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_rosters_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_rosters_workspace_id_id UNIQUE (workspace_id, id),
    CONSTRAINT uq_rosters_workspace_id_month_revision_no UNIQUE (workspace_id, month, revision_no)
);

CREATE INDEX ix_rosters_workspace_id_month_status ON rosterdesk.rosters (workspace_id, month, status);

CREATE INDEX ix_rosters_workspace_id_previous_roster_id ON rosterdesk.rosters (workspace_id, previous_roster_id);

CREATE INDEX ix_rosters_workspace_id_published_by ON rosterdesk.rosters (workspace_id, published_by);

CREATE UNIQUE INDEX uq_rosters_active_published_month ON rosterdesk.rosters (workspace_id, month) WHERE status = 'published';

CREATE TABLE rosterdesk.conflicts (
    roster_id UUID NOT NULL,
    date DATE,
    type VARCHAR(64) NOT NULL,
    severity VARCHAR(16) NOT NULL,
    details JSONB NOT NULL,
    employee_id UUID,
    brand_process_id UUID,
    shift_id UUID,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_conflicts PRIMARY KEY (id),
    CONSTRAINT ck_conflicts_details_object CHECK (jsonb_typeof(details) = 'object'),
    CONSTRAINT ck_conflicts_severity_valid CHECK (severity IN ('critical','warning','info')),
    CONSTRAINT ck_conflicts_severity_trimmed CHECK (severity ~ '[^[:space:]]' AND severity !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_conflicts_type_trimmed CHECK (type ~ '[^[:space:]]' AND type !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT fk_conflicts_workspace_id_brand_process_id_brand_processes FOREIGN KEY(workspace_id, brand_process_id) REFERENCES rosterdesk.brand_processes (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_conflicts_workspace_id_employee_id_employees FOREIGN KEY(workspace_id, employee_id) REFERENCES rosterdesk.employees (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_conflicts_workspace_id_roster_id_rosters FOREIGN KEY(workspace_id, roster_id) REFERENCES rosterdesk.rosters (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_conflicts_workspace_id_shift_id_shifts FOREIGN KEY(workspace_id, shift_id) REFERENCES rosterdesk.shifts (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_conflicts_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_conflicts_workspace_id_id UNIQUE (workspace_id, id)
);

CREATE INDEX ix_conflicts_workspace_id_brand_process_id ON rosterdesk.conflicts (workspace_id, brand_process_id);

CREATE INDEX ix_conflicts_workspace_id_employee_id ON rosterdesk.conflicts (workspace_id, employee_id);

CREATE INDEX ix_conflicts_workspace_id_roster_id_severity_date ON rosterdesk.conflicts (workspace_id, roster_id, severity, date);

CREATE INDEX ix_conflicts_workspace_id_shift_id ON rosterdesk.conflicts (workspace_id, shift_id);

CREATE TABLE rosterdesk.roster_input_snapshots (
    roster_id UUID NOT NULL,
    input_revision BIGINT NOT NULL,
    snapshot_no INTEGER NOT NULL,
    schema_version INTEGER DEFAULT 1 NOT NULL,
    purpose VARCHAR(16) NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_roster_input_snapshots PRIMARY KEY (id),
    CONSTRAINT ck_roster_input_snapshots_payload_object CHECK (jsonb_typeof(payload) = 'object'),
    CONSTRAINT ck_roster_input_snapshots_purpose_valid CHECK (purpose IN ('generated','edited','published')),
    CONSTRAINT ck_roster_input_snapshots_purpose_trimmed CHECK (purpose ~ '[^[:space:]]' AND purpose !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_roster_input_snapshots_input_revision_positive CHECK (input_revision >= 1),
    CONSTRAINT ck_roster_input_snapshots_schema_version_positive CHECK (schema_version >= 1),
    CONSTRAINT ck_roster_input_snapshots_snapshot_no_positive CHECK (snapshot_no >= 1),
    CONSTRAINT fk_roster_input_snapshots_workspace_id_roster_id_rosters FOREIGN KEY(workspace_id, roster_id) REFERENCES rosterdesk.rosters (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_roster_input_snapshots_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_roster_input_snapshots_workspace_id_id UNIQUE (workspace_id, id),
    CONSTRAINT uq_roster_input_snapshots_workspace_id_roster_id_snapshot_no UNIQUE (workspace_id, roster_id, snapshot_no)
);

CREATE INDEX ix_roster_input_snapshots_workspace_id_roster_id_input_revision ON rosterdesk.roster_input_snapshots (workspace_id, roster_id, input_revision);

CREATE UNIQUE INDEX uq_roster_input_snapshots_published ON rosterdesk.roster_input_snapshots (workspace_id, roster_id) WHERE purpose = 'published';

CREATE TABLE rosterdesk.roster_entries (
    roster_id UUID NOT NULL,
    employee_id UUID NOT NULL,
    date DATE NOT NULL,
    work_status VARCHAR(16) NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_roster_entries PRIMARY KEY (id),
    CONSTRAINT ck_roster_entries_work_status_valid CHECK (work_status IN ('work','off','leave','comp_off','holiday','unavailable')),
    CONSTRAINT ck_roster_entries_work_status_trimmed CHECK (work_status ~ '[^[:space:]]' AND work_status !~ '^[[:space:]]|[[:space:]]$'),
    CONSTRAINT ck_roster_entries_positive_version CHECK (version >= 1),
    CONSTRAINT fk_roster_entries_workspace_id_employee_id_employees FOREIGN KEY(workspace_id, employee_id) REFERENCES rosterdesk.employees (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_roster_entries_workspace_id_roster_id_rosters FOREIGN KEY(workspace_id, roster_id) REFERENCES rosterdesk.rosters (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_roster_entries_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_roster_entries_workspace_id_id UNIQUE (workspace_id, id),
    CONSTRAINT uq_roster_entries_workspace_id_roster_id_employee_id_date UNIQUE (workspace_id, roster_id, employee_id, date)
);

CREATE INDEX ix_roster_entries_workspace_id_employee_id_date ON rosterdesk.roster_entries (workspace_id, employee_id, date);

CREATE INDEX ix_roster_entries_workspace_id_roster_id_date ON rosterdesk.roster_entries (workspace_id, roster_id, date);

CREATE TABLE rosterdesk.roster_allocations (
    roster_entry_id UUID NOT NULL,
    brand_process_id UUID NOT NULL,
    shift_id UUID NOT NULL,
    capacity_points SMALLINT NOT NULL,
    version BIGINT DEFAULT 1 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    workspace_id UUID NOT NULL,
    id UUID NOT NULL,
    CONSTRAINT pk_roster_allocations PRIMARY KEY (id),
    CONSTRAINT ck_roster_allocations_capacity_range CHECK (capacity_points BETWEEN 1 AND 100),
    CONSTRAINT ck_roster_allocations_positive_version CHECK (version >= 1),
    CONSTRAINT fk_roster_allocations_workspace_id_brand_process_id_bra_2d60 FOREIGN KEY(workspace_id, brand_process_id) REFERENCES rosterdesk.brand_processes (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_roster_allocations_workspace_id_roster_entry_id_rost_7cde FOREIGN KEY(workspace_id, roster_entry_id) REFERENCES rosterdesk.roster_entries (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_roster_allocations_workspace_id_shift_id_shifts FOREIGN KEY(workspace_id, shift_id) REFERENCES rosterdesk.shifts (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_roster_allocations_workspace_id_workspaces FOREIGN KEY(workspace_id) REFERENCES rosterdesk.workspaces (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_roster_allocations_workspace_id_id UNIQUE (workspace_id, id),
    CONSTRAINT uq_roster_allocations_workspace_id_roster_entry_id_bran_968b UNIQUE (workspace_id, roster_entry_id, brand_process_id, shift_id)
);

CREATE INDEX ix_roster_allocations_workspace_id_brand_process_id_shift_id ON rosterdesk.roster_allocations (workspace_id, brand_process_id, shift_id);

CREATE INDEX ix_roster_allocations_workspace_id_shift_id ON rosterdesk.roster_allocations (workspace_id, shift_id);

ALTER TABLE rosterdesk.pods ADD CONSTRAINT fk_pods_workspace_id_lead_employee_id_employees FOREIGN KEY(workspace_id, lead_employee_id) REFERENCES rosterdesk.employees (workspace_id, id) MATCH SIMPLE ON DELETE RESTRICT ON UPDATE RESTRICT;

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
        $$;;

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
        $$;;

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
        $$;;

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
        $$;;

CREATE TRIGGER guard_roster_lifecycle BEFORE INSERT OR UPDATE OR DELETE
        ON rosterdesk.rosters
        FOR EACH ROW EXECUTE FUNCTION rosterdesk.guard_roster_lifecycle();

CREATE TRIGGER guard_draft_content BEFORE INSERT OR UPDATE OR DELETE
            ON rosterdesk.roster_entries
            FOR EACH ROW EXECUTE FUNCTION rosterdesk.guard_draft_content();

CREATE TRIGGER guard_draft_content BEFORE INSERT OR UPDATE OR DELETE
            ON rosterdesk.roster_allocations
            FOR EACH ROW EXECUTE FUNCTION rosterdesk.guard_draft_content();

CREATE TRIGGER guard_draft_content BEFORE INSERT OR UPDATE OR DELETE
            ON rosterdesk.conflicts
            FOR EACH ROW EXECUTE FUNCTION rosterdesk.guard_draft_content();

CREATE TRIGGER guard_snapshot_history BEFORE INSERT OR UPDATE OR DELETE
        ON rosterdesk.roster_input_snapshots
        FOR EACH ROW EXECUTE FUNCTION rosterdesk.guard_append_only_history();

CREATE TRIGGER guard_audit_history BEFORE UPDATE OR DELETE ON rosterdesk.audit_logs
        FOR EACH ROW EXECUTE FUNCTION rosterdesk.guard_append_only_history();

CREATE CONSTRAINT TRIGGER check_roster_publication_snapshot AFTER INSERT OR UPDATE
        ON rosterdesk.rosters DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION rosterdesk.check_publication_snapshot();

CREATE CONSTRAINT TRIGGER check_snapshot_publication AFTER INSERT
        ON rosterdesk.roster_input_snapshots DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION rosterdesk.check_publication_snapshot();

REVOKE ALL ON SCHEMA rosterdesk FROM PUBLIC, rosterdesk_app;

GRANT USAGE ON SCHEMA rosterdesk TO rosterdesk_app;

ALTER DEFAULT PRIVILEGES REVOKE ALL ON TABLES FROM PUBLIC, rosterdesk_app;

ALTER DEFAULT PRIVILEGES REVOKE ALL ON FUNCTIONS FROM PUBLIC, rosterdesk_app;

ALTER DEFAULT PRIVILEGES IN SCHEMA rosterdesk REVOKE ALL ON TABLES FROM PUBLIC, rosterdesk_app;

ALTER DEFAULT PRIVILEGES IN SCHEMA rosterdesk REVOKE ALL ON FUNCTIONS FROM PUBLIC, rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.workspaces FROM PUBLIC, rosterdesk_app;

GRANT SELECT ON TABLE rosterdesk.workspaces TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.memberships FROM PUBLIC, rosterdesk_app;

GRANT SELECT ON TABLE rosterdesk.memberships TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.pods FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.pods TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.employees FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.employees TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.brands FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.brands TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.processes FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.processes TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.brand_processes FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.brand_processes TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.employee_skills FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.employee_skills TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.assignments FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.assignments TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.shifts FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.shifts TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.coverage_rules FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.coverage_rules TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.holidays FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.holidays TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.availability FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.availability TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.leave_requests FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.leave_requests TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.weekly_off_rules FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.weekly_off_rules TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.employee_preferences FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.employee_preferences TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.boundary_context FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.boundary_context TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.rosters FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.rosters TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.roster_input_snapshots FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT ON TABLE rosterdesk.roster_input_snapshots TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.roster_entries FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE ON TABLE rosterdesk.roster_entries TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.roster_allocations FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE rosterdesk.roster_allocations TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.conflicts FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT, DELETE ON TABLE rosterdesk.conflicts TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.audit_logs FROM PUBLIC, rosterdesk_app;

GRANT SELECT, INSERT ON TABLE rosterdesk.audit_logs TO rosterdesk_app;

GRANT UPDATE (name, rest_minutes, input_revision, version, updated_at) ON rosterdesk.workspaces TO rosterdesk_app;

REVOKE ALL ON TABLE rosterdesk.alembic_version FROM PUBLIC, rosterdesk_app;

REVOKE ALL ON FUNCTION rosterdesk.guard_roster_lifecycle() FROM PUBLIC, rosterdesk_app;

REVOKE ALL ON FUNCTION rosterdesk.guard_draft_content() FROM PUBLIC, rosterdesk_app;

REVOKE ALL ON FUNCTION rosterdesk.guard_append_only_history() FROM PUBLIC, rosterdesk_app;

REVOKE ALL ON FUNCTION rosterdesk.check_publication_snapshot() FROM PUBLIC, rosterdesk_app;

INSERT INTO rosterdesk.alembic_version (version_num) VALUES ('20261218_01') RETURNING rosterdesk.alembic_version.version_num;

DO $$ BEGIN
    IF (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='rosterdesk' AND c.relkind='r') <> 24
       OR (SELECT version_num FROM rosterdesk.alembic_version) <> '20261218_01'
       OR has_table_privilege('rosterdesk_app','rosterdesk.alembic_version','SELECT')
       OR has_table_privilege('rosterdesk_app','rosterdesk.audit_logs','UPDATE')
       OR has_table_privilege('rosterdesk_app','rosterdesk.audit_logs','DELETE')
       OR EXISTS (
           SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
           WHERE n.nspname='rosterdesk' AND c.relkind='r'
             AND (c.relowner <> (SELECT oid FROM pg_roles WHERE rolname='rosterdesk_migrator')
                  OR has_table_privilege('anon',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                  OR has_table_privilege('authenticated',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                  OR has_table_privilege('service_role',c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER'))
       )
    THEN RAISE EXCEPTION 'Production migration postflight failed'; END IF;
END; $$;

COMMIT;
