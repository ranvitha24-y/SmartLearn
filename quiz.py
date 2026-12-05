"""Question selection, answer checking, scoring, and result storage."""

import random
import sqlite3

try:
    # Package import, for example: from backend import quiz
    from . import database
except ImportError:
    # Direct import when Python is run from inside the backend folder.
    import database


SUPPORTED_LANGUAGES = ("C", "C++", "Java", "Python")
SUPPORTED_DIFFICULTIES = ("Easy", "Medium", "Hard")
VALID_OPTIONS = ("A", "B", "C", "D")


def _result(success, message, **details):
    """Build a predictable response for callers of this module."""
    response = {"success": success, "message": message}
    response.update(details)
    return response


def get_quiz_questions(language, difficulty, number_of_questions):
    """Return a random set of questions without answer or explanation fields."""
    if not isinstance(language, str) or language.strip() not in SUPPORTED_LANGUAGES:
        return _result(False, "Unsupported programming language.", questions=[])
    if not isinstance(difficulty, str) or difficulty.strip().title() not in SUPPORTED_DIFFICULTIES:
        return _result(False, "Unsupported difficulty level.", questions=[])
    if isinstance(number_of_questions, bool) or not isinstance(number_of_questions, int) or number_of_questions <= 0:
        return _result(False, "Number of questions must be a positive whole number.", questions=[])

    language = language.strip()
    difficulty = difficulty.strip().title()
    connection = database.get_connection()
    try:
        rows = connection.execute(
            """SELECT question_id, question, option_a, option_b, option_c,
                      option_d, topic
               FROM Questions WHERE language = ? AND difficulty = ?""",
            (language, difficulty),
        ).fetchall()
        # Sampling in Python avoids database-specific random ordering syntax.
        selected = random.sample(rows, min(number_of_questions, len(rows)))
        questions = [
            {
                "question_id": row["question_id"],
                "question": row["question"],
                "option_a": row["option_a"],
                "option_b": row["option_b"],
                "option_c": row["option_c"],
                "option_d": row["option_d"],
                "topic": row["topic"],
            }
            for row in selected
        ]
        return _result(True, "Questions retrieved successfully.", questions=questions)
    except sqlite3.Error:
        return _result(False, "Could not retrieve quiz questions.", questions=[])
    finally:
        connection.close()


def check_answer(question_id, selected_option):
    """Check A-D and reveal the answer and explanation only after submission."""
    if isinstance(question_id, bool) or not isinstance(question_id, int) or question_id <= 0:
        return _result(False, "Question ID must be a positive whole number.")
    if not isinstance(selected_option, str) or selected_option.strip().upper() not in VALID_OPTIONS:
        return _result(False, "Selected option must be A, B, C, or D.")

    connection = database.get_connection()
    try:
        row = connection.execute(
            "SELECT correct_option, correct_answer, explanation FROM Questions WHERE question_id = ?",
            (question_id,),
        ).fetchone()
        if row is None:
            return _result(False, "Question not found.")
        correct_option = (row["correct_option"] or "").strip().upper()
        if correct_option not in VALID_OPTIONS:
            return _result(False, "This question does not have a valid stored answer.")
        return _result(
            True,
            "Answer checked.",
            is_correct=selected_option.strip().upper() == correct_option,
            correct_answer=correct_option,
            explanation=row["explanation"],
        )
    except sqlite3.Error:
        return _result(False, "Could not check the answer.")
    finally:
        connection.close()


def calculate_score(submitted_answers):
    """Score submitted question IDs and options against the database answers."""
    if isinstance(submitted_answers, (str, bytes, dict)) or submitted_answers is None:
        return _result(False, "Submitted answers must be a list of answer records.")
    try:
        answer_list = list(submitted_answers)
    except TypeError:
        return _result(False, "Submitted answers must be a list of answer records.")

    normalized = []
    seen_ids = set()
    for item in answer_list:
        if not isinstance(item, dict):
            return _result(False, "Each submitted answer must be a dictionary.")
        if set(item) != {"question_id", "selected_option"}:
            return _result(
                False,
                "Each answer must contain only question_id and selected_option.",
            )
        question_id = item.get("question_id")
        option = item.get("selected_option")
        if isinstance(question_id, bool) or not isinstance(question_id, int) or question_id <= 0:
            return _result(False, "Each answer needs a positive question ID.")
        if not isinstance(option, str) or option.strip().upper() not in VALID_OPTIONS:
            return _result(False, "Each selected option must be A, B, C, or D.")
        if question_id in seen_ids:
            return _result(False, "A question may only be submitted once.")
        seen_ids.add(question_id)
        normalized.append((question_id, option.strip().upper()))

    correct = 0
    if normalized:
        connection = database.get_connection()
        try:
            for question_id, option in normalized:
                row = connection.execute(
                    "SELECT correct_option FROM Questions WHERE question_id = ?", (question_id,)
                ).fetchone()
                if row is None:
                    return _result(False, "A submitted question was not found.")
                if option == (row["correct_option"] or "").strip().upper():
                    correct += 1
        except sqlite3.Error:
            return _result(False, "Could not calculate the score.")
        finally:
            connection.close()

    total = len(normalized)
    incorrect = total - correct
    percentage = round((correct / total) * 100, 2) if total else 0.0
    return _result(
        True, "Score calculated.", total_questions=total,
        correct_answers=correct, incorrect_answers=incorrect,
        percentage_score=percentage,
    )


def save_quiz_result(user_id, language, difficulty, total_questions, correct_answers, score):
    """Save valid aggregate results using the existing Quiz Results schema."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return _result(False, "A valid user ID is required.")
    if not isinstance(language, str) or language.strip() not in SUPPORTED_LANGUAGES:
        return _result(False, "Unsupported programming language.")
    if not isinstance(difficulty, str) or difficulty.strip().title() not in SUPPORTED_DIFFICULTIES:
        return _result(False, "Unsupported difficulty level.")
    if (isinstance(total_questions, bool) or not isinstance(total_questions, int)
            or total_questions <= 0):
        return _result(False, "Total questions must be a positive whole number.")
    if (isinstance(correct_answers, bool) or not isinstance(correct_answers, int)
            or not 0 <= correct_answers <= total_questions):
        return _result(False, "Correct answers must be between zero and total questions.")
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        return _result(False, "Score must be a number from 0 to 100.")
    expected_score = round((correct_answers / total_questions) * 100, 2)
    if not 0 <= score <= 100 or abs(float(score) - expected_score) > 0.01:
        return _result(False, "Score does not match the submitted answer totals.")

    connection = database.get_connection()
    try:
        user = connection.execute(
            "SELECT user_id FROM Users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if user is None:
            return _result(False, "User not found.")
        cursor = connection.execute(
            'INSERT INTO "Quiz Results" '
            '(user_id, language, difficulty, total_questions, correct_answers, score) '
            'VALUES (?, ?, ?, ?, ?, ?)',
            (user_id, language.strip(), difficulty.strip().title(),
             total_questions, correct_answers, expected_score),
        )
        connection.commit()
        return _result(True, "Quiz result saved.", result_id=cursor.lastrowid)
    except sqlite3.Error:
        connection.rollback()
        return _result(False, "Could not save the quiz result.")
    finally:
        connection.close()
