const shipAttributes = {
    'Country of origin': 'origin',
    'Departure time': 'departure',
    'Cargo': 'cargo',
    'Chimney colour': 'chimney',
    'Destination': 'destination',
};
const ships = Array.from(document.querySelectorAll('.harbour-berths [data-position]'));

export function connectShips(rows) {
    for (const ship of ships) {
        const position = Number(ship.dataset.position) - 1;
        const control = rows[0].cells[position];
        ship.querySelector('button').addEventListener('click', () => control.focus());
    }
}

export function renderShips(board, locked) {
    for (const ship of ships) {
        const position = Number(ship.dataset.position) - 1;
        ship.querySelector('button').disabled = locked;
        for (const [category, attribute] of Object.entries(shipAttributes)) {
            const value = board[category][position];
            ship.querySelector(`[data-ship-${attribute}]`).textContent = value || '—';
            if (attribute === 'chimney') ship.dataset.chimney = value;
        }
    }
}