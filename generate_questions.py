

import os
import sqlite3
import json
import time

from dotenv import load_dotenv
from groq import Groq


# ==========================================
# CONFIGURATION
# ==========================================

load_dotenv()

API_KEY = os.getenv("GROQ_API_KEY")

if not API_KEY:
    raise ValueError("GROQ_API_KEY is missing from .env")

client = Groq(api_key=API_KEY)

DB_PATH = "smart_learning.db"
QUESTIONS_PER_TOPIC = 10
MODEL = "openai/gpt-oss-20b"
MAX_RETRIES = 3


# ==========================================
# NORMALIZE QUESTION TEXT
# ==========================================

def normalize_question(question):

    return " ".join(question.lower().split())


# ==========================================
# GENERATE AI QUESTIONS USING GROQ
# ==========================================

def generate_ai_questions(
    subject,
    topic,
    material_content,
    count=10,
    existing_questions=None
):

    existing_questions = existing_questions or []

    existing_text = "\n".join(
        f"- {question}" for question in existing_questions
    )

    prompt = f"""
You are an expert educational assessment generator.

Generate exactly {count} unique multiple-choice questions.

Subject: {subject}
Topic: {topic}

STUDY MATERIAL:

{material_content}

EXISTING QUESTIONS - DO NOT REPEAT THESE:

{existing_text}

Return ONLY valid JSON in this format:

{{
    "questions": [
        {{
            "question": "Question text",
            "option_a": "Option A",
            "option_b": "Option B",
            "option_c": "Option C",
            "option_d": "Option D",
            "correct_answer": "A",
            "explanation": "Detailed explanation",
            "concept_tags": ["Concept1", "Concept2"]
        }}
    ]
}}

RULES:

1. Generate exactly {count} questions.
2. Every question must have four options.
3. Only one option must be correct.
4. Base questions on the supplied study material.
5. Never repeat an existing question.
6. Avoid repeating questions within this batch.
7. Include beginner, intermediate and advanced questions.
8. Correct answer must be A, B, C or D.
9. Provide an explanation for every answer.
10. Add 1-3 meaningful concept tags.
11. Concept tags must identify specific knowledge areas.
12. Ensure all questions are relevant to the topic.
13. Do not include Markdown or code fences.
14. Return valid JSON only.
"""

    response = client.chat.completions.create(

        model=MODEL,

        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ],

        temperature=0.7,

        max_tokens=6000,

        response_format={"type": "json_object"}
    )

    result = response.choices[0].message.content

    if not result:
        raise ValueError("Groq returned an empty response")

    result = result.strip()

    try:
        data = json.loads(result)

    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON response: {e}")

    if not isinstance(data, dict):
        raise ValueError("AI response must be a JSON object")

    questions = data.get("questions")

    if not isinstance(questions, list):
        raise ValueError("Missing or invalid questions list")

    if len(questions) != count:
        raise ValueError(
            f"Expected {count} questions, received {len(questions)}"
        )

    required_fields = [
        "question",
        "option_a",
        "option_b",
        "option_c",
        "option_d",
        "correct_answer",
        "explanation",
        "concept_tags"
    ]

    seen_questions = {
        normalize_question(q)
        for q in existing_questions
    }

    for index, q in enumerate(questions, start=1):

        if not isinstance(q, dict):
            raise ValueError(
                f"Question {index} has an invalid format"
            )

        for field in required_fields:

            if field not in q:
                raise ValueError(
                    f"Question {index}: Missing {field}"
                )

        text_fields = [
            "question",
            "option_a",
            "option_b",
            "option_c",
            "option_d",
            "correct_answer",
            "explanation"
        ]

        for field in text_fields:

            if not isinstance(q[field], str) or not q[field].strip():
                raise ValueError(
                    f"Question {index}: Invalid {field}"
                )

            q[field] = q[field].strip()

        q["correct_answer"] = q["correct_answer"].upper()

        if q["correct_answer"] not in ["A", "B", "C", "D"]:
            raise ValueError(
                f"Question {index}: Invalid correct answer"
            )

        options = [
            q["option_a"],
            q["option_b"],
            q["option_c"],
            q["option_d"]
        ]

        if len(set(option.lower() for option in options)) != 4:
            raise ValueError(
                f"Question {index}: Duplicate options detected"
            )

        if not isinstance(q["concept_tags"], list):
            raise ValueError(
                f"Question {index}: Concept tags must be a list"
            )

        if not 1 <= len(q["concept_tags"]) <= 3:
            raise ValueError(
                f"Question {index}: Expected 1-3 concept tags"
            )

        for tag in q["concept_tags"]:

            if not isinstance(tag, str) or not tag.strip():
                raise ValueError(
                    f"Question {index}: Invalid concept tag"
                )

        q["concept_tags"] = [
            tag.strip() for tag in q["concept_tags"]
        ]

        normalized = normalize_question(q["question"])

        if normalized in seen_questions:
            raise ValueError(
                f"Duplicate question detected: {q['question']}"
            )

        seen_questions.add(normalized)

    return questions


# ==========================================
# SAVE QUESTIONS TO SQLITE
# ==========================================

def save_questions(conn, subject, topic, questions):

    saved = 0

    existing_rows = conn.execute(
        """
        SELECT question
        FROM quiz_questions
        WHERE subject = ?
        AND topic = ?
        """,
        (subject, topic)
    ).fetchall()

    existing_questions = {
        normalize_question(row["question"])
        for row in existing_rows
    }

    for q in questions:

        normalized = normalize_question(q["question"])

        if normalized in existing_questions:
            print("Duplicate skipped:", q["question"])
            continue

        concept_json = json.dumps(
            q["concept_tags"],
            ensure_ascii=False
        )

        conn.execute(
            """
            INSERT INTO quiz_questions
            (
                subject,
                topic,
                question,
                option_a,
                option_b,
                option_c,
                option_d,
                correct_answer,
                explanation,
                source,
                concept
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'AI', ?)
            """,
            (
                subject,
                topic,
                q["question"],
                q["option_a"],
                q["option_b"],
                q["option_c"],
                q["option_d"],
                q["correct_answer"],
                q["explanation"],
                concept_json
            )
        )

        existing_questions.add(normalized)
        saved += 1

    return saved


