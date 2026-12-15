import {
    SCORING, elapsedSeconds, formatElapsed, investigationScore, isUsefulHint,
    recordHint, recordVerification, startInvestigation,
} from './investigation.js';
import {completionDate, makeCompletion, saveCompletion, validateCompletion} from './history_store.js';
import {playEffect} from './audio.js';
import {connectShips, renderShips} from './ships.js';
import {
    investigationKey, requestHeaders, savedInvestigation, startRanked, takeInvestigation, unrankedNotice,
} from './ranked_game.js';

const form = document.querySelector('#deduction-form');
const rows = Array.from(form.querySelectorAll('[data-category]'), (row) => ({
    category: row.dataset.category,
    cells: Array.from(row.querySelectorAll('select')),
}));
const categories = Object.fromEntries(rows.map(({category, cells}) => [
    category, Array.from(cells[0].options, (option) => option.value).filter(Boolean),
]));
const answers = Array.from(form.querySelectorAll('[data-answer]'));
const clues = Array.from(form.querySelectorAll('[data-clue]'));
const cellTotal = rows.reduce((total, row) => total + row.cells.length, 0);
const progress = document.querySelector('#board-progress');
const count = document.querySelector('#board-count');
const answerCount = document.querySelector('#answer-count');
const elapsed = document.querySelector('#elapsed-time');
const score = document.querySelector('#investigation-score');
const scoreLabel = document.querySelector('#score-label');
const attempts = document.querySelector('#incorrect-attempts');
const hintsUsed = document.querySelector('#hints-used');
const hintButton = document.querySelector('#request-hint');
const hintStatus = document.querySelector('#hint-status');
const hintPanel = document.querySelector('#hint-panel');
const undo = document.querySelector('#undo');
const redo = document.querySelector('#redo');
const reset = document.querySelector('#reset-board');
const restart = document.querySelector('#new-investigation');
const check = document.querySelector('#check-solution');
const verifySaved = document.querySelector('#verify-saved');
const legacyStatus = document.querySelector('#legacy-status');
const summary = document.querySelector('#victory-summary');
const openResults = document.querySelector('#open-results');
const playAgain = document.querySelector('#play-again');
for (const button of [undo, redo, restart, check, verifySaved, hintButton]) {
    button.dataset.audioManaged = '';
}
const feedback = document.querySelector('#board-feedback');
const storageFeedback = document.querySelector('#storage-feedback');
const storageKey = form.dataset.storageKey;
const newPlayer = takeInvestigation();
let launching = Boolean(newPlayer);
const rankStatus = document.querySelector('#ranking-status');
const victoryRanking = document.querySelector('#victory-ranking');
const storageErrors = new Set();
const past = [];
const future = [];
let boardVersion = 0;
let pending = null;
let pendingHint = null;
let timer = null;

function readForm() {
    return {
        board: Object.fromEntries(rows.map(({category, cells}) => [
            category, cells.map((cell) => cell.value),
        ])),
        answers: answers.map((select) => select.value),
        clues: clues.map((checkbox) => checkbox.checked),
    };
}

function validSelections(values, selects) {
    return Array.isArray(values) && values.length === selects.length
        && selects.every((select, index) => Array.from(select.options)
            .some((option) => option.value === values[index]));
}

function uniqueValues(values) {
    const filled = values.filter(Boolean);
    return new Set(filled).size === filled.length;
}

function restoreBoard(fallback = readForm()) {
    try {
        const saved = JSON.parse(localStorage.getItem(storageKey));
        if (saved?.board && Object.keys(saved.board).length === rows.length
            && rows.every(({category, cells}) => {
                const values = saved.board[category];
                return validSelections(values, cells) && uniqueValues(values);
            }) && validSelections(saved.answers, answers) && Array.isArray(saved.clues)
            && saved.clues.length === clues.length
            && saved.clues.every((value) => typeof value === 'boolean')) {
            return saved;
        }
    } catch {
        // Use the fallback if storage is blocked or unreadable.
    }
    return fallback;
}

