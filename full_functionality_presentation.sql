-- Logical PostgreSQL model for the complete website functionality.
-- Simplified for a readable ER diagram; not intended as a production migration.

CREATE TABLE clients (
    id uuid PRIMARY KEY,
    company_name varchar(255) NOT NULL UNIQUE,
    phone varchar(32),
    email varchar(255)
);

-- Employees and company portal accounts are combined for the presentation.
CREATE TABLE users (
    id uuid PRIMARY KEY,
    client_id uuid,
    full_name varchar(255) NOT NULL,
    email varchar(255) NOT NULL UNIQUE,
    password_hash varchar(255) NOT NULL,
    user_type varchar(32) NOT NULL,
    role varchar(32),
    is_active boolean NOT NULL
);

CREATE TABLE configurations (
    id uuid PRIMARY KEY,
    name varchar(255) NOT NULL UNIQUE,
    description text
);

CREATE TABLE configuration_versions (
    id uuid PRIMARY KEY,
    configuration_id uuid NOT NULL,
    version varchar(64) NOT NULL,
    released_at date,
    is_current boolean NOT NULL,
    UNIQUE (configuration_id, version)
);

-- A configuration installed at a specific client.
CREATE TABLE client_configurations (
    id uuid PRIMARY KEY,
    client_id uuid NOT NULL,
    installed_version_id uuid NOT NULL,
    infobase_name varchar(255),
    UNIQUE (client_id, installed_version_id, infobase_name)
);

-- History of comparisons between installed and current versions.
CREATE TABLE version_checks (
    id uuid PRIMARY KEY,
    client_configuration_id uuid NOT NULL,
    checked_by_user_id uuid NOT NULL,
    installed_version varchar(64) NOT NULL,
    actual_version varchar(64) NOT NULL,
    is_outdated boolean NOT NULL,
    checked_at timestamp with time zone NOT NULL
);

-- Available appointments created by a support specialist.
CREATE TABLE update_slots (
    id uuid PRIMARY KEY,
    specialist_id uuid NOT NULL,
    slot_date date NOT NULL,
    start_time time NOT NULL,
    end_time time NOT NULL,
    capacity integer NOT NULL,
    is_active boolean NOT NULL
);

-- Client request and the update workflow.
CREATE TABLE scheduled_updates (
    id uuid PRIMARY KEY,
    client_configuration_id uuid NOT NULL,
    slot_id uuid,
    requested_by_user_id uuid NOT NULL,
    status varchar(32) NOT NULL,
    source_version varchar(64),
    target_version varchar(64),
    comment text,
    created_at timestamp with time zone NOT NULL,
    completed_at timestamp with time zone
);

-- Audit trail for status transitions.
CREATE TABLE update_status_history (
    id uuid PRIMARY KEY,
    scheduled_update_id uuid NOT NULL,
    changed_by_user_id uuid NOT NULL,
    old_status varchar(32),
    new_status varchar(32) NOT NULL,
    comment text,
    changed_at timestamp with time zone NOT NULL
);

-- Messages shown to users in the web portal.
CREATE TABLE notifications (
    id uuid PRIMARY KEY,
    recipient_user_id uuid NOT NULL,
    client_configuration_id uuid,
    type varchar(32) NOT NULL,
    title varchar(255) NOT NULL,
    message text NOT NULL,
    is_read boolean NOT NULL,
    created_at timestamp with time zone NOT NULL
);

ALTER TABLE users
    ADD CONSTRAINT fk_users_client
    FOREIGN KEY (client_id) REFERENCES clients(id);

ALTER TABLE configuration_versions
    ADD CONSTRAINT fk_versions_configuration
    FOREIGN KEY (configuration_id) REFERENCES configurations(id);

ALTER TABLE client_configurations
    ADD CONSTRAINT fk_installations_client
    FOREIGN KEY (client_id) REFERENCES clients(id);

ALTER TABLE client_configurations
    ADD CONSTRAINT fk_installations_version
    FOREIGN KEY (installed_version_id) REFERENCES configuration_versions(id);

ALTER TABLE version_checks
    ADD CONSTRAINT fk_checks_installation
    FOREIGN KEY (client_configuration_id) REFERENCES client_configurations(id);

ALTER TABLE version_checks
    ADD CONSTRAINT fk_checks_user
    FOREIGN KEY (checked_by_user_id) REFERENCES users(id);

ALTER TABLE update_slots
    ADD CONSTRAINT fk_slots_specialist
    FOREIGN KEY (specialist_id) REFERENCES users(id);

ALTER TABLE scheduled_updates
    ADD CONSTRAINT fk_updates_installation
    FOREIGN KEY (client_configuration_id) REFERENCES client_configurations(id);

ALTER TABLE scheduled_updates
    ADD CONSTRAINT fk_updates_slot
    FOREIGN KEY (slot_id) REFERENCES update_slots(id);

ALTER TABLE scheduled_updates
    ADD CONSTRAINT fk_updates_requester
    FOREIGN KEY (requested_by_user_id) REFERENCES users(id);

ALTER TABLE update_status_history
    ADD CONSTRAINT fk_status_history_update
    FOREIGN KEY (scheduled_update_id) REFERENCES scheduled_updates(id);

ALTER TABLE update_status_history
    ADD CONSTRAINT fk_status_history_user
    FOREIGN KEY (changed_by_user_id) REFERENCES users(id);

ALTER TABLE notifications
    ADD CONSTRAINT fk_notifications_recipient
    FOREIGN KEY (recipient_user_id) REFERENCES users(id);

ALTER TABLE notifications
    ADD CONSTRAINT fk_notifications_installation
    FOREIGN KEY (client_configuration_id) REFERENCES client_configurations(id);
