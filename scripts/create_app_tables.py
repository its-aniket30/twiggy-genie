from app.database import get_connection

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE,
    password TEXT,
    profile TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    cart_limit INTEGER,
    cart_policy TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS tokens (
    hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    expires DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS password_resets (
    hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL UNIQUE REFERENCES users(id),
    expires DOUBLE PRECISION NOT NULL,
    created DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS recovery_codes (
    hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    created DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS cart (
    user_id TEXT NOT NULL REFERENCES users(id),
    dish_id TEXT NOT NULL REFERENCES dishes(id),
    quantity INTEGER NOT NULL CHECK (
        quantity BETWEEN 1 AND 50
    ),
    PRIMARY KEY (user_id, dish_id)
);

CREATE TABLE IF NOT EXISTS confirmations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    revision INTEGER NOT NULL,
    snapshot TEXT NOT NULL,
    expires DOUBLE PRECISION NOT NULL,
    used INTEGER NOT NULL DEFAULT 0
        CHECK (used IN (0, 1))
);

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    snapshot TEXT NOT NULL,
    created DOUBLE PRECISION NOT NULL,
    cancelled INTEGER NOT NULL DEFAULT 0
        CHECK (cancelled IN (0, 1))
);

CREATE TABLE IF NOT EXISTS chats (
    user_id TEXT PRIMARY KEY REFERENCES users(id),
    state TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS account_rate (
    scope TEXT NOT NULL,
    key TEXT NOT NULL,
    start DOUBLE PRECISION NOT NULL,
    count INTEGER NOT NULL,
    PRIMARY KEY (scope, key)
);

CREATE TABLE IF NOT EXISTS groups (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    invite_hash TEXT NOT NULL UNIQUE,
    expires DOUBLE PRECISION NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN'
);

CREATE TABLE IF NOT EXISTS group_members (
    group_id TEXT NOT NULL REFERENCES groups(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    joined DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (group_id, user_id)
);

CREATE TABLE IF NOT EXISTS group_items (
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    dish_id TEXT NOT NULL REFERENCES dishes(id),
    quantity INTEGER NOT NULL CHECK (
        quantity BETWEEN 1 AND 50
    ),
    PRIMARY KEY (group_id, user_id, dish_id),
    FOREIGN KEY (group_id, user_id)
        REFERENCES group_members(group_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_orders_user
    ON orders(user_id, created);

CREATE INDEX IF NOT EXISTS idx_recovery_user
    ON recovery_codes(user_id);

CREATE INDEX IF NOT EXISTS idx_groups_owner
    ON groups(owner_id);

CREATE INDEX IF NOT EXISTS idx_tokens_user
    ON tokens(user_id);

CREATE INDEX IF NOT EXISTS idx_confirmations_user
    ON confirmations(user_id);
"""


def create_tables():
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                for statement in SCHEMA.split(";"):
                    if statement.strip():
                        cursor.execute(statement)

            conn.commit()

        print("All application tables created successfully!")
        print("Database schema initialized.")

    except Exception as error:
        print("Database initialization failed:", error)
        raise SystemExit(1)


if __name__ == "__main__":
    create_tables()