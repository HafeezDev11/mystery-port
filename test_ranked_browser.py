"""Browser checks for named runs, board illustrations, and shared rankings."""

import unittest

import test_gameplay_browser as gameplay


@unittest.skipUnless(gameplay.sync_playwright, "Install Playwright to run the browser tests.")
class RankedBrowserTests(unittest.TestCase):
    setUpClass = classmethod(gameplay.GameplayBrowserTests.setUpClass.__func__)
    text = gameplay.GameplayBrowserTests.text
    submit = gameplay.GameplayBrowserTests.submit
    select_board = gameplay.GameplayBrowserTests.select_board

    def setUp(self):
        self.page = self.browser.new_page(locale="en-US", viewport={"width": 390, "height": 844})
        self.addCleanup(self.page.close)

    def start(self, name):
        self.page.goto(self.url + "/briefing")
        self.page.get_by_label("Player Name").fill(name)
        self.page.get_by_role("button", name="Continue").click()
        gameplay.expect(self.page.locator("#check-solution")).to_be_enabled()

    def test_names_resume_and_replace_with_confirmation(self):
        expect = gameplay.expect
        self.page.goto(self.url + "/briefing")
        self.page.get_by_role("button", name="Continue").click()
        self.text("player-status", "Enter your name.")
        self.assertEqual(self.page.evaluate("localStorage.length"), 0)
        self.start("  Zoë 船  ")
        self.text("active-player", "Zoë 船")
        self.page.get_by_label("Cargo, position 1", exact=True).select_option("rice")
        state = "() => JSON.parse(localStorage['mystery-port:MP-001:deduction:v1:investigation:v1'])"
        first = self.page.evaluate(state)
        self.start("zoë 船")
        self.assertEqual(self.page.evaluate(state)["id"], first["id"])
        self.text("active-player", "Zoë 船")
        expect(self.page.get_by_label("Cargo, position 1", exact=True)).to_have_value("rice")
        self.page.goto(self.url + "/briefing")
        self.page.get_by_label("Player Name").fill("Other player")
        self.page.once("dialog", lambda dialog: dialog.dismiss())
        self.page.get_by_role("button", name="Continue").click()
        expect(self.page).to_have_url(self.url + "/briefing")
        self.assertEqual(self.page.evaluate(state)["id"], first["id"])
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.get_by_role("button", name="Continue").click()
        expect(self.page.locator("#check-solution")).to_be_enabled()
        self.assertNotEqual(self.page.evaluate(state)["id"], first["id"])
        self.text("active-player", "Other player")
        self.text("board-count", "0 of 25 cells filled")
        self.text("hints-used", "0")
        self.text("incorrect-attempts", "0")

    def test_ship_updates_keyboard_focus_history_and_refresh(self):
        self.start("Ship Tester")
        expect = gameplay.expect
        ship = self.page.locator('[data-position="3"]')
        ship.get_by_role("button").press("Enter")
        expect(self.page.get_by_label("Country of origin, position 3", exact=True)).to_be_focused()
        attributes = {"Country of origin": ("origin", "Malaysian"),
                      "Departure time": ("departure", "seven o'clock"), "Cargo": ("cargo", "tea"),
                      "Destination": ("destination", "Tokyo"), "Chimney colour": ("chimney", "white")}
        for category, (attribute, value) in attributes.items():
            self.page.get_by_label(f"{category}, position 3", exact=True).select_option(value)
            expect(ship.locator(f"[data-ship-{attribute}]")).to_have_text(value)
        expect(ship.locator(".ship-chimney")).to_have_css("fill", "rgb(255, 255, 255)")
        self.page.locator("#undo").click()
        expect(ship.locator("[data-ship-chimney]")).to_have_text("—")
        self.page.locator("#redo").click()
        expect(ship.locator("[data-ship-chimney]")).to_have_text("white")
        self.page.reload()
        expect(ship.locator("[data-ship-destination]")).to_have_text("Tokyo")
        expect(ship.locator("[data-ship-chimney]")).to_have_text("white")
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.locator("#reset-board").click()
        for attribute, _ in attributes.values():
            expect(ship.locator(f"[data-ship-{attribute}]")).to_have_text("—")
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth === innerWidth"))

    def test_verified_result_visible_in_independent_context(self):
        expect = gameplay.expect
        self.start("Leaderboard Tester")
        self.select_board()
        self.submit("correct")
        self.text("victory-player", "Leaderboard Tester")
        expect(self.page.locator("#victory-ranking")).to_contain_text("Your current rank is")
        expect(self.page.get_by_role("button", name="Edit ship at position 1")).to_be_disabled()
        self.page.get_by_role("link", name="View Leaderboard").click()
        expect(self.page.locator("#personal-rank")).to_contain_text("Your current rank is")
        other = self.browser.new_page()
        self.addCleanup(other.close)
        other.goto(self.url + "/leaderboard")
        expect(other.get_by_role("cell", name="Leaderboard Tester")).to_be_visible()
        expect(other.locator("#personal-rank")).to_have_text("")

    def test_storage_failure_keeps_named_game_playable(self):
        self.page.route("**/investigation/start", lambda route: route.fulfill(status=503, json={}))
        self.start("Fallback Tester")
        gameplay.expect(self.page.locator("#ranking-status")).to_contain_text("continue unranked")
        self.select_board()
        self.submit("correct")
        self.text("victory-player", "Fallback Tester")
        self.text("victory-ranking", "Unranked investigation.")