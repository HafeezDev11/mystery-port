import {queueInvestigation, savedInvestigation} from './ranked_game.js';

const form = document.querySelector('#player-form');
const input = document.querySelector('#player-name');
const status = document.querySelector('#player-status');
const resume = document.querySelector('#resume-investigation');
const forceNew = new URLSearchParams(location.search).has('new');
const nameKey = (name) => name.normalize('NFKC').trim().replace(/\s+/gu, ' ').toLowerCase();

function initialize() {
    const saved = savedInvestigation();
    input.value = saved?.playerName ?? '';
    resume.hidden = forceNew || !saved || saved.completedAt !== null || Boolean(saved.playerName);
    status.textContent = '';
}

form.addEventListener('submit', (event) => {
    event.preventDefault();
    const name = input.value.trim().normalize('NFC');
    const message = /[\p{Cc}\p{Cf}\p{Cs}]/u.test(input.value)
        ? 'Player names cannot contain control or invisible formatting characters.'
        : !name ? 'Enter your name.' : [...name].length > 30 ? 'Use at most 30 characters for your name.' : '';
    status.textContent = message;
    if (message) {
        input.setAttribute('aria-invalid', 'true');
        input.focus();
        return;
    }
    input.removeAttribute('aria-invalid');
    const saved = savedInvestigation();
    const unfinished = saved && saved.completedAt === null;
    const same = unfinished && saved.playerName && nameKey(saved.playerName) === nameKey(name);
    if (!forceNew && same) {
        location.assign(form.action);
        return;
    }
    if (!forceNew && unfinished
        && !window.confirm('Replace the unfinished investigation and clear its progress?')) return;
    try {
        queueInvestigation(name);
    } catch {
        status.textContent = 'This browser could not prepare a saved investigation. You can play unranked.';
        resume.textContent = 'Continue unranked';
        resume.hidden = false;
        return;
    }
    location.assign(form.action);
});
input.addEventListener('input', () => {
    input.removeAttribute('aria-invalid');
    status.textContent = '';
});
window.addEventListener('pageshow', (event) => { if (event.persisted) initialize(); });
initialize();
input.disabled = false;
form.querySelector("button[type=submit]").disabled = false;