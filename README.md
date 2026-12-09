
# AI MCQ Generator

An AI-powered web application that automatically generates multiple-choice questions from uploaded study materials using Large Language Models (LLMs).

Users can upload PDF, DOCX, and TXT documents, customize quiz settings, attempt generated quizzes, view their performance, and download question papers and answer keys.

## Features

### AI-Powered MCQ Generation
- Generate multiple-choice questions from uploaded documents.
- Powered by the OpenRouter API.
- Supports PDF, DOCX, and TXT formats.
- Smart document chunking for handling longer documents.
- Topic-based question generation.

### Customizable Quizzes
- Choose 5, 10, 15, or 20 questions.
- Select Easy, Medium, or Hard difficulty.
- Choose a quiz timer or no time limit.
- Navigate between questions.
- Track quiz completion using a progress bar.

### User Account Management
- Student registration and login.
- Secure password hashing.
- Profile management.
- Password updates.
- Session management.

### Quiz Management
- Save generated quizzes in SQLite.
- View quiz history.
- Retake previously generated quizzes.
- Server-side answer evaluation.
- Store quiz attempts and scores.

### Performance Analytics
- Total quiz attempts.
- Average score.
- Highest score.
- Correct answers.
- Recent quiz performance.

### Export Functionality
- Download question papers in PDF format.
- Download answer keys in PDF format.
- Export question papers as TXT.
- Export answer keys as TXT.

### Security Features
- CSRF token validation for protected operations.
- Login rate limiting.
- Password hashing.
- HTTP security headers.
- Content Security Policy.
- User-specific quiz and attempt access.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, Flask |
| Frontend | HTML, CSS, JavaScript |
| AI Integration | OpenRouter API |
| Database | SQLite |
| Document Processing | pdfplumber, python-docx |
| PDF Generation | FPDF |
| Authentication | Flask Sessions, Werkzeug |
| Environment Configuration | python-dotenv |

## Project Structure

```text
MCQ Generator using LLMs/
│
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       ├── script.js
│       ├── auth.js
│       ├── account.js
│       └── profile.js
│
├── templates/
│   ├── index.html
│   ├── auth.html
│   └── profile.html
│
├── app.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

The SQLite database and virtual environment are generated or maintained locally and should not be committed to GitHub.

## Installation and Setup

### 1. Clone the Repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
```

### 2. Open the Project Directory

```bash
cd "MCQ Generator using LLMs"
```

### 3. Create a Virtual Environment

```bash
python -m venv .venv
```

### 4. Install Dependencies

On Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 5. Configure Environment Variables

Create a `.env` file in the project root directory.

You can copy `.env.example` and edit it with your own credentials.

```env
OPENROUTER_API_KEY=your_openrouter_api_key
OPENROUTER_MODEL=openrouter/free

FLASK_SECRET_KEY=your_random_secret_key
FLASK_DEBUG=true
SESSION_COOKIE_SECURE=false
```

Obtain an API key from:

https://openrouter.ai/

Never upload your actual `.env` file or API keys to GitHub.

### 6. Run the Application

```powershell
.\.venv\Scripts\python.exe app.py
```

### 7. Open in Your Browser

```text
http://127.0.0.1:5000
```

Register an account and start generating quizzes.

## Database

The application uses SQLite to store:

- User accounts.
- Quiz history.
- Quiz attempts.
- Scores and performance information.
- Login rate-limiting records.

The database is initialized automatically when the application starts.

## Security Notes

- Keep API keys and secret keys private.
- Do not commit `.env` or local database files.
- Use HTTPS and secure session cookies when deployed.
- Disable Flask debug mode in production.
- Configure trusted proxy handling and appropriate production rate limiting before public deployment.

## Future Improvements

- Additional AI model support.
- Improved quiz personalization.
- More detailed performance charts.
- Cloud database integration.
- Public deployment.
- Responsive UI enhancements.

## Author

Developed as a full-stack AI-powered educational project using Python, Flask, JavaScript, and OpenRouter.

## License

This project is available for educational and personal development purposes.
