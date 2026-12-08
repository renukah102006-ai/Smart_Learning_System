import json
import sqlite3
from pathlib import Path

from database import DB_PATH, create_database

BASE_DIR = Path(__file__).resolve().parent
SEED_PATH = BASE_DIR / "seed_data.json"

QUESTION_COLUMNS = [
    "id", "subject", "topic", "question",
    "option_a", "option_b", "option_c", "option_d",
    "correct_answer", "explanation", "source", "concept"
]

MATERIAL_COLUMNS = [
    "id", "subject", "topic", "title", "content", "pdf_file"
]


def import_table(conn, table, columns, rows):
    existing_count = conn.execute(
        f"SELECT COUNT(*) FROM {table}"
    ).fetchone()[0]

    if existing_count > 0:
        print(
            f"Skipping {table}: already contains "
            f"{existing_count} records."
        )
        return

    if not rows:
        print(f"No seed records found for {table}.")
        return

    placeholders = ", ".join(["?"] * len(columns))
    column_names = ", ".join(columns)

    query = (
        f"INSERT INTO {table} ({column_names}) "
        f"VALUES ({placeholders})"
    )

    values = [
        tuple(row.get(column) for column in columns)
        for row in rows
    ]

    conn.executemany(query, values)

    print(f"Imported {len(values)} records into {table}.")


def main():
    if not SEED_PATH.exists():
        raise FileNotFoundError(
            "seed_data.json is missing. "
            "Please keep it in the project folder."
        )

    with open(SEED_PATH, "r", encoding="utf-8") as file:
        seed_data = json.load(file)

    questions = seed_data.get("quiz_questions", [])
    materials = seed_data.get("learning_materials", [])

    create_database()

    conn = sqlite3.connect(DB_PATH)

    try:
        conn.execute("PRAGMA foreign_keys = ON")

        with conn:
            import_table(
                conn,
                "quiz_questions",
                QUESTION_COLUMNS,
                questions
            )

            import_table(
                conn,
                "learning_materials",
                MATERIAL_COLUMNS,
                materials
            )

        question_count = conn.execute(
            "SELECT COUNT(*) FROM quiz_questions"
        ).fetchone()[0]

        material_count = conn.execute(
            "SELECT COUNT(*) FROM learning_materials"
        ).fetchone()[0]

        print("\nDatabase setup completed.")
        print(f"Total questions: {question_count}")
        print(f"Total learning materials: {material_count}")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
