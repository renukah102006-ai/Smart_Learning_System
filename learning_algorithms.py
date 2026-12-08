
import sqlite3
from datetime import datetime, timedelta


# -------------------------------------------------
# 1. GET STUDENT LEARNING HISTORY
# -------------------------------------------------

def get_learning_history(conn, student_id, subject):

    return conn.execute("""
        SELECT
            r.question_id,
            r.topic,
            r.is_correct,
            a.attempted_at
        FROM quiz_responses r
        JOIN quiz_attempts a
            ON r.attempt_id = a.id
        WHERE a.student_id = ?
        AND a.subject = ?
        ORDER BY a.attempted_at, r.id
    """, (student_id, subject)).fetchall()


# -------------------------------------------------
# 2. KNOWLEDGE TRACING - BKT
# -------------------------------------------------

def knowledge_tracing(history):

    topics = {}

    # Bayesian Knowledge Tracing parameters
    p_init = 0.30
    p_learn = 0.20
    p_guess = 0.20
    p_slip = 0.10

    for response in history:

        topic = response["topic"]
        correct = response["is_correct"]

        if topic not in topics:
            topics[topic] = {
                "mastery": p_init,
                "attempts": 0
            }

        p = topics[topic]["mastery"]

        if correct:
            posterior = (
                p * (1 - p_slip)
            ) / (
                p * (1 - p_slip) +
                (1 - p) * p_guess
            )
        else:
            posterior = (
                p * p_slip
            ) / (
                p * p_slip +
                (1 - p) * (1 - p_guess)
            )

        updated_mastery = (
            posterior +
            (1 - posterior) * p_learn
        )

        topics[topic]["mastery"] = updated_mastery
        topics[topic]["attempts"] += 1

    return topics


# -------------------------------------------------
# 3. SPACED REPETITION
# -------------------------------------------------

def spaced_repetition(history):

    topic_data = {}

    for response in history:

        topic = response["topic"]

        if topic not in topic_data:
            topic_data[topic] = {
                "correct": 0,
                "attempts": 0,
                "last_attempt": response["attempted_at"]
            }

        topic_data[topic]["attempts"] += 1
        topic_data[topic]["correct"] += response["is_correct"]
        topic_data[topic]["last_attempt"] = response["attempted_at"]

    recommendations = []

    for topic, data in topic_data.items():

        accuracy = (
            data["correct"] / data["attempts"]
        ) * 100

        if accuracy < 50:
            interval = 1
        elif accuracy < 80:
            interval = 3
        else:
            interval = 7

        try:
            last_date = datetime.fromisoformat(
                data["last_attempt"]
            )
        except (ValueError, TypeError):
            continue

        next_review = last_date + timedelta(days=interval)

        recommendations.append({
            "topic": topic,
            "accuracy": round(accuracy, 2),
            "interval_days": interval,
            "next_review": next_review.strftime("%Y-%m-%d"),
            "status": (
                "Review Due"
                if datetime.now() >= next_review
                else "Upcoming"
            )
        })

    return recommendations


# -------------------------------------------------
# 4. MISCONCEPTION DETECTION
# -------------------------------------------------


# -------------------------------------------------
# 4. CONCEPT-BASED MISCONCEPTION DETECTION
# -------------------------------------------------



