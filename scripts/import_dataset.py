"""Import Twiggy Genie evaluator JSON into PostgreSQL.

Place this file in twiggy-genie/scripts/ and run from the project root:
    python -m scripts.import_dataset --dry-run
    python -m scripts.import_dataset

Requires the existing app.database.get_connection() for a real import.
Uses parameterized upserts, original IDs and one atomic transaction.
"""
from pathlib import Path
from collections import Counter
import argparse
import json

ROOT = Path(__file__).resolve().parents[1]

RESTAURANT_COLUMNS = (
    "id", "name", "city", "cuisine", "description", "lat", "lng",
    "rating", "open_hours", "is_open", "price_band",
)
DISH_COLUMNS = (
    "id", "restaurant_id", "name", "veg_type", "jain_friendly",
    "spice_level", "allergens", "price", "prep_minutes", "rating",
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS public.restaurants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    cuisine TEXT NOT NULL,
    description TEXT NOT NULL,
    lat DOUBLE PRECISION NOT NULL CHECK (lat BETWEEN -90 AND 90),
    lng DOUBLE PRECISION NOT NULL CHECK (lng BETWEEN -180 AND 180),
    rating DOUBLE PRECISION NOT NULL CHECK (rating BETWEEN 0 AND 5),
    open_hours TEXT NOT NULL,
    is_open BOOLEAN NOT NULL,
    price_band SMALLINT NOT NULL CHECK (price_band BETWEEN 1 AND 4)
);
CREATE TABLE IF NOT EXISTS public.dishes (
    id TEXT PRIMARY KEY,
    restaurant_id TEXT NOT NULL REFERENCES public.restaurants(id),
    name TEXT NOT NULL,
    veg_type TEXT NOT NULL CHECK (veg_type IN ('veg','egg','nonveg')),
    jain_friendly BOOLEAN NOT NULL,
    spice_level SMALLINT NOT NULL CHECK (spice_level BETWEEN 0 AND 5),
    allergens TEXT[] NOT NULL DEFAULT '{}',
    price INTEGER NOT NULL CHECK (price > 0),
    prep_minutes INTEGER NOT NULL CHECK (prep_minutes >= 0),
    rating DOUBLE PRECISION NOT NULL CHECK (rating BETWEEN 0 AND 5)
);
CREATE TABLE IF NOT EXISTS public.eval_intents (
    id INTEGER PRIMARY KEY,
    profile JSONB NOT NULL,
    request_text TEXT NOT NULL,
    expected_outcome JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_restaurants_city_cuisine
    ON public.restaurants (city, cuisine);
CREATE INDEX IF NOT EXISTS idx_dishes_restaurant
    ON public.dishes (restaurant_id);
CREATE INDEX IF NOT EXISTS idx_dishes_diet_price
    ON public.dishes (veg_type, price);
CREATE INDEX IF NOT EXISTS idx_dishes_allergens
    ON public.dishes USING GIN (allergens);
"""


def read_json(folder, stem):
    original = folder / f"{stem}.json"
    duplicate = folder / f"{stem}(1).json"
    if original.exists() and duplicate.exists():
        if json.loads(original.read_text(encoding="utf-8-sig")) != json.loads(
            duplicate.read_text(encoding="utf-8-sig")
        ):
            raise ValueError(f"Conflicting copies of {stem}.json. Keep the official dataset only.")
    path = original if original.exists() else duplicate
    if not path.is_file():
        raise FileNotFoundError(f"Missing {stem}.json in {folder}")
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError(f"{path.name} must contain a list of JSON objects")
    return rows


def validate(restaurants, dishes, intents):
    for label, rows, expected_count, columns in (
        ("restaurants", restaurants, 120, RESTAURANT_COLUMNS),
        ("dishes", dishes, 3000, DISH_COLUMNS),
        ("intents", intents, 40, ("id", "profile", "text", "expect")),
    ):
        if len(rows) != expected_count:
            raise ValueError(f"{label}: expected {expected_count} rows, got {len(rows)}")
        for row in rows:
            missing = set(columns) - set(row)
            if missing:
                raise ValueError(f"{label}: record {row.get('id')} missing fields {sorted(missing)}")
        if len({row["id"] for row in rows}) != expected_count:
            raise ValueError(f"{label}: duplicate IDs")
    if {r["id"] for r in restaurants} != {f"R{i:03d}" for i in range(1, 121)}:
        raise ValueError("Restaurant IDs differ from the evaluator dataset")
    if {d["id"] for d in dishes} != {f"D{i:04d}" for i in range(1, 3001)}:
        raise ValueError("Dish IDs differ from the evaluator dataset")
    if {r["id"] for r in intents} != set(range(1, 41)):
        raise ValueError("Intent IDs differ from the evaluator dataset")
    counts = Counter(d["restaurant_id"] for d in dishes)
    if set(counts) != {r["id"] for r in restaurants} or any(n != 25 for n in counts.values()):
        raise ValueError("Each restaurant must reference exactly 25 dishes")
    for r in restaurants:
        if not (-90 <= r["lat"] <= 90 and -180 <= r["lng"] <= 180
                and 0 <= r["rating"] <= 5 and 1 <= r["price_band"] <= 4
                and isinstance(r["is_open"], bool)):
            raise ValueError(f"Invalid restaurant fields for {r['id']}")
    for d in dishes:
        if not isinstance(d["allergens"], list) or not all(isinstance(a, str) for a in d["allergens"]):
            raise ValueError(f"Invalid allergen list for {d['id']}")
        if not (d["veg_type"] in {"veg", "egg", "nonveg"} and d["price"] > 0
                and 0 <= d["spice_level"] <= 5 and d["prep_minutes"] >= 0
                and 0 <= d["rating"] <= 5 and isinstance(d["jain_friendly"], bool)):
            raise ValueError(f"Invalid dietary type, price, spice or rating for {d['id']}")
    print(f"Validated {len(restaurants)} restaurants, {len(dishes)} dishes, {len(intents)} intents.")
    print(f"All IDs preserved; 25 dishes per restaurant; {len({r['city'] for r in restaurants})} cities.")


def upsert(cursor, table, columns, values):
    # Identifiers below come only from constants in this file, never from data.
    fields = ", ".join(columns)
    placeholders = ", ".join(["%s"] * len(columns))
    updates = ", ".join(f"{key} = EXCLUDED.{key}" for key in columns if key != "id")
    cursor.executemany(
        f"INSERT INTO public.{table} ({fields}) VALUES ({placeholders}) "
        f"ON CONFLICT (id) DO UPDATE SET {updates}",
        values,
    )


def import_postgres(restaurants, dishes, intents):
    from app.database import get_connection
    from psycopg.types.json import Jsonb

    # Connection context commits once on success or rolls back on any exception.
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT current_database(), current_user")
            database, user = cursor.fetchone()
            print(f"Connected to {database} as {user}")
            # Keep the entire import atomic (even if the local connection helper
            # was configured with autocommit enabled).
            if conn.autocommit:
                raise RuntimeError("Set autocommit=False in app/database.py before importing.")
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    cursor.execute(statement)
            # Foreign keys require restaurants before dishes.
            upsert(cursor, "restaurants", RESTAURANT_COLUMNS,
                   [tuple(row[k] for k in RESTAURANT_COLUMNS) for row in restaurants])
            upsert(cursor, "dishes", DISH_COLUMNS,
                   [tuple(row[k] for k in DISH_COLUMNS) for row in dishes])
            upsert(cursor, "eval_intents",
                   ("id", "profile", "request_text", "expected_outcome"),
                   [(row["id"], Jsonb(row["profile"]), row["text"], Jsonb(row["expect"])) for row in intents])
            for table, rows in (("restaurants", restaurants), ("dishes", dishes), ("eval_intents", intents)):
                cursor.execute(f"SELECT COUNT(*) FROM public.{table} WHERE id = ANY(%s)",
                               ([row["id"] for row in rows],))
                count = cursor.fetchone()[0]
                if count != len(rows):
                    raise RuntimeError(f"Verification failed for {table}: {count}/{len(rows)}")
                print(f"{table}: {count} dataset records verified")
    print("Import committed successfully. No duplicate IDs were created.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--dry-run", action="store_true", help="Validate files only. Do not connect to PostgreSQL.")
    args = parser.parse_args()
    restaurants, dishes, intents = [read_json(args.data_dir, stem) for stem in ("restaurants", "dishes", "intents")]
    validate(restaurants, dishes, intents)
    if args.dry_run:
        print("Dry run complete. No database changes were made.")
        return
    import_postgres(restaurants, dishes, intents)


if __name__ == "__main__":
    main()
