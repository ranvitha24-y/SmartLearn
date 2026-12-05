"""Prototype Decision Tree for recommending a student's next quiz difficulty.

The current database has no validated progression labels, so training uses a
small, clearly separate synthetic example set. Replace it with validated real
student progression data before relying on recommendations in production.
"""

import sqlite3
from pathlib import Path

import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.tree import DecisionTreeClassifier

try:
    from . import database
except ImportError:
    import database


SUPPORTED_LANGUAGES = ("C", "C++", "Java", "Python")
DIFFICULTY_LEVELS = ("Easy", "Medium", "Hard")
MODEL_PATH = Path(__file__).resolve().parent / "models" / "difficulty_model.joblib"
FEATURE_COLUMNS = ("previous_score", "previous_difficulty", "language")


def _response(success, message, **details):
    """Build a consistent response for the app or a beginner-friendly script."""
    response = {"success": success, "message": message}
    response.update(details)
    return response


def _make_training_data():
    """Create separate prototype examples with sensible progression patterns.

    Weak results suggest Easy, middle results suggest practicing the current
    level or moving to Medium, and strong results can lead to Hard. The same
    score patterns are represented for each language and previous difficulty.
    These examples are not taken from users or the Quiz Results table.
    """
    examples = []
    target_difficulty = []
    sample_scores = (20, 40, 55, 65, 75, 82, 90, 100)

    for language in SUPPORTED_LANGUAGES:
        for previous in DIFFICULTY_LEVELS:
            for score in sample_scores:
                if score < 50:
                    target = "Easy"
                elif score < 70:
                    target = "Easy" if previous == "Easy" else "Medium"
                elif score < 85:
                    target = "Medium" if previous != "Hard" else "Hard"
                else:
                    target = "Medium" if previous == "Easy" else "Hard"

                examples.append(
                    {
                        "previous_score": score,
                        "previous_difficulty": previous,
                        "language": language,
                    }
                )
                target_difficulty.append(target)

    return pd.DataFrame(examples, columns=FEATURE_COLUMNS), target_difficulty


def _build_model():
    """Train a reproducible Decision Tree using the synthetic examples."""
    features, labels = _make_training_data()
    preprocessing = ColumnTransformer(
        transformers=[
            ("categories", OneHotEncoder(handle_unknown="ignore"),
             ["previous_difficulty", "language"]),
            ("score", "passthrough", ["previous_score"]),
        ]
    )
    model = Pipeline(
        steps=[
            ("preprocessing", preprocessing),
            ("classifier", DecisionTreeClassifier(random_state=42, max_depth=5)),
        ]
    )
    model.fit(features, labels)
    return model, len(features)


def train_model(model_path=None):
    """Train and save the initial model, returning its file path and sample count.

    An optional path makes it possible to test model saving without creating
    or changing files in the project's models folder.
    """
    path = Path(model_path) if model_path is not None else MODEL_PATH
    try:
        model, sample_count = _build_model()
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(model, path)
        return _response(
            True,
            "Prototype model trained and saved using synthetic examples.",
            model_path=str(path),
            training_examples=sample_count,
        )
    except Exception:
        # Keep an unavailable ML dependency or file system from crashing the app.
        return _response(False, "Could not train or save the recommendation model.")


def recommend_difficulty(user_id, language):
    """Recommend a quiz level from the student's latest result in a language."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return _response(False, "A valid positive user ID is required.")
    if not isinstance(language, str) or language.strip() not in SUPPORTED_LANGUAGES:
        return _response(False, "Unsupported programming language.")
    language = language.strip()

    connection = None
    try:
        connection = database.get_connection()
        user = connection.execute(
            "SELECT user_id FROM Users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if user is None:
            return _response(False, "User not found.")

        latest_result = connection.execute(
            'SELECT score, difficulty FROM "Quiz Results" '
            'WHERE user_id = ? AND language = ? '
            'ORDER BY attempted_at DESC, result_id DESC LIMIT 1',
            (user_id, language),
        ).fetchone()
    except sqlite3.Error:
        return _response(False, "Could not read quiz history.")
    finally:
        if connection is not None:
            connection.close()

    if latest_result is None:
        return _response(
            True,
            "No quiz history for this language yet; start with Easy.",
            recommended_difficulty="Easy",
            explanation="Easy is a good starting level until there is quiz history.",
        )

    score = latest_result["score"]
    previous_difficulty = latest_result["difficulty"]
    if (isinstance(score, bool) or not isinstance(score, (int, float))
            or not 0 <= score <= 100):
        return _response(False, "The latest quiz result contains an invalid score.")
    if previous_difficulty not in DIFFICULTY_LEVELS:
        return _response(False, "The latest quiz result has an invalid difficulty.")

    model_path = MODEL_PATH
    try:
        # Recover safely when the saved file is absent by training the prototype.
        if not model_path.is_file():
            training_result = train_model()
            if not training_result["success"]:
                return _response(False, "Recommendation model is unavailable.")
        model = joblib.load(model_path)
        features = pd.DataFrame(
            [{
                "previous_score": float(score),
                "previous_difficulty": previous_difficulty,
                "language": language,
            }],
            columns=FEATURE_COLUMNS,
        )
        recommendation = model.predict(features)[0]
    except Exception:
        # A missing, incomplete, or incompatible model file becomes a safe result.
        return _response(False, "Could not load or use the recommendation model.")

    explanations = {
        "Easy": "The latest result suggests reviewing the basics before increasing difficulty.",
        "Medium": "The latest result suggests practicing at a moderate difficulty.",
        "Hard": "The latest result suggests the student is ready for a greater challenge.",
    }
    return _response(
        True,
        "Difficulty recommendation ready.",
        recommended_difficulty=recommendation,
        explanation=explanations.get(recommendation, "Based on the latest quiz result."),
    )
