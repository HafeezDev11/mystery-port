export const DEFAULT_AUDIO = Object.freeze({
    muted: false, music: true, effects: true, musicVolume: 20, effectsVolume: 50,
});

export const AUDIO_KEY = 'mystery-port:audio:preferences:v1';
const PLAYBACK_KEY = 'mystery-port:audio:playback:v1';
const MUSIC_LOCK = 'mystery-port:audio:music';
const effects = new Set(['button', 'selection', 'undo', 'redo', 'hint', 'incorrect', 'victory', 'restart']);
const music = document.getElementById('background-music');
const effect = document.getElementById('sound-effect');
const listeners = new Set();

function readStorage(scope, key) {
    try {
        return JSON.parse(window[scope].getItem(key));
    } catch {
        return null;
    }
}

function writeStorage(scope, key, value) {
    try {
        window[scope].setItem(key, JSON.stringify(value));
    } catch {
        // Audio still works for this page when storage is unavailable.
    }
}

function normalize(source) {
    const value = (key) => typeof source?.[key] === 'boolean' ? source[key] : DEFAULT_AUDIO[key];
    const volume = (key) => Number.isFinite(source?.[key])
        ? Math.round(Math.max(0, Math.min(100, source[key]))) : DEFAULT_AUDIO[key];
    return {
        muted: value('muted'), music: value('music'), effects: value('effects'),
        musicVolume: volume('musicVolume'), effectsVolume: volume('effectsVolume'),
    };
}

const savedPlayback = readStorage('sessionStorage', PLAYBACK_KEY);
let preferences = normalize(readStorage('localStorage', AUDIO_KEY));
let activated = savedPlayback?.activated === true;
let position = Number.isFinite(savedPlayback?.position) ? Math.max(0, savedPlayback.position) : 0;
let musicState = 'waiting';
let available = true;
let activePage = true;
let job = null;
let lastSaved = 0;

function notify(state = musicState) {
    musicState = state;
    for (const listener of listeners) listener({...preferences}, musicState);
}

export function subscribeAudio(listener) {
    listeners.add(listener);
    listener({...preferences}, musicState);
}

function savePlayback() {
    if (music.readyState >= 1 && Number.isFinite(music.currentTime)) position = music.currentTime;
    writeStorage('sessionStorage', PLAYBACK_KEY, {activated, position});
}

function stopMusic() {
    if (!job) return;
    const previous = job;
    job = null;
    music.pause();
    savePlayback();
    previous.controller.abort();
    previous.release?.();
}

function stopEffect() {
    effect.pause();
}

function shouldPlay() {
    if (preferences.muted) return 'muted';
    if (!preferences.music || preferences.musicVolume === 0) return 'off';
    if (!available) return 'unavailable';
    if (!activePage || document.hidden) return 'paused';
    if (!activated) return 'waiting';
    return null;
}

function syncMusic() {
    const inactive = shouldPlay();
    if (inactive) {
        stopMusic();
        notify(inactive);
        return;
    }
    if (job) return;

    const next = {controller: new AbortController(), release: null};
    job = next;
    notify('starting');
    const play = async () => {
        if (job !== next) return;
        const released = new Promise((resolve) => { next.release = resolve; });
        try {
            await music.play();
            if (job !== next) return;
            notify('playing');
            await released;
        } catch (error) {
            if (job !== next) return;
            if (error.name === 'NotAllowedError') {
                notify('blocked');
            } else {
                available = false;
                notify('unavailable');
            }
        } finally {
            if (job === next) job = null;
        }
    };

    // Hold the lock for the lifetime of playback, so same-origin tabs cannot overlap.
    if (navigator.locks) {
        navigator.locks.request(MUSIC_LOCK, {signal: next.controller.signal}, play).catch(() => {
            if (job === next) {
                job = null;
                notify('paused');
            }
        });
    } else {
        void play();
    }
}

function applyPreferences() {
    music.volume = preferences.musicVolume / 100;
    effect.volume = preferences.effectsVolume / 100;
    if (preferences.muted || !preferences.effects || preferences.effectsVolume === 0) stopEffect();
    syncMusic();
    notify();
}

export function setAudioPreferences(changes) {
    preferences = normalize({...preferences, ...changes});
    writeStorage('localStorage', AUDIO_KEY, preferences);
    applyPreferences();
}

export function activateAudio() {
    if (!activated) {
        activated = true;
        savePlayback();
    }
    syncMusic();
}

export function playEffect(name) {
    if (!activated || !activePage || document.hidden || preferences.muted
        || !preferences.effects || preferences.effectsVolume === 0 || !effects.has(name)) return;
    try {
        effect.pause();
        const source = new URL(`${effect.dataset.directory}${name}.wav`, document.baseURI).href;
        if (effect.src !== source) effect.src = source;
        effect.currentTime = 0;
        effect.play()?.catch(() => {});
    } catch {
        // An unavailable sound must never interrupt a gameplay action.
    }
}

function restorePosition() {
    if (Number.isFinite(music.duration) && music.duration > 0) {
        music.currentTime = position % music.duration;
    }
}

function restorePlayback() {
    const latest = readStorage('sessionStorage', PLAYBACK_KEY);
    if (latest?.activated === true) activated = true;
    if (Number.isFinite(latest?.position)) {
        position = Math.max(0, latest.position);
        if (music.readyState >= 1) restorePosition();
    }
}

music.addEventListener('loadedmetadata', restorePosition);
if (music.readyState >= 1) restorePosition();

music.addEventListener('timeupdate', () => {
    const now = performance.now();
    if (now - lastSaved >= 2000) {
        lastSaved = now;
        savePlayback();
    }
});
music.addEventListener('error', () => {
    available = false;
    syncMusic();
});

document.addEventListener('click', (event) => {
    if (!event.isTrusted || event.target.closest('#audio-settings')) return;
    activateAudio();
    const button = event.target.closest('button, a.button');
    if (button && !button.disabled && !button.hasAttribute('data-audio-managed')) playEffect('button');
}, true);
document.addEventListener('keydown', (event) => {
    if (event.isTrusted && !event.target.closest('#audio-settings')
        && ['Enter', ' ', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(event.key)) {
        activateAudio();
    }
}, true);

document.addEventListener('visibilitychange', () => {
    if (document.hidden) stopEffect();
    syncMusic();
});
window.addEventListener('pagehide', () => {
    activePage = false;
    stopEffect();
    syncMusic();
});
window.addEventListener('pageshow', (event) => {
    activePage = true;
    // A cached document still has the position it held when it was left.
    if (event.persisted) restorePlayback();
    syncMusic();
});
window.addEventListener('storage', (event) => {
    // A departing page can save its position after the cached page is shown.
    if (event.key === PLAYBACK_KEY && event.storageArea === window.sessionStorage) {
        if (activePage) {
            restorePlayback();
            syncMusic();
        }
        return;
    }
    if (event.key !== AUDIO_KEY && event.key !== null) return;
    preferences = normalize(readStorage('localStorage', AUDIO_KEY));
    applyPreferences();
});

applyPreferences();