function save(key, state) {
    try {
        localStorage.setItem(key, JSON.stringify(state));
        storageErrors.delete(key);
    } catch {
        storageErrors.add(key);
    }
    storageFeedback.textContent = storageErrors.size ? 'This browser could not save your progress.' : '';
}

let current = launching ? readForm() : restoreBoard();
let investigation = launching
    ? {...startInvestigation(), playerName: newPlayer}
    : savedInvestigation() ?? startInvestigation();

connectShips(rows);

function mergeRanked(stats) {
    if (!stats) return;
    investigation = {...investigation,
        startedAt: stats.startedAt,
        clockOffset: stats.serverNow - Date.now(),
        hintsUsed: stats.hintsUsed,
        incorrectAttempts: stats.incorrectAttempts,
    };
}

function continueUnranked() {
    investigation = {...investigation, rankToken: null, rankUnavailable: true};
    rankStatus.textContent = unrankedNotice;
    save(investigationKey, investigation);
}

async function updateVictoryRank() {
    if (!investigation.completion || !investigation.rankToken) return;
    const {id} = investigation;
    victoryRanking.textContent = 'Ranked investigation.';
    let currentRank = null;
    try {
        const response = await fetch(form.dataset.rankingsUrl, {
            headers: requestHeaders(investigation, false), signal: AbortSignal.timeout(5000),
        });
        if (response.ok) ({currentRank} = await response.json());
    } catch {
        // The saved ranked result can still be viewed when standings are available again.
    }
    if (investigation.id === id) {
        victoryRanking.textContent = currentRank === null
            ? 'Ranked investigation. Current rank unavailable.'
            : `Ranked investigation. Your current rank is ${currentRank}.`;
    }
}

function restoreCompletion() {
    const record = validateCompletion(investigation.completion, categories);
    if (!record || record.id !== investigation.id || record.completedAt !== investigation.completedAt
        || record.score !== investigationScore(investigation)
        || record.elapsedSeconds !== elapsedSeconds(investigation)
        || record.hintsUsed !== investigation.hintsUsed
        || record.incorrectAttempts !== investigation.incorrectAttempts) {
        investigation.completion = null;
        return;
    }
    investigation.completion = record;
    current = {...current, board: record.board, answers: record.answers};
}

function completed() {
    return investigation.completedAt !== null;
}

function renderVictory() {
    const record = investigation.completion;
    openResults.hidden = !record;
    document.querySelector('#legacy-summary').hidden = !completed() || Boolean(record);
    if (!record) {
        summary.close();
        return;
    }
    if (!investigation.rankToken) victoryRanking.textContent = 'Unranked investigation.';
    for (const [field, value] of Object.entries({
        player: investigation.playerName || 'Unnamed',
        score: record.score.toLocaleString(),
        elapsed: formatElapsed(record.elapsedSeconds),
        hints: record.hintsUsed,
        attempts: record.incorrectAttempts,
        date: completionDate(record.completedAt),
    })) {
        document.querySelector(`#victory-${field}`).textContent = value;
    }
    document.querySelectorAll('[data-verified-answer]').forEach((answer, index) => {
        answer.textContent = `${record.answers[index]} ship`;
    });
}

function showResults() {
    if (!investigation.completion || summary.open) return;
    summary.showModal();
    document.querySelector('#victory-title').focus();
}

openResults.addEventListener('click', showResults);
summary.addEventListener('close', () => {
    if (!openResults.hidden) openResults.focus({preventScroll: true});
});

function archiveCompletion() {
    const record = investigation.completion;
    document.querySelector('#history-save-status').textContent =
        record && !saveCompletion(record, categories)
            ? 'This browser could not save the result to history. Reopening the board will retry.' : '';
}

function showFeedback(message, result = '') {
    feedback.textContent = message;
    feedback.dataset.result = result;
}

