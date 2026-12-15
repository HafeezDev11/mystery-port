import {completionDate, personalBests, readHistory} from './history_store.js';
import {formatElapsed} from './investigation.js';

const {categories, questions} = JSON.parse(document.getElementById('history-data').textContent);
const list = document.getElementById('history-records');
const empty = document.getElementById('history-empty');
const stats = document.getElementById('history-stats');
const notice = document.getElementById('history-notice');

function element(tag, text) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    return node;
}

function snapshot(record) {
    const region = element('div');
    region.className = 'record-table';
    region.tabIndex = 0;
    region.setAttribute('role', 'region');
    region.setAttribute('aria-label', 'Verified board snapshot');
    const table = element('table');
    table.createCaption().textContent = 'Verified board snapshot';
    const heading = table.createTHead().insertRow();
    for (const text of ['Category', ...Object.values(record.board)[0].map((_, i) => `Position ${i + 1}`)]) {
        const column = element('th', text);
        column.scope = 'col';
        heading.append(column);
    }
    const body = table.createTBody();
    for (const [category, values] of Object.entries(record.board)) {
        const row = body.insertRow();
        const label = element('th', category);
        label.scope = 'row';
        row.append(label, ...values.map((value) => element('td', value)));
    }
    region.append(table);
    return region;
}

function resultItem(record) {
    const item = element('li');
    const details = element('details');
    details.append(element('summary', `${completionDate(record.completedAt)} · ${record.score.toLocaleString()} pts · ${formatElapsed(record.elapsedSeconds)}`));
    details.append(element('p', `Hints used ${record.hintsUsed} · Incorrect attempts ${record.incorrectAttempts}`));
    const answers = element('dl');
    questions.forEach((question, index) => {
        answers.append(element('dt', question), element('dd', `${record.answers[index]} ship`));
    });
    details.append(answers, snapshot(record));
    item.append(details);
    return item;
}

function renderHistory() {
    const {records, readable, repaired} = readHistory(categories);
    notice.textContent = !readable ? 'Investigation history could not be accessed.'
        : repaired ? 'Some saved history could not be read.' : '';
    empty.hidden = records.length > 0 || !readable;
    stats.hidden = records.length === 0;
    list.replaceChildren(...records.map(resultItem));
    const best = personalBests(records);
    if (!best) return;
    for (const [name, value] of Object.entries({
        retained: records.length,
        score: best.score.toLocaleString(),
        elapsed: formatElapsed(best.elapsedSeconds),
        hints: best.hintsUsed,
        attempts: best.incorrectAttempts,
    })) {
        document.getElementById(`history-${name}`).textContent = value;
    }
}

renderHistory();
window.addEventListener('pageshow', renderHistory);