import assert from 'node:assert/strict';
import test from 'node:test';

import { setGenerationUi } from '../frontend/generation_ui.mjs';

function createElements() {
  return {
    progress: { style: { display: 'none' } },
    success: { style: { display: 'none' } },
    error: { style: { display: 'none' } },
    errorMessage: { textContent: '' },
    button: { disabled: false },
  };
}

test('generation errors are displayed and release the Generate button', () => {
  const elements = createElements();
  setGenerationUi(elements, 'loading');
  setGenerationUi(elements, 'error', 'OpenCode could not be started.');

  assert.equal(elements.progress.style.display, 'none');
  assert.equal(elements.success.style.display, 'none');
  assert.equal(elements.error.style.display, '');
  assert.equal(elements.errorMessage.textContent, 'OpenCode could not be started.');
  assert.equal(elements.button.disabled, false);
});

test('successful generation clears loading and error state', () => {
  const elements = createElements();
  setGenerationUi(elements, 'loading');
  setGenerationUi(elements, 'error', 'Previous attempt failed.');
  setGenerationUi(elements, 'success');

  assert.equal(elements.progress.style.display, 'none');
  assert.equal(elements.error.style.display, 'none');
  assert.equal(elements.errorMessage.textContent, '');
  assert.equal(elements.success.style.display, '');
  assert.equal(elements.button.disabled, false);
});

test('loading hides previous terminal state and disables Generate', () => {
  const elements = createElements();
  setGenerationUi(elements, 'error', 'Previous attempt failed.');
  setGenerationUi(elements, 'loading');

  assert.equal(elements.progress.style.display, '');
  assert.equal(elements.error.style.display, 'none');
  assert.equal(elements.errorMessage.textContent, '');
  assert.equal(elements.success.style.display, 'none');
  assert.equal(elements.button.disabled, true);
});