function renderInvestigation() {
    document.querySelector('#active-player').textContent = investigation.playerName || 'Unranked';
    const now = Date.now();
    elapsed.textContent = formatElapsed(elapsedSeconds(investigation, now));
    score.textContent = investigationScore(investigation, now).toLocaleString();
    scoreLabel.textContent = investigation.completedAt === null ? 'Score' : 'Final score';
    attempts.textContent = investigation.incorrectAttempts.toLocaleString();
    hintsUsed.textContent = investigation.hintsUsed.toLocaleString();
}

function syncActions() {
    const busy = launching || pending !== null || pendingHint !== null;
    restart.disabled = launching || Boolean(investigation.rankToken && busy);
    check.disabled = busy || completed();
    hintButton.disabled = check.disabled;
    verifySaved.disabled = busy || !completed() || Boolean(investigation.completion);
    if (completed()) {
        hintPanel.hidden = true;
        hintStatus.textContent = 'Hints are unavailable after completion.';
    }
}

function syncTimer() {
    renderInvestigation();
    if (investigation.completedAt === null && timer === null) {
        timer = window.setInterval(renderInvestigation, 1000);
    } else if (investigation.completedAt !== null && timer !== null) {
        window.clearInterval(timer);
        timer = null;
    }
}

function render() {
    // Keep the submitted revision stable while the server charges or finalizes a ranked request.
    const locked = completed() || launching || Boolean(investigation.rankToken && (pending || pendingHint));
    let filled = 0;
    for (const {category, cells} of rows) {
        const values = current.board[category];
        const selected = new Set(values.filter(Boolean));
        filled += selected.size;
        cells.forEach((cell, index) => {
            cell.value = values[index];
            cell.disabled = locked;
            for (const option of cell.options) {
                option.disabled = selected.has(option.value) && option.value !== cell.value;
            }
        });
    }
    answers.forEach((select, index) => {
        select.value = current.answers[index];
        select.disabled = locked;
    });
    clues.forEach((checkbox, index) => {
        checkbox.checked = current.clues[index];
        checkbox.disabled = locked;
    });
    const answered = current.answers.filter(Boolean).length;
    progress.value = filled + answered;
    count.textContent = `${filled} of ${cellTotal} cells filled`;
    answerCount.textContent = `${answered} of ${answers.length} questions answered`;
    undo.disabled = locked || past.length === 0;
    redo.disabled = locked || future.length === 0;
    reset.disabled = locked || !(filled || answered || current.clues.some(Boolean));
    renderShips(current.board, locked);
    renderVictory();
    syncActions();
}

function apply(next) {
    current = next;
    boardVersion += 1;
    showFeedback('');
    hintPanel.hidden = true;
    hintStatus.textContent = pendingHint ? 'Board changed. The pending hint will be discarded.' : '';
    render();
    save(storageKey, current);
}

function commit(next) {
    past.push(current);
    future.length = 0;
    apply(next);
}

form.addEventListener('change', (event) => {
    if (completed() || launching || (investigation.rankToken && (pending || pendingHint))) {
        render();
        return;
    }
    const next = readForm();
    if (Object.values(next.board).every(uniqueValues)) {
        commit(next);
        if (event.isTrusted && event.target.matches('select')) playEffect('selection');
    } else {
        render();
        showFeedback('Each value can appear only once in its row.');
    }
});

undo.addEventListener('click', (event) => {
    if (completed() || !past.length) return;
    future.push(current);
    apply(past.pop());
    (undo.disabled ? redo : undo).focus();
    if (event.isTrusted) playEffect('undo');
});

redo.addEventListener('click', (event) => {
    if (completed() || !future.length) return;
    past.push(current);
    apply(future.pop());
    (redo.disabled ? undo : redo).focus();
    if (event.isTrusted) playEffect('redo');
});

reset.addEventListener('click', () => {
    if (completed()) return;
    if (window.confirm('Clear the board, the answers and the clue checklist?')) {
        form.reset();
        commit(readForm());
        undo.focus();
    }
});

