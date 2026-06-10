// =====================================================
// TIERRA CLARA — Expediente digital
// =====================================================

const API_BASE = 'http://localhost:8000';

// === DOM ===
const sectionInput        = document.getElementById('section-input');
const sectionTranscription = document.getElementById('section-transcription');
const sectionMissing      = document.getElementById('section-missing');
const sectionLoading      = document.getElementById('section-loading');
const sectionResults      = document.getElementById('section-results');

// Saved so showError can restore the spinner after retry
const _LOADING_HTML_INNER = sectionLoading.innerHTML;

const audioInput          = document.getElementById('audio-input');
const audioPreview        = document.getElementById('audio-preview');
const audioPlayer         = document.getElementById('audio-player');
const btnClearAudio       = document.getElementById('btn-clear-audio');
const btnAttach           = document.getElementById('btn-attach');
const btnMic              = document.getElementById('btn-mic');
const recTimerEl          = document.getElementById('rec-timer');
const micError            = document.getElementById('mic-error');
const textInput           = document.getElementById('text-input');
const btnSubmitInput      = document.getElementById('btn-submit-input');

const transcriptionText         = document.getElementById('transcription-text');
const btnConfirmTranscription   = document.getElementById('btn-confirm-transcription');
const btnBackToInput            = document.getElementById('btn-back-to-input');

const missingFieldsContainer = document.getElementById('missing-fields-container');
const btnSubmitMissing       = document.getElementById('btn-submit-missing');

let loadingMessage = document.getElementById('loading-message');
const headerBack     = document.getElementById('header-back');

// === State ===
let currentAudioFile = null;
let currentText = '';

// === Recording state ===
let isRecording      = false;
let mediaRecorder    = null;
let recordedChunks   = [];
let recordingTimer   = null;
let recordingSeconds = 0;

const MIC_SVG = `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="22"/></svg>`;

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
// AUDIO — FILE UPLOAD
// =====================================================

btnAttach.addEventListener('click', () => audioInput.click());

audioInput.addEventListener('change', (e) => {
  const file = e.target.files[0];
  if (!file) return;
  currentAudioFile = file;
  showAudioPreview(URL.createObjectURL(file));
  textInput.value = '';
});

btnClearAudio.addEventListener('click', () => {
  currentAudioFile = null;
  audioInput.value = '';
  audioPlayer.src = '';
  audioPreview.classList.add('hidden');
  if (isRecording) stopRecording();
});

function showAudioPreview(src) {
  audioPlayer.src = src;
  audioPreview.classList.remove('hidden');
}

// =====================================================
// AUDIO — LIVE RECORDING
// =====================================================

function formatTime(seconds) {
  const m = Math.floor(seconds / 60).toString().padStart(2, '0');
  const s = (seconds % 60).toString().padStart(2, '0');
  return `${m}:${s}`;
}

function updateMicButton(recording) {
  if (recording) {
    btnMic.innerHTML = `<div class="rec-indicator"><div class="rec-dot"></div></div>`;
    btnMic.classList.add('is-recording');
    recTimerEl.classList.remove('hidden');
    recTimerEl.textContent = '00:00';
  } else {
    btnMic.innerHTML = MIC_SVG;
    btnMic.classList.remove('is-recording');
    recTimerEl.classList.add('hidden');
  }
}

async function startRecording() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    micError.classList.add('hidden');
    recordedChunks = [];
    recordingSeconds = 0;

    const mimeType = MediaRecorder.isTypeSupported('audio/mp4') ? 'audio/mp4' : 'audio/webm';
    mediaRecorder = new MediaRecorder(stream, { mimeType });

    mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) recordedChunks.push(e.data);
    };

    mediaRecorder.onstop = () => {
      const blob = new Blob(recordedChunks, { type: mimeType });
      const ext  = mimeType.includes('mp4') ? 'm4a' : 'webm';
      currentAudioFile = new File([blob], `grabacion.${ext}`, { type: mimeType });
      showAudioPreview(URL.createObjectURL(blob));
      textInput.value = '';
      stream.getTracks().forEach(t => t.stop());
    };

    mediaRecorder.start();
    isRecording = true;
    updateMicButton(true);

    recordingTimer = setInterval(() => {
      recordingSeconds++;
      recTimerEl.textContent = formatTime(recordingSeconds);
    }, 1000);

  } catch (err) {
    if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
      micError.classList.remove('hidden');
    } else {
      console.error('Recording error:', err);
    }
  }
}

function stopRecording() {
  if (mediaRecorder && mediaRecorder.state !== 'inactive') {
    mediaRecorder.stop();
  }
  isRecording = false;
  clearInterval(recordingTimer);
  recordingTimer = null;
  updateMicButton(false);
}

