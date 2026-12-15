"""Browser coverage for the Phase 6C victory dialog and responsive game screens."""

import unittest

import test_audio_browser as audio
import test_gameplay_browser as gameplay


@unittest.skipUnless(gameplay.sync_playwright, "Install Playwright to run the browser tests.")
class VictoryMobileBrowserTests(unittest.TestCase):
    setUpClass = classmethod(gameplay.GameplayBrowserTests.setUpClass.__func__)
    select_board = gameplay.GameplayBrowserTests.select_board
    submit = gameplay.GameplayBrowserTests.submit

    def setUp(self):
        self.page = self.browser.new_page(locale="en-US")
        self.addCleanup(self.page.close)
        self.page.add_init_script(audio.MOCK_MEDIA)

    def start_ranked(self):
        expect = gameplay.expect
        self.page.goto(self.url + "/briefing")
        player = self.page.get_by_label("Player Name")
        expect(player).to_be_enabled()
        player.fill("Coastal Investigator")
        self.page.get_by_role("button", name="Continue").click()
        expect(self.page).to_have_url(self.url + "/deduction")
        expect(self.page.locator("#check-solution")).to_be_enabled()
        expect(self.page.locator("#ranking-status")).to_have_text("")

    def assert_no_page_overflow(self):
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"))

    def test_dialog_requires_fresh_verification_and_restores_keyboard_focus(self):
        expect = gameplay.expect
        self.page.goto(self.url + "/deduction")
        popup = self.page.get_by_role("dialog", name="Congratulations!")
        self.submit("incomplete")
        expect(popup).to_be_hidden()

        answers = self.select_board()
        wrong = self.page.locator("#answer-1").locator(
            f'option:not([value="{answers[0]}"]):not([value=""])'
        ).first.get_attribute("value")
        self.page.locator("#answer-1").select_option(wrong)
        self.submit("incorrect")
        expect(popup).to_be_hidden()
        self.page.locator("#answer-1").select_option(answers[0])
        self.submit("correct")
        expect(popup).to_be_visible()
        expect(popup.get_by_text("Case Solved", exact=False)).to_be_visible()
        expect(popup.locator("[data-verified-answer]")).to_have_text([f"{value} ship" for value in answers])
        expect(popup.locator("#victory-attempts")).to_have_text("1")
        expect(self.page.locator("#victory-title")).to_be_focused()
        for _ in range(8):
            self.page.keyboard.press("Tab")
            self.assertTrue(popup.evaluate("dialog => dialog.contains(document.activeElement) "
                                           "|| document.activeElement === document.body"))
        self.page.keyboard.press("Escape")
        expect(popup).to_be_hidden()
        expect(self.page.locator("#open-results")).to_be_focused()
        expect(self.page.locator("select").first).to_be_disabled()
        self.assertEqual(self.page.evaluate("audioCalls.filter(name => name === 'victory.wav').length"), 1)

        self.page.reload()
        expect(self.page.locator("#open-results")).to_be_visible()
        expect(popup).to_be_hidden()
        self.page.locator("#open-results").press("Enter")
        expect(popup).to_be_visible()
        self.assertEqual(self.page.evaluate("audioCalls.filter(name => name === 'victory.wav').length"), 0)

    def test_rank_unavailable_and_play_again_prefills_player(self):
        expect = gameplay.expect
        self.start_ranked()
        self.page.route("**/leaderboard/rankings", lambda route: route.fulfill(status=503, json={}))
        self.select_board()
        self.submit("correct")
        expect(self.page.locator("#victory-ranking")).to_contain_text("Current rank unavailable")
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.get_by_role("button", name="Play Again").click()
        expect(self.page).to_have_url(self.url + "/briefing?new=1")
        expect(self.page.get_by_label("Player Name")).to_have_value("Coastal Investigator")
        self.page.get_by_role("button", name="Continue").click()
        expect(self.page.locator("#check-solution")).to_be_enabled()
        expect(self.page.locator("#board-count")).to_have_text("0 of 25 cells filled")
        expect(self.page.get_by_role("dialog", name="Congratulations!")).to_be_hidden()

    def test_requested_viewports_fit_game_screens_and_populated_leaderboard(self):
        expect = gameplay.expect
        self.start_ranked()
        self.select_board()
        self.submit("correct")
        for width in (320, 360, 390, 430, 768, 1440):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 720})
                for route in ("/", "/briefing", "/deduction", "/leaderboard"):
                    self.page.goto(self.url + route)
                    self.assert_no_page_overflow()
                    if route == "/":
                        self.page.get_by_role("button", name="Settings").click()
                        settings = self.page.get_by_role("dialog", name="Audio Settings")
                        expect(settings).to_be_visible()
                        self.assertTrue(settings.evaluate("el => el.scrollWidth <= el.clientWidth"))
                        settings.get_by_role("button", name="Close Settings").click()
                    elif route == "/briefing":
                        field = self.page.get_by_label("Player Name")
                        expect(field).to_be_enabled()
                        if width <= 430:
                            self.page.set_viewport_size({"width": width, "height": 300})
                            field.focus()
                            expect(field).to_be_in_viewport()
                            continue_button = self.page.get_by_role("button", name="Continue")
                            continue_button.scroll_into_view_if_needed()
                            expect(continue_button).to_be_in_viewport()
                            self.assert_no_page_overflow()
                            self.page.set_viewport_size({"width": width, "height": 720})
                    elif route == "/deduction":
                        ships = self.page.locator(".harbour-berths li")
                        expect(ships).to_have_count(5)
                        self.assertEqual(ships.evaluate_all(
                            "ships => ships.map(ship => Number(ship.dataset.position))"
                        ), [1, 2, 3, 4, 5])
                        self.assertTrue(ships.evaluate_all("""ships => ships.slice(1).every(
                            (ship, index) => ships[index].getBoundingClientRect().right
                                <= ship.getBoundingClientRect().left
                        )"""))
                        expect(self.page.locator(".evidence-scroll li")).to_have_count(17)
                        expect(self.page.locator("[data-answer]")).to_have_count(2)
                        self.page.locator("#open-results").click()
                        popup = self.page.get_by_role("dialog", name="Congratulations!")
                        expect(popup).to_be_visible()
                        self.assertTrue(popup.evaluate("el => el.scrollWidth <= el.clientWidth"))
                        if width <= 430:
                            self.page.set_viewport_size({"width": width, "height": 300})
                            for action in (
                                popup.get_by_role("button", name="Play Again"),
                                popup.get_by_role("link", name="View Leaderboard"),
                                popup.get_by_role("link", name="Main Menu"),
                            ):
                                action.scroll_into_view_if_needed()
                                expect(action).to_be_in_viewport()
                        popup.get_by_role("button", name="Review Board").click()
                        self.page.set_viewport_size({"width": width, "height": 720})
                    else:
                        expect(self.page.get_by_role("cell", name="Coastal Investigator")).to_be_visible()
                        self.assertTrue(self.page.locator(".rankings-table").evaluate(
                            "el => el.scrollWidth <= el.clientWidth"
                        ))