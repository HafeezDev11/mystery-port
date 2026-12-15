const find = (id) => document.getElementById(id);

const solveButton = find('solve-puzzle');
const compareButton = find('compare-algorithms');
const results = find('solver-results');
const comparison = find('comparison-results');
const picker = find('step-picker');
const previous = find('step-previous');
const next = find('step-next');

let steps = [];


// Create text elements safely

function textElement(tag, text) {
    const element = document.createElement(tag);
    element.textContent = text;
    return element;
}


// Render result tables

function renderTable(table, headings, rows) {
    const header = document.createElement('tr');

    for (const heading of headings) {
        const cell = textElement('th', heading);
        cell.scope = 'col';
        header.append(cell);
    }

    table.tHead.replaceChildren(header);

    table.tBodies[0].replaceChildren(
        ...rows.map(([first, ...rest]) => {
            const row = document.createElement('tr');

            const label = textElement('th', first);
            label.scope = 'row';

            row.append(
                label,
                ...rest.map((value) => textElement('td', value))
            );

            return row;
        })
    );
}


// Display individual deduction steps

function showStep(index) {
    const step = steps[index];

    picker.selectedIndex = index;

    previous.disabled = index <= 0;
    next.disabled = index >= steps.length - 1;

    find('step-title').textContent = step?.title ?? '';

    find('step-reason').textContent =
        step?.reason ?? 'No domain reductions were recorded.';

    find('step-changes').replaceChildren(
        ...(step?.changes ?? []).map(
            (change) => textElement('li', change)
        )
    );
}


// Display verified solution

function showSolution(report) {
    steps = report.steps;

    picker.replaceChildren(
        ...steps.map((step, index) =>
            textElement(
                'option',
                `Step ${index + 1} of ${steps.length} · ${step.title}`
            )
        )
    );

    find('step-controls').hidden = steps.length === 0;
    find('trace-note').hidden = !report.trace_truncated;

    showStep(0);

    renderTable(
        find('solution-table'),
        ['Position', ...report.categories],
        report.ships
    );

    find('solution-answers').replaceChildren(
        ...report.answers.flatMap(({question, ship}) => [
            textElement('dt', question),
            textElement('dd', ship)
        ])
    );

    const uniqueness = report.unique
        ? 'The completed search found exactly one valid arrangement.'
        : 'The completed search found multiple valid arrangements.';

    find('solution-verification').textContent =
        `Verified against all ${report.clues_verified} clues. ${uniqueness}`;

    results.hidden = false;
}


// Format algorithm search status

function searchStatus(result) {
    if (result.status === 'completed') {
        return 'Completed';
    }

    return result.limit === 'candidates'
        ? 'Stopped at candidate limit'
        : 'Stopped at time limit';
}


// Display algorithm comparison

function showComparison(report) {
    renderTable(
        find('comparison-table'),
        [
            'Algorithm',
            'Search status',
            'Time (ms)',
            'Complete candidates',
            'Solutions found'
        ],
        report.algorithms.map((result) => [
            result.algorithm,
            searchStatus(result),
            (result.metrics.seconds * 1000).toFixed(2),
            result.metrics.candidates.toLocaleString(),
            result.metrics.valid_solutions.toLocaleString()
        ])
    );

    comparison.hidden = false;
}


// Send requests to Flask backend

async function runReport(
    button,
    status,
    panel,
    render,
    loading,
    success
) {
    button.disabled = true;
    panel.hidden = true;
    status.textContent = loading;

    try {
        const response = await fetch(button.dataset.url, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: '{}',
            signal: AbortSignal.timeout(8000)
        });

        const report = await response.json();

        if (!response.ok) {
            status.textContent =
                report.error || 'The report could not be loaded.';

            return;
        }

        render(report);
        status.textContent = success;

    } catch {
        status.textContent =
            'The report could not be loaded. Please try again.';

    } finally {
        button.disabled = false;
    }
}


// Deduction navigation controls

picker.addEventListener('change', () => {
    showStep(picker.selectedIndex);
});

previous.addEventListener('click', () => {
    showStep(picker.selectedIndex - 1);

    if (previous.disabled) {
        picker.focus();
    }
});

next.addEventListener('click', () => {
    showStep(picker.selectedIndex + 1);

    if (next.disabled) {
        picker.focus();
    }
});


// Solve Puzzle button

solveButton.addEventListener('click', () => {
    runReport(
        solveButton,
        find('solve-status'),
        results,
        showSolution,
        'Solving and verifying…',
        'Solution verified.'
    );
});


// Algorithm Comparison button

compareButton.addEventListener('click', () => {
    runReport(
        compareButton,
        find('compare-status'),
        comparison,
        showComparison,
        'Running the three algorithms…',
        'Comparison ready.'
    );
});


// Enable buttons after JavaScript loads

solveButton.disabled = false;
compareButton.disabled = false;