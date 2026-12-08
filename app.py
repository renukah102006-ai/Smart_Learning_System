from dotenv import load_dotenv

load_dotenv()
import os
import sqlite3
import random

from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from database import create_database

from learning_algorithms import (
    analyze_learning,
    misconception_detection
)


app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")

if not app.secret_key:
    raise ValueError("FLASK_SECRET_KEY is missing from the .env file")


create_database()


# ==================================================
# DATABASE CONNECTION
# ==================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "smart_learning.db")


def get_db_connection():

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


# ==================================================
# HOME PAGE
# ==================================================

@app.route("/")
def home():

    return redirect(url_for("login"))


# ==================================================
# STUDENT REGISTRATION
# ==================================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]

        hashed_password = generate_password_hash(password)

        conn = get_db_connection()

        try:

            conn.execute(
                """
                INSERT INTO students (name, email, password)
                VALUES (?, ?, ?)
                """,
                (name, email, hashed_password)
            )

            conn.commit()

            flash("Registration successful! Please login.")

            return redirect(url_for("login"))

        except sqlite3.IntegrityError:

            flash("Email already registered.")

        finally:

            conn.close()

    return render_template("register.html")


# ==================================================
# STUDENT LOGIN
# ==================================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"]
        password = request.form["password"]

        conn = get_db_connection()

        try:

            student = conn.execute(
                "SELECT * FROM students WHERE email = ?",
                (email,)
            ).fetchone()

        finally:

            conn.close()

        if student:

            stored_password = student["password"]

            try:

                valid_password = check_password_hash(
                    stored_password,
                    password
                )

            except (ValueError, TypeError):

                valid_password = False

            # Support accounts created before password hashing
            if not valid_password and stored_password == password:

                valid_password = True

                conn = get_db_connection()

                try:

                    conn.execute(
                        """
                        UPDATE students
                        SET password = ?
                        WHERE id = ?
                        """,
                        (
                            generate_password_hash(password),
                            student["id"]
                        )
                    )

                    conn.commit()

                finally:

                    conn.close()

            if valid_password:

                session["student_id"] = student["id"]
                session["student_name"] = student["name"]

                return redirect(url_for("dashboard"))

        flash("Invalid email or password.")

    return render_template("login.html")


# ==================================================
# STUDENT DASHBOARD
# ==================================================

@app.route("/dashboard")
def dashboard():

    if "student_id" not in session:

        return redirect(url_for("login"))

    return render_template("dashboard.html")


# ==================================================
# LEARNING MATERIALS PAGE
# ==================================================

@app.route("/learning-materials")
def learning_materials():

    if "student_id" not in session:

        return redirect(url_for("login"))

    conn = get_db_connection()

    try:

        materials = conn.execute(
            """
            SELECT *
            FROM learning_materials
            ORDER BY id DESC
            """
        ).fetchall()

    finally:

        conn.close()

    return render_template(
        "learning_materials.html",
        materials=materials
    )


# ==================================================
# INDIVIDUAL STUDY MATERIAL PAGE
# ==================================================

@app.route("/material/<int:material_id>")
def material_detail(material_id):

    if "student_id" not in session:

        return redirect(url_for("login"))

    conn = get_db_connection()

    try:

        material = conn.execute(
            """
            SELECT *
            FROM learning_materials
            WHERE id = ?
            """,
            (material_id,)
        ).fetchone()

    finally:

        conn.close()

    if material is None:

        flash("Study material not found.")

        return redirect(url_for("learning_materials"))

    return render_template(
        "material_detail.html",
        material=material
    )


# ==================================================
# QUIZ SELECTION PAGE
# ==================================================

@app.route("/quizzes")
def quizzes():

    if "student_id" not in session:

        return redirect(url_for("login"))

    conn = get_db_connection()

    try:

        subjects = conn.execute(
            """
            SELECT DISTINCT subject
            FROM learning_materials
            ORDER BY subject
            """
        ).fetchall()

    finally:

        conn.close()

    subjects = [row["subject"] for row in subjects]

    return render_template(
        "quizzes.html",
        subjects=subjects
    )


# ==================================================
# START ADAPTIVE QUIZ
# ==================================================

