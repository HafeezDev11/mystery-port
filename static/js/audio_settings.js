import {activateAudio, DEFAULT_AUDIO, setAudioPreferences, subscribeAudio} from './audio.js';

const panel = document.getElementById('audio-settings');
const status = document.getElementById('audio-status');
const switches = [...panel.querySelectorAll('input[type="checkbox"]')];
const sliders = [...panel.querySelectorAll('input[type="range"]')];
let opener = null;

const musicMessages = {
    waiting: 'Music starts after you interact.',
    starting: 'Starting music…',
    playing: 'Music playing.',
    blocked: 'Playback is blocked. Interact again to start music.',
    muted: 'All audio muted.',
    off: 'Music off.',
    paused: 'Music paused.',
    unavailable: 'Music unavailable. You can keep playing.',
};

subscribeAudio((preferences, state) => {
    for (const input of switches) input.checked = preferences[input.name];
    for (const input of sliders) {
        input.value = preferences[input.name];
        panel.querySelector(`output[for="${input.id}"]`).textContent = `${input.value}%`;
    }
    const effectsOn = !preferences.muted && preferences.effects && preferences.effectsVolume > 0;
    const message = `${musicMessages[state]} Sound effects ${effectsOn ? 'on' : 'off'}.`;
    if (status.textContent !== message) status.textContent = message;
});

for (const input of switches) {
    input.addEventListener('change', (event) => {
        if (!event.isTrusted) return;
        setAudioPreferences({[input.name]: input.checked});
        activateAudio();
    });
}
for (const input of sliders) {
    input.addEventListener('input', (event) => {
        if (!event.isTrusted) return;
        setAudioPreferences({[input.name]: input.valueAsNumber});
        activateAudio();
    });
}
for (const button of document.querySelectorAll('[data-audio-open]')) {
    button.addEventListener('click', (event) => {
        opener = button;
        panel.showModal();
        if (event.isTrusted) activateAudio();
    });
}
panel.addEventListener('close', () => opener?.focus());

document.getElementById('audio-defaults').addEventListener('click', (event) => {
    if (!event.isTrusted) return;
    setAudioPreferences(DEFAULT_AUDIO);
    activateAudio();
});