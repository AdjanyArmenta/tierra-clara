// =====================================================
// TIERRA CLARA — Expediente digital (composition root)
// =====================================================

import { transcribeAudio, analyzeText } from './api.js';
import { initAudio, getAudioFile } from './audio.js';
import { renderExpediente, animateExpediente } from './render.js';
import { initExplore } from './explore.js';

// === DOM ===
const sectionInput         = document.getElementById('section-input');
const sectionTranscription = document.getElementById('section-transcription');
const sectionMissing       = document.getElementById('section-missing');
const sectionLoading       = document.getElementById('section-loading');
const sectionResults       = document.getElementById('section-results');

// Saved so showError can restore the spinner after retry
const _LOADING_HTML_INNER = sectionLoading.innerHTML;

const textInput      = document.getElementById('text-input');
const btnSubmitInput = document.getElementById('btn-submit-input');

const transcriptionText       = document.getElementById('transcription-text');
const btnConfirmTranscription = document.getElementById('btn-confirm-transcription');
const btnBackToInput          = document.getElementById('btn-back-to-input');

const missingFieldsContainer = document.getElementById('missing-fields-container');
const btnSubmitMissing       = document.getElementById('btn-submit-missing');

const headerBack = document.getElementById('header-back');
let loadingMessage = document.getElementById('loading-message');

// === State ===
let currentText = '';

// =====================================================
// SECTION NAVIGATION
// =====================================================