function restartInvestigation(event) {
    if (!window.confirm('Start a new investigation and clear the board, timer and score?')) return;
    if (investigation.playerName || event.currentTarget === playAgain) {
        if (event.isTrusted) playEffect('restart');
        location.assign(form.dataset.briefingUrl);
        return;
    }
    pending = null;
    pendingHint = null;
    investigation = startInvestigation();
    legacyStatus.textContent = '';
    past.length = 0;
    future.length = 0;
    form.reset();
    apply(readForm());
    save(investigationKey, investigation);
    syncTimer();
    if (event.isTrusted) playEffect('restart');
}

restart.addEventListener('click', restartInvestigation);
playAgain.addEventListener('click', restartInvestigation);

function fillList(selector, lines) {
    document.querySelector(selector).replaceChildren(...lines.map((line) => {
        const item = document.createElement('li');
        item.textContent = line;
        return item;
    }));
}

function showHint(hint, cached) {
    const describe = ({category, position, value}) => `${category}, position ${position} — ${value}`;
    const action = hint.hint_type === 'deduction' ? 'Consider' : 'Review';
    document.querySelector('#hint-message').textContent = hint.message;
    document.querySelector('#hint-explanation').textContent = hint.explanation;
    fillList('#hint-cells', [
        ...hint.cells.map((entry) => `${action} ${describe(entry)}`),
        ...hint.supporting_cells.map((entry) => `Uses ${describe(entry)}`),
    ]);
    fillList('#hint-clues', hint.clues.map(({number, text}) => `Clue ${number} · ${text}`));
    hintPanel.hidden = false;
    hintStatus.textContent = cached ? 'Saved hint shown again. No points deducted.' : 'Hint delivered. 100 points deducted.';
}

hintButton.addEventListener('click', async (event) => {
    if (pending || pendingHint || investigation.completedAt !== null) return;
    const board = current.board;
    const key = JSON.stringify(rows.map(({category}) => board[category]));
    const cached = investigation.hints.find((entry) => entry.board === key);
    if (cached) {
        showHint(cached.hint, true);
        return;
    }
    if (investigationScore(investigation) < SCORING.hintPenalty) {
        hintStatus.textContent = 'A new hint requires at least 100 points.';
        return;
    }
    if (!window.confirm('Request a hint? A useful hint costs 100 points.')) return;

    const attempt = {boardVersion, investigationId: investigation.id};
    pendingHint = attempt;
    const rankedRequest = Boolean(investigation.rankToken);
    if (rankedRequest) render();
    else syncActions();
    hintPanel.hidden = true;
    hintStatus.textContent = 'Looking for a useful hint…';
    try {
        const response = await fetch(hintButton.dataset.url, {
            method: 'POST',
            headers: requestHeaders(investigation),
            body: JSON.stringify({board}),
            signal: AbortSignal.timeout(8000),
        });
        const hint = await response.json();
        if (pendingHint !== attempt || !isCurrent(attempt) || completed()) return;
        if (hint.rankedUnavailable) continueUnranked();
        if (!response.ok || !isUsefulHint(hint)) {
            hintStatus.textContent = hint.status === 'no_hint' || !response.ok
                ? hint.message || 'The hint could not be loaded.' : 'The hint could not be loaded.';
            return;
        }
        const updated = hint.ranked
            ? {...investigation, hints: [...investigation.hints, {board: key, hint}]}
            : recordHint(investigation, key, hint);
        if (updated === investigation) {
            hintStatus.textContent = 'A new hint requires at least 100 points.';
            return;
        }
        investigation = updated;
        mergeRanked(hint.ranked);
        save(investigationKey, investigation);
        renderInvestigation();
        showHint(hint, hint.cached === true);
        if (event.isTrusted) playEffect('hint');
    } catch {
        if (pendingHint === attempt && isCurrent(attempt)) {
            hintStatus.textContent = 'The hint could not be loaded. Please try again.';
        }
    } finally {
        if (pendingHint === attempt) {
            pendingHint = null;
            if (rankedRequest) {
                render();
                hintButton.focus();
            } else syncActions();
        }
    }
});

function isCurrent(attempt) {
    return attempt.boardVersion === boardVersion && attempt.investigationId === investigation.id;
}

