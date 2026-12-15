"""Phase 5E checks for the complete manual journey and cached audio resume."""

from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from puzzle_data import EVIDENCE
import test_audio_browser as audio
import test_gameplay_browser as gameplay


@unittest.skipUnless(gameplay.sync_playwright, "Install Playwright to run the stability tests.")
class StabilityBrowserTests(unittest.TestCase):
    setUpClass = classmethod(gameplay.GameplayBrowserTests.setUpClass.__func__)
    select_board = gameplay.GameplayBrowserTests.select_board
    submit = gameplay.GameplayBrowserTests.submit
    text = gameplay.GameplayBrowserTests.text

    def setUp(self):
        self.page = self.browser.new_page(locale="en-US", viewport={"width": 390, "height": 844})
        self.addCleanup(self.page.close)
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.add_init_script(audio.MOCK_MEDIA)

    def test_full_manual_investigation_from_menu_to_history_and_restart(self):
        expect = gameplay.expect
        initial = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.page.clock.install(time=initial)
        self.page.clock.pause_at(initial + timedelta(minutes=1))
        self.page.goto(self.url)
        navigation = self.page.get_by_role("navigation", name="Game menu")
        expect(navigation.get_by_role("link")).to_have_text([
            "Play Game →", "Show Solution", "Leaderboard",
        ])
        expect(navigation.get_by_role("button", name="Settings")).to_be_visible()
        expect(navigation.get_by_role("link", name="Leaderboard")).to_have_attribute("href", "/leaderboard")
        expect(self.page.get_by_role("contentinfo")).to_have_text("CSC510 — Discrete Structures Project")
        self.page.get_by_role("link", name="Play Game").click()
        expect(self.page).to_have_url(f"{self.url}/briefing")
        self.page.clock.run_for(20_000)
        self.assertFalse(self.page.evaluate("Object.keys(localStorage).some(key => key.endsWith(':investigation:v1'))"))
        clock = self.enterContext(patch("leaderboard.now_ms", return_value=1234567890000))
        self.page.get_by_label("Player Name").fill("Stability Tester")
        self.page.get_by_role("button", name="Continue").click()
        expect(self.page).to_have_url(f"{self.url}/deduction")
        self.text("elapsed-time", "00:00:00")
        expect(self.page.locator(".evidence-scroll li span")).to_have_text([text for text, _ in EVIDENCE])
        expect(self.page.locator(".harbour-berths li")).to_have_count(5)
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.locator("#request-hint").click()
        self.text("hints-used", "1")
        self.text("investigation-score", "900")
        self.text("board-count", "0 of 25 cells filled")
        clock.return_value += 10_000
        self.page.clock.run_for(10_000)
        self.page.reload()
        self.text("elapsed-time", "00:00:10")
        self.text("investigation-score", "899")

        self.submit("incomplete")
        self.select_board()
        self.text("board-count", "25 of 25 cells filled")
        self.text("answer-count", "2 of 2 questions answered")
        self.submit("correct")
        self.text("victory-score", "899")
        self.text("victory-elapsed", "00:00:10")
        self.page.get_by_role("link", name="View Investigation History").click()
        expect(self.page).to_have_url(f"{self.url}/history")
        self.text("history-retained", "1")
        self.text("history-score", "899")
        self.page.get_by_role("link", name="Return to Deduction Board").click()
        expect(self.page.locator("#check-solution")).to_be_disabled()
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.locator("#new-investigation").click()
        expect(self.page).to_have_url(f"{self.url}/briefing?new=1")
        self.page.get_by_role("button", name="Continue").click()
        self.text("investigation-score", "1,000")
        self.text("hints-used", "0")
        self.page.get_by_role("link", name="Menu", exact=True).click()
        self.page.get_by_role("link", name="Investigation History").click()
        self.text("history-retained", "1")
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth === innerWidth"))
        self.assertEqual(self.errors, [])

    def test_restoring_a_cached_page_uses_the_latest_tab_playback_position(self):
        self.page.goto(self.url)
        self.page.get_by_role("button", name="Settings", exact=True).click()
        self.page.wait_for_function("!document.querySelector('#background-music').paused")

        # Drive the page lifecycle without relying on a particular browser cache policy.
        self.page.evaluate("""() => {
            const player = document.querySelector('#background-music');
            player.currentTime = 4;
            window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true}));
            sessionStorage.setItem('mystery-port:audio:playback:v1',
                JSON.stringify({activated: true, position: 18}));
            window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}));
        }""")
        self.page.wait_for_function("!document.querySelector('#background-music').paused")
        self.assertEqual(self.page.locator("#background-music").evaluate("node => node.currentTime"), 18)
        self.page.evaluate("""() => {
            const key = 'mystery-port:audio:playback:v1';
            sessionStorage.setItem(key, JSON.stringify({activated: true, position: 21}));
            window.dispatchEvent(new StorageEvent('storage', {key, storageArea: sessionStorage}));
        }""")
        self.assertEqual(self.page.locator("#background-music").evaluate("node => node.currentTime"), 21)
        self.assertEqual(self.errors, [])

    def test_settings_dialog_supports_keyboard_and_returns_focus(self):
        expect = gameplay.expect
        self.page.goto(self.url)
        opener = self.page.get_by_role("button", name="Settings", exact=True)
        dialog = self.page.get_by_role("dialog", name="Audio Settings")
        opener.focus()
        self.page.keyboard.press("Enter")
        expect(dialog).to_be_visible()
        expect(dialog.get_by_role("button", name="Close Settings")).to_be_focused()
        self.page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        expect(opener).to_be_focused()
        opener.click()
        dialog.get_by_role("button", name="Close Settings").click()
        expect(dialog).to_be_hidden()
        expect(opener).to_be_focused()

    def test_saved_board_restores_and_solver_remains_a_separate_action(self):
        expect = gameplay.expect
        self.page.goto(f"{self.url}/deduction")
        cell = self.page.get_by_label("Cargo, position 1", exact=True)
        cell.select_option("coffee")
        self.page.locator("[data-clue]").first.check()
        self.page.get_by_role("link", name="Menu", exact=True).click()
        self.page.get_by_role("link", name="Play Game").click()
        self.page.get_by_role("link", name="Resume unranked investigation").click()
        expect(cell).to_have_value("coffee")
        expect(self.page.locator("[data-clue]").first).to_be_checked()
        expect(self.page.locator("#victory-summary")).to_be_hidden()
        expect(self.page.locator("[data-verified-answer]")).to_have_text(["", ""])
        for answer in self.page.locator("[data-answer]").all():
            expect(answer).to_have_value("")
        self.page.get_by_role("link", name="Menu", exact=True).click()
        self.page.get_by_role("link", name="Show Solution").click()
        expect(self.page).to_have_url(f"{self.url}/solver")
        expect(self.page.get_by_role("button", name="Solve Puzzle")).to_be_visible()
        expect(self.page.get_by_text("Algorithm Comparison", exact=True)).to_be_visible()


if __name__ == "__main__":
    unittest.main()