function showSection(section) {
  [sectionInput, sectionTranscription, sectionMissing, sectionLoading, sectionResults]
    .forEach(s => s.classList.add('hidden'));
  section.classList.remove('hidden');
  if (section !== sectionResults) section.classList.add('fade-in');
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

// =====================================================
// MISSING FIELDS CONFIG
// =====================================================

const FIELD_LABELS = {
  state:        { question: '¿En qué estado se ubica el proyecto?', type: 'dropdown', options: ['Yucatán', 'Campeche', 'Quintana Roo'] },
  municipality: { question: '¿En qué municipio se ubica el proyecto?', type: 'text' },
  capacity_mw:  { question: '¿Cuál es la capacidad del proyecto en megawatts?', type: 'number' },
  technology:   { question: '¿Qué tecnología usa el proyecto?', type: 'dropdown', options: ['solar', 'eólico', 'solar_eólico'] },
  project_name: { question: '¿Cuál es el nombre del proyecto?', type: 'text' },
};

// =====================================================
// SUBMIT INPUT
// =====================================================

btnSubmitInput.addEventListener('click', async () => {
  if (btnSubmitInput.disabled) return;

  const audioFile = getAudioFile();
  if (audioFile) {
    btnSubmitInput.disabled = true;
    showSection(sectionLoading);
    loadingMessage.textContent = 'Transcribiendo el audio...';
    try {
      const transcription = await transcribeAudio(audioFile);
      currentText = transcription;
      transcriptionText.value = transcription;
      showSection(sectionTranscription);
    } catch (err) {
      console.error('Transcription error:', err);
      showError(
        `No pudimos transcribir el audio.<br>${err.message || '¿Está corriendo el backend?'}`,
        sectionInput
      );
    } finally {
      btnSubmitInput.disabled = false;
    }
  } else if (textInput.value.trim()) {
    btnSubmitInput.disabled = true;
    currentText = textInput.value.trim();
    try {
      await proceedToAnalysis(currentText, sectionInput);
    } finally {
      btnSubmitInput.disabled = false;
    }
  } else {
    alert('Sube un audio, graba uno, o escribe una descripción.');
  }
});

// =====================================================
// TRANSCRIPTION
// =====================================================

btnConfirmTranscription.addEventListener('click', () => {
  currentText = transcriptionText.value.trim();
  if (!currentText) { alert('La transcripción está vacía.'); return; }
  proceedToAnalysis(currentText, sectionTranscription);
});

btnBackToInput.addEventListener('click', () => showSection(sectionInput));

// =====================================================
// ANALYSIS PIPELINE
// =====================================================

async function proceedToAnalysis(text, fallbackSection = sectionInput) {
  showSection(sectionLoading);

  const messages = [
    'Extrayendo información del caso...',
    'Buscando regulación aplicable...',
    'Identificando 955 chunks de marco legal...',
    'Buscando proyectos análogos...',
    'Analizando casos históricos...',
    'Generando análisis comparativo...',
    'Preparando recomendaciones...',
  ];

  let msgIdx = 0;
  loadingMessage.textContent = messages[0];
  const interval = setInterval(() => {
    msgIdx = (msgIdx + 1) % messages.length;
    loadingMessage.textContent = messages[msgIdx];
  }, 3500);

  try {
    const response = await analyzeText(text);
    clearInterval(interval);

    if (response.status === 'incomplete') {
      renderMissingFields(response.missing_fields);
      showSection(sectionMissing);
    } else {
      renderExpediente(response.report);
      showSection(sectionResults);
      headerBack.classList.remove('hidden');
      animateExpediente();
    }
  } catch (err) {
    clearInterval(interval);
    console.error('Analysis error:', err);
    showError(
      `No pudimos conectar con el servidor. ${err.message || '¿Está corriendo el backend?'}`,
      fallbackSection
    );
  }
}

// =====================================================
// MISSING FIELDS
// =====================================================

function renderMissingFields(fields) {
  missingFieldsContainer.innerHTML = '';
  fields.forEach(field => {
    const meta = FIELD_LABELS[field] || { question: `Información sobre: ${field}`, type: 'text' };
    let inputHtml = '';
    if (meta.type === 'dropdown') {
      inputHtml = `<select data-field="${field}" class="input-field rounded-xl p-4 w-full">
        <option value="">— Selecciona —</option>
        ${meta.options.map(opt => `<option value="${opt}">${opt}</option>`).join('')}
      </select>`;
    } else if (meta.type === 'number') {
      inputHtml = `<input type="number" data-field="${field}" class="input-field rounded-xl p-4 w-full" placeholder="Por ejemplo: 180">`;
    } else {
      inputHtml = `<input type="text" data-field="${field}" class="input-field rounded-xl p-4 w-full" placeholder="Tu respuesta">`;
    }
    const wrapper = document.createElement('div');
    wrapper.innerHTML = `
      <label class="block mb-3">
        <div class="text-base font-semibold mb-1" style="color: var(--color-tinta);">${meta.question}</div>
      </label>
      ${inputHtml}
    `;
    missingFieldsContainer.appendChild(wrapper);
  });
}

btnSubmitMissing.addEventListener('click', () => {
  const additions = [];
  let allFilled = true;
  document.querySelectorAll('#missing-fields-container [data-field]').forEach(input => {
    const value = input.value.trim();
    if (!value) {
      allFilled = false;
      input.style.borderColor = 'var(--color-rojo)';
    } else {
      input.style.borderColor = '';
      additions.push(fieldToPhrase(input.dataset.field, value));
    }
  });
  if (!allFilled) { alert('Completa todos los campos.'); return; }
  currentText = currentText + ' ' + additions.join(' ');
  proceedToAnalysis(currentText, sectionMissing);
});

function fieldToPhrase(field, value) {
  const phrases = {
    state:        `El proyecto está ubicado en el estado de ${value}.`,
    municipality: `El proyecto está en el municipio de ${value}.`,
    capacity_mw:  `La capacidad del proyecto es de ${value} MW.`,
    technology:   `La tecnología del proyecto es ${value}.`,
    project_name: `El nombre del proyecto es ${value}.`,
  };
  return phrases[field] || `${field}: ${value}.`;
}

// =====================================================
// ERROR STATE
// =====================================================

function showError(message, fallbackSection) {
  sectionLoading.innerHTML = `
    <div style="text-align:center; max-width:440px; margin:0 auto;">
      <div style="
        width:52px; height:52px; border-radius:50%;
        background:var(--color-rojo-bg);
        display:flex; align-items:center; justify-content:center;
        margin:0 auto 24px;
      ">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="var(--color-rojo)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <circle cx="12" cy="12" r="10"/>
          <line x1="12" y1="8" x2="12" y2="12"/>
          <line x1="12" y1="16" x2="12.01" y2="16"/>
        </svg>
      </div>
      <h2 style="font-family:'Fraunces',serif; font-size:22px; font-weight:600; color:var(--color-tinta); margin-bottom:10px; letter-spacing:-0.01em;">
        Algo salió mal
      </h2>
      <p style="color:var(--color-tinta-soft); font-size:14px; line-height:1.65; margin-bottom:28px;">
        ${message}
      </p>
      <button id="btn-error-retry" class="btn-primary px-8 py-3.5 rounded-xl" style="font-size:14px;">
        Intentar de nuevo
      </button>
    </div>
  `;
  document.getElementById('btn-error-retry').addEventListener('click', () => {
    sectionLoading.innerHTML = _LOADING_HTML_INNER;
    loadingMessage = document.getElementById('loading-message');
    showSection(fallbackSection);
  });
}

// =====================================================
// INIT
// =====================================================

document.getElementById('btn-new-analysis-header').addEventListener('click', () => location.reload());

initAudio();
initExplore();

console.log('Tierra Clara — Chat loaded.');
