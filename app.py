"""Flask API that connects SmartLearn authentication, quizzes, and recommendations."""

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from werkzeug.exceptions import HTTPException
from pathlib import Path

try:
    from . import ai_model, auth, quiz
except ImportError:
    # Also allow running this file directly from the backend directory.
    import ai_model
    import auth
    import quiz


app = Flask(__name__)
# Allow the separately hosted frontend to call this JSON API.
CORS(app)

NOTES_FOLDER = Path(__file__).resolve().parent / "notes"
NOTES_BY_LANGUAGE = {
    "C": "c_detailed_notes.pdf",
    "C++": "cpp_detailed_notes.pdf",
    "Java": "java_detailed_notes.pdf",
    "Python": "python_detailed_notes.pdf",
}


def _json_body():
    """Return a JSON object body, or None for missing/malformed JSON."""
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else None


def _api_error(message, status_code):
    """Create a consistent JSON error response."""
    return jsonify({"success": False, "message": message}), status_code


def _positive_int(value):
    """Parse a positive integer while rejecting booleans and decimals."""
    if isinstance(value, bool):
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    if parsed <= 0 or (isinstance(value, float) and not value.is_integer()):
        return None
    if isinstance(value, str) and str(parsed) != value.strip():
        return None
    return parsed


@app.get("/api/health")
def health():
    """Confirm that the Flask backend is responding."""
    return jsonify({"success": True, "message": "SmartLearn backend is running."})


@app.get("/api/notes")
def notes():
    """Serve an existing course notes PDF for a supported language."""
    language = request.args.get("language", "")
    filename = NOTES_BY_LANGUAGE.get(language)
    if filename is None:
        return _api_error("Choose a supported programming language.", 400)
    if not (NOTES_FOLDER / filename).is_file():
        return _api_error("Notes are not available for this language.", 404)
    return send_from_directory(NOTES_FOLDER, filename, mimetype="application/pdf", as_attachment=False)


@app.post("/api/register")
def register():
    """Register an account and return only its public user fields."""
    body = _json_body()
    if body is None:
        return _api_error("A JSON object is required.", 400)
    if any(field not in body for field in ("name", "email", "password")):
        return _api_error("Name, email, and password are required.", 400)
    if any(not isinstance(body[field], str) for field in ("name", "email", "password")):
        return _api_error("Name, email, and password must be text.", 400)

    result = auth.register_user(body["name"], body["email"], body["password"])
    if result.get("success"):
        return jsonify(result), 201
    status = 409 if "already exists" in result.get("message", "") else 400
    return jsonify(result), status


@app.post("/api/login")
def login():
    """Log in and return safe user details only."""
    body = _json_body()
    if body is None:
        return _api_error("A JSON object is required.", 400)
    if "email" not in body or "password" not in body:
        return _api_error("Email and password are required.", 400)
    if not isinstance(body["email"], str) or not isinstance(body["password"], str):
        return _api_error("Email and password must be text.", 400)

    result = auth.login_user(body["email"], body["password"])
    return (jsonify(result), 200) if result.get("success") else (jsonify(result), 401)


@app.delete("/api/account")
def delete_account():
    """Permanently delete an account and its saved quiz results."""
    body = _json_body()
    if body is None:
        return _api_error("A JSON object is required.", 400)
    if any(field not in body for field in ("user_id", "email", "password")):
        return _api_error("user_id, email, and password are required.", 400)
    if not isinstance(body["email"], str) or not isinstance(body["password"], str):
        return _api_error("email and password must be text.", 400)
    user_id = _positive_int(body["user_id"])
    if user_id is None:
        return _api_error("user_id must be a positive whole number.", 400)

    result = auth.delete_user_account(user_id, body["email"], body["password"])
    if result.get("success"):
        return jsonify(result)
    status = 401 if result.get("message") == "Account details could not be verified." else 400
    return jsonify(result), status


@app.get("/api/questions")
def questions():
    """Return quiz questions without answers or explanations."""
    language = request.args.get("language")
    difficulty = request.args.get("difficulty")
    number_text = request.args.get("number_of_questions")
    if not language or not difficulty or number_text is None:
        return _api_error(
            "language, difficulty, and number_of_questions are required.", 400
        )
    number = _positive_int(number_text)
    if number is None:
        return _api_error("number_of_questions must be a positive whole number.", 400)

    result = quiz.get_quiz_questions(language, difficulty, number)
    if not result.get("success"):
        return jsonify(result), 400
    # Rebuild the question fields as a safety guard against accidental leaks.
    safe_questions = [
        {
            key: item.get(key)
            for key in (
                "question_id", "question", "option_a", "option_b", "option_c",
                "option_d", "topic",
            )
        }
        for item in result.get("questions", [])
    ]
    return jsonify({"success": True, "message": result.get("message"), "questions": safe_questions})