def misconception_detection(conn, student_id, subject):

    import json

    # Fetch all incorrect responses for this student and subject.
    rows = conn.execute("""
        SELECT
            r.question_id,
            r.topic,
            r.selected_answer,
            r.correct_answer,
            r.attempt_id,
            q.question,
            q.option_a,
            q.option_b,
            q.option_c,
            q.option_d,
            q.concept,
            q.source

        FROM quiz_responses r

        JOIN quiz_attempts a
            ON r.attempt_id = a.id

        JOIN quiz_questions q
            ON r.question_id = q.id

        WHERE a.student_id = ?
          AND a.subject = ?
          AND r.is_correct = 0

        ORDER BY r.attempt_id, r.question_id

    """, (student_id, subject)).fetchall()

    concept_errors = {}
    topic_errors = {}

    # Convert concept data into individual concept tags.
    def extract_concepts(raw_concept, topic):

        tags = []

        if raw_concept:

            try:
                parsed = json.loads(raw_concept)

                if isinstance(parsed, list):
                    tags = parsed

                elif isinstance(parsed, str):
                    tags = [parsed]

                else:
                    tags = [str(raw_concept)]

            except (json.JSONDecodeError, TypeError):
                tags = [str(raw_concept)]

        # Remove empty values and duplicate tags.
        clean_tags = []
        seen = set()

        for tag in tags:

            if not isinstance(tag, str):
                continue

            tag = tag.strip()

            if not tag:
                continue

            key = tag.casefold()

            if key not in seen:
                clean_tags.append(tag)
                seen.add(key)

        # Use topic when concept information is unavailable.
        if not clean_tags:
            clean_tags = ["Topic: " + str(topic or "Uncategorized")]

        return clean_tags

    # Safely retrieve selected and correct option text.
    def get_option_text(row, answer):

        if answer in ("A", "B", "C", "D"):
            return row["option_" + answer.lower()]

        return None

    # Process every incorrect response.
    for row in rows:

        topic_name = str(row["topic"] or "Uncategorized").strip()

        tags = extract_concepts(
            row["concept"],
            topic_name
        )

        selected_answer = row["selected_answer"]
        correct_answer = row["correct_answer"]

        selected_option = get_option_text(
            row, selected_answer
        )

        correct_option = get_option_text(
            row, correct_answer
        )

        # Store complete response information.
        question_data = {

            "question_id": row["question_id"],
            "question": row["question"],
            "selected_answer": selected_answer,
            "selected_option": selected_option,
            "correct_answer": correct_answer,
            "correct_option": correct_option,
            "attempt_id": row["attempt_id"],
            "source": row["source"],
            "concept_tags": tags

        }

        # ---------------------------------------
        # LEVEL 1: SAME-CONCEPT DETECTION
        # ---------------------------------------

        for tag in tags:

            concept_key = tag.casefold()

            if concept_key not in concept_errors:

                concept_errors[concept_key] = {

                    "concept": tag,
                    "topic": topic_name,
                    "error_count": 0,
                    "attempt_ids": set(),
                    "affected_questions": []

                }

            group = concept_errors[concept_key]

            group["error_count"] += 1

            group["attempt_ids"].add(
                row["attempt_id"]
            )

            group["affected_questions"].append(
                question_data
            )

        # ---------------------------------------
        # LEVEL 2: RELATED-TOPIC DETECTION
        # ---------------------------------------

        topic_key = topic_name.casefold()

        if topic_key not in topic_errors:

            topic_errors[topic_key] = {

                "topic": topic_name,
                "error_count": 0,
                "attempt_ids": set(),
                "question_ids": set(),
                "concepts": {},
                "affected_questions": []

            }

        topic_group = topic_errors[topic_key]

        # Count each incorrect response once per topic.
        topic_group["error_count"] += 1

        topic_group["attempt_ids"].add(
            row["attempt_id"]
        )

        topic_group["question_ids"].add(
            row["question_id"]
        )

        # Store individual concepts belonging to this topic.
        for tag in tags:

            topic_group["concepts"][tag.casefold()] = tag

        topic_group["affected_questions"].append(
            question_data
        )

    # ---------------------------------------
    # BUILD MISCONCEPTION RESULTS
    # ---------------------------------------

    misconceptions = []

    # LEVEL 1: Repeated errors in the same concept.
    for group in concept_errors.values():

        if group["error_count"] < 2:
            continue

        affected_question_ids = {
            q["question_id"]
            for q in group["affected_questions"]
        }

        first_question = group["affected_questions"][0]

        misconceptions.append({

            "detection_type": "same_concept",

            "concept": group["concept"],

            "topic": group["topic"],

            "repeated_errors": group["error_count"],

            "error_count": group["error_count"],

            "repeated_attempts": len(group["attempt_ids"]),

            "question_count": len(affected_question_ids),

            "affected_questions": group["affected_questions"],

            # Backward-compatible fields.
            "question_id": first_question["question_id"],

            "question": first_question["question"],

            "selected_answer": first_question["selected_answer"],

            "selected_option": first_question["selected_option"],

            "correct_answer": first_question["correct_answer"],

            "correct_option": first_question["correct_option"],

            "recommendation": (
                "Repeated errors detected in "
                + group["concept"]
                + ". Revise this concept and practise targeted questions."
            )

        })

    # LEVEL 2: Errors across related concepts in the same topic.
    for group in topic_errors.values():

        # Require at least two incorrect responses.
        if group["error_count"] < 2:
            continue

        # Require multiple distinct questions.
        if len(group["question_ids"]) < 2:
            continue

        # Require multiple distinct concepts.
        if len(group["concepts"]) < 2:
            continue

        first_question = group["affected_questions"][0]

        related_concepts = list(
            group["concepts"].values()
        )

        misconceptions.append({

            "detection_type": "related_topic",

            "concept": "Topic: " + group["topic"],

            "topic": group["topic"],

            "related_concepts": related_concepts,

            "repeated_errors": group["error_count"],

            "error_count": group["error_count"],

            "repeated_attempts": len(group["attempt_ids"]),

            "question_count": len(group["question_ids"]),

            "affected_questions": group["affected_questions"],

            # Backward-compatible fields.
            "question_id": first_question["question_id"],

            "question": first_question["question"],

            "selected_answer": first_question["selected_answer"],

            "selected_option": first_question["selected_option"],

            "correct_answer": first_question["correct_answer"],

            "correct_option": first_question["correct_option"],

            "recommendation": (
                "Repeated errors detected across related concepts in "
                + group["topic"]
                + ". Revise the topic and practise questions covering "
                + ", ".join(related_concepts)
                + "."
            )

        })

    # Sort results by highest error count.
    misconceptions.sort(
        key=lambda item: (
            item["error_count"],
            item["question_count"]
        ),
        reverse=True
    )

    return misconceptions