async function verifySubmission(legacy = false, audible = false) {
    if (pending || pendingHint || (legacy ? verifySaved.disabled : completed())) return;
    const attempt = {boardVersion, investigationId: investigation.id};
    const submission = structuredClone({board: current.board, answers: current.answers});
    pending = attempt;
    const rankedRequest = Boolean(investigation.rankToken);
    if (rankedRequest) render();
    else syncActions();
    const report = legacy ? (message) => { legacyStatus.textContent = message; } : showFeedback;
    report('Checking your submission…');
    try {
        const response = await fetch(form.action, {
            method: 'POST',
            headers: requestHeaders(investigation),
            body: JSON.stringify(submission),
            signal: AbortSignal.timeout(10000),
        });
        const result = await response.json();
        // A response must match both the submitted board revision and the active investigation.
        if (pending !== attempt || !isCurrent(attempt)) return;

        if (result.rankedUnavailable) continueUnranked();
        mergeRanked(result.ranked);
        if (response.ok && result.status === 'correct') {
            const frozen = result.ranked
                ? {...investigation, completedAt: result.ranked.completedAt}
                : recordVerification(investigation, 'correct', Date.now() + (investigation.clockOffset ?? 0));
            const completion = makeCompletion(frozen, submission, categories);
            if (!completion) throw new Error('Invalid completion snapshot');
            investigation = {...frozen, completion};
            restoreCompletion();
            save(investigationKey, investigation);
            archiveCompletion();
            render();
            syncTimer();
            showFeedback(result.message, result.status);
            updateVictoryRank();
            if (!legacy) {
                showResults();
                if (audible) playEffect('victory');
            }
        } else if (legacy) {
            report('The saved board could not be verified. You can start a new investigation.');
        } else {
            if (response.ok && result.status === 'incorrect') {
                if (!result.ranked) investigation = recordVerification(investigation, result.status);
                save(investigationKey, investigation);
                syncTimer();
                if (audible) playEffect('incorrect');
            }
            report(result.message, result.status);
        }
    } catch {
        if (pending === attempt && isCurrent(attempt)) {
            report('The board could not be checked. Please try again.');
        }
    } finally {
        if (pending === attempt) {
            pending = null;
            if (rankedRequest) {
                render();
                if (!completed()) check.focus();
            } else syncActions();
        }
    }
}

form.addEventListener('submit', (event) => {
    event.preventDefault();
    verifySubmission(false, event.isTrusted);
});
verifySaved.addEventListener('click', () => verifySubmission(true));

window.addEventListener('pageshow', (event) => {
    if (!event.persisted) return;
    summary.close();
    const restored = savedInvestigation();
    if (restored && restored.id !== investigation.id) {
        pending = null;
        pendingHint = null;
        hintPanel.hidden = true;
        hintStatus.textContent = '';
    }
    investigation = restored ?? investigation;
    rankStatus.textContent = investigation.rankUnavailable ? unrankedNotice : '';
    const savedBoard = restoreBoard(current);
    if (JSON.stringify(savedBoard) !== JSON.stringify(current)) {
        current = savedBoard;
        past.length = 0;
        future.length = 0;
        boardVersion += 1;
        showFeedback('');
        hintPanel.hidden = true;
        hintStatus.textContent = '';
    }
    restoreCompletion();
    archiveCompletion();
    render();
    syncTimer();
    updateVictoryRank();
});

async function launchRanked() {
    rankStatus.textContent = 'Starting ranked investigation…';
    try {
        const ranked = await startRanked(form.dataset.startUrl, newPlayer);
        investigation = {...investigation, ...ranked};
        rankStatus.textContent = '';
    } catch {
        continueUnranked();
    } finally {
        launching = false;
        save(investigationKey, investigation);
        render();
        syncTimer();
    }
}

restoreCompletion();
archiveCompletion();
render();
if (investigation.rankUnavailable) rankStatus.textContent = unrankedNotice;
if (launching) {
    save(storageKey, current);
    save(investigationKey, investigation);
    launchRanked();
} else {
    save(investigationKey, investigation);
    syncTimer();
    updateVictoryRank();
}