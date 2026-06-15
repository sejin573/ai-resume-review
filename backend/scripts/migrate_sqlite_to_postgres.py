from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import DateTime, create_engine, inspect, text


TABLE_ORDER = [
    "users",
    "data_sources",
    "review_requests",
    "review_results",
    "review_refinements",
    "review_final_documents",
    "review_feedback",
    "training_consents",
    "imported_documents",
    "anonymized_training_samples",
    "training_sample_reviews",
    "usage_events",
]

JSON_COLUMNS = {
    "review_results": {"result_json"},
    "review_refinements": {"warnings_json"},
    "anonymized_training_samples": {"input_payload", "output_payload", "training_record_json"},
}

BOOLEAN_COLUMNS = {
    "users": {"is_active"},
    "data_sources": {"is_active"},
    "training_consents": {"consent_given"},
    "anonymized_training_samples": {"reviewed_by_human", "contains_real_user_data"},
}


def backend_root() -> Path:
    return Path(__file__).resolve().parents[1]


def normalize_database_url(database_url: str) -> str:
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return database_url


def parse_datetime(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value


def normalize_row(table_name: str, row: dict[str, Any], datetime_columns: set[str]) -> dict[str, Any]:
    if "updated_at" in row and row.get("updated_at") is None:
        row["updated_at"] = row.get("created_at") or datetime.now()

    for column in JSON_COLUMNS.get(table_name, set()):
        value = row.get(column)
        if isinstance(value, str) and value:
            row[column] = json.loads(value)

    for column in BOOLEAN_COLUMNS.get(table_name, set()):
        if row.get(column) is not None:
            row[column] = bool(row[column])

    for column in datetime_columns:
        if row.get(column) is not None:
            row[column] = parse_datetime(row[column])

    return row


def load_sqlite_rows(sqlite_engine, table_name: str, datetime_columns: set[str]) -> list[dict[str, Any]]:
    inspector = inspect(sqlite_engine)
    if table_name not in inspector.get_table_names():
        return []

    with sqlite_engine.connect() as connection:
        rows = connection.execute(text(f"SELECT * FROM {table_name} ORDER BY id")).mappings().all()
    return [normalize_row(table_name, dict(row), datetime_columns) for row in rows]


def table_has_data(connection, table_name: str) -> bool:
    return bool(connection.execute(text(f"SELECT EXISTS (SELECT 1 FROM {table_name} LIMIT 1)")).scalar())


def reset_postgres_sequences(connection, table_names: list[str]) -> None:
    for table_name in table_names:
        connection.execute(
            text(
                """
                SELECT setval(
                    pg_get_serial_sequence(:table_name, 'id'),
                    COALESCE((SELECT MAX(id) FROM {table_name}), 1),
                    (SELECT COUNT(*) > 0 FROM {table_name})
                )
                """.format(table_name=table_name)
            ),
            {"table_name": table_name},
        )


def main() -> int:
    default_sqlite_path = Path(__file__).resolve().parents[1] / "local.db"
    default_postgres_url = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/ai_resume_review",
    )

    parser = argparse.ArgumentParser(description="Copy local SQLite app data into PostgreSQL.")
    parser.add_argument("--sqlite-path", default=str(default_sqlite_path), help="Source SQLite DB path.")
    parser.add_argument("--postgres-url", default=default_postgres_url, help="Target PostgreSQL SQLAlchemy URL.")
    parser.add_argument("--replace", action="store_true", help="Drop and recreate target tables before copying.")
    args = parser.parse_args()

    sqlite_path = Path(args.sqlite_path).resolve()
    if not sqlite_path.exists():
        print(f"SQLite DB not found: {sqlite_path}", file=sys.stderr)
        return 1

    postgres_url = normalize_database_url(args.postgres_url)
    os.environ["DATABASE_URL"] = postgres_url

    if str(backend_root()) not in sys.path:
        sys.path.insert(0, str(backend_root()))

    from app.db.bootstrap import ensure_schema_updates
    from app.db.session import Base
    from app.models import review as _review_models  # noqa: F401
    from app.models import user as _user_models  # noqa: F401

    sqlite_engine = create_engine(f"sqlite:///{sqlite_path}", future=True, connect_args={"check_same_thread": False})
    postgres_engine = create_engine(postgres_url, future=True)

    if args.replace:
        Base.metadata.drop_all(bind=postgres_engine)

    Base.metadata.create_all(bind=postgres_engine)
    ensure_schema_updates(postgres_engine)

    with postgres_engine.begin() as connection:
        non_empty = [table_name for table_name in TABLE_ORDER if table_has_data(connection, table_name)]
        if non_empty and not args.replace:
            print(
                "Target PostgreSQL DB already has data. Re-run with --replace to overwrite: "
                + ", ".join(non_empty),
                file=sys.stderr,
            )
            return 1

    copied: dict[str, int] = {}
    with postgres_engine.begin() as connection:
        for table_name in TABLE_ORDER:
            table = Base.metadata.tables[table_name]
            datetime_columns = {column.name for column in table.columns if isinstance(column.type, DateTime)}
            rows = load_sqlite_rows(sqlite_engine, table_name, datetime_columns)
            if rows:
                connection.execute(table.insert(), rows)
            copied[table_name] = len(rows)
        reset_postgres_sequences(connection, TABLE_ORDER)

    print("SQLite to PostgreSQL migration complete.")
    for table_name, count in copied.items():
        print(f"- {table_name}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
