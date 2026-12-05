"""SQLite setup and CSV question import for SmartLearn."""

import csv
import os
import sqlite3
from pathlib import Path


# Paths are based on this file, so initialization works from any folder.
BACKEND_FOLDER = Path(__file__).resolve().parent
DATABASE_FOLDER = BACKEND_FOLDER / "database"
DATABASE_PATH = Path(os.environ.get(
    "SMARTLEARN_DATABASE_PATH", DATABASE_FOLDER / "smartlearn.db"
))
CSV_FILES = {
    "C": BACKEND_FOLDER / "data" / "c.csv",
    "C++": BACKEND_FOLDER / "data" / "cpp.csv",
    "Java": BACKEND_FOLDER / "data" / "java.csv",
    "Python": BACKEND_FOLDER / "data" / "python.csv",
}


def get_connection():
    """Create the database folder if needed and return a SQLite connection."""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    # SQLite leaves foreign key checks off by default for each connection.
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def create_tables(connection):
    """Create the three SmartLearn tables if they do not already exist."""
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS Users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS Questions (
            question_id INTEGER PRIMARY KEY AUTOINCREMENT,
            language TEXT NOT NULL,
            topic TEXT,
            difficulty TEXT,
            question_type TEXT NOT NULL DEFAULT 'multiple_choice',
            question TEXT NOT NULL,
            option_a TEXT,
            option_b TEXT,
            option_c TEXT,
            option_d TEXT,
            correct_option TEXT,
            correct_answer TEXT,
            explanation TEXT,
            UNIQUE (language, question)
        );

        CREATE TABLE IF NOT EXISTS "Quiz Results" (
            result_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            language TEXT NOT NULL,
            difficulty TEXT,
            total_questions INTEGER NOT NULL,
            correct_answers INTEGER NOT NULL,
            score REAL NOT NULL,
            attempted_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES Users(user_id)
        );
        """
    )


def _clean(value):
    """Return trimmed CSV text, or an empty string for a missing value."""
    return (value or "").strip()


def import_questions(connection):
    """Import valid question rows; INSERT OR IGNORE prevents repeat imports."""
    imported_counts = {}

    for language, csv_path in CSV_FILES.items():
        imported_counts[language] = 0

        # A missing language file should not stop imports from the other files.
        if not csv_path.exists():
            print(f"Warning: CSV file not found for {language}: {csv_path}")
            continue

        with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
            reader = csv.DictReader(csv_file)
            if not reader.fieldnames:
                continue

            # Look up CSV columns without assuming their order or letter casing.
            columns = {name.strip().lower(): name for name in reader.fieldnames if name}

            def value(row, column):
                original_name = columns.get(column.lower())
                return _clean(row.get(original_name)) if original_name else ""

            for row in reader:
                question = value(row, "question")
                row_language = value(row, "language") or language
                # Rows without the core fields cannot be used as quiz questions.
                if not question or not row_language:
                    continue

                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO Questions (
                        language, topic, difficulty, question_type, question,
                        option_a, option_b, option_c, option_d,
                        correct_option, correct_answer, explanation
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row_language,
                        value(row, "topic"),
                        value(row, "difficulty"),
                        "multiple_choice",
                        question,
                        value(row, "option_a"),
                        value(row, "option_b"),
                        value(row, "option_c"),
                        value(row, "option_d"),
                        value(row, "correct_option"),
                        value(row, "correct_answer"),
                        value(row, "explanation"),
                    ),
                )
                imported_counts[language] += cursor.rowcount

    connection.commit()
    return imported_counts


def initialize_database():
    """Create the schema and import questions, returning this run's counts."""
    connection = get_connection()
    try:
        create_tables(connection)
        return import_questions(connection)
    finally:
        connection.close()


if __name__ == "__main__":
    counts = initialize_database()
    print(f"Database ready: {DATABASE_PATH}")
    print("Questions newly imported this run:")
    for language, count in counts.items():
        print(f"  {language}: {count}")
