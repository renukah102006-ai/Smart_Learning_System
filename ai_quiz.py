
import os
import json
from dotenv import load_dotenv
from groq import Groq

# Load API key from .env
load_dotenv()

api_key = os.getenv("GROQ_API_KEY")

if not api_key:
    raise ValueError("GROQ_API_KEY not found in .env file")

client = Groq(api_key=api_key)


def generate_ai_quiz(topic, material_text=None, difficulty="Medium", num_questions=10):

    if material_text:
        source = f"""
        Generate questions using the following study material.
        Topic: {topic}
        Study Material:
        {material_text}
        """
    else:
        source = f"""
        Generate questions using your knowledge of this topic:
        {topic}
        """

    prompt = f"""
    You are an expert educational quiz generator.

    Generate exactly {num_questions} multiple-choice questions.

    {source}

    Difficulty: {difficulty}

    Requirements:
    1. Each question must have exactly four options.
    2. Only one option must be correct.
    3. Include the correct answer.
    4. Include a clear explanation.
    5. Avoid duplicate questions.
    6. Questions must be educational and factually accurate.

    Return ONLY valid JSON in this format:

    {{
        "questions": [
            {{
                "question": "Question text",
                "options": {{
                    "A": "Option A",
                    "B": "Option B",
                    "C": "Option C",
                    "D": "Option D"
                }},
                "correct_answer": "A",
                "explanation": "Explanation of the correct answer"
            }}
        ]
    }}
    """

    try:
        response = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {
                    "role": "system",
                    "content": "You generate accurate educational MCQs and valid JSON."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.4,
            max_completion_tokens=5000,
            response_format={"type": "json_object"}
        )

        result = response.choices[0].message.content

        quiz_data = json.loads(result)
        questions = quiz_data.get("questions", [])

        if len(questions) != num_questions:
            raise ValueError(
                f"Expected {num_questions} questions, received {len(questions)}"
            )

        for question in questions:
            if not all(key in question for key in [
                "question", "options", "correct_answer", "explanation"
            ]):
                raise ValueError("Invalid question structure")

            if set(question["options"].keys()) != {"A", "B", "C", "D"}:
                raise ValueError("Each question must have four options")

            if question["correct_answer"] not in ["A", "B", "C", "D"]:
                raise ValueError("Invalid correct answer")

        return questions

    except Exception as e:
        print("AI Quiz Generation Error:", str(e))
        raise
