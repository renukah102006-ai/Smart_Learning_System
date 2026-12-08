import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "smart_learning.db")


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_database():
    conn = get_db_connection()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS learning_materials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject TEXT NOT NULL,
                topic TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                pdf_file TEXT
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS quiz_questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject TEXT NOT NULL,
                topic TEXT NOT NULL,
                question TEXT NOT NULL,
                option_a TEXT NOT NULL,
                option_b TEXT NOT NULL,
                option_c TEXT NOT NULL,
                option_d TEXT NOT NULL,
                correct_answer TEXT NOT NULL,
                explanation TEXT,
                source TEXT NOT NULL DEFAULT 'existing',
                concept TEXT
            )
        """)

        # Migrate older databases without deleting existing data.
        columns = {
            row["name"]
            for row in cursor.execute(
                "PRAGMA table_info(quiz_questions)"
            ).fetchall()
        }

        if "source" not in columns:
            cursor.execute("""
                ALTER TABLE quiz_questions
                ADD COLUMN source TEXT NOT NULL DEFAULT 'existing'
            """)

        if "concept" not in columns:
            cursor.execute("""
                ALTER TABLE quiz_questions
                ADD COLUMN concept TEXT
            """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS quiz_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                subject TEXT NOT NULL,
                score INTEGER NOT NULL,
                total_questions INTEGER NOT NULL,
                accuracy REAL NOT NULL,
                attempted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (student_id) REFERENCES students(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS quiz_responses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                attempt_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                topic TEXT NOT NULL,
                selected_answer TEXT,
                correct_answer TEXT NOT NULL,
                is_correct INTEGER NOT NULL,
                FOREIGN KEY (attempt_id)
                    REFERENCES quiz_attempts(id)
                    ON DELETE CASCADE,
                FOREIGN KEY (question_id)
                    REFERENCES quiz_questions(id)
            )
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_attempts_student
            ON quiz_attempts(student_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_responses_attempt
            ON quiz_responses(attempt_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_responses_topic
            ON quiz_responses(topic)
        """)

        conn.commit()
        print("Database and tables are ready!")

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    create_database()
