-- PostgreSQL schema cleaned for dbdiagram.io
-- Contains tables, primary/unique constraints, and foreign keys only.

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);

CREATE TABLE public.client_configurations (
    id uuid NOT NULL,
    client_id uuid NOT NULL,
    configuration_id uuid NOT NULL,
    installed_version_id uuid NOT NULL,
    infobase_name character varying(255),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.client_users (
    id uuid NOT NULL,
    full_name character varying(255) NOT NULL,
    email character varying(255) NOT NULL,
    hashed_password character varying(255) NOT NULL,
    phone character varying(32),
    is_active boolean DEFAULT true NOT NULL,
    client_id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.clients (
    id uuid NOT NULL,
    company_name character varying(255) NOT NULL,
    phone character varying(32) NOT NULL,
    email character varying(255) NOT NULL,
    responsible_employee_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.configuration_versions (
    id uuid NOT NULL,
    configuration_id uuid NOT NULL,
    version character varying(64) NOT NULL,
    released_at date,
    is_current boolean DEFAULT false NOT NULL,
    notes text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.configurations (
    id uuid NOT NULL,
    name character varying(255) NOT NULL,
    description text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.employees (
    id uuid NOT NULL,
    full_name character varying(255) NOT NULL,
    email character varying(255) NOT NULL,
    hashed_password character varying(255) NOT NULL,
    phone character varying(32),
    is_active boolean DEFAULT true NOT NULL,
    role_id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.notifications (
    id uuid NOT NULL,
    type character varying(32) NOT NULL,
    title character varying(255) NOT NULL,
    message text NOT NULL,
    is_read boolean DEFAULT false NOT NULL,
    recipient_id uuid NOT NULL,
    client_id uuid NOT NULL,
    client_configuration_id uuid,
    scheduled_update_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_by_employee_id uuid,
    created_by_client_user_id uuid,
    CONSTRAINT ck_notifications_one_author CHECK (((
CASE
    WHEN (created_by_employee_id IS NOT NULL) THEN 1
    ELSE 0
END +
CASE
    WHEN (created_by_client_user_id IS NOT NULL) THEN 1
    ELSE 0
END) <= 1))
);

CREATE TABLE public.roles (
    id uuid NOT NULL,
    code character varying(32) NOT NULL,
    name character varying(128) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.scheduled_updates (
    id uuid NOT NULL,
    status character varying(32) DEFAULT 'requested'::character varying NOT NULL,
    comment text,
    completed_at timestamp with time zone,
    client_id uuid NOT NULL,
    client_configuration_id uuid NOT NULL,
    slot_id uuid,
    assigned_specialist_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    source_version_id uuid,
    target_version_id uuid,
    requested_by_employee_id uuid,
    requested_by_client_user_id uuid,
    CONSTRAINT ck_scheduled_updates_one_requester CHECK (((
CASE
    WHEN (requested_by_employee_id IS NOT NULL) THEN 1
    ELSE 0
END +
CASE
    WHEN (requested_by_client_user_id IS NOT NULL) THEN 1
    ELSE 0
END) = 1))
);

CREATE TABLE public.update_slots (
    id uuid NOT NULL,
    slot_date date NOT NULL,
    start_time time without time zone NOT NULL,
    end_time time without time zone NOT NULL,
    capacity integer DEFAULT 1 NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    specialist_id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.update_status_history (
    id uuid NOT NULL,
    old_status character varying(32),
    new_status character varying(32) NOT NULL,
    comment text,
    changed_at timestamp with time zone DEFAULT now() NOT NULL,
    scheduled_update_id uuid NOT NULL,
    changed_by_employee_id uuid,
    changed_by_client_user_id uuid,
    CONSTRAINT ck_update_status_history_one_changer CHECK (((
CASE
    WHEN (changed_by_employee_id IS NOT NULL) THEN 1
    ELSE 0
END +
CASE
    WHEN (changed_by_client_user_id IS NOT NULL) THEN 1
    ELSE 0
END) = 1))
);

CREATE TABLE public.version_checks (
    id uuid NOT NULL,
    client_configuration_id uuid NOT NULL,
    installed_version_id uuid NOT NULL,
    actual_version_id uuid NOT NULL,
    is_outdated boolean NOT NULL,
    checked_at timestamp with time zone DEFAULT now() NOT NULL,
    checked_by_id uuid NOT NULL
);

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);

ALTER TABLE ONLY public.client_configurations
    ADD CONSTRAINT client_configurations_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.client_users
    ADD CONSTRAINT client_users_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.clients
    ADD CONSTRAINT clients_company_name_key UNIQUE (company_name);

ALTER TABLE ONLY public.clients
    ADD CONSTRAINT clients_email_key UNIQUE (email);

ALTER TABLE ONLY public.clients
    ADD CONSTRAINT clients_phone_key UNIQUE (phone);

ALTER TABLE ONLY public.clients
    ADD CONSTRAINT clients_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.configuration_versions
    ADD CONSTRAINT configuration_versions_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.configurations
    ADD CONSTRAINT configurations_name_key UNIQUE (name);

ALTER TABLE ONLY public.configurations
    ADD CONSTRAINT configurations_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.employees
    ADD CONSTRAINT employees_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_code_key UNIQUE (code);

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_name_key UNIQUE (name);

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.scheduled_updates
    ADD CONSTRAINT scheduled_updates_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.update_slots
    ADD CONSTRAINT update_slots_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.update_status_history
    ADD CONSTRAINT update_status_history_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.client_configurations
    ADD CONSTRAINT uq_client_configuration UNIQUE (client_id, configuration_id);

ALTER TABLE ONLY public.client_users
    ADD CONSTRAINT uq_client_users_email UNIQUE (email);

ALTER TABLE ONLY public.configuration_versions
    ADD CONSTRAINT uq_configuration_version UNIQUE (configuration_id, version);

ALTER TABLE ONLY public.employees
    ADD CONSTRAINT uq_employees_email UNIQUE (email);

ALTER TABLE ONLY public.update_slots
    ADD CONSTRAINT uq_specialist_slot UNIQUE (specialist_id, slot_date, start_time);

ALTER TABLE ONLY public.version_checks
    ADD CONSTRAINT version_checks_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.client_configurations
    ADD CONSTRAINT client_configurations_client_id_fkey FOREIGN KEY (client_id) REFERENCES public.clients(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.client_configurations
    ADD CONSTRAINT client_configurations_configuration_id_fkey FOREIGN KEY (configuration_id) REFERENCES public.configurations(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.client_configurations
    ADD CONSTRAINT client_configurations_installed_version_id_fkey FOREIGN KEY (installed_version_id) REFERENCES public.configuration_versions(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.client_users
    ADD CONSTRAINT client_users_client_id_fkey FOREIGN KEY (client_id) REFERENCES public.clients(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.configuration_versions
    ADD CONSTRAINT configuration_versions_configuration_id_fkey FOREIGN KEY (configuration_id) REFERENCES public.configurations(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.employees
    ADD CONSTRAINT employees_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.roles(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.clients
    ADD CONSTRAINT fk_clients_responsible_employee_id_employees FOREIGN KEY (responsible_employee_id) REFERENCES public.employees(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT fk_notifications_created_by_client_user_id FOREIGN KEY (created_by_client_user_id) REFERENCES public.client_users(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT fk_notifications_created_by_employee_id FOREIGN KEY (created_by_employee_id) REFERENCES public.employees(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT fk_notifications_recipient_id_client_users FOREIGN KEY (recipient_id) REFERENCES public.client_users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.scheduled_updates
    ADD CONSTRAINT fk_scheduled_updates_assigned_specialist_id_employees FOREIGN KEY (assigned_specialist_id) REFERENCES public.employees(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.scheduled_updates
    ADD CONSTRAINT fk_scheduled_updates_requested_by_client_user_id FOREIGN KEY (requested_by_client_user_id) REFERENCES public.client_users(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.scheduled_updates
    ADD CONSTRAINT fk_scheduled_updates_requested_by_employee_id FOREIGN KEY (requested_by_employee_id) REFERENCES public.employees(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.scheduled_updates
    ADD CONSTRAINT fk_scheduled_updates_source_version_id FOREIGN KEY (source_version_id) REFERENCES public.configuration_versions(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.scheduled_updates
    ADD CONSTRAINT fk_scheduled_updates_target_version_id FOREIGN KEY (target_version_id) REFERENCES public.configuration_versions(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.update_slots
    ADD CONSTRAINT fk_update_slots_specialist_id_employees FOREIGN KEY (specialist_id) REFERENCES public.employees(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.update_status_history
    ADD CONSTRAINT fk_update_status_history_changed_by_client_user_id FOREIGN KEY (changed_by_client_user_id) REFERENCES public.client_users(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.update_status_history
    ADD CONSTRAINT fk_update_status_history_changed_by_employee_id FOREIGN KEY (changed_by_employee_id) REFERENCES public.employees(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.version_checks
    ADD CONSTRAINT fk_version_checks_checked_by_id_employees FOREIGN KEY (checked_by_id) REFERENCES public.employees(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_client_configuration_id_fkey FOREIGN KEY (client_configuration_id) REFERENCES public.client_configurations(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_client_id_fkey FOREIGN KEY (client_id) REFERENCES public.clients(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_scheduled_update_id_fkey FOREIGN KEY (scheduled_update_id) REFERENCES public.scheduled_updates(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.scheduled_updates
    ADD CONSTRAINT scheduled_updates_client_configuration_id_fkey FOREIGN KEY (client_configuration_id) REFERENCES public.client_configurations(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.scheduled_updates
    ADD CONSTRAINT scheduled_updates_client_id_fkey FOREIGN KEY (client_id) REFERENCES public.clients(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.scheduled_updates
    ADD CONSTRAINT scheduled_updates_slot_id_fkey FOREIGN KEY (slot_id) REFERENCES public.update_slots(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.update_status_history
    ADD CONSTRAINT update_status_history_scheduled_update_id_fkey FOREIGN KEY (scheduled_update_id) REFERENCES public.scheduled_updates(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.version_checks
    ADD CONSTRAINT version_checks_actual_version_id_fkey FOREIGN KEY (actual_version_id) REFERENCES public.configuration_versions(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.version_checks
    ADD CONSTRAINT version_checks_client_configuration_id_fkey FOREIGN KEY (client_configuration_id) REFERENCES public.client_configurations(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.version_checks
    ADD CONSTRAINT version_checks_installed_version_id_fkey FOREIGN KEY (installed_version_id) REFERENCES public.configuration_versions(id) ON DELETE RESTRICT;