@app.post("/api/check-answer")
def check_answer():
    """Check one answer and reveal the correct option after submission."""
    body = _json_body()
    if body is None:
        return _api_error("A JSON object is required.", 400)
    if "question_id" not in body or "selected_option" not in body:
        return _api_error("question_id and selected_option are required.", 400)
    question_id = _positive_int(body["question_id"])
    if question_id is None:
        return _api_error("question_id must be a positive whole number.", 400)
    if not isinstance(body["selected_option"], str):
        return _api_error("selected_option must be A, B, C, or D.", 400)

    result = quiz.check_answer(question_id, body["selected_option"])
    if not result.get("success"):
        status = 404 if result.get("message") == "Question not found." else 400
        return jsonify(result), status
    return jsonify(result)


@app.post("/api/submit-quiz")
def submit_quiz():
    """Verify submitted choices on the server, calculate, and save the result."""
    body = _json_body()
    if body is None:
        return _api_error("A JSON object is required.", 400)
    required = ("user_id", "language", "difficulty", "submitted_answers")
    if any(field not in body for field in required):
        return _api_error(
            "user_id, language, difficulty, and submitted_answers are required.", 400
        )

    user_id = _positive_int(body["user_id"])
    if user_id is None:
        return _api_error("user_id must be a positive whole number.", 400)
    if not isinstance(body["language"], str) or not isinstance(body["difficulty"], str):
        return _api_error("language and difficulty must be text.", 400)
    if not isinstance(body["submitted_answers"], list):
        return _api_error("submitted_answers must be a list.", 400)

    # Reject legacy/extra client fields before calling the quiz helper.
    for answer in body["submitted_answers"]:
        if not isinstance(answer, dict) or set(answer) != {"question_id", "selected_option"}:
            return _api_error(
                "Each answer must contain only question_id and selected_option.", 400
            )
    if not body["submitted_answers"]:
        return _api_error("Submit at least one answer to save a quiz result.", 400)

    score_result = quiz.calculate_score(body["submitted_answers"])
    if not score_result.get("success"):
        return jsonify(score_result), 400

    save_result = quiz.save_quiz_result(
        user_id,
        body["language"],
        body["difficulty"],
        score_result["total_questions"],
        score_result["correct_answers"],
        score_result["percentage_score"],
    )
    if not save_result.get("success"):
        status = 404 if save_result.get("message") == "User not found." else 400
        return jsonify(save_result), status

    return jsonify(
        {
            "success": True,
            "message": "Quiz submitted and result saved.",
            "total_questions": score_result["total_questions"],
            "correct_answers": score_result["correct_answers"],
            "incorrect_answers": score_result["incorrect_answers"],
            "percentage_score": score_result["percentage_score"],
            "result_id": save_result.get("result_id"),
        }
    ), 201


@app.get("/api/recommend-difficulty")
def recommend_difficulty():
    """Return the ML difficulty recommendation for a user and language."""
    user_id_text = request.args.get("user_id")
    language = request.args.get("language")
    if user_id_text is None or not language:
        return _api_error("user_id and language are required.", 400)
    user_id = _positive_int(user_id_text)
    if user_id is None:
        return _api_error("user_id must be a positive whole number.", 400)

    result = ai_model.recommend_difficulty(user_id, language)
    if not result.get("success"):
        status = 404 if result.get("message") == "User not found." else 400
        return jsonify(result), status
    return jsonify(result)


@app.errorhandler(HTTPException)
def handle_http_error(error):
    """Return Flask routing and method errors in the same JSON format."""
    return _api_error(error.description, error.code or 500)


@app.errorhandler(Exception)
def handle_unexpected_error(_error):
    """Hide internal exception details from API callers."""
    return _api_error("An internal server error occurred.", 500)


if __name__ == "__main__":
    # Run with: python app.py (from backend) or python -m backend.app (from root).
    app.run(host="0.0.0.0", port=5000, debug=False)
