// =====================================================
// API — capa de red hacia el backend FastAPI
// =====================================================

// En local apunta al backend en :8000; en producción usa el mismo origen
// (FastAPI sirve el frontend), así que las llamadas /api/* son relativas.
export const API_BASE = ['localhost', '127.0.0.1'].includes(location.hostname)
  ? 'http://localhost:8000'
  : '';

// El análisis completo puede tardar ~2 min (extracción + regulación +
// proyectos análogos + razonamiento comparativo en Gemini). Timeout generoso
// para que un request largo no se corte solo.
export const ANALYZE_TIMEOUT_MS = 240000;   // 4 min
export const DEFAULT_TIMEOUT_MS  = 60000;    // 1 min para transcribe/explore

// fetch con timeout vía AbortController + mensajes de error legibles.
// Distingue "la conexión se cortó / servidor no responde" (que Chrome
// suele disfrazar de error de CORS) de un error real devuelto por el server.
export async function fetchWithTimeout(url, options = {}, timeoutMs = DEFAULT_TIMEOUT_MS) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (err) {
    if (err.name === 'AbortError') {
      throw new Error(
        `El servidor tardó más de ${Math.round(timeoutMs / 1000)}s en responder. ` +
        'El análisis puede tardar; vuelve a intentarlo o revisa que el backend siga activo.'
      );
    }
    // TypeError: Failed to fetch → backend caído o conexión interrumpida.
    throw new Error(
      'No se pudo conectar con el servidor (¿está corriendo el backend en ' +
      `${API_BASE}?). La conexión se interrumpió antes de recibir respuesta.`
    );
  } finally {
    clearTimeout(timer);
  }
}

export async function exploreDatabase(question) {
  const res = await fetchWithTimeout(`${API_BASE}/api/explore`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  }, ANALYZE_TIMEOUT_MS);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error desconocido del servidor.' }));
    throw new Error(err.detail || `Error ${res.status}`);
  }
  return res.json();
}

export async function transcribeAudio(audioFile) {
  const formData = new FormData();
  formData.append('audio', audioFile);
  const res = await fetchWithTimeout(`${API_BASE}/api/transcribe`, {
    method: 'POST',
    body: formData,
  }, DEFAULT_TIMEOUT_MS);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error desconocido del servidor.' }));
    throw new Error(err.detail || `Error ${res.status}`);
  }
  const data = await res.json();
  return data.transcription;
}

export async function analyzeText(text) {
  const res = await fetchWithTimeout(`${API_BASE}/api/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  }, ANALYZE_TIMEOUT_MS);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Error desconocido del servidor.' }));
    throw new Error(err.detail || `Error ${res.status}`);
  }
  return res.json();
}
