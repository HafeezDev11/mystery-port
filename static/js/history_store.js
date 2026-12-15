import {SCORING, elapsedSeconds, investigationScore, isInvestigationId} from './investigation.js';

const HISTORY_KEY = 'mystery-port:MP-001:history:v1';
const HISTORY_LIMIT = 100;
const isCount = (value) => Number.isSafeInteger(value) && value >= 0;

export function validateCompletion(record, categories) {
    if (!record || !isInvestigationId(record.id) || !isCount(record.completedAt)
        || record.completedAt > 8.64e15 || !isCount(record.elapsedSeconds)
        || record.elapsedSeconds > Math.floor(record.completedAt / 1000)
        || !isCount(record.hintsUsed) || !isCount(record.incorrectAttempts)
        || !isCount(record.score) || record.score > SCORING.startingPoints
        || !record.board || typeof record.board !== 'object'
        || Object.keys(record.board).length !== Object.keys(categories).length
        || !Array.isArray(record.answers) || record.answers.length !== 2
        || !record.answers.every((answer) => categories['Country of origin'].includes(answer))) {
        return null;
    }
    const elapsedMs = record.elapsedSeconds * 1000;
    if (record.score !== investigationScore({...record, startedAt: 0, completedAt: elapsedMs})) {
        return null;
    }
    const board = {};
    for (const [category, values] of Object.entries(categories)) {
        const row = record.board[category];
        if (!Array.isArray(row) || row.length !== values.length
            || new Set(row).size !== values.length || !row.every((value) => values.includes(value))) {
            return null;
        }
        board[category] = Object.freeze([...row]);
    }
    const {id, completedAt, score, hintsUsed, incorrectAttempts} = record;
    return Object.freeze({
        id, completedAt, score, elapsedSeconds: record.elapsedSeconds, hintsUsed, incorrectAttempts,
        board: Object.freeze(board), answers: Object.freeze([...record.answers]),
    });
}

export function makeCompletion(investigation, submission, categories) {
    return validateCompletion({
        id: investigation.id,
        completedAt: investigation.completedAt,
        score: investigationScore(investigation),
        elapsedSeconds: elapsedSeconds(investigation),
        hintsUsed: investigation.hintsUsed,
        incorrectAttempts: investigation.incorrectAttempts,
        ...submission,
    }, categories);
}

function newestFirst(left, right) {
    return right.completedAt - left.completedAt || left.id.localeCompare(right.id);
}

export function readHistory(categories) {
    try {
        const raw = localStorage.getItem(HISTORY_KEY);
        if (raw === null) return {records: [], readable: true, repaired: false};
        const saved = JSON.parse(raw);
        if (saved?.version !== 1 || !Array.isArray(saved.records)) {
            return {records: [], readable: true, repaired: true};
        }
        const valid = saved.records.map((record) => validateCompletion(record, categories)).filter(Boolean);
        const unique = new Map();
        for (const record of valid.sort(newestFirst)) {
            if (!unique.has(record.id)) unique.set(record.id, record);
        }
        return {
            records: [...unique.values()].slice(0, HISTORY_LIMIT),
            readable: true,
            repaired: valid.length !== saved.records.length,
        };
    } catch (error) {
        return {records: [], readable: error instanceof SyntaxError, repaired: true};
    }
}

export function saveCompletion(record, categories) {
    const history = readHistory(categories);
    if (!history.readable) return false;
    if (history.records.some((entry) => entry.id === record.id)) return true;
    const records = [record, ...history.records].sort(newestFirst).slice(0, HISTORY_LIMIT);
    try {
        localStorage.setItem(HISTORY_KEY, JSON.stringify({version: 1, records}));
        return true;
    } catch {
        return false;
    }
}

export function personalBests(records) {
    if (!records.length) return null;
    return {
        score: Math.max(...records.map((record) => record.score)),
        elapsedSeconds: Math.min(...records.map((record) => record.elapsedSeconds)),
        hintsUsed: Math.min(...records.map((record) => record.hintsUsed)),
        incorrectAttempts: Math.min(...records.map((record) => record.incorrectAttempts)),
    };
}

export function completionDate(timestamp) {
    return new Intl.DateTimeFormat(undefined, {dateStyle: 'medium', timeStyle: 'short'}).format(timestamp);
}