const GENERATION_STATES = new Set(['loading', 'success', 'error']);

export function setGenerationUi(elements, state, message = '') {
  if (!GENERATION_STATES.has(state)) {
    throw new TypeError(`Unknown generation UI state: ${state}`);
  }

  elements.progress.style.display = state === 'loading' ? '' : 'none';
  elements.success.style.display = state === 'success' ? '' : 'none';
  elements.error.style.display = state === 'error' ? '' : 'none';
  elements.button.disabled = state === 'loading';
  elements.errorMessage.textContent = state === 'error' ? message : '';
}
