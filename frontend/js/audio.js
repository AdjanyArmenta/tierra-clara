// =====================================================
// AUDIO — subida de archivo + grabación en vivo
// Es dueño de currentAudioFile; main.js lo lee con getAudioFile().
// =====================================================

const MIC_SVG = `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="22"/></svg>`;

let currentAudioFile = null;

export function getAudioFile() {
  return currentAudioFile;
}

export function initAudio() {
  const audioInput    = document.getElementById('audio-input');
  const audioPreview  = document.getElementById('audio-preview');
  const audioPlayer   = document.getElementById('audio-player');
  const btnClearAudio = document.getElementById('btn-clear-audio');
  const btnAttach     = document.getElementById('btn-attach');
  const btnMic        = document.getElementById('btn-mic');
  const recTimerEl    = document.getElementById('rec-timer');
  const micError      = document.getElementById('mic-error');
  const textInput     = document.getElementById('text-input');

  // Recording state (local al módulo)
  let isRecording      = false;
  let mediaRecorder    = null;
  let recordedChunks   = [];
  let recordingTimer   = null;
  let recordingSeconds = 0;

  function showAudioPreview(src) {
    audioPlayer.src = src;
    audioPreview.classList.remove('hidden');
  }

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

  // --- Wiring ---
  btnAttach.addEventListener('click', (e) => { e.preventDefault(); audioInput.click(); });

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

  btnMic.addEventListener('click', async () => {
    if (isRecording) stopRecording();
    else await startRecording();
  });
}