@app.route("/start-quiz/<subject>")
def start_quiz(subject):

    if "student_id" not in session:

        return redirect(url_for("login"))

    student_id = session["student_id"]

    conn = get_db_connection()

    try:

        # ------------------------------------------
        # 1. GET ALL QUESTIONS FOR THE SUBJECT
        # ------------------------------------------

        all_questions = conn.execute(
            """
            SELECT *
            FROM quiz_questions
            WHERE subject = ?
            """,
            (subject,)
        ).fetchall()

        if len(all_questions) < 10:

            flash(
                "At least 10 questions are required for this quiz."
            )

            return redirect(url_for("quizzes"))

        # ------------------------------------------
        # 2. GET TOPIC-WISE PREVIOUS PERFORMANCE
        # ------------------------------------------

        performance = conn.execute(
            """
            SELECT
                r.topic,
                COUNT(*) AS attempted,
                SUM(r.is_correct) AS correct,
                SUM(
                    CASE
                        WHEN r.is_correct = 0 THEN 1
                        ELSE 0
                    END
                ) AS incorrect
            FROM quiz_responses r
            JOIN quiz_attempts a
                ON r.attempt_id = a.id
            WHERE a.student_id = ?
            AND a.subject = ?
            GROUP BY r.topic
            """,
            (student_id, subject)
        ).fetchall()

        # ------------------------------------------
        # 3. DETECT REPEATEDLY INCORRECT QUESTIONS
        # ------------------------------------------

        repeated_errors = conn.execute(
            """
            SELECT
                r.question_id,
                COUNT(*) AS error_count
            FROM quiz_responses r
            JOIN quiz_attempts a
                ON r.attempt_id = a.id
            WHERE a.student_id = ?
            AND a.subject = ?
            AND r.is_correct = 0
            GROUP BY r.question_id
            HAVING COUNT(*) >= 2
            """,
            (student_id, subject)
        ).fetchall()

    finally:

        conn.close()

    # ----------------------------------------------
    # 4. CALCULATE TOPIC-WISE ACCURACY
    # ----------------------------------------------

    topic_performance = {}

    for row in performance:

        attempted = row["attempted"]
        correct = row["correct"] or 0
        incorrect = row["incorrect"] or 0

        accuracy = (correct / attempted) * 100

        topic_performance[row["topic"]] = {
            "accuracy": accuracy,
            "incorrect": incorrect
        }

    # Store repeated-error question IDs
    repeated_question_ids = {
        row["question_id"]
        for row in repeated_errors
    }

    # ----------------------------------------------
    # 5. GROUP QUESTIONS BY TOPIC
    # ----------------------------------------------

    topic_questions = {}

    for question in all_questions:

        topic = question["topic"]

        if topic not in topic_questions:

            topic_questions[topic] = []

        topic_questions[topic].append(question)

    # ----------------------------------------------
    # 6. ASSIGN ADAPTIVE TOPIC PRIORITIES
    # ----------------------------------------------

    topic_priority = {}

    for topic, questions in topic_questions.items():

        performance_data = topic_performance.get(topic)

        if performance_data is None:

            priority = 2

        else:

            accuracy = performance_data["accuracy"]
            incorrect = performance_data["incorrect"]

            if accuracy < 60 and incorrect >= 2:

                priority = 5

            elif accuracy < 60:

                priority = 4

            elif accuracy < 80:

                priority = 3

            else:

                priority = 1

        # Increase priority for repeated question errors
        has_repeated_errors = any(
            question["id"] in repeated_question_ids
            for question in questions
        )

        if has_repeated_errors and priority < 5:

            priority += 1

        topic_priority[topic] = priority

    # ----------------------------------------------
    # 7. SELECT QUESTIONS BY SOURCE AND TOPIC
    # ----------------------------------------------

    def select_from_source(source, required_count):

        source_topic_questions = {}

        # Group questions by source and topic
        for question in all_questions:

            if question["source"] != source:
                continue

            topic = question["topic"]

            if topic not in source_topic_questions:

                source_topic_questions[topic] = []

            source_topic_questions[topic].append(question)

        # Shuffle questions and prioritize repeated mistakes
        for topic in source_topic_questions:

            random.shuffle(source_topic_questions[topic])

            source_topic_questions[topic].sort(
                key=lambda q: q["id"] in repeated_question_ids,
                reverse=True
            )

        selected = []

        # Weakest topics are selected first
        sorted_topics = sorted(
            source_topic_questions,
            key=lambda topic: topic_priority.get(topic, 2),
            reverse=True
        )

        # Round-robin selection across topics
        while len(selected) < required_count:

            added = False

            for topic in sorted_topics:

                if source_topic_questions[topic]:

                    selected.append(
                        source_topic_questions[topic].pop(0)
                    )

                    added = True

                    if len(selected) == required_count:
                        break

            if not added:
                break

        return selected

    # Select 5 AI-generated questions
    selected_questions = select_from_source("AI", 5)

    # Select 5 existing questions
    selected_questions.extend(
        select_from_source("existing", 5)
    )

    # ----------------------------------------------
    # 8. FILL REMAINING QUESTIONS IF NECESSARY
    # ----------------------------------------------

    if len(selected_questions) < 10:

        selected_ids = {
            question["id"]
            for question in selected_questions
        }

        remaining_questions = [
            question
            for question in all_questions
            if question["id"] not in selected_ids
        ]

        remaining_by_topic = {}

        for question in remaining_questions:

            topic = question["topic"]

            if topic not in remaining_by_topic:

                remaining_by_topic[topic] = []

            remaining_by_topic[topic].append(question)

        for topic in remaining_by_topic:

            random.shuffle(remaining_by_topic[topic])

            remaining_by_topic[topic].sort(
                key=lambda q: q["id"] in repeated_question_ids,
                reverse=True
            )

        sorted_topics = sorted(
            remaining_by_topic,
            key=lambda topic: topic_priority.get(topic, 2),
            reverse=True
        )

        while len(selected_questions) < 10:

            added = False

            for topic in sorted_topics:

                if remaining_by_topic[topic]:

                    selected_questions.append(
                        remaining_by_topic[topic].pop(0)
                    )

                    added = True

                    if len(selected_questions) == 10:
                        break

            if not added:
                break

    # Mix the final question order
    random.shuffle(selected_questions)

    # ----------------------------------------------
    # 9. VERIFY SELECTED QUESTIONS
    # ----------------------------------------------

    if len(selected_questions) < 10:

        flash(
            "Unable to generate a complete 10-question quiz."
        )

        return redirect(url_for("quizzes"))

    # ----------------------------------------------
    # 10. DEBUG QUESTION SOURCE SUMMARY
    # ----------------------------------------------

    print("\n========== SELECTED QUIZ QUESTIONS ==========")

    ai_count = 0
    existing_count = 0

    for index, question in enumerate(
        selected_questions,
        start=1
    ):

        source = question["source"]

        print(
            f"Question {index}",
            "| ID:", question["id"],
            "| Subject:", question["subject"],
            "| Topic:", question["topic"],
            "| Source:", source
        )

        if source == "AI":

            ai_count += 1

        elif source == "existing":

            existing_count += 1

    print("\n---------- QUESTION SOURCE SUMMARY ----------")
    print("Total selected questions:", len(selected_questions))
    print("AI-generated questions:", ai_count)
    print("Existing questions:", existing_count)
    print("=============================================\n")

    # ----------------------------------------------
    # 11. STORE SELECTED QUESTIONS IN SESSION
    # ----------------------------------------------

    session["active_quiz"] = {

        "subject": subject,

        "question_ids": [
            question["id"]
            for question in selected_questions
        ]

    }

    return render_template(
        "quiz.html",
        questions=selected_questions,
        subject=subject
    )


