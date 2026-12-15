export const SCORING = Object.freeze({
    startingPoints: 1000,
    secondsPerPoint: 10,
    incorrectPenalty: 50,
    hintPenalty: 100,
});

function newId() {
    return Array.from(crypto.getRandomValues(new Uint8Array(16)),
        (byte) => byte.toString(16).padStart(2, '0')).join('');
}

export function isInvestigationId(value) {
    return typeof value === 'string' && /^[0-9a-f]{32}$/.test(value);
}

export function startInvestigation(now = Date.now()) {
    return {id: newId(), startedAt: now, completedAt: null, completion: null,
        incorrectAttempts: 0, hintsUsed: 0, hints: []};
}

export function isUsefulHint(hint) {
    const isCell = (cell) => cell && typeof cell.category === 'string'
        && typeof cell.value === 'string' && Number.isInteger(cell.position)
        && cell.position >= 1 && cell.position <= 5;
    return hint?.status === 'useful' && ['deduction', 'contradiction'].includes(hint.hint_type)
        && typeof hint.message === 'string' && typeof hint.explanation === 'string'
        && Array.isArray(hint.clues) && hint.clues.every((clue) => clue
            && Number.isInteger(clue.number) && clue.number >= 1 && clue.number <= 17
            && typeof clue.text === 'string')
        && Array.isArray(hint.cells) && hint.cells.length > 0 && hint.cells.every(isCell)
        && Array.isArray(hint.supporting_cells) && hint.supporting_cells.every(isCell);
}

export function parseInvestigation(raw, now = Date.now()) {
    let saved;
    try {
        saved = JSON.parse(raw);
    } catch {
        return null;
    }
    const ranked = typeof saved?.rankToken === 'string' && /^[0-9a-f]{64}$/.test(saved.rankToken);
    const clockOffset = Number.isSafeInteger(saved?.clockOffset) ? saved.clockOffset : 0;
    const effectiveNow = now + clockOffset;
    const isCount = (value) => Number.isSafeInteger(value) && value >= 0;
    if (!saved || !isCount(saved.startedAt) || saved.startedAt > Math.max(now, effectiveNow) + 1000
        || !isCount(saved.incorrectAttempts)) {
        return null;
    }
    if (saved.completedAt !== null && (!isCount(saved.completedAt)
        || saved.completedAt < saved.startedAt || saved.completedAt > Math.max(now, effectiveNow) + 1000)) {
        return null;
    }
    const hintsUsed = saved.hintsUsed === undefined ? 0 : saved.hintsUsed;
    if (!isCount(hintsUsed)) return null;
    const hints = Array.isArray(saved.hints) ? saved.hints.filter((entry) =>
        entry && typeof entry.board === 'string' && isUsefulHint(entry.hint)
    ).slice(0, Math.min(hintsUsed, SCORING.startingPoints / SCORING.hintPenalty)) : [];
    return {
        id: isInvestigationId(saved.id) ? saved.id : newId(),
        startedAt: saved.startedAt,
        completedAt: saved.completedAt,
        completion: saved.completedAt === null ? null : saved.completion ?? null,
        incorrectAttempts: saved.incorrectAttempts,
        hintsUsed,
        hints,
        playerName: typeof saved.playerName === 'string' && [...saved.playerName].length <= 30
            ? saved.playerName : null,
        rankToken: ranked ? saved.rankToken : null,
        clockOffset,
        rankUnavailable: saved.rankUnavailable === true,
    };
}

export function elapsedSeconds(state, now = Date.now()) {
    return Math.floor(Math.max(0, (state.completedAt ?? (now + (state.clockOffset ?? 0))) - state.startedAt) / 1000);
}

export function formatElapsed(seconds) {
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor(seconds / 60) % 60;
    return [hours, minutes, seconds % 60].map((part) => String(part).padStart(2, '0')).join(':');
}

export function investigationScore(state, now = Date.now()) {
    const timePenalty = Math.floor(elapsedSeconds(state, now) / SCORING.secondsPerPoint);
    return Math.max(0, SCORING.startingPoints - timePenalty
        - state.incorrectAttempts * SCORING.incorrectPenalty - state.hintsUsed * SCORING.hintPenalty);
}

export function recordHint(state, board, hint, now = Date.now()) {
    if (state.completedAt !== null || investigationScore(state, now) < SCORING.hintPenalty
        || !isUsefulHint(hint) || state.hints.some((entry) => entry.board === board)) {
        return state;
    }
    return {...state, hintsUsed: state.hintsUsed + 1, hints: [...state.hints, {board, hint}]};
}

export function recordVerification(state, status, now = Date.now()) {
    if (state.completedAt !== null) return state;
    if (status === 'correct') {
        return {...state, completedAt: Math.max(state.startedAt, now)};
    }
    if (status === 'incorrect') {
        return {...state, incorrectAttempts: Math.min(state.incorrectAttempts + 1, Number.MAX_SAFE_INTEGER)};
    }
    return state;
}