"""Flask endpoints and adapters for the optional shared leaderboard."""

import sqlite3

from flask import Blueprint, current_app, jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

from hint_engine import read_entries
from leaderboard import InvalidToken, Leaderboard, validate_name

ranked = Blueprint("ranked", __name__)
FALLBACK = "Ranked play is unavailable. Your investigation can continue unranked."


def storage():
    return Leaderboard(current_app.config["LEADERBOARD_DATABASE"])


def authorization():
    header = request.headers.get("Authorization")
    if header is None:
        return None
    scheme, _, token = header.partition(" ")
    return token if scheme.lower() == "bearer" else ""


def track_check(status):
    token = authorization()
    if token is None or status == "invalid":
        return {}
    try:
        return {"ranked": storage().check(token, status)}
    except (sqlite3.Error, OSError, InvalidToken):
        return {"rankedUnavailable": True}


def track_hint(payload, derive):
    token = authorization()
    if token is None:
        return derive(payload)
    try:
        read_entries(payload)
    except ValueError:
        return derive(payload)
    try:
        return storage().hint(token, payload, derive)
    except (sqlite3.Error, OSError, InvalidToken):
        return {"status": "ranked_unavailable", "message": FALLBACK,
                "rankedUnavailable": True}


@ranked.post("/investigation/start")
def start():
    request.max_content_length = 1024
    try:
        payload = request.get_json(silent=True)
    except RequestEntityTooLarge:
        return jsonify(message="The player name request is too large."), 413
    if not isinstance(payload, dict) or set(payload) != {"name"}:
        return jsonify(message="Enter a player name."), 400
    try:
        name, key = validate_name(payload["name"])
    except ValueError as error:
        return jsonify(message=str(error)), 400
    try:
        result = storage().start(name, key)
    except (sqlite3.Error, OSError):
        return jsonify(message=FALLBACK), 503
    response = jsonify(result)
    response.cache_control.no_store = True
    return response, 201


@ranked.get("/leaderboard/rankings")
def rankings():
    try:
        rows = storage().rankings(authorization())
    except InvalidToken:
        return jsonify(message="This ranked investigation is unavailable."), 401
    except (sqlite3.Error, OSError):
        return jsonify(message="The shared leaderboard is temporarily unavailable."), 503
    response = jsonify(players=[row for row in rows if row["rank"] <= 20],
                       currentRank=next((row["rank"] for row in rows if row["current_player"]), None))
    response.cache_control.no_store = True
    return response