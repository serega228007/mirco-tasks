CREATE TABLE IF NOT EXISTS users (
    login text PRIMARY KEY,
    password_hash text NOT NULL,
    role text NOT NULL CHECK (role IN ('reader', 'editor'))
);

CREATE TABLE IF NOT EXISTS tasks (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title text NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 120),
    done boolean NOT NULL DEFAULT false
);

GRANT SELECT ON users TO task_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON tasks TO task_app;
