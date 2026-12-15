"""Optional browser regression tests. Requires Playwright and Chromium."""

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from werkzeug.serving import make_server

from app import app
from puzzle_data import CATEGORIES, POSITIONS, QUESTIONS
from validate_puzzle import find_layouts, position_of, prepare_rules

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None


@unittest.skipUnless(sync_playwright, "Install Playwright to run the browser tests.")
class GameplayBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        old = app.config["LEADERBOARD_DATABASE"]
        cls.addClassCleanup(app.config.__setitem__, "LEADERBOARD_DATABASE", old)
        app.config["LEADERBOARD_DATABASE"] = Path(temporary.name) / "rankings.sqlite3"
        server = make_server("127.0.0.1", 0, app, threaded=True)
        cls.addClassCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}"
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        path = os.environ.get("MYSTERY_PORT_CHROMIUM")
        cls.browser = playwright.chromium.launch(**({"executable_path": path} if path else {}))
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page(locale="en-US")
        self.addCleanup(self.page.close)
        initial = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.page.clock.install(time=initial)
        self.page.clock.pause_at(initial + timedelta(minutes=1))
        self.open_board()

    def open_board(self):
        self.page.goto(f"{self.url}/deduction")
        expect(self.page.locator("#check-solution")).to_be_enabled()

    def text(self, element_id, expected):
        expect(self.page.locator(f"#{element_id}")).to_have_text(expected)

    def submit(self, status):
        self.page.locator("#check-solution").click()
        expect(self.page.locator("#board-feedback")).to_have_attribute("data-result", status)
        if status == "correct":
            expect(self.page.locator("#check-solution")).to_be_disabled()
        else:
            expect(self.page.locator("#check-solution")).to_be_enabled()

    def select_board(self):
        layout = next(find_layouts(prepare_rules()))
        for category, values in layout.items():
            for value, position in values.items():
                self.page.get_by_label(f"{category}, position {position}", exact=True).select_option(value)
        origins = {position: value for value, position in layout["Country of origin"].items()}
        answers = [origins[position_of(target, layout)] for _, target in QUESTIONS]
        for index, answer in enumerate(answers, start=1):
            self.page.locator(f"#answer-{index}").select_option(answer)
        return answers

    def test_timer_counts_time_away_and_progress_tracks_undo_redo_reset(self):
        self.page.set_viewport_size({"width": 320, "height": 750})
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth === innerWidth"))
        self.text("elapsed-time", "00:00:00")
        self.text("investigation-score", "1,000")
        self.page.get_by_label("Cargo, position 1", exact=True).select_option("coffee")
        self.page.locator("#answer-1").select_option(CATEGORIES["Country of origin"][0])
        self.text("board-count", "1 of 25 cells filled")
        self.text("answer-count", "1 of 2 questions answered")
        expect(self.page.locator("#board-progress")).to_have_attribute("max", "27")
        self.assertEqual(self.page.locator("#board-progress").evaluate("element => element.value"), 2)
        self.page.locator("#undo").click()
        self.text("answer-count", "0 of 2 questions answered")
        self.page.locator("#redo").click()
        self.text("answer-count", "1 of 2 questions answered")

        self.page.clock.run_for(10_000)
        self.text("investigation-score", "999")
        self.page.reload()
        self.text("elapsed-time", "00:00:10")
        self.text("answer-count", "1 of 2 questions answered")
        self.page.goto(f"{self.url}/evidence")
        self.page.clock.run_for(5_000)
        self.open_board()
        self.text("elapsed-time", "00:00:15")
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.locator("#reset-board").click()
        self.text("board-count", "0 of 25 cells filled")
        self.text("answer-count", "0 of 2 questions answered")
        self.text("elapsed-time", "00:00:15")
        self.page.locator("#undo").click()
        self.text("answer-count", "1 of 2 questions answered")

    def test_submissions_and_frozen_score(self):
        self.page.clock.run_for(10_000)
        self.submit("incomplete")
        replacement = lambda route: route.continue_(post_data="{}")
        self.page.route("**/deduction/check", replacement)
        self.submit("invalid")
        self.page.unroute("**/deduction/check", replacement)
        self.text("investigation-score", "999")
        self.text("incorrect-attempts", "0")

        answers = self.select_board()
        wrong = next(value for value in CATEGORIES["Country of origin"] if value != answers[0])
        self.page.locator("#answer-1").select_option(wrong)
        self.submit("incorrect")
        self.text("investigation-score", "949")
        self.text("incorrect-attempts", "1")
        self.page.locator("#undo").click()
        self.text("investigation-score", "949")
        self.submit("correct")
        self.text("score-label", "Final score")
        self.page.clock.run_for(20_000)
        self.text("elapsed-time", "00:00:10")
        self.text("investigation-score", "949")
        self.page.reload()
        self.page.locator("#open-results").click()
        expect(self.page.locator("#victory-summary")).to_be_visible()
        expect(self.page.locator("#check-solution")).to_be_disabled()
        self.text("elapsed-time", "00:00:10")
        self.text("investigation-score", "949")
        self.page.get_by_role("button", name="Review Board").click()

        self.page.evaluate("""() => {
            const original = window.setInterval.bind(window);
            window.timerStarts = 0;
            window.setInterval = (...args) => {
                window.timerStarts += 1;
                return original(...args);
            };
        }""")
        self.page.once("dialog", lambda dialog: dialog.dismiss())
        self.page.locator("#new-investigation").click()
        self.text("investigation-score", "949")
        for _ in range(2):
            self.page.once("dialog", lambda dialog: dialog.accept())
            self.page.locator("#new-investigation").click()
        self.assertEqual(self.page.evaluate("window.timerStarts"), 1)
        self.text("score-label", "Score")
        self.text("investigation-score", "1,000")
        self.text("incorrect-attempts", "0")
        self.text("board-count", "0 of 25 cells filled")
        self.text("answer-count", "0 of 2 questions answered")
        expect(self.page.locator("#undo")).to_be_disabled()
        self.page.clock.run_for(1_000)
        self.text("elapsed-time", "00:00:01")

    def test_legacy_board_survives_corrupt_investigation_and_score_floors_at_zero(self):
        self.page.get_by_label("Cargo, position 1", exact=True).select_option("coffee")
        self.page.evaluate("""() => {
            const key = document.querySelector('#deduction-form').dataset.storageKey;
            localStorage.setItem(key + ':investigation:v1', '{bad');
        }""")
        self.page.reload()
        self.text("elapsed-time", "00:00:00")
        self.text("board-count", "1 of 25 cells filled")
        self.page.clock.fast_forward(10_010_000)
        self.text("elapsed-time", "02:46:50")
        self.text("investigation-score", "0")

    def test_late_response_cannot_score_a_new_investigation(self):
        answers = self.select_board()
        wrong = next(value for value in CATEGORIES["Country of origin"] if value != answers[0])
        self.page.locator("#answer-1").select_option(wrong)
        requests = []
        capture = lambda route: requests.append(route)
        self.page.route("**/deduction/check", capture)
        self.page.locator("#check-solution").click()
        self.text("board-feedback", "Checking your submission…")
        expect(self.page.locator("#check-solution")).to_be_disabled()
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.locator("#new-investigation").click()
        with self.page.expect_response("**/deduction/check") as late:
            requests[0].continue_()
        self.assertEqual(json.loads(late.value.body())["status"], "incorrect")
        self.page.unroute("**/deduction/check", capture)
        self.submit("incomplete")
        self.text("investigation-score", "1,000")
        self.text("incorrect-attempts", "0")

    def request_hint(self, accept=True):
        self.page.once("dialog", lambda dialog: dialog.accept() if accept else dialog.dismiss())
        self.page.locator("#request-hint").click()

    def test_hint_cancellation_payment_and_cached_hint_persist(self):
        self.request_hint(accept=False)
        self.text("hints-used", "0")
        self.text("investigation-score", "1,000")
        self.request_hint()
        self.text("hint-status", "Hint delivered. 100 points deducted.")
        self.text("hints-used", "1")
        self.text("investigation-score", "900")
        self.text("board-count", "0 of 25 cells filled")
        expect(self.page.locator("#hint-clues")).to_contain_text("Clue 2")
        self.page.reload()
        self.page.locator("#request-hint").click()
        self.text("hint-status", "Saved hint shown again. No points deducted.")
        self.text("hints-used", "1")
        self.text("investigation-score", "900")

    def test_legacy_hint_state_and_board_history_do_not_refund_penalties(self):
        self.page.evaluate("""() => {
            const key = document.querySelector('#deduction-form').dataset.storageKey + ':investigation:v1';
            const state = JSON.parse(localStorage.getItem(key));
            delete state.hintsUsed;
            delete state.hints;
            localStorage.setItem(key, JSON.stringify(state));
        }""")
        self.page.reload()
        self.text("hints-used", "0")
        self.page.get_by_label("Country of origin, position 3", exact=True).select_option("Chinese")
        self.request_hint()
        self.text("hint-message", "Review the conflicting entries.")
        self.text("hints-used", "1")
        self.page.locator("#undo").click()
        self.page.locator("#redo").click()
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.locator("#reset-board").click()
        self.text("hints-used", "1")
        self.text("investigation-score", "900")
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.locator("#new-investigation").click()
        self.text("hints-used", "0")
        self.text("investigation-score", "1,000")

    def test_failed_unavailable_and_insufficient_hint_requests_do_not_charge(self):
        endpoint = "**/deduction/hint"
        failed = lambda route: route.fulfill(status=503, json={
            "status": "unavailable", "message": "The hint search timed out. Please try again.",
        })
        self.page.route(endpoint, failed)
        self.request_hint()
        self.text("hint-status", "The hint search timed out. Please try again.")
        self.text("hints-used", "0")
        self.page.unroute(endpoint, failed)
        self.select_board()
        self.request_hint()
        self.text("hint-status", "No useful placement is available for this board.")
        self.text("hints-used", "0")
        self.page.clock.fast_forward(9_010_000)
        self.page.locator("#request-hint").click()
        self.text("hint-status", "A new hint requires at least 100 points.")
        self.text("investigation-score", "99")

    def test_stale_hints_cannot_charge_and_block_verification_while_pending(self):
        endpoint = "**/deduction/hint"
        requests = []
        capture = lambda route: requests.append(route)
        self.page.route(endpoint, capture)
        for restart in (False, True):
            self.request_hint()
            self.text("hint-status", "Looking for a useful hint…")
            expect(self.page.locator("#request-hint")).to_be_disabled()
            expect(self.page.locator("#check-solution")).to_be_disabled()
            if restart:
                self.page.once("dialog", lambda dialog: dialog.accept())
                self.page.locator("#new-investigation").click()
            else:
                self.page.get_by_label("Cargo, position 1", exact=True).select_option("coffee")
            with self.page.expect_response(endpoint) as response:
                requests.pop(0).continue_()
            self.assertEqual(response.value.json()["status"], "useful")
            expect(self.page.locator("#request-hint")).to_be_enabled()
            expect(self.page.locator("#hint-panel")).to_be_hidden()
            self.text("hints-used", "0")

    def test_completed_investigation_disables_hints_even_after_reload(self):
        self.request_hint()
        self.text("hints-used", "1")
        self.select_board()
        self.submit("correct")
        expect(self.page.locator("#request-hint")).to_be_disabled()
        expect(self.page.locator("#hint-panel")).to_be_hidden()
        self.page.reload()
        expect(self.page.locator("#request-hint")).to_be_disabled()
        self.text("investigation-score", "900")
        self.text("hints-used", "1")

    def stored_history(self):
        return self.page.evaluate("""() => {
            const history = JSON.parse(localStorage.getItem('mystery-port:MP-001:history:v1'));
            return history ? history.records : [];
        }""")

    def start_new(self):
        if self.page.locator("#victory-summary").is_visible():
            self.page.get_by_role("button", name="Review Board").click()
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.locator("#new-investigation").click()

    def test_victory_snapshot_lock_and_archive_are_idempotent(self):
        answers = self.select_board()
        self.page.locator("[data-clue]").first.check()
        self.submit("correct")
        expect(self.page.locator("#victory-title")).to_be_focused()
        expect(self.page.locator("[data-verified-answer]")).to_have_text([f"{answer} ship" for answer in answers])
        records = self.stored_history()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["answers"], answers)
        for category, values in next(find_layouts(prepare_rules())).items():
            self.assertEqual(records[0]["board"][category], sorted(values, key=values.get))
        for selector in (
            "[data-category] select", "[data-answer]", "[data-clue]", "#undo",
            "#redo", "#reset-board", "#request-hint", "#check-solution",
        ):
            self.assertTrue(all(control.is_disabled() for control in self.page.locator(selector).all()))
        self.page.locator("#deduction-form").dispatch_event("submit")
        self.page.reload()
        self.page.locator("#open-results").click()
        expect(self.page.locator("#victory-summary")).to_be_visible()
        expect(self.page.locator("[data-category] select").first).to_be_disabled()
        self.assertEqual(self.stored_history(), records)
        self.page.get_by_role("link", name="View Investigation History").click()
        self.text("history-retained", "1")
        self.page.locator("#history-records summary").click()
        expect(self.page.get_by_role("table", name="Verified board snapshot")).to_be_visible()

    def test_stale_success_after_an_edit_reset_or_restart_cannot_complete(self):
        endpoint = "**/deduction/check"
        requests = []
        capture = lambda route: requests.append(route)
        self.page.route(endpoint, capture)
        for action in ("edit", "reset", "restart"):
            self.start_new()
            self.select_board()
            self.page.locator("#check-solution").click()
            self.text("board-feedback", "Checking your submission…")
            self.page.locator("#deduction-form").dispatch_event("submit")
            if action == "edit":
                self.page.locator("#answer-1").select_option("")
            elif action == "reset":
                self.page.once("dialog", lambda dialog: dialog.accept())
                self.page.locator("#reset-board").click()
            else:
                self.start_new()
            with self.page.expect_response(endpoint) as response:
                requests.pop(0).continue_()
            self.assertEqual(response.value.json()["status"], "correct")
            expect(self.page.locator("#check-solution")).to_be_enabled()
            expect(self.page.locator("#victory-summary")).to_be_hidden()
            self.assertEqual(self.stored_history(), [])
            self.assertEqual(requests, [])
            self.page.clock.run_for(1000)
            self.text("elapsed-time", "00:00:01")

    def test_failed_incomplete_and_incorrect_checks_do_not_enter_history(self):
        self.submit("incomplete")
        answers = self.select_board()
        wrong = next(value for value in CATEGORIES["Country of origin"] if value != answers[0])
        self.page.locator("#answer-1").select_option(wrong)
        self.submit("incorrect")
        self.page.locator("#answer-1").select_option(answers[0])
        self.page.route("**/deduction/check", lambda route: route.abort())
        self.page.locator("#check-solution").click()
        self.text("board-feedback", "The board could not be checked. Please try again.")
        expect(self.page.locator("#victory-summary")).to_be_hidden()
        self.assertEqual(self.stored_history(), [])

    def test_history_and_independent_personal_bests_survive_a_restart(self):
        self.page.clock.run_for(20_000)
        self.select_board()
        self.submit("correct")
        first, = self.stored_history()
        self.start_new()
        self.text("board-count", "0 of 25 cells filled")
        self.text("answer-count", "0 of 2 questions answered")
        self.text("investigation-score", "1,000")
        self.text("hints-used", "0")
        self.text("incorrect-attempts", "0")
        expect(self.page.locator("[data-clue]:checked")).to_have_count(0)
        expect(self.page.locator("#undo")).to_be_disabled()
        expect(self.page.locator("#redo")).to_be_disabled()
        self.assertEqual(self.stored_history(), [first])
        self.request_hint()
        self.text("hints-used", "1")
        self.page.clock.run_for(10_000)
        answers = self.select_board()
        wrong = next(value for value in CATEGORIES["Country of origin"] if value != answers[0])
        self.page.locator("#answer-1").select_option(wrong)
        self.submit("incorrect")
        self.page.locator("#answer-1").select_option(answers[0])
        self.submit("correct")
        newer, older = self.stored_history()
        self.assertNotEqual(newer["id"], older["id"])
        self.assertGreater(newer["completedAt"], older["completedAt"])
        self.page.goto(f"{self.url}/history")
        self.text("history-retained", "2")
        self.text("history-score", "998")
        self.text("history-elapsed", "00:00:10")
        self.text("history-hints", "0")
        self.text("history-attempts", "0")

    def test_empty_and_corrupt_history_excludes_automatic_solver_runs(self):
        self.page.goto(f"{self.url}/history")
        expect(self.page.locator("#history-empty")).to_be_visible()
        self.page.evaluate("localStorage.setItem('mystery-port:MP-001:history:v1', '{bad')")
        self.page.reload()
        self.text("history-notice", "Some saved history could not be read.")
        expect(self.page.locator("#history-empty")).to_be_visible()
        self.page.evaluate("localStorage.removeItem('mystery-port:MP-001:history:v1')")
        response = self.page.request.post(f"{self.url}/solver/solve", data={})
        self.assertTrue(response.ok)
        self.page.reload()
        expect(self.page.locator("#history-empty")).to_be_visible()
        expect(self.page.locator("#history-stats")).to_be_hidden()

    def test_legacy_completion_requires_a_successful_recheck(self):
        answers = self.select_board()
        self.page.evaluate("""() => {
            const key = document.querySelector('#deduction-form').dataset.storageKey;
            const investigationKey = key + ':investigation:v1';
            const state = JSON.parse(localStorage.getItem(investigationKey));
            const board = localStorage.getItem(key);
            const invalid = JSON.parse(board);
            invalid.answers[0] = '';
            localStorage.setItem('test-verified-board', board);
            localStorage.setItem(key, JSON.stringify(invalid));
            state.completedAt = Date.now();
            delete state.id;
            delete state.completion;
            localStorage.setItem(investigationKey, JSON.stringify(state));
        }""")
        self.page.reload()
        expect(self.page.locator("#legacy-summary")).to_be_visible()
        self.assertEqual(self.stored_history(), [])
        self.page.locator("#verify-saved").click()
        expect(self.page.locator("#legacy-status")).to_contain_text("could not be verified")
        self.assertEqual(self.stored_history(), [])
        self.page.evaluate("""() => {
            const key = document.querySelector('#deduction-form').dataset.storageKey;
            localStorage.setItem(key, localStorage.getItem('test-verified-board'));
        }""")
        self.page.reload()
        self.page.locator("#verify-saved").click()
        self.page.locator("#open-results").click()
        expect(self.page.locator("#victory-summary")).to_be_visible()
        record, = self.stored_history()
        self.assertEqual(record["answers"], answers)

    def test_history_cap_and_failed_write_recovery(self):
        self.select_board()
        self.page.evaluate("""() => {
            const set = Storage.prototype.setItem;
            Storage.prototype.setItem = function (key, value) {
                if (key.endsWith(':history:v1')) throw new Error('Storage full');
                return set.call(this, key, value);
            };
        }""")
        self.submit("correct")
        expect(self.page.locator("#history-save-status")).to_contain_text("could not save")
        self.assertEqual(self.stored_history(), [])
        self.page.reload()
        self.page.locator("#open-results").click()
        expect(self.page.locator("#victory-summary")).to_be_visible()
        record, = self.stored_history()
        self.page.evaluate("""(record) => {
            const records = Array.from({length: 104}, (_, index) => ({
                ...record, id: (index + 1).toString(16).padStart(32, '0'),
                completedAt: record.completedAt - index - 1,
            }));
            records.push({...record, score: -1}, records[0]);
            localStorage.setItem('mystery-port:MP-001:history:v1', JSON.stringify({version: 1, records}));
        }""", record)
        self.start_new()
        self.page.clock.run_for(1000)
        self.select_board()
        self.submit("correct")
        self.assertEqual(len(self.stored_history()), 100)
        self.page.goto(f"{self.url}/history")
        self.text("history-retained", "100")


if __name__ == "__main__":
    unittest.main()