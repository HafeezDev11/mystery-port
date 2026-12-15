const helpButton = document.querySelector('#open-help');
const helpDialog = document.querySelector('#help-dialog');

helpButton.addEventListener('click', () => {
    helpDialog.showModal();
});

helpDialog.addEventListener('close', () => {
    helpButton.focus();
});