# ==========================================
# GET ALL EXISTING AI QUESTIONS
# ==========================================

def get_existing_ai_count(conn, subject, topic):

    return conn.execute(
        """
        SELECT COUNT(*)
        FROM quiz_questions
        WHERE subject = ?
        AND topic = ?
        AND source = 'AI'
        """,
        (subject, topic)
    ).fetchone()[0]


# ==========================================
# MAIN GENERATION PROGRAM
# ==========================================

if __name__ == "__main__":

    conn = sqlite3.connect(DB_PATH)

    conn.row_factory = sqlite3.Row

    completed = 0
    skipped = 0
    failed = []

    try:

        # Retrieve every uploaded material for each topic.
        topics = conn.execute(
            """
            SELECT DISTINCT subject, topic
            FROM learning_materials
            ORDER BY subject, topic
            """
        ).fetchall()

        total = len(topics)

        print("\nSMART LEARNING SYSTEM")
        print("AI QUESTION GENERATION")
        print("=" * 55)

        print(f"Total topics: {total}")
        print(
            f"Target: {QUESTIONS_PER_TOPIC} AI questions per topic"
        )

        for index, item in enumerate(topics, start=1):

            subject = item["subject"]
            topic = item["topic"]

            print("\n" + "-" * 55)
            print(f"Topic {index}/{total}: {subject} - {topic}")

            try:

                # Combine all materials belonging to this topic.
                materials = conn.execute(
                    """
                    SELECT content
                    FROM learning_materials
                    WHERE subject = ?
                    AND topic = ?
                    ORDER BY id
                    """,
                    (subject, topic)
                ).fetchall()

                material_content = "\n\n".join(
                    row["content"].strip()
                    for row in materials
                    if row["content"] and row["content"].strip()
                )

                if not material_content:
                    raise ValueError("Study material is empty")

                # Check existing AI questions.
                existing_count = get_existing_ai_count(
                    conn,
                    subject,
                    topic
                )

                print(f"Existing AI questions: {existing_count}")

                if existing_count >= QUESTIONS_PER_TOPIC:

                    print("Already has 10 AI questions. Skipping.")
                    skipped += 1
                    continue

                needed = QUESTIONS_PER_TOPIC - existing_count

                print(f"Questions needed: {needed}")

                # Retrieve existing questions from ALL sources.
                existing_rows = conn.execute(
                    """
                    SELECT question
                    FROM quiz_questions
                    WHERE subject = ?
                    AND topic = ?
                    """,
                    (subject, topic)
                ).fetchall()

                existing_questions = [
                    row["question"]
                    for row in existing_rows
                ]

                # Retry if the AI produces duplicates.
                for attempt in range(1, MAX_RETRIES + 1):

                    current_count = get_existing_ai_count(
                        conn,
                        subject,
                        topic
                    )

                    needed = QUESTIONS_PER_TOPIC - current_count

                    if needed <= 0:
                        break

                    print(
                        f"\nGeneration attempt {attempt}/{MAX_RETRIES}"
                    )

                    print(f"Generating {needed} questions...")

                    questions = generate_ai_questions(
                        subject,
                        topic,
                        material_content,
                        count=needed,
                        existing_questions=existing_questions
                    )

                    saved = save_questions(
                        conn,
                        subject,
                        topic,
                        questions
                    )

                    conn.commit()

                    print(f"Generated: {len(questions)}")
                    print(f"New questions saved: {saved}")

                    # Refresh existing questions for next attempt.
                    existing_rows = conn.execute(
                        """
                        SELECT question
                        FROM quiz_questions
                        WHERE subject = ?
                        AND topic = ?
                        """,
                        (subject, topic)
                    ).fetchall()

                    existing_questions = [
                        row["question"]
                        for row in existing_rows
                    ]

                    time.sleep(2)

                # Verify final count.
                final_count = get_existing_ai_count(
                    conn,
                    subject,
                    topic
                )

                print(
                    f"\nFinal AI question count: "
                    f"{final_count}/{QUESTIONS_PER_TOPIC}"
                )

                if final_count == QUESTIONS_PER_TOPIC:

                    completed += 1
                    print("STATUS: COMPLETE")

                else:

                    failed.append(
                        f"{subject} - {topic}: {final_count}/10"
                    )

                    print("STATUS: INCOMPLETE")

            except Exception as e:

                conn.rollback()

                failed.append(
                    f"{subject} - {topic}: {str(e)}"
                )

                print(f"ERROR: {e}")
                print("Moving to next topic...")

        # ==================================
        # FINAL SUMMARY
        # ==================================

        total_ai = conn.execute(
            """
            SELECT COUNT(*)
            FROM quiz_questions
            WHERE source = 'AI'
            """
        ).fetchone()[0]

        print("\n" + "=" * 55)
        print("FINAL GENERATION SUMMARY")
        print("=" * 55)

        print(f"Total topics: {total}")
        print(f"Completed topics: {completed}")
        print(f"Skipped topics: {skipped}")
        print(f"Failed/incomplete topics: {len(failed)}")
        print(f"Total AI questions: {total_ai}")

        if failed:

            print("\nTOPICS NEEDING ATTENTION:")

            for item in failed:
                print("-", item)

        print("\nGeneration process finished.")

    finally:

        conn.close()
