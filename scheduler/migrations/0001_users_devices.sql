-- Team accounts and the phones they are signed in on.
-- {schema} is replaced by the migration runner with settings.DB_SCHEMA.

CREATE TABLE IF NOT EXISTS {schema}.users (
    id            UUID PRIMARY KEY,
    name          VARCHAR(80)  NOT NULL,
    email         VARCHAR(255) NOT NULL,
    password_hash TEXT         NOT NULL,
    color_hex     CHAR(6)      NOT NULL DEFAULT '1F6FEB',
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- Emails are compared case-insensitively.
CREATE UNIQUE INDEX IF NOT EXISTS users_email_lower_key ON {schema}.users (lower(email));

CREATE TABLE IF NOT EXISTS {schema}.devices (
    id            UUID PRIMARY KEY,
    user_id       UUID         NOT NULL REFERENCES {schema}.users(id) ON DELETE CASCADE,
    name          VARCHAR(120) NOT NULL DEFAULT 'iPhone',
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    last_seen_at  TIMESTAMPTZ,
    revoked_at    TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS devices_user_id_idx ON {schema}.devices (user_id);