# ==================================================
# SUBMIT ADAPTIVE QUIZ AND SAVE PERFORMANCE
# ==================================================

@app.route("/submit-quiz", methods=["POST"])
def submit_quiz():

    if "student_id" not in session:

        return redirect(url_for("login"))

    student_id = session["student_id"]
    subject = request.form.get("subject")

    # ----------------------------------------------
    # 1. VERIFY ACTIVE QUIZ
    # ----------------------------------------------

    active_quiz = session.get("active_quiz")

    if (
        not active_quiz
        or active_quiz["subject"] != subject
    ):

        flash("Invalid or expired quiz. Please start again.")

        return redirect(url_for("quizzes"))

    question_ids = active_quiz["question_ids"]

    if not question_ids:

        flash("No questions found.")

        return redirect(url_for("quizzes"))

    conn = get_db_connection()

    try:

        # ------------------------------------------
        # 2. FETCH ONLY SELECTED QUESTIONS
        # ------------------------------------------

        placeholders = ",".join(
            "?" for _ in question_ids
        )

        questions = conn.execute(
            f"""
            SELECT *
            FROM quiz_questions
            WHERE subject = ?
            AND id IN ({placeholders})
            """,
            [subject] + question_ids
        ).fetchall()

        question_map = {
            question["id"]: question
            for question in questions
        }

        if len(question_map) != len(question_ids):

            flash("Quiz questions could not be verified.")

            return redirect(url_for("quizzes"))

        score = 0
        total = len(question_ids)
        results = []

        # ------------------------------------------
        # 3. CHECK ANSWERS
        # ------------------------------------------

        for question_id in question_ids:

            question = question_map[question_id]

            selected_answer = request.form.get(
                "answer_" + str(question_id)
            )

            correct_answer = question["correct_answer"]

            is_correct = selected_answer == correct_answer

            if is_correct:

                score += 1

            results.append({

                "question": question["question"],
                "selected_answer": selected_answer,
                "correct_answer": correct_answer,
                "is_correct": is_correct,
                "explanation": question["explanation"]

            })

        # ------------------------------------------
        # 4. CALCULATE ACCURACY
        # ------------------------------------------

        accuracy = round(
            (score / total) * 100,
            2
        )

        # ------------------------------------------
        # 5. SAVE QUIZ ATTEMPT
        # ------------------------------------------

        cursor = conn.execute(
            """
            INSERT INTO quiz_attempts
            (
                student_id,
                subject,
                score,
                total_questions,
                accuracy
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                student_id,
                subject,
                score,
                total,
                accuracy
            )
        )

        attempt_id = cursor.lastrowid

        # ------------------------------------------
        # 6. SAVE INDIVIDUAL RESPONSES
        # ------------------------------------------

        for question_id in question_ids:

            question = question_map[question_id]

            selected_answer = request.form.get(
                "answer_" + str(question_id)
            )

            correct_answer = question["correct_answer"]

            is_correct = selected_answer == correct_answer

            conn.execute(
                """
                INSERT INTO quiz_responses
                (
                    attempt_id,
                    question_id,
                    topic,
                    selected_answer,
                    correct_answer,
                    is_correct
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    attempt_id,
                    question_id,
                    question["topic"],
                    selected_answer,
                    correct_answer,
                    1 if is_correct else 0
                )
            )

        conn.commit()

        # Clear completed quiz
        session.pop("active_quiz", None)

    except Exception:

        conn.rollback()

        raise

    finally:

        conn.close()

    return render_template(
        "quiz_result.html",
        subject=subject,
        score=score,
        total=total,
        results=results
    )


