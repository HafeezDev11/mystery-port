"""Browser audio tests with deterministic media playback and no speaker requirement."""

import unittest

import test_gameplay_browser as gameplay

MOCK_MEDIA = """
const media = new WeakMap();
window.audioCalls = [];
window.audioFailure = null;
function state(element) {
    if (!media.has(element)) media.set(element, {paused: true, time: 0, ready: false});
    return media.get(element);
}
Object.defineProperties(HTMLMediaElement.prototype, {
    paused: {get() { return state(this).paused; }, configurable: true},
    readyState: {get() { return state(this).ready ? 1 : 0; }, configurable: true},
    duration: {get() { return 32; }, configurable: true},
    currentTime: {
        get() { return state(this).time; },
        set(time) { state(this).time = time; },
        configurable: true,
    },
});
HTMLMediaElement.prototype.play = function () {
    const name = this.src.split('/').at(-1);
    window.audioCalls.push(name);
    if (this.id === 'background-music' && window.audioFailure) {
        return Promise.reject(new DOMException('Mock playback error', window.audioFailure));
    }
    const mediaState = state(this);
    mediaState.paused = false;
    if (!mediaState.ready) {
        mediaState.ready = true;
        this.dispatchEvent(new Event('loadedmetadata'));
    }
    return Promise.resolve();
};
HTMLMediaElement.prototype.pause = function () { state(this).paused = true; };
"""


