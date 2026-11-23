-- Simplified PostgreSQL schema for an ER diagram.
-- Core website model with notifications and employee roles.

CREATE TABLE roles (
    id uuid PRIMARY KEY,
    code varchar(32) NOT NULL UNIQUE,
    name varchar(128) NOT NULL UNIQUE
);

CREATE TABLE employees (
    id uuid PRIMARY KEY,
    role_id uuid NOT NULL,
    full_name varchar(255) NOT NULL,
    email varchar(255) NOT NULL UNIQUE,
    is_active boolean NOT NULL
);

CREATE TABLE clients (
    id uuid PRIMARY KEY,
    company_name varchar(255) NOT NULL UNIQUE,
    phone varchar(32),
    email varchar(255)
);

CREATE TABLE client_users (
    id uuid PRIMARY KEY,
    client_id uuid NOT NULL,
    full_name varchar(255) NOT NULL,
    email varchar(255) NOT NULL UNIQUE,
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

CREATE TABLE client_configurations (
    id uuid PRIMARY KEY,
    client_id uuid NOT NULL,
    installed_version_id uuid NOT NULL,
    infobase_name varchar(255)
);

CREATE TABLE scheduled_updates (
    id uuid PRIMARY KEY,
    client_configuration_id uuid NOT NULL,
    assigned_specialist_id uuid,
    status varchar(32) NOT NULL,
    comment text,
    completed_at timestamp with time zone
);

CREATE TABLE notifications (
    id uuid PRIMARY KEY,
    recipient_id uuid NOT NULL,
    client_configuration_id uuid NOT NULL,
    type varchar(32) NOT NULL,
    title varchar(255) NOT NULL,
    message text NOT NULL,
    is_read boolean NOT NULL,
    created_at timestamp with time zone NOT NULL
);

ALTER TABLE employees
    ADD CONSTRAINT fk_employees_role
    FOREIGN KEY (role_id) REFERENCES roles(id);

ALTER TABLE client_users
    ADD CONSTRAINT fk_client_users_client
    FOREIGN KEY (client_id) REFERENCES clients(id);

ALTER TABLE configuration_versions
    ADD CONSTRAINT fk_versions_configuration
    FOREIGN KEY (configuration_id) REFERENCES configurations(id);

ALTER TABLE client_configurations
    ADD CONSTRAINT fk_client_configurations_client
    FOREIGN KEY (client_id) REFERENCES clients(id);

ALTER TABLE client_configurations
    ADD CONSTRAINT fk_client_configurations_version
    FOREIGN KEY (installed_version_id) REFERENCES configuration_versions(id);

ALTER TABLE scheduled_updates
    ADD CONSTRAINT fk_scheduled_updates_configuration
    FOREIGN KEY (client_configuration_id) REFERENCES client_configurations(id);

ALTER TABLE scheduled_updates
    ADD CONSTRAINT fk_scheduled_updates_specialist
    FOREIGN KEY (assigned_specialist_id) REFERENCES employees(id);

ALTER TABLE notifications
    ADD CONSTRAINT fk_notifications_recipient
    FOREIGN KEY (recipient_id) REFERENCES client_users(id);

ALTER TABLE notifications
    ADD CONSTRAINT fk_notifications_configuration
    FOREIGN KEY (client_configuration_id) REFERENCES client_configurations(id);
