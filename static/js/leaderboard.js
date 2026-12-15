import {formatElapsed} from './investigation.js';
import {requestHeaders, savedInvestigation} from './ranked_game.js';

const section = document.querySelector('#leaderboard');
const status = document.querySelector('#leaderboard-status');
const personal = document.querySelector('#personal-rank');
const table = section.querySelector('table');

async function loadRankings() {
    try {
        let response = await fetch(section.dataset.url, {
            headers: requestHeaders(savedInvestigation(), false),
            signal: AbortSignal.timeout(5000),
        });
        if (response.status === 401) response = await fetch(section.dataset.url, {
            signal: AbortSignal.timeout(5000),
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.message);
        status.textContent = result.players.length ? '' : 'No ranked investigations have been completed yet.';
        personal.textContent = result.currentRank === null ? '' : `Your current rank is ${result.currentRank}.`;
        table.hidden = !result.players.length;
        table.querySelector('tbody').replaceChildren(...result.players.map((player) => {
            const row = document.createElement('tr');
            for (const value of [player.rank, player.player_name, player.score,
                formatElapsed(player.elapsed_seconds), player.hints_used, player.incorrect_attempts]) {
                const cell = document.createElement('td');
                cell.textContent = value;
                row.append(cell);
            }
            return row;
        }));
    } catch {
        table.hidden = true;
        personal.textContent = '';
        status.textContent = 'The shared leaderboard is temporarily unavailable. Try refreshing this page.';
    }
}

window.addEventListener('pageshow', (event) => { if (event.persisted) loadRankings(); });
loadRankings();