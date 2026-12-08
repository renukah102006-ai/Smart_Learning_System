import sqlite3
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "smart_learning.db"
OUTPUT_PATH = BASE_DIR / "seed_data.json"

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

data = {}

for table in ["quiz_questions", "learning_materials"]:
    rows = conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
    data[table] = [dict(row) for row in rows]
    print(f"Exported {len(rows)} rows from {table}")

conn.close()

with open(OUTPUT_PATH, "w", encoding="utf-8") as file:
    json.dump(data, file, indent=2, ensure_ascii=False)

print("\nSeed data exported successfully!")
print("Output:", OUTPUT_PATH)
print("Only questions and learning materials were exported.")