btnMic.addEventListener('click', async () => {
  if (isRecording) stopRecording();
  else await startRecording();
});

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
  if (currentAudioFile) {
    showSection(sectionLoading);
    loadingMessage.textContent = 'Transcribiendo el audio...';
    try {
      const transcription = await transcribeAudio(currentAudioFile);
      currentText = transcription;
      transcriptionText.value = transcription;
      showSection(sectionTranscription);
    } catch (err) {
      console.error('Transcription error:', err);
      showError(
        `No pudimos transcribir el audio.<br>${err.message || '¿Está corriendo el backend?'}`,
        sectionInput
      );
    }
  } else if (textInput.value.trim()) {
    currentText = textInput.value.trim();
    proceedToAnalysis(currentText, sectionInput);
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
// RENDER EXPEDIENTE — card dashboard layout
// =====================================================

function renderExpediente(report) {
  const date    = new Date().toLocaleDateString('es-MX', { day: 'numeric', month: 'long', year: 'numeric' });
  const elapsed = Math.round(report.metadata?.elapsed_seconds || 89);
  const sa      = report.site_analysis;

  // Top analog for hero card
  const topRanked = report.relative_ranking[0];
  const topAnalog = topRanked
    ? report.analogous_projects.find(a => a.citation_id === topRanked.citation_id)
    : null;

  sectionResults.innerHTML = `
    <div class="expediente-wrapper">

      <!-- PDF DOWNLOAD -->
      <div style="display:flex; justify-content:flex-end; margin-bottom:20px;">
        <button id="btn-download-pdf" onclick="window.print()" class="btn-secondary px-4 py-2 rounded-xl text-sm flex items-center gap-2">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7,10 12,15 17,10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
          Descargar PDF
        </button>
      </div>

      <!-- HEADER -->
      <div class="expediente-header" id="exp-header">
        <div class="expediente-marca">
          <span>Expediente · Tierra Clara</span>
          <span>${report.report_id || 'REPORT_2026_06_09_001'}</span>
        </div>
        <h1 class="expediente-titulo">${sa.project_name || 'Análisis del caso'}</h1>
        <div class="expediente-subtitulo">
          Análisis comparativo · ${sa.municipality ? sa.municipality + ', ' : ''}${sa.state || ''} · ${date} · ${elapsed}s de procesamiento
        </div>
      </div>

      <!-- HERO ROW: 2fr hero + 1fr stats column -->
      <div class="hero-row">

        <!-- HERO CARD -->
        <div class="hero-card" id="exp-hero">
          <div class="hero-label">Precedente histórico #1</div>
          <div class="hero-name">${topAnalog ? topAnalog.name : 'Sin precedente'}</div>
          <div class="hero-badge">${topAnalog ? getStatusReadable(topAnalog.regulatory_status) : '—'}</div>
          <p class="hero-text">${buildPatternWarning(report)}</p>
          <a class="hero-cta" href="#exp-comparison" onclick="document.getElementById('exp-comparison').scrollIntoView({behavior:'smooth'}); return false;">
            ▸ Ver comparación detallada
          </a>
        </div>

        <!-- STATS COLUMN -->
        <div class="stats-col" id="exp-stats">
          <div class="stat-card">
            <div class="stat-number" data-target="${sa.red_flags.length}">0</div>
            <div class="stat-label">Banderas<br/>rojas</div>
          </div>
          <div class="stat-card">
            <div class="stat-number" data-target="${sa.applicable_articles.length}">0</div>
            <div class="stat-label">Artículos<br/>citados</div>
          </div>
          <div class="stat-card">
            <div class="stat-number" data-target="${report.analogous_projects.length}">0</div>
            <div class="stat-label">Casos<br/>históricos</div>
          </div>
        </div>

      </div>

      <!-- EXECUTIVE SUMMARY CARD -->
      <div class="result-card" id="exp-summary">
        <span class="result-card-label">Folio 01 · Resumen ejecutivo</span>
        <p class="summary-text">
          ${report.executive_summary || report.comparative_summary.split('\n')[0]}
        </p>
      </div>

      <!-- COMPARISON CARD -->
      <div class="result-card" id="exp-comparison">
        <span class="result-card-label">Folio 02 · Tu caso vs precedente</span>
        <div class="comparison">
          ${buildComparison(report)}
        </div>
      </div>

      <!-- RED FLAGS CARD -->
      <div class="result-card" id="exp-redflags">
        <span class="result-card-label">Folio 03 · Banderas rojas detectadas</span>
        <ul class="red-flags-list">
          ${sa.red_flags.map((flag, i) => `
            <li class="red-flag-item">
              <div class="red-flag-num">${String(i + 1).padStart(2, '0')}</div>
              <div style="font-size:15px; line-height:1.65; color:var(--color-tinta);">${linkifyCitations(flag)}</div>
            </li>
          `).join('')}
        </ul>
      </div>

      <!-- MARCO LEGAL CARD -->
      <div class="result-card" id="exp-articles">
        <span class="result-card-label">Folio 04 · Marco legal aplicable</span>
        <div class="articles-grid">
          ${sa.applicable_articles.slice(0, 8).map(art => `
            <div class="article-item">
              <div class="article-header">
                <div>
                  <div class="article-title">${art.article_label}</div>
                  <div class="article-law">${art.law_name}</div>
                </div>
                <span class="citation-id">${art.citation_id}</span>
              </div>
              <div class="article-relevance">${art.relevance_to_site}</div>
            </div>
          `).join('')}
        </div>
        ${sa.applicable_articles.length > 8 ? `
          <p class="text-xs text-center mt-6" style="color: var(--color-sage); letter-spacing: 0.05em;">
            + ${sa.applicable_articles.length - 8} artículos adicionales en el expediente completo
          </p>
        ` : ''}
      </div>

      <!-- CASOS ANÁLOGOS CARD -->
      <div class="result-card" id="exp-analogs">
        <span class="result-card-label">Folio 05 · Casos análogos del histórico</span>
        ${report.relative_ranking.map(ranked => {
          const analog = report.analogous_projects.find(a => a.citation_id === ranked.citation_id);
          if (!analog) return '';
          return `
            <div class="analog-item">
              <div class="analog-header">
                <div class="flex items-start gap-4 flex-1">
                  <div class="analog-rank">#${ranked.rank}</div>
                  <div>
                    <div class="analog-name">${analog.name}</div>
                    <div class="analog-meta">
                      ${analog.developer ? analog.developer + ' · ' : ''}${analog.state}${analog.municipality ? ', ' + analog.municipality : ''} · ${analog.capacity_mw || '?'} MW · ${analog.project_type}
                    </div>
                  </div>
                </div>
                ${getStatusBadge(analog.regulatory_status)}
              </div>
              <div class="analog-rationale">${linkifyCitations(ranked.rationale)}</div>
            </div>
          `;
        }).join('')}
      </div>

      <!-- ANÁLISIS COMPARATIVO CARD -->
      <div class="result-card" id="exp-comparative">
        <span class="result-card-label">Folio 06 · Análisis comparativo</span>
        <div class="comparative-summary">
          ${report.comparative_summary.split('\n\n').map(p => `<p>${linkifyCitations(p)}</p>`).join('')}
        </div>
        ${report.cross_cutting_risks && report.cross_cutting_risks.length > 0 ? `
          <div class="mt-10 pt-8" style="border-top: 1px solid var(--color-border);">
            <div style="font-family:'Inter',sans-serif; font-size:10px; font-weight:600; text-transform:uppercase; letter-spacing:0.2em; color:var(--color-sage); margin-bottom:20px;">
              Riesgos transversales
            </div>
            <ul class="space-y-4">
              ${report.cross_cutting_risks.map(risk => `
                <li class="flex gap-4 items-start">
                  <span class="serif text-2xl font-semibold flex-shrink-0" style="color: var(--color-sage-light); line-height:1;">▸</span>
                  <span style="font-size:14px; line-height:1.65; color:var(--color-tinta);">${linkifyCitations(risk)}</span>
                </li>
              `).join('')}
            </ul>
          </div>
        ` : ''}
      </div>

      <!-- RECOMENDACIONES GRID -->
      <div id="exp-recommendations" style="opacity:0; margin-bottom:16px;">
        <div style="font-family:'Inter',sans-serif; font-size:10px; font-weight:600; text-transform:uppercase; letter-spacing:0.2em; color:var(--color-sage); margin-bottom:20px;">
          Folio 07 · Acciones recomendadas
        </div>
        <div class="recommendations-grid">
          ${formatRecommendations(report.recommendations_to_user)}
        </div>
      </div>

      <!-- FOOTER -->
      <div class="expediente-footer" id="exp-footer">
        <div class="signature">— Fin del expediente —</div>
        <button id="btn-new-analysis" class="btn-secondary px-10 py-3.5 rounded-xl">
          Analizar otro caso
        </button>
      </div>

      <!-- EXPLORE SECTION -->
      <div id="exp-explore" style="margin-top:48px; opacity:0;">
        <div class="result-card" style="opacity:1; border-top:3px solid var(--color-selva);">
          <div style="display:flex; align-items:baseline; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-bottom:24px;">
            <div>
              <span class="result-card-label" style="margin-bottom:6px;">Herramienta · Explorar la base de datos</span>
              <h2 class="serif" style="font-size:20px; font-weight:600; color:var(--color-tinta); letter-spacing:-0.015em;">
                Explorar la base de datos
              </h2>
            </div>
            <span class="mono" style="font-size:10.5px; color:var(--color-sage-light); white-space:nowrap;">
              MongoDB MCP Server · read-only
            </span>
          </div>

          <!-- INPUT STATE -->
          <div id="explore-input-state">
            <div style="display:flex; gap:12px; align-items:center;">
              <input type="text" id="explore-question" class="input-field rounded-xl px-4 py-3"
                style="flex:1; font-size:14px;"
                placeholder="¿Cuántos proyectos eólicos hay en el estado de Yucatán?" />
              <button id="explore-btn-ask" class="btn-primary px-6 py-3 rounded-xl"
                style="white-space:nowrap; font-size:14px;">
                Preguntar
              </button>
            </div>
          </div>

          <!-- LOADING STATE -->
          <div id="explore-loading-state" class="hidden">
            <div style="display:flex; align-items:center; gap:12px; padding:12px 0;">
              <span class="pulse-dot" style="width:10px; height:10px; border-radius:50%; background:var(--color-sage); flex-shrink:0; display:inline-block;"></span>
              <span id="explore-loading-msg" style="font-size:13px; color:var(--color-sage);">
                Conectando al MongoDB MCP Server...
              </span>
            </div>
          </div>

          <!-- RESULT STATE -->
          <div id="explore-result-state" class="hidden">
            <div style="background:var(--color-fondo); border-radius:12px; padding:20px 24px; margin-bottom:24px;">
              <div style="font-family:'Inter',sans-serif; font-size:10px; font-weight:600; letter-spacing:0.2em; text-transform:uppercase; color:var(--color-sage); margin-bottom:14px;">
                Lo que hizo el agente
              </div>
              <div id="explore-tool-calls-list"></div>
            </div>
            <div style="font-family:'Inter',sans-serif; font-size:10px; font-weight:600; letter-spacing:0.2em; text-transform:uppercase; color:var(--color-sage); margin-bottom:14px;">
              Respuesta
            </div>
            <div id="explore-answer-text" class="serif"
              style="font-size:22px; line-height:1.5; color:var(--color-tinta); letter-spacing:-0.01em; margin-bottom:28px;">
            </div>
            <button id="explore-btn-reset" class="btn-secondary px-6 py-3 rounded-xl" style="font-size:14px;">
              Preguntar otra vez
            </button>
          </div>
        </div>
      </div>

    </div>
  `;

  document.getElementById('btn-new-analysis').addEventListener('click', () => location.reload());
  setupExploreSection();
}

// =====================================================
// RENDER HELPERS
// =====================================================

function buildComparison(report) {
  const sa         = report.site_analysis;
  const topRanked  = report.relative_ranking[0];
  if (!topRanked) return '';
  const topAnalog  = report.analogous_projects.find(a => a.citation_id === topRanked.citation_id);
  if (!topAnalog) return '';

  return `
    <div class="comparison-card actual">
      <div class="comparison-header">
        <div class="comparison-label">Tu caso</div>
      </div>
      <div class="comparison-title">${sa.project_name || 'Proyecto en evaluación'}</div>
      <div class="comparison-meta">${sa.municipality || ''}${sa.municipality && sa.state ? ', ' : ''}${sa.state || ''}</div>

      <div class="comparison-row">
        <span class="comparison-key">Tecnología</span>
        <span class="comparison-val">${capitalize(sa.technology || '?')} · ${sa.capacity_mw || '?'} MW</span>
      </div>
      <div class="comparison-row">
        <span class="comparison-key">Tierra ejidal</span>
        <span class="comparison-val">Confirmada</span>
      </div>
      <div class="comparison-row">
        <span class="comparison-key">Consulta previa</span>
        <span class="comparison-val warn">No documentada</span>
      </div>
      <div class="comparison-row">
        <span class="comparison-key">MIA</span>
        <span class="comparison-val warn">Pendiente</span>
      </div>
      <div class="comparison-row">
        <span class="comparison-key">Permiso CRE</span>
        <span class="comparison-val warn">Sin confirmar</span>
      </div>
      <div class="comparison-row">
        <span class="comparison-key">Estatus</span>
        <span class="comparison-val">En evaluación</span>
      </div>
    </div>

    <div class="comparison-card precedent">
      <div class="comparison-header">
        <div class="comparison-label">Precedente · #1</div>
      </div>
      <div class="comparison-title">${topAnalog.name}</div>
      <div class="comparison-meta">${topAnalog.municipality ? topAnalog.municipality + ', ' : ''}${topAnalog.state}</div>

      <div class="comparison-row">
        <span class="comparison-key">Tecnología</span>
        <span class="comparison-val">${capitalize(topAnalog.project_type)} · ${topAnalog.capacity_mw || '?'} MW</span>
      </div>
      <div class="comparison-row">
        <span class="comparison-key">Tierra ejidal</span>
        <span class="comparison-val">${topAnalog.ejidal_land_hectares ? topAnalog.ejidal_land_hectares + ' ha' : 'No registrada'}</span>
      </div>
      <div class="comparison-row">
        <span class="comparison-key">Consulta previa</span>
        <span class="comparison-val warn">No documentada</span>
      </div>
      <div class="comparison-row">
        <span class="comparison-key">MIA</span>
        <span class="comparison-val ${isBad(topAnalog.permiso_mia) ? 'warn' : 'ok'}">${topAnalog.permiso_mia || '?'}</span>
      </div>
      <div class="comparison-row">
        <span class="comparison-key">Permiso CRE</span>
        <span class="comparison-val ${topAnalog.permiso_cre === 'Si' ? 'ok' : 'warn'}">${topAnalog.permiso_cre === 'Si' ? 'Otorgado' : 'Negado / pendiente'}</span>
      </div>
      <div class="comparison-row">
        <span class="comparison-key">Estatus</span>
        <span class="comparison-val warn">${getStatusReadable(topAnalog.regulatory_status)}</span>
      </div>
    </div>
  `;
}

function buildPatternWarning(report) {
  const topRanked = report.relative_ranking[0];
  if (!topRanked) return 'Se detectaron patrones regulatorios de riesgo en el análisis.';
  const topAnalog = report.analogous_projects.find(a => a.citation_id === topRanked.citation_id);
  if (!topAnalog) return 'Se detectaron patrones regulatorios de riesgo en el análisis.';
  return `${topAnalog.name} fue ${getStatusReadable(topAnalog.regulatory_status).toLowerCase()} por razones similares a las que tu caso presenta. El precedente está documentado en el expediente.`;
}

function capitalize(str) {
  if (!str) return '';
  return str.charAt(0).toUpperCase() + str.slice(1);
}

function isBad(val) {
  return !val || val === 'No' || val === 'Negado' || val === 'SD';
}

function getStatusBadge(status) {
  const map = {
    en_operacion: { color: 'green', label: 'En operación' },
    aprobado:     { color: 'blue',  label: 'Aprobado' },
    en_proceso:   { color: 'sage',  label: 'En proceso' },
    suspendido:   { color: 'red',   label: 'Suspendido' },
    negado:       { color: 'red',   label: 'Negado' },
    cancelado:    { color: 'sage',  label: 'Cancelado' },
    impugnado:    { color: 'red',   label: 'Impugnado' },
  };
  const cfg = map[status] || { color: 'sage', label: status };
  return `<span class="badge badge-${cfg.color}">${cfg.label}</span>`;
}

function getStatusReadable(status) {
  const map = {
    en_operacion: 'En operación',
    aprobado:     'Aprobado',
    en_proceso:   'En proceso',
    suspendido:   'SUSPENDIDO JUDICIALMENTE',
    negado:       'NEGADO POR SEMARNAT',
    cancelado:    'CANCELADO',
    impugnado:    'IMPUGNADO',
  };
  return map[status] || status;
}

function linkifyCitations(text) {
  if (!text) return '';
  return text.replace(/\b([a-z_]+:[a-z0-9_]+(?::[a-z0-9_]*)?)\b/g, '<span class="citation-id">$1</span>');
}

function formatRecommendations(recommendations) {
  if (!recommendations) return '';
  const items = recommendations.split(/\n?(?=\d+\.\s)/).filter(s => s.trim());
  if (items.length <= 1) {
    return `<div class="recommendation-card" style="grid-column:1/-1">
      <div class="recommendation-num">01</div>
      <div class="recommendation-text">${linkifyCitations(recommendations)}</div>
    </div>`;
  }
  return items.map((item, i) => {
    const cleaned = item.replace(/^\d+\.\s*/, '').trim();
    return `
      <div class="recommendation-card">
        <div class="recommendation-num">${String(i + 1).padStart(2, '0')}</div>
        <div class="recommendation-text">${linkifyCitations(cleaned)}</div>
      </div>
    `;
  }).join('');
}

// =====================================================
// ANIMATION — GSAP reveal
// =====================================================

function animateExpediente() {
  const tl = gsap.timeline();

  // 1. Header
  tl.to('#exp-header', { opacity: 1, duration: 0.6, ease: 'power2.out' }, 0);

  // 2. Hero card
  gsap.set('#exp-hero', { y: 14 });
  tl.to('#exp-hero', { opacity: 1, y: 0, duration: 0.65, ease: 'power2.out' }, 0.2);

  // 3. Stat cards — stagger after hero starts
  gsap.set('.stat-card', { y: 14 });
  tl.to('.stat-card', { opacity: 1, y: 0, duration: 0.5, stagger: 0.1, ease: 'power2.out' }, 0.35);

  // 4. Count-up
  document.querySelectorAll('.stat-number').forEach(el => {
    const target = parseInt(el.dataset.target, 10);
    const suffix = el.dataset.suffix || '';
    const obj    = { val: 0 };
    gsap.to(obj, {
      val: target,
      duration: 1.3,
      ease: 'power2.out',
      delay: 0.45,
      onUpdate: () => { el.textContent = Math.round(obj.val) + suffix; },
    });
  });

  // 5. Result cards cascade
  const cards = [
    '#exp-summary', '#exp-comparison', '#exp-redflags',
    '#exp-articles', '#exp-analogs', '#exp-comparative',
    '#exp-recommendations', '#exp-footer', '#exp-explore',
  ];

  gsap.set(cards, { y: 14 });
  cards.forEach((sel, i) => {
    tl.to(sel, { opacity: 1, y: 0, duration: 0.5, ease: 'power2.out' }, 1.1 + i * 0.1);
  });
}

// Header back button
document.getElementById('btn-new-analysis-header').addEventListener('click', () => location.reload());

// =====================================================
// EXPLORE DATABASE — MongoDB MCP Server
// =====================================================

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

// =====================================================
// REAL API
// =====================================================

async function exploreDatabase(question) {
  const res = await fetch(`${API_BASE}/api/explore`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error desconocido del servidor.' }));
    throw new Error(err.detail || `Error ${res.status}`);
  }
  return res.json();
}

async function transcribeAudio(audioFile) {
  const formData = new FormData();
  formData.append('audio', audioFile);
  const res = await fetch(`${API_BASE}/api/transcribe`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error desconocido del servidor.' }));
    throw new Error(err.detail || `Error ${res.status}`);
  }
  const data = await res.json();
  return data.transcription;
}

async function analyzeText(text) {
  const res = await fetch(`${API_BASE}/api/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error desconocido del servidor.' }));
    throw new Error(err.detail || `Error ${res.status}`);
  }
  return res.json();
}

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
// MOCK API
// =====================================================

// async function mockTranscribe(audioFile) {
//   await sleep(1800);
//   return 'Hola, necesito tu ayuda. Una comunidad Maya en Hopelchén, Campeche, me consultó por un parque solar de 180 MW sobre tierras ejidales. La asamblea fue el 15 de marzo, solo asistieron 87 de 320 ejidatarios y aprobaron por mayoría simple. No hay constancia de consulta previa conforme al 169. El contrato es 30 años con prórroga de 30. Me preocupa una cláusula que da uso exclusivo al desarrollador y otra que pone arbitraje en Ciudad de México, renunciando a jurisdicción local. La asamblea de seguimiento es el viernes. ¿Qué deberíamos de verificar y exigir formalmente? Ayúdame, por favor.';
// }

// async function mockAnalyze(text) {
//   await sleep(2500);
//   const hasState = /campeche|yucat[aá]n|quintana\s*roo/i.test(text);
//   if (!hasState) return { status: 'incomplete', missing_fields: ['state'], report: null };
//   return { status: 'complete', missing_fields: [], report: MOCK_REPORT };
// }

// function sleep(ms) { return new Promise(resolve => setTimeout(resolve, ms)); }

// =====================================================
// MOCK REPORT — comentado, úsalo para debugging local
// =====================================================

/* const MOCK_REPORT = {
  report_id: 'REPORT_2026_06_09_001',
  executive_summary: 'El proyecto presenta riesgos legales graves alineados con precedentes recientes: omisión de consulta previa libre e informada, asamblea ejidal con quórum cuestionable y cláusulas contractuales que limitan derechos de la comunidad. Casos como Cansahcab (geocomunes:gc_036) demuestran que estos patrones pueden detenerse por la vía administrativa antes de la construcción.',
  site_analysis: {
    project_name: 'Proyecto Solar Hopelchén',
    technology:   'solar',
    capacity_mw:  180,
    municipality: 'Hopelchén',
    state:        'Campeche',
    red_flags: [
      'Omisión de la consulta previa, libre e informada conforme al Convenio 169 de la OIT antes de la asamblea ejidal y la negociación del contrato.',
      'Aprobación del contrato de arrendamiento por mayoría simple (87 de 320 ejidatarios), que podría no cumplir los requisitos de mayoría calificada de la Ley Agraria.',
      'Incumplimiento del Art. 86 del Reglamento de la LIE: la Evaluación de Impacto Social debe presentarse 90 días antes de iniciar negociaciones con el ejido.',
      'Cláusula 7.2 otorga derechos exclusivos al desarrollador y obliga al ejido a no interferir, menoscabando autonomía territorial.',
      'Cláusula 12.1 impone arbitraje en Ciudad de México, renunciando a jurisdicción local — contraviene Art. 12 del Convenio 169 OIT.',
      'Sin permiso CRE confirmado: sin este permiso el proyecto no puede operar legalmente, según LIE Art. 17.',
      'MIA pendiente ante SEMARNAT sin análisis exhaustivo sobre Reserva de la Biósfera Los Petenes.',
    ],
    applicable_articles: [
      { citation_id: 'reglamento_ley_industria_electrica:89:', law_name: 'Reglamento de la LIE', article_label: 'Artículo 89', relevance_to_site: 'Establece la responsabilidad de SENER en consulta para proyectos en comunidades indígenas, exigiendo información veraz y culturalmente pertinente.' },
      { citation_id: 'ley_industria_electrica:119:', law_name: 'Ley de la Industria Eléctrica', article_label: 'Artículo 119', relevance_to_site: 'Obliga a SENER a llevar a cabo procedimientos de consulta para salvaguardar los derechos de las comunidades indígenas afectadas por proyectos de la industria eléctrica.' },
      { citation_id: 'convenio_169_oit:12:', law_name: 'Convenio 169 OIT', article_label: 'Artículo 12', relevance_to_site: 'Los pueblos indígenas tienen derecho a protección legal contra la violación de sus derechos, incluyendo el acceso a procedimientos en su jurisdicción y con intérpretes en su lengua.' },
      { citation_id: 'ley_agraria:45:', law_name: 'Ley Agraria', article_label: 'Artículo 45', relevance_to_site: 'Regula contratos de asociación o aprovechamiento de tierras ejidales por terceros, limitando su duración a 30 años prorrogables. Aplica directamente al contrato propuesto de 30+30 años.' },
      { citation_id: 'ley_agraria:77:', law_name: 'Ley Agraria', article_label: 'Artículo 77', relevance_to_site: 'La asamblea o el comisariado ejidal no pueden disponer de tierras parceladas sin el consentimiento previo escrito de sus titulares.' },
      { citation_id: 'reglamento_ley_industria_electrica:86:', law_name: 'Reglamento de la LIE', article_label: 'Artículo 86', relevance_to_site: 'Exige presentación de la EIS 90 días antes de iniciar negociaciones con propietarios o poseedores de los terrenos.' },
      { citation_id: 'ley_industria_electrica:120:', law_name: 'Ley de la Industria Eléctrica', article_label: 'Artículo 120', relevance_to_site: 'Establece obligación de presentar Evaluación de Impacto Social con caracterización de impactos y medidas de mitigación.' },
      { citation_id: 'lgeepa:34:', law_name: 'LGEEPA', article_label: 'Artículo 34', relevance_to_site: 'Garantiza el derecho de acceso público a la MIA y la posibilidad de solicitar consulta pública sobre proyectos.' },
    ],
  },
  analogous_projects: [
    { citation_id: 'geocomunes:gc_036', name: 'Cansahcab', developer: 'BHCE Yucatán', state: 'Yucatán', municipality: 'Cansahcab', project_type: 'eólico', capacity_mw: 250, regulatory_status: 'negado', ejidal_land_hectares: 6868, permiso_mia: 'Negado', permiso_cre: 'No', is_emblematic: true },
    { citation_id: 'geocomunes:gc_010', name: 'La Esperanza', developer: 'Tequila Solar', state: 'Campeche', municipality: '', project_type: 'solar', capacity_mw: 300, regulatory_status: 'aprobado', ejidal_land_hectares: 0, permiso_mia: 'Autorizado', permiso_cre: 'No', is_emblematic: false },
    { citation_id: 'geocomunes:gc_015', name: 'Yucatán Solar', developer: 'Jinkosolar Investment', state: 'Yucatán', municipality: 'Valladolid', project_type: 'solar', capacity_mw: 7, regulatory_status: 'suspendido', ejidal_land_hectares: 0, permiso_mia: 'Autorizado', permiso_cre: 'Si', is_emblematic: true },
    { citation_id: 'geocomunes:gc_005', name: 'Sucilá', developer: 'Basol de San Francisco', state: 'Yucatán', municipality: 'Sucilá', project_type: 'solar', capacity_mw: 22, regulatory_status: 'en_operacion', ejidal_land_hectares: 47, permiso_mia: 'Autorizado', permiso_cre: 'Si', is_emblematic: false },
    { citation_id: 'geocomunes:gc_011', name: 'La Pimienta', developer: 'Pimienta Solar', state: 'Campeche', municipality: '', project_type: 'solar', capacity_mw: 300, regulatory_status: 'aprobado', ejidal_land_hectares: 0, permiso_mia: 'Autorizado', permiso_cre: 'No', is_emblematic: false },
  ],
  relative_ranking: [
    { citation_id: 'geocomunes:gc_036', rank: 1, rationale: 'Precedente más cercano: BHCE Yucatán propuso un parque de 250 MW sobre 6,868 hectáreas ejidales (91% del polígono) y fue NEGADO por SEMARNAT por defectos en consulta previa. Comparte con el caso actual la sobreposición masiva con tierra ejidal y un proceso de consulta cuestionable.' },
    { citation_id: 'geocomunes:gc_010', rank: 2, rationale: 'Proyecto solar de 300 MW en Campeche con MIA autorizada pero sin permiso CRE, bloqueado de operar desde hace años. Demuestra que la falta de un solo permiso clave puede paralizar megaproyectos.' },
    { citation_id: 'geocomunes:gc_015', rank: 3, rationale: 'Suspendido judicialmente por amparo IV-171/2019 por afectación al cenote Múusench\'een, sitio ceremonial. Referencia donde la vía judicial detuvo un proyecto formalmente aprobado.' },
    { citation_id: 'geocomunes:gc_005', rank: 4, rationale: 'Único caso del corpus en operación sobre tierra 100% ejidal sin conflicto documentado. Demuestra que es posible cuando el proceso comunitario se respeta — contraste informativo.' },
    { citation_id: 'geocomunes:gc_011', rank: 5, rationale: 'Patrón idéntico a La Esperanza: misma capacidad, mismo estado, mismo bloqueo regulatorio. Confirma la regularidad del problema en Campeche.' },
  ],
  comparative_summary: 'El proyecto en Hopelchén comparte características críticas con casos donde SEMARNAT y el sistema judicial han detenido megaproyectos energéticos. El caso de Cansahcab (geocomunes:gc_036) es el precedente más directo: BHCE Yucatán propuso un parque eólico de 250 MW sobre 6,868 hectáreas ejidales (91% del polígono) y fue NEGADO por SEMARNAT por defectos en consulta previa.\n\nUna segunda lección viene de La Esperanza (geocomunes:gc_010) y La Pimienta (geocomunes:gc_011): proyectos solares de 300 MW en Campeche con MIA autorizada pero sin permiso CRE, paralizados desde hace años. La falta de confirmación del permiso CRE es un riesgo regulatorio inmediato para el caso actual.\n\nFinalmente, Yucatán Solar (geocomunes:gc_015) muestra que incluso proyectos formalmente aprobados pueden detenerse por la vía judicial cuando afectan sitios bioculturales — el amparo IV-171/2019 lo suspendió definitivamente. Esto es relevante si el proyecto en Hopelchén tiene cercanía con la Reserva de la Biósfera Los Petenes.',
  cross_cutting_risks: [
    'Patrón regulatorio: proyectos sin consulta previa documentada son vulnerables a negación administrativa (caso Cansahcab geocomunes:gc_036) o suspensión judicial (caso Yucatán Solar geocomunes:gc_015).',
    'Patrón económico: sin permiso CRE, los proyectos quedan en limbo regulatorio indefinido aunque tengan MIA aprobada (La Esperanza geocomunes:gc_010, La Pimienta geocomunes:gc_011).',
    'Patrón territorial: contratos a 30+30 años con cláusulas de exclusividad limitan la autonomía ejidal en plazos que exceden generaciones — problema central en todos los casos análogos analizados.',
  ],
  recommendations_to_user: '1. Verificar inmediatamente si el desarrollador cuenta con permiso CRE: sin este, el proyecto no puede operar aunque la MIA sea aprobada. Casos como La Esperanza (geocomunes:gc_010) y La Pimienta (geocomunes:gc_011) llevan años bloqueados por esto.\n2. Solicitar al desarrollador el número de expediente de la MIA ante SEMARNAT y exigir que incluya análisis exhaustivo sobre Reserva Los Petenes.\n3. Solicitar la Evaluación de Impacto Social (EIS) y la fecha de su presentación: si no fue presentada 90 días antes de las negociaciones con el ejido, viola el Art. 86 del Reglamento de la LIE.\n4. Impugnar la validez de la asamblea ejidal con asistencia 87/320: la Ley Agraria exige mayoría calificada para actos de afectación de tierras ejidales de larga duración.\n5. Documentar formalmente ante SENER la ausencia de consulta previa libre e informada conforme al Convenio 169 OIT y exigir el inicio del proceso con información en lengua maya.\n6. Asesorar a la comunidad sobre los riesgos de la cláusula de arbitraje en CDMX: limita acceso a justicia local. Documentar formalmente la oposición en el protocolo del ejido.\n7. Acompañar a la comunidad en la asamblea del viernes con un acta legal que documente las irregularidades del proceso, para uso en eventual amparo (siguiendo precedente del amparo IV-171/2019 de Yucatán Solar geocomunes:gc_015).',
  metadata: { site_id: 'demo', num_analogous_retrieved: 5, comparative_reasoning_succeeded: true, elapsed_seconds: 89.2 },
}; */

console.log('Tierra Clara — Chat loaded.');