# -------------------------------------------------
# 5. PREREQUISITE RECOMMENDATION
# -------------------------------------------------

def prerequisite_recommendation(accuracy):

    prerequisites = {
        "Complexity": ["Basics"],
        "Searching": ["Basics"],
        "Sorting": ["Basics", "Complexity"],
        "Linked List": ["Basics"],
        "Stack": ["Basics"],
        "Queue": ["Basics"],
        "Trees": ["Basics", "Linked List"],
        "Graphs": ["Basics", "Trees"]
    }

    recommendations = []

    for topic, required_topics in prerequisites.items():

        for required in required_topics:

            prerequisite_accuracy = accuracy.get(required)

            if prerequisite_accuracy is not None:

                if prerequisite_accuracy < 80:
                    recommendations.append({
                        "topic": topic,
                        "prerequisite": required,
                        "recommendation": (
                            "Study the prerequisite before "
                            "continuing with this topic"
                        )
                    })

    return recommendations


# -------------------------------------------------
# 6. MASTERY PREDICTION
# -------------------------------------------------

def mastery_prediction(history, bkt_results):

    topic_data = {}

    for response in history:

        topic = response["topic"]

        if topic not in topic_data:
            topic_data[topic] = {
                "correct": 0,
                "attempts": 0
            }

        topic_data[topic]["attempts"] += 1
        topic_data[topic]["correct"] += response["is_correct"]

    predictions = []

    for topic, data in topic_data.items():

        accuracy = (
            data["correct"] / data["attempts"]
        )

        bkt_mastery = bkt_results[topic]["mastery"]

        predicted_mastery = (
            0.60 * bkt_mastery +
            0.40 * accuracy
        )

        if data["attempts"] < 3:
            status = "Insufficient Data"
        elif predicted_mastery >= 0.80:
            status = "Mastered"
        elif predicted_mastery >= 0.50:
            status = "Developing"
        else:
            status = "Needs Improvement"

        predictions.append({
            "topic": topic,
            "predicted_mastery": round(
                predicted_mastery * 100, 2
            ),
            "status": status,
            "attempts": data["attempts"]
        })

    return predictions


# -------------------------------------------------
# COMPLETE LEARNING ANALYSIS
# -------------------------------------------------

def analyze_learning(conn, student_id, subject):

    history = get_learning_history(
        conn, student_id, subject
    )

    bkt = knowledge_tracing(history)

    accuracy = {}

    for topic, data in bkt.items():

        topic_responses = [
            r for r in history if r["topic"] == topic
        ]

        accuracy[topic] = (
            sum(r["is_correct"] for r in topic_responses)
            / len(topic_responses)
        ) * 100

    return {
        "knowledge_tracing": bkt,
        "spaced_repetition": spaced_repetition(history),
        "misconceptions": misconception_detection(
            conn, student_id, subject
        ),
        "prerequisites": prerequisite_recommendation(
            accuracy
        ),
        "mastery_prediction": mastery_prediction(
            history, bkt
        )
    }