@unittest.skipUnless(gameplay.sync_playwright, "Install Playwright to run the audio tests.")
class AudioBrowserTests(unittest.TestCase):
    setUpClass = classmethod(gameplay.GameplayBrowserTests.setUpClass.__func__)
    select_board = gameplay.GameplayBrowserTests.select_board

    def setUp(self):
        self.context = self.browser.new_context(locale="en-US")
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.page.add_init_script(MOCK_MEDIA)

    def open(self, path="/"):
        self.page.goto(self.url + path)
        gameplay.expect(self.page.get_by_role("button", name="Settings", exact=True)).to_be_visible()

    def settings(self):
        self.page.get_by_role("button", name="Settings", exact=True).click()
        return self.page.locator("#audio-settings")

    def close_settings(self):
        self.page.get_by_role("button", name="Close Settings", exact=True).click()

    def tracks(self):
        return self.page.evaluate("window.audioCalls")

    def effects(self):
        return [name for name in self.tracks() if name != "harbour.wav"]

    def music_playing(self):
        self.page.wait_for_function("!document.querySelector('#background-music').paused")

    def test_defaults_require_gesture_and_use_one_music_element(self):
        self.open()
        self.assertEqual(self.tracks(), [])
        self.assertEqual(self.page.locator("audio[loop]").count(), 1)
        panel = self.settings()
        self.music_playing()
        gameplay.expect(panel.get_by_label("Master mute")).not_to_be_checked()
        gameplay.expect(panel.get_by_label("Background music")).to_be_checked()
        gameplay.expect(panel.get_by_label("Sound effects")).to_be_checked()
        gameplay.expect(panel.get_by_label("Music volume")).to_have_value("20")
        gameplay.expect(panel.get_by_label("Effects volume")).to_have_value("50")
        self.close_settings()
        self.page.get_by_role("button", name="How to Play").click()
        self.page.get_by_role("button", name="Close").click()
        self.assertEqual(self.tracks().count("harbour.wav"), 1)
        self.assertEqual(self.effects(), ["button.wav", "button.wav"])

    def test_independent_switches_mute_volumes_and_defaults(self):
        self.open()
        panel = self.settings()
        self.music_playing()
        panel.get_by_label("Sound effects").uncheck()
        self.assertFalse(self.page.locator("#background-music").evaluate("node => node.paused"))
        self.close_settings()
        self.page.get_by_role("button", name="How to Play").click()
        self.page.get_by_role("button", name="Close").click()
        self.assertEqual(self.effects(), [])
        self.settings()
        panel.get_by_label("Background music").uncheck()
        panel.get_by_label("Sound effects").check()
        self.close_settings()
        self.page.get_by_role("button", name="How to Play").click()
        self.page.get_by_role("button", name="Close").click()
        self.assertEqual(self.effects(), ["button.wav", "button.wav"])
        self.assertTrue(self.page.locator("#background-music").evaluate("node => node.paused"))
        self.settings()
        panel.get_by_label("Background music").check()
        self.music_playing()
        panel.get_by_label("Music volume").press("End")
        panel.get_by_label("Effects volume").press("Home")
        self.assertEqual(self.page.locator("#background-music").evaluate("node => node.volume"), 1)
        self.assertEqual(self.page.locator("#sound-effect").evaluate("node => node.volume"), 0)
        panel.get_by_label("Effects volume").press("End")
        panel.get_by_label("Master mute").check()
        self.assertTrue(self.page.locator("#background-music").evaluate("node => node.paused"))
        self.assertTrue(self.page.locator("#sound-effect").evaluate("node => node.paused"))
        panel.get_by_role("button", name="Restore Audio Defaults").click()
        self.music_playing()
        gameplay.expect(panel.get_by_label("Master mute")).not_to_be_checked()
        gameplay.expect(panel.get_by_label("Music volume")).to_have_value("20")
        gameplay.expect(panel.get_by_label("Effects volume")).to_have_value("50")

    def test_navigation_refresh_and_restart_preserve_preferences_and_position(self):
        board_url = f"{self.url}/deduction"
        restart = self.page.locator("#new-investigation")

        def continue_to_board():
            with self.page.expect_response(f"{self.url}/investigation/start") as started:
                self.page.get_by_role("button", name="Continue").click()
                gameplay.expect(self.page).to_have_url(board_url)
            self.assertEqual(started.value.status, 201)
            gameplay.expect(restart).to_be_enabled()

        self.open("/")
        panel = self.settings()
        self.music_playing()
        panel.get_by_label("Music volume").press("End")
        panel.get_by_label("Sound effects").uncheck()
        self.page.locator("#background-music").evaluate("node => { node.currentTime = 12.5; }")
        self.close_settings()
        self.page.get_by_role("link", name="Play Game").click()
        self.page.get_by_label("Player Name").fill("Audio Tester")
        continue_to_board()
        self.music_playing()
        self.assertEqual(self.page.locator("#background-music").evaluate("node => node.currentTime"), 12.5)
        self.page.reload()
        gameplay.expect(self.page).to_have_url(board_url)
        gameplay.expect(restart).to_be_enabled()
        self.music_playing()
        panel = self.settings()
        gameplay.expect(panel.get_by_label("Music volume")).to_have_value("100")
        gameplay.expect(panel.get_by_label("Sound effects")).not_to_be_checked()
        self.close_settings()
        self.page.once("dialog", lambda dialog: dialog.accept())
        restart.click()
        gameplay.expect(self.page).to_have_url(f"{self.url}/briefing?new=1")
        continue_to_board()
        self.settings()
        gameplay.expect(panel.get_by_label("Music volume")).to_have_value("100")
        gameplay.expect(panel.get_by_label("Sound effects")).not_to_be_checked()
        self.assertEqual(self.effects(), [])

    def test_malformed_preferences_defaults_and_volume_clamping(self):
        self.open()
        key = 'mystery-port:audio:preferences:v1'
        self.page.evaluate("(key) => localStorage.setItem(key, '{bad')", key)
        self.page.reload()
        panel = self.settings()
        gameplay.expect(panel.get_by_label("Music volume")).to_have_value("20")
        gameplay.expect(panel.get_by_label("Effects volume")).to_have_value("50")
        self.page.evaluate("""(key) => localStorage.setItem(key, JSON.stringify({
            musicVolume: 240, effectsVolume: -5, muted: 'true', music: false
        }))""", key)
        self.page.reload()
        panel = self.settings()
        gameplay.expect(panel.get_by_label("Music volume")).to_have_value("100")
        gameplay.expect(panel.get_by_label("Effects volume")).to_have_value("0")
        gameplay.expect(panel.get_by_label("Master mute")).not_to_be_checked()
        gameplay.expect(panel.get_by_label("Background music")).not_to_be_checked()

    def test_storage_failure_still_allows_page_local_settings(self):
        self.page.add_init_script("""Object.defineProperty(window, 'localStorage', {
            get() { throw new Error('Storage unavailable'); }
        })""")
        self.open()
        panel = self.settings()
        self.music_playing()
        panel.get_by_label("Master mute").check()
        gameplay.expect(self.page.locator("#audio-status")).to_contain_text("All audio muted")
        self.assertTrue(self.page.locator("#background-music").evaluate("node => node.paused"))

    def test_music_lock_prevents_two_tabs_from_playing_at_once(self):
        self.open()
        self.settings()
        self.music_playing()
        second = self.context.new_page()
        second.add_init_script(MOCK_MEDIA)
        second.goto(self.url)
        second.get_by_role("button", name="Settings", exact=True).click()
        second.wait_for_function("""async () => (await navigator.locks.query())
            .held.some(lock => lock.name === 'mystery-port:audio:music')""")
        locks = second.evaluate("navigator.locks.query()")
        self.assertEqual(sum(lock["name"] == "mystery-port:audio:music" for lock in locks["held"]), 1)
        playing = [
            page.locator("#background-music").evaluate("node => !node.paused")
            for page in (self.page, second)
        ]
        self.assertEqual(sum(playing), 1)

    def test_autoplay_rejection_recovers_and_asset_failure_keeps_controls_usable(self):
        self.open()
        self.page.evaluate("window.audioFailure = 'NotAllowedError'")
        self.settings()
        gameplay.expect(self.page.locator("#audio-status")).to_contain_text("Playback is blocked")
        self.page.evaluate("window.audioFailure = null")
        self.close_settings()
        self.page.get_by_role("button", name="How to Play").click()
        self.music_playing()
        self.page.get_by_role("button", name="Close").click()

        self.page.add_init_script("window.audioFailure = 'NotSupportedError'")
        self.open("/deduction")
        gameplay.expect(self.page.locator("#audio-status")).to_contain_text("Music unavailable")
        self.page.locator("#check-solution").click()
        gameplay.expect(self.page.locator("#board-feedback")).to_have_attribute("data-result", "incomplete")

    def test_selection_undo_redo_restart_and_verified_result_effects(self):
        self.open("/deduction")
        cell = self.page.get_by_role("combobox", name="Cargo, position 1", exact=True)
        cell.focus()
        self.page.keyboard.press("ArrowDown")
        gameplay.expect(cell).to_have_value("coffee")
        self.page.locator("#undo").click()
        self.page.locator("#redo").click()
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.locator("#new-investigation").click()
        self.assertEqual(self.effects(), ["selection.wav", "undo.wav", "redo.wav", "restart.wav"])

        answers = self.select_board()
        wrong = self.page.locator("#answer-1").locator(f'option:not([value="{answers[0]}"]):not([value=""])').first.get_attribute("value")
        self.page.locator("#answer-1").select_option(wrong)
        self.assertEqual(self.effects(), ["selection.wav", "undo.wav", "redo.wav", "restart.wav"])
        self.page.locator("#check-solution").click()
        gameplay.expect(self.page.locator("#board-feedback")).to_have_attribute("data-result", "incorrect")
        self.page.locator("#answer-1").select_option(answers[0])
        self.page.locator("#check-solution").click()
        gameplay.expect(self.page.locator("#victory-summary")).to_be_visible()
        self.assertEqual(self.effects()[-2:], ["incorrect.wav", "victory.wav"])
        self.page.reload()
        self.page.locator("#open-results").click()
        gameplay.expect(self.page.locator("#victory-summary")).to_be_visible()
        self.open("/history")
        gameplay.expect(self.page.locator("#history-records summary")).to_be_visible()
        self.assertEqual(self.effects(), [])

    def test_only_a_new_delivered_hint_plays_its_effect(self):
        self.open("/deduction")
        endpoint = "**/deduction/hint"

        def ask(accept=True):
            self.page.once("dialog", lambda dialog: dialog.accept() if accept else dialog.dismiss())
            self.page.locator("#request-hint").click()

        ask(False)
        fail = lambda route: route.fulfill(status=503, json={"status": "unavailable", "message": "Try again."})
        self.page.route(endpoint, fail)
        ask()
        gameplay.expect(self.page.locator("#hint-status")).to_have_text("Try again.")
        self.page.unroute(endpoint, fail)

        requests = []
        hold = lambda route: requests.append(route)
        self.page.route(endpoint, hold)
        ask()
        gameplay.expect(self.page.locator("#hint-status")).to_contain_text("Looking")
        self.page.get_by_role("combobox", name="Cargo, position 1", exact=True).select_option("coffee")
        with self.page.expect_response(endpoint):
            requests[0].continue_()
        gameplay.expect(self.page.locator("#request-hint")).to_be_enabled()
        self.page.unroute(endpoint, hold)
        self.assertEqual(self.effects(), [])
        ask()
        gameplay.expect(self.page.locator("#hint-status")).to_contain_text("Hint delivered")
        self.page.locator("#request-hint").click()
        gameplay.expect(self.page.locator("#hint-status")).to_contain_text("Saved hint")
        self.assertEqual(self.effects(), ["hint.wav"])


if __name__ == "__main__":
    unittest.main()