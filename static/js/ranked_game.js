import {parseInvestigation} from './investigation.js';

export const investigationKey = 'mystery-port:MP-001:deduction:v1:investigation:v1';
export const unrankedNotice = 'Ranked play is unavailable. Your investigation can continue unranked.';
const launchKey = 'mystery-port:MP-001:launch';

export function savedInvestigation() {
    try {
        return parseInvestigation(localStorage.getItem(investigationKey));
    } catch {
        return null;
    }
}

export function queueInvestigation(name) {
    sessionStorage.setItem(launchKey, name);
}

export function takeInvestigation() {
    try {
        const name = sessionStorage.getItem(launchKey);
        sessionStorage.removeItem(launchKey);
        return name;
    } catch {
        return null;
    }
}

export function requestHeaders(investigation, json = true) {
    const headers = json ? {'Content-Type': 'application/json'} : {};
    if (investigation?.rankToken) headers.Authorization = `Bearer ${investigation.rankToken}`;
    return headers;
}

export async function startRanked(url, name) {
    const response = await fetch(url, {
        method: 'POST',
        headers: requestHeaders(null),
        body: JSON.stringify({name}),
        signal: AbortSignal.timeout(5000),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message);
    return {
        id: data.id,
        playerName: data.playerName,
        rankToken: data.token,
        startedAt: data.startedAt,
        clockOffset: data.serverNow - Date.now(),
    };
}