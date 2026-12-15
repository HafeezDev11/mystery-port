
import os
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import RequestEntityTooLarge

from board_validation import ORIGINS, check_submission
from hint_engine import get_hint
from puzzle_data import CATEGORIES, EVIDENCE, INTRODUCTION, POSITIONS, QUESTIONS
from ranked_web import ranked, track_check, track_hint
from solver_web import comparison_report, solution_report, solver_action

app = Flask(__name__)
database_path = os.environ.get("LEADERBOARD_DATABASE")
app.config["LEADERBOARD_DATABASE"] = (
    Path(database_path) if database_path else Path(app.instance_path) / "leaderboard.sqlite3"
)
app.register_blueprint(ranked)

CASE = {
    "id": "MP-001",
    "title": "Five Ships at a Port",
    "source": "CSC510 · Puzzle 2",
    "status": "Unsolved",
}


@app.get("/")
def main_menu():
    return render_template("index.html", case=CASE)


@app.get("/briefing")
def case_briefing():
    return render_template(
        "briefing.html",
        case=CASE,
        introduction=INTRODUCTION,
        questions=[question for question, _ in QUESTIONS],
    )


@app.get("/evidence")
def evidence_records():
    return render_template(
        "evidence.html",
        case=CASE,
        categories=CATEGORIES,
        statements=[statement for statement, _ in EVIDENCE],
    )


@app.get("/deduction")
def deduction_board():
    return render_template(
        "board.html",
        case=CASE,
        categories=CATEGORIES,
        positions=POSITIONS,
        origins=ORIGINS,
        questions=[question for question, _ in QUESTIONS],
        statements=[statement for statement, _ in EVIDENCE],
    )


@app.post("/deduction/check")
def check_board():
    request.max_content_length = 4096
    try:
        status = check_submission(request.get_json(silent=True))
    except RequestEntityTooLarge:
        return jsonify(status="invalid", message="The board request is too large."), 413
    messages = {
        "invalid": "The board data was invalid. Check the selections and try again.",
        "incomplete": "Fill all 25 cells and answer both questions before checking.",
        "incorrect": "The board or one of the answers is incorrect. Review the clues and try again.",
        "correct": "Investigation complete. The board and both answers are correct.",
    }
    response = jsonify(status=status, message=messages[status], **track_check(status))
    response.cache_control.no_store = True
    return response, 400 if status == "invalid" else 200


@app.post("/deduction/hint")
def request_hint():
    request.max_content_length = 4096
    if not request.is_json:
        return jsonify(status="invalid", message="Send a JSON board."), 415
    try:
        payload = request.get_json(silent=True)
    except RequestEntityTooLarge:
        return jsonify(status="invalid", message="The board request is too large."), 413

    result = track_hint(payload, get_hint)
    response = jsonify(result)
    response.cache_control.no_store = True
    return response, {"invalid": 400, "unavailable": 503, "ranked_unavailable": 503}.get(result["status"], 200)


@app.get("/leaderboard")
def leaderboard_page():
    return render_template("leaderboard.html", case=CASE)


@app.get("/solver")
def solver_page():
    return render_template("solver.html", case=CASE)


@app.get("/history")
def investigation_history():
    return render_template(
        "history.html", case=CASE, categories=CATEGORIES,
        questions=[question for question, _ in QUESTIONS],
    )


@app.post("/solver/solve")
def solver_run():
    return solver_action(solution_report)


@app.post("/solver/compare")
def solver_compare():
    return solver_action(comparison_report)
