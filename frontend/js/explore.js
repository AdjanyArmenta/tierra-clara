// =====================================================
// EXPLORE DATABASE — widget flotante (MongoDB MCP Server)
// =====================================================

import { exploreDatabase } from './api.js';

const EXPLORE_LOADING_MESSAGES = [
  'Conectando al MongoDB MCP Server...',
  'El agente está analizando tu pregunta...',
  'Consultando la base de datos...',
  'Preparando la respuesta...',
];

function setupExploreSection() {
  const inputState    = document.getElementById('explore-input-state');
  const loadingState  = document.getElementById('explore-loading-state');
  const resultState   = document.getElementById('explore-result-state');
  const questionInput = document.getElementById('explore-question');
  const btnAsk        = document.getElementById('explore-btn-ask');
  const loadingMsg    = document.getElementById('explore-loading-msg');
  const toolCallsList = document.getElementById('explore-tool-calls-list');
  const answerText    = document.getElementById('explore-answer-text');
  const btnReset      = document.getElementById('explore-btn-reset');

  let loadingInterval = null;

  function showExploreState(state) {
    [inputState, loadingState, resultState].forEach(el => el.classList.add('hidden'));
    document.getElementById(`explore-${state}-state`).classList.remove('hidden');
  }

  async function runExplore() {
    const question = questionInput.value.trim();
    if (!question) { questionInput.focus(); return; }

    showExploreState('loading');
    btnAsk.disabled = true;

    let msgIdx = 0;
    loadingMsg.textContent = EXPLORE_LOADING_MESSAGES[0];
    loadingInterval = setInterval(() => {
      msgIdx = (msgIdx + 1) % EXPLORE_LOADING_MESSAGES.length;
      loadingMsg.textContent = EXPLORE_LOADING_MESSAGES[msgIdx];
    }, 3500);

    try {
      const data = await exploreDatabase(question);
      clearInterval(loadingInterval);

      toolCallsList.innerHTML = data.tool_calls.length === 0
        ? '<div class="explore-tool-call-item" style="color:var(--color-sage-light);">Sin llamadas a herramientas registradas.</div>'
        : data.tool_calls.map(tc => `
            <div class="explore-tool-call-item">
              <div>▸ <span class="explore-tool-name">${tc.tool}</span></div>
              <div class="explore-tool-args">${JSON.stringify(tc.args)}</div>
            </div>
          `).join('');

      answerText.textContent = data.answer || 'Sin respuesta del agente.';
      showExploreState('result');
    } catch (err) {
      clearInterval(loadingInterval);
      toolCallsList.innerHTML = '';
      answerText.textContent = `Error: ${err.message}`;
      showExploreState('result');
    } finally {
      btnAsk.disabled = false;
    }
  }

  btnAsk.addEventListener('click', runExplore);

  questionInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') runExplore();
  });

  btnReset.addEventListener('click', () => {
    questionInput.value = '';
    toolCallsList.innerHTML = '';
    answerText.textContent = '';
    showExploreState('input');
    questionInput.focus();
  });
}

// Botón flotante: abre/cierra el panel
function setupExploreWidget() {
  const fab   = document.getElementById('explore-fab');
  const panel = document.getElementById('explore-panel');
  const close = document.getElementById('explore-panel-close');
  if (!fab || !panel) return;

  function openPanel() {
    panel.classList.add('open');
    fab.setAttribute('aria-expanded', 'true');
    const q = document.getElementById('explore-question');
    if (q) setTimeout(() => q.focus(), 150);
  }
  function closePanel() {
    panel.classList.remove('open');
    fab.setAttribute('aria-expanded', 'false');
  }

  fab.addEventListener('click', () => {
    panel.classList.contains('open') ? closePanel() : openPanel();
  });
  close.addEventListener('click', closePanel);
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && panel.classList.contains('open')) closePanel();
  });
}

export function initExplore() {
  setupExploreSection();
  setupExploreWidget();
}
