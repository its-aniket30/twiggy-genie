import sqlite3
from pathlib import Path
from datetime import datetime

from app.database import get_connection

BASE_DIR = Path(__file__).resolve().parents[1]
SQLITE_PATH = BASE_DIR / "var" / "twiggy.db"

TABLES = {
    "users": (
        "id", "email", "password", "profile",
        "revision", "cart_limit", "cart_policy"
    ),
    "recovery_codes": (
        "hash", "user_id", "created"
    ),
    "cart": (
        "user_id", "dish_id", "quantity"
    ),
    "orders": (
        "id", "user_id", "snapshot",
        "created", "cancelled"
    ),
    "groups": (
        "id", "owner_id", "title", "invite_hash",
        "expires", "status"
    ),
    "group_members": (
        "group_id", "user_id", "joined"
    ),
    "group_items": (
        "group_id", "user_id", "dish_id", "quantity"
    )
}


def migrate():

    if not SQLITE_PATH.exists():
        print("No existing SQLite database found.")
        print("Migration is not required.")
        return

    source = sqlite3.connect(
        SQLITE_PATH.resolve().as_uri() + "?mode=ro",
        uri=True
    )

    source.row_factory = sqlite3.Row

    try:
        # Create a consistent SQLite backup.
        backup_dir = BASE_DIR / "var" / "migration_backups"
        backup_dir.mkdir(parents=True, exist_ok=True)

        backup_path = backup_dir / (
            "twiggy_" +
            datetime.now().strftime("%Y%m%d_%H%M%S") +
            ".db"
        )

        with sqlite3.connect(backup_path) as backup:
            source.backup(backup)

        print("SQLite backup created successfully.")

        with get_connection() as target:

            with target.cursor() as cursor:

                # Prevent overwriting existing PostgreSQL data.
                for table in TABLES:
                    cursor.execute(
                        f"SELECT COUNT(*) FROM {table}"
                    )

                    if cursor.fetchone()[0] != 0:
                        raise RuntimeError(
                            f"Table {table} already contains data. "
                            "Migration stopped to prevent conflicts."
                        )

                for table, columns in TABLES.items():

                    exists = source.execute(
                        """
                        SELECT name
                        FROM sqlite_master
                        WHERE type = 'table' AND name = ?
                        """,
                        (table,)
                    ).fetchone()

                    if not exists:
                        print(f"{table}: not available in SQLite")
                        continue

                    rows = source.execute(
                        f"SELECT * FROM {table}"
                    ).fetchall()

                    values = []

                    for row in rows:
                        values.append(tuple(
                            row[column]
                            if column in row.keys()
                            else "{}"
                            if column == "cart_policy"
                            else None
                            for column in columns
                        ))

                    if values:

                        column_names = ", ".join(columns)

                        placeholders = ", ".join(
                            ["%s"] * len(columns)
                        )

                        query = (
                            f"INSERT INTO {table} "
                            f"({column_names}) "
                            f"VALUES ({placeholders})"
                        )

                        cursor.executemany(query, values)

                    cursor.execute(
                        f"SELECT COUNT(*) FROM {table}"
                    )

                    count = cursor.fetchone()[0]

                    if count != len(rows):
                        raise RuntimeError(
                            f"Verification failed for {table}"
                        )

                    print(f"{table}: {count} records migrated")

            target.commit()

        print("\nMigration completed successfully!")

    except Exception as error:
        print("Migration failed:", error)
        raise SystemExit(1)

    finally:
        source.close()


if __name__ == "__main__":
    migrate()
    