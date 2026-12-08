# Smart Learning System

An AI-powered adaptive learning platform that helps students learn more effectively through personalized quizzes, learning analytics, and recommended study resources.

## Features

- **AI-Generated Questions:** Generate multiple-choice questions using Groq AI.
- **Adaptive Quizzes:** Select questions using the learner's previous performance and available question bank.
- **Bayesian Knowledge Tracing (BKT):** Estimate a student's knowledge mastery for different concepts.
- **Misconception Detection:** Identify concepts where students repeatedly make mistakes.
- **Spaced Repetition:** Support revision by identifying concepts that need further practice.
- **Personalized Recommendations:** Recommend learning resources based on performance and knowledge gaps.
- **Progress Dashboard:** Display quiz performance and learning progress through graphs.
- **Question Bank:** Combine AI-generated and existing questions.

## Technologies Used

| Category | Technologies |
|---|---|
| Backend | Python, Flask |
| Frontend | HTML, CSS, JavaScript, Bootstrap |
| Database | SQLite |
| AI Integration | Groq API |
| Machine Learning | Bayesian Knowledge Tracing and adaptive learning logic |
| Data Visualization | Chart.js |
| Version Control | Git and GitHub |

## Learning Algorithms

### 1. Bayesian Knowledge Tracing (BKT)
Estimates the probability that a student has mastered a particular concept based on their quiz responses.

### 2. Misconception Detection
Analyzes incorrect answers to identify concepts that students may not understand correctly.

### 3. Adaptive Question Selection
Uses learning performance and concept-level information to select relevant questions for subsequent quizzes.

### 4. Spaced Repetition
Supports revision of concepts that require additional practice.

### 5. Personalized Resource Recommendation
Identifies learning gaps and recommends relevant study materials.

## Project Structure

```text
Smart_Learning_System/
│
├── app.py
├── database.py
├── setup_database.py
├── learning_algorithms.py
├── ai_quiz.py
├── generate_questions.py
├── tag_existing_questions.py
├── seed_data.json
├── requirements.txt
├── .env.example
├── .gitignore
│
├── templates/
│
└── static/
```

## Installation and Setup

### 1. Clone the repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd Smart_Learning_System
```

### 2. Create a virtual environment

```bash
python -m venv venv
```

### 3. Activate the virtual environment

For Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

If PowerShell blocks activation:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure environment variables

Create a local `.env` file from the example:

```powershell
Copy-Item .env.example .env
```

Open `.env` and configure:

```env
GROQ_API_KEY=your_own_groq_api_key
FLASK_SECRET_KEY=your_own_random_secret_key
```

Use your own credentials. Never publish the `.env` file.

The Groq API key is required for the separate AI question-generation scripts. The Flask application requires a configured secret key.

### 6. Initialize the database

```bash
python setup_database.py
```

This creates the SQLite database and imports the educational question bank and learning materials from `seed_data.json`.

The seed file contains educational content, not the original developer's student accounts or quiz history.

### 7. Run the application

```bash
python app.py
```

Open the application in your browser:

http://127.0.0.1:5000

Register a student account to start using the platform.

## AI Question Generation

The project includes Groq-powered scripts for generating questions and assigning concept tags.

Configure your `GROQ_API_KEY` in `.env` before running these scripts.

## Database

The project uses SQLite to store:

- Student accounts
- Quiz questions
- Learning materials
- Quiz attempts
- Individual quiz responses

Each new installation creates its own database locally.

## Security Notes

- API keys and secret values are stored in environment variables.
- `.env` files are excluded from Git.
- SQLite database files and local backups are excluded from Git.
- Each user should create their own environment configuration.

## Future Enhancements

- More detailed learner performance analytics.
- Improved concept dependency mapping.
- Personalized learning paths.
- Additional AI-generated learning resources.
- Enhanced adaptive assessment strategies.

---

Developed as an adaptive learning platform using AI and learning analytics.
