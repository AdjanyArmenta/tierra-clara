// =====================================================
// RENDER EXPEDIENTE — dashboard de resultados + animación
// (gsap viene del CDN como global)
// =====================================================

export function renderExpediente(report) {
  const date    = new Date().toLocaleDateString('es-MX', { day: 'numeric', month: 'long', year: 'numeric' });
  const elapsed = Math.round(report.metadata?.elapsed_seconds || 89);
  const sa      = report.site_analysis;
  const sectionResults = document.getElementById('section-results');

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

    </div>
  `;

  document.getElementById('btn-new-analysis').addEventListener('click', () => location.reload());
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
  const statusText = getStatusReadable(topAnalog.regulatory_status).toLowerCase();
  // "en proceso"/"en operación" piden "está"; el resto (negado/suspendido/...) piden "fue".
  const statusPhrase =
    statusText === 'en proceso'   ? 'está en proceso'   :
    statusText === 'en operación' ? 'está en operación' :
    `fue ${statusText}`;
  return `${topAnalog.name} ${statusPhrase} por razones similares a las que tu caso presenta. El precedente está documentado en el expediente.`;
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
  // Markdown **negrita** → <strong> (Gemini lo usa en títulos de recomendaciones, etc.)
  let html = text.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  // citation_ids → chip
  html = html.replace(/\b([a-z_]+:[a-z0-9_]+(?::[a-z0-9_]*)?)\b/g, '<span class="citation-id">$1</span>');
  return html;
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

export function animateExpediente() {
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
    '#exp-recommendations', '#exp-footer',
  ];

  gsap.set(cards, { y: 14 });
  cards.forEach((sel, i) => {
    tl.to(sel, { opacity: 1, y: 0, duration: 0.5, ease: 'power2.out' }, 1.1 + i * 0.1);
  });
}
