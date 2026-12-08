
import os
import json
import sqlite3
import time
from datetime import datetime

from dotenv import load_dotenv
from groq import Groq


# -----------------------------
# CONFIGURATION
# -----------------------------

load_dotenv()

API_KEY = os.getenv("GROQ_API_KEY")

if not API_KEY:
    raise ValueError("GROQ_API_KEY is missing from .env")

client = Groq(api_key=API_KEY)

DB_PATH = "smart_learning.db"
MODEL = "openai/gpt-oss-20b"

BATCH_SIZE = 10
MAX_RETRIES = 3


# -----------------------------
# BACKUP DATABASE
# -----------------------------

def create_backup(conn):

    backup_path = (
        f"smart_learning_backup_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    )

    backup_conn = sqlite3.connect(backup_path)

    conn.backup(backup_conn)

    backup_conn.close()

    print("Database backup created:", backup_path)


# -----------------------------
# GENERATE CONCEPT TAGS
# -----------------------------

def generate_concept_tags(batch):

    questions_text = []

    for item in batch:
        questions_text.append({
            "id": item["id"],
            "subject": item["subject"],
            "topic": item["topic"],
            "question": item["question"],
            "explanation": item["explanation"]
        })

    prompt = f"""
You are an expert computer science educator.

Analyze each MCQ and identify its underlying knowledge concepts.

Return valid JSON in this exact format:

{{
    "questions": [
        {{
            "id": 1,
            "concept_tags": [
                "Loop Initialization",
                "Iteration Control"
            ]
        }}
    ]
}}

RULES:

1. Return one result for every supplied question.
2. Preserve the original question IDs.
3. Assign 1 to 3 meaningful concept tags.
4. Tags must identify specific knowledge concepts.
5. Use consistent terminology for related concepts.
6. Avoid generic tags such as "Programming" or "Computer Science".
7. Use the question and explanation to identify the concepts.
8. Do not invent unrelated concepts.
9. Return JSON only.

QUESTIONS:

{json.dumps(questions_text, ensure_ascii=False)}
"""

    for attempt in range(1, MAX_RETRIES + 1):

        try:

            response = client.chat.completions.create(
                model=MODEL,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                response_format={"type": "json_object"},
                temperature=0
            )

            result = json.loads(
                response.choices[0].message.content
            )

            results = result.get("questions", [])

            expected_ids = {item["id"] for item in batch}
            received_ids = set()

            for item in results:

                question_id = item.get("id")
                tags = item.get("concept_tags")

                if question_id not in expected_ids:
                    raise ValueError("Unexpected question ID")

                if question_id in received_ids:
                    raise ValueError("Duplicate question ID")

                if not isinstance(tags, list):
                    raise ValueError("Concept tags must be a list")

                if not 1 <= len(tags) <= 3:
                    raise ValueError("Expected 1-3 concept tags")

                if any(
                    not isinstance(tag, str) or not tag.strip()
                    for tag in tags
                ):
                    raise ValueError("Invalid concept tag")

                received_ids.add(question_id)

            if received_ids != expected_ids:
                raise ValueError("Some question IDs are missing")

            return results

        except Exception as error:

            print(
                f"Attempt {attempt}/{MAX_RETRIES} failed:",
                error
            )

            if attempt == MAX_RETRIES:
                raise

            time.sleep(3)


# -----------------------------
# MAIN DATABASE UPDATE
# -----------------------------

def main():

    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    try:

        # Confirm the concept column exists.
        columns = [
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(quiz_questions)"
            ).fetchall()
        ]

        if "concept" not in columns:
            raise RuntimeError(
                "The concept column does not exist."
            )

        # Select only existing AI questions without tags.
        rows = conn.execute("""
            SELECT
                id,
                subject,
                topic,
                question,
                explanation
            FROM quiz_questions
            WHERE source = 'AI'
            AND (
                concept IS NULL
                OR TRIM(concept) = ''
            )
            ORDER BY id
        """).fetchall()

        total = len(rows)

        print("\nQuestions needing concept tags:", total)

        if total == 0:
            print("All AI questions already have concept tags.")
            return

        # Create a backup before making changes.
        create_backup(conn)

        updated = 0

        # Process questions in batches.
        for start in range(0, total, BATCH_SIZE):

            batch = rows[start:start + BATCH_SIZE]

            print(
                f"\nProcessing {start + 1} "
                f"to {start + len(batch)} of {total}"
            )

            tagged_questions = generate_concept_tags(batch)

            # Save only the concept column.
            for item in tagged_questions:

                concept_json = json.dumps(
                    item["concept_tags"],
                    ensure_ascii=False
                )

                cursor = conn.execute("""
                    UPDATE quiz_questions
                    SET concept = ?
                    WHERE id = ?
                    AND source = 'AI'
                    AND (
                        concept IS NULL
                        OR TRIM(concept) = ''
                    )
                """, (
                    concept_json,
                    item["id"]
                ))

                if cursor.rowcount != 1:
                    raise RuntimeError(
                        f"Could not update question {item['id']}"
                    )

            conn.commit()

            updated += len(tagged_questions)

            print("Successfully updated:", updated)

            time.sleep(1)

        # Final verification.
        remaining = conn.execute("""
            SELECT COUNT(*)
            FROM quiz_questions
            WHERE source = 'AI'
            AND (
                concept IS NULL
                OR TRIM(concept) = ''
            )
        """).fetchone()[0]

        total_ai = conn.execute("""
            SELECT COUNT(*)
            FROM quiz_questions
            WHERE source = 'AI'
        """).fetchone()[0]

        print("\n-----------------------------")
        print("CONCEPT TAGGING COMPLETED")
        print("-----------------------------")
        print("Total AI questions:", total_ai)
        print("Questions updated:", updated)
        print("Questions still missing tags:", remaining)

    finally:
        conn.close()


if __name__ == "__main__":
    main()