# ==================================================
# MY PROGRESS - ADAPTIVE LEARNING ANALYSIS
# ==================================================

@app.route("/my-progress")
def my_progress():

    if "student_id" not in session:

        return redirect(url_for("login"))

    student_id = session["student_id"]
    conn = get_db_connection()

    try:

        # ==========================================
        # 1. GET TOPIC-WISE PERFORMANCE
        # ==========================================

        topic_results = conn.execute(
            """
            SELECT
                a.subject,
                COALESCE(
                    NULLIF(TRIM(r.topic), ''),
                    'Uncategorized'
                ) AS topic,
                COUNT(*) AS total_questions,
                SUM(r.is_correct) AS correct_answers,
                SUM(
                    CASE
                        WHEN r.is_correct = 0 THEN 1
                        ELSE 0
                    END
                ) AS incorrect_answers
            FROM quiz_responses r
            JOIN quiz_attempts a
                ON r.attempt_id = a.id
            WHERE a.student_id = ?
            GROUP BY a.subject, r.topic
            ORDER BY a.subject, r.topic
            """,
            (student_id,)
        ).fetchall()

        # ==========================================
        # 2. TOTAL QUIZ ATTEMPTS
        # ==========================================

        total_attempts = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM quiz_attempts
            WHERE student_id = ?
            """,
            (student_id,)
        ).fetchone()["total"]

        # Get quiz performance history for progress graph
        attempt_history = conn.execute(
            """
            SELECT subject, accuracy
            FROM quiz_attempts
            WHERE student_id = ?
            ORDER BY id ASC
            """,
            (student_id,)
        ).fetchall()

        # ==========================================
        # 3. INITIALIZE LEARNING ANALYSIS
        # ==========================================

        learning_analyses = {}
        misconception_results = {}

        subjects = sorted(set(
            row["subject"]
            for row in topic_results
        ))

        # ==========================================
        # 4. RUN ADAPTIVE LEARNING ALGORITHMS
        # ==========================================

        for subject in subjects:

            analysis = analyze_learning(
                conn,
                student_id,
                subject
            )

            learning_analyses[subject] = analysis

            misconception_results[subject] = (
                analysis.get("misconceptions", [])
            )

        # ==========================================
        # 5. TOPIC PERFORMANCE AND PERSONALIZATION
        # ==========================================

        topics = []
        recommendations = []

        total_questions = 0
        total_correct = 0

        for row in topic_results:

            subject = row["subject"]
            topic = row["topic"]

            attempted = row["total_questions"]
            correct = row["correct_answers"] or 0
            incorrect = row["incorrect_answers"] or 0

            accuracy = round(
                (correct / attempted) * 100,
                2
            ) if attempted else 0

            total_questions += attempted
            total_correct += correct

            # --------------------------------------
            # GET SUBJECT LEARNING ANALYSIS
            # --------------------------------------

            analysis = learning_analyses.get(
                subject,
                {}
            )

            mastery_data = analysis.get(
                "mastery_prediction",
                []
            )

            spaced_data = analysis.get(
                "spaced_repetition",
                []
            )

            # --------------------------------------
            # FIND TOPIC MASTERY
            # --------------------------------------

            mastery = next(
                (
                    item for item in mastery_data
                    if str(item["topic"]).casefold()
                    == str(topic).casefold()
                ),
                None
            )

            mastery_score = (
                mastery["predicted_mastery"]
                if mastery else None
            )

            mastery_status = (
                mastery["status"]
                if mastery else "Insufficient Data"
            )

            # --------------------------------------
            # FIND SPACED REPETITION STATUS
            # --------------------------------------

            review = next(
                (
                    item for item in spaced_data
                    if str(item["topic"]).casefold()
                    == str(topic).casefold()
                ),
                None
            )

            review_status = (
                review["status"]
                if review else "Not Available"
            )

            next_review = (
                review["next_review"]
                if review else None
            )

            # --------------------------------------
            # FIND TOPIC MISCONCEPTIONS
            # --------------------------------------

            topic_misconceptions = [
                item
                for item in misconception_results.get(
                    subject,
                    []
                )
                if str(item.get("topic", "")).casefold()
                == str(topic).casefold()
            ]

            concept_names = []

            for item in topic_misconceptions:

                if item.get("detection_type") == "same_concept":

                    concept_names.append(
                        item.get("concept", topic)
                    )

                elif item.get("related_concepts"):

                    concept_names.extend(
                        item["related_concepts"]
                    )

            concept_names = list(dict.fromkeys(
                concept_names
            ))

            # --------------------------------------
            # CLASSIFY PERFORMANCE
            # --------------------------------------

            if accuracy < 60:

                status = "Knowledge Gap"

            elif accuracy < 80:

                status = "Needs Practice"

            else:

                status = "Good Understanding"

            repeated_mistakes = incorrect >= 2

            topics.append({

                "subject": subject,
                "topic": topic,
                "accuracy": accuracy,
                "correct": correct,
                "total": attempted,
                "incorrect": incorrect,
                "status": status,
                "repeated_mistakes": repeated_mistakes,

                "mastery": mastery_score,
                "mastery_status": mastery_status,

                "review_status": review_status,
                "next_review": next_review,

                "misconceptions": concept_names

            })

            # ======================================
            # 6. GENERATE PERSONALIZED RECOMMENDATION
            # ======================================

            reasons = []

            priority = "Low"
            next_step = "Continue regular practice."

            # Accuracy-based recommendation

            if accuracy < 50:

                priority = "High"

                reasons.append(
                    "Very low topic accuracy."
                )

                next_step = (
                    "Revise the fundamentals and "
                    "practise basic questions."
                )

            elif accuracy < 60:

                priority = "High"

                reasons.append(
                    "Topic accuracy is below 60%."
                )

                next_step = (
                    "Revise the topic and practise "
                    "targeted questions."
                )

            elif accuracy < 80:

                priority = "Medium"

                reasons.append(
                    "Topic needs additional practice."
                )

                next_step = (
                    "Study the topic and solve "
                    "additional practice questions."
                )

            # Mastery-based recommendation

            if mastery_score is not None:

                if mastery_score < 50:

                    priority = "High"

                    reasons.append(
                        "Predicted mastery is below 50%."
                    )

                    next_step = (
                        "Revisit foundational concepts "
                        "before attempting advanced questions."
                    )

                elif mastery_score < 80:

                    reasons.append(
                        "Topic mastery is still developing."
                    )

            # Misconception-based recommendation

            if topic_misconceptions:

                priority = "High"

                reasons.append(
                    "Repeated concept-level mistakes detected."
                )

                next_step = (
                    "Revise the identified concepts and "
                    "practise targeted questions."
                )

            # Spaced repetition recommendation

            if review_status == "Review Due":

                if priority == "Low":

                    priority = "Medium"

                reasons.append(
                    "Scheduled revision is due."
                )

            # --------------------------------------
            # SAVE RECOMMENDATION
            # --------------------------------------

            if reasons:

                recommendations.append({

                    "subject": subject,
                    "topic": topic,
                    "accuracy": accuracy,

                    "priority": priority,

                    "reasons": reasons,

                    "next_step": next_step,

                    "mastery": mastery_score,

                    "mastery_status": mastery_status,

                    "review_status": review_status,

                    "next_review": next_review,

                    "misconceptions": concept_names

                })

        # ==========================================
        # 7. PRIORITIZE RECOMMENDATIONS
        # ==========================================

        priority_order = {
            "High": 0,
            "Medium": 1,
            "Low": 2
        }

        recommendations.sort(
            key=lambda item: (
                priority_order[item["priority"]],
                item["accuracy"]
            )
        )

        # ==========================================
        # 8. FETCH PERSONALIZED STUDY MATERIALS
        # ==========================================

        recommended_materials = []
        added_material_ids = set()

        for item in recommendations:

            materials = conn.execute(
                """
                SELECT
                    id,
                    subject,
                    topic,
                    title,
                    content,
                    pdf_file
                FROM learning_materials
                WHERE LOWER(TRIM(subject))
                    = LOWER(TRIM(?))
                AND LOWER(TRIM(topic))
                    = LOWER(TRIM(?))
                ORDER BY id DESC
                """,
                (
                    item["subject"],
                    item["topic"]
                )
            ).fetchall()

            for material in materials:

                if material["id"] in added_material_ids:

                    continue

                added_material_ids.add(
                    material["id"]
                )

                recommended_materials.append({

                    "id": material["id"],
                    "subject": material["subject"],
                    "topic": material["topic"],
                    "title": material["title"],
                    "content": material["content"],
                    "pdf_file": material["pdf_file"],

                    "priority": item["priority"],
                    "accuracy": item["accuracy"],
                    "reason": item["next_step"]

                })

        # ==========================================
        # 9. OVERALL PERFORMANCE
        # ==========================================

        overall_accuracy = (

            round(
                (total_correct / total_questions) * 100,
                2
            )

            if total_questions > 0 else 0

        )

    finally:

        conn.close()

    # ==========================================
    # 10. DISPLAY MY PROGRESS
    # ==========================================

    return render_template(
        "my_progress.html",

        topics=topics,

        recommendations=recommendations,

        recommended_materials=recommended_materials,

        total_attempts=total_attempts,

        overall_accuracy=overall_accuracy,

        total_correct=total_correct,

        total_questions=total_questions,

        attempt_history=attempt_history,

        learning_analyses=learning_analyses,

        misconception_results=misconception_results
    )


# ==================================================
# STUDENT LOGOUT
# ==================================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


# ==================================================
# RUN FLASK APPLICATION
# ==================================================

if __name__ == "__main__":

    app.run(debug=True)
