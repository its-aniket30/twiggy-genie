import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parents[1]

load_dotenv(BASE_DIR / ".env")


def get_connection():

    # Cloud PostgreSQL connection
    database_url = os.getenv("DATABASE_URL", "").strip()

    if database_url:
        return psycopg.connect(
            database_url,
            connect_timeout=5,
            autocommit=False
        )

    # Local PostgreSQL connection
    return psycopg.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME", "twiggy_genie"),
        user=os.getenv("DB_USER", "twiggy_app"),
        password=os.environ["DB_PASSWORD"],
        connect_timeout=5,
        autocommit=False
    )


def test_connection():
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:

                cursor.execute(
                    "SELECT current_database(), current_user"
                )

                database, user = cursor.fetchone()

                print("PostgreSQL connected successfully!")
                print("Database:", database)
                print("User:", user)

    except Exception as error:
        print("Database connection failed:", error)


if __name__ == "__main__":
    test_connection()