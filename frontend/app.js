const API = (window.location.protocol === 'file:' || window.location.port === '5173')
  ? 'http://localhost:8000'
  : '';

let selectedLanguage = 'en';
let currentElderText = '';
let currentElderAudio = null;
let currentElderLang = 'en';
let activeAudioEl = null;

let mediaRecorder = null;
let recordedChunks = [];
let recordingStream = null;
let recordTimerId = null;
let autoStopTimerId = null;
let recordSeconds = 0;
let isStartingRecording = false;
let isSubmitting = false;

const MAX_RECORD_SECONDS = 60;
const LANG_BCP47 = { en: 'en-IN', hi: 'hi-IN', te: 'te-IN' };

const micBtn = document.getElementById('micBtn');
const micBtnText = document.getElementById('micBtnText');
const micLabel = document.getElementById('micLabel');
const recDot = document.getElementById('recDot');
const recordTimer = document.getElementById('recordTimer');
const statusBanner = document.getElementById('statusBanner');
const replayVoiceBtn = document.getElementById('replayVoiceBtn');
const stopVoiceBtn = document.getElementById('stopVoiceBtn');
const voiceStateText = document.getElementById('voiceStateText');

function setStatus(message) {
  if (!message) {
    statusBanner.textContent = '';
    statusBanner.hidden = true;
    return;
  }
  statusBanner.textContent = message;
  statusBanner.hidden = false;
}

function stopAudioPlayback() {
  if (activeAudioEl) {
    activeAudioEl.pause();
    activeAudioEl.currentTime = 0;
    activeAudioEl = null;
  }
  if ('speechSynthesis' in window) {
    window.speechSynthesis.cancel();
  }
  stopVoiceBtn.hidden = true;
  voiceStateText.textContent = '';
}

function stripEmoji(text) {
  return String(text || '').replace(/[\u{1F300}-\u{1FAFF}]/gu, '').trim();
}

function cleanDisplaySentence(text) {
  return stripEmoji(text).replace(/\s+/g, ' ').trim();
}

function cleanHeadline(text) {
  return stripEmoji(text)
    .replace(/^\s*(Low|Moderate|High)\s+concern\s*[—–-]\s*/i, '')
    .replace(/^\s*Urgent\s*[—–-]\s*/i, '')
    .replace(/\.$/, '')
    .trim();
}

function playBrowserSpeech(text, lang) {
  const clean = stripEmoji(text);
  if (!clean || !('speechSynthesis' in window)) {
    voiceStateText.textContent = '';
    stopVoiceBtn.hidden = true;
    return;
  }
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(clean);
  const targetCode = LANG_BCP47[lang] || 'en-IN';
  utterance.lang = targetCode;
  utterance.rate = 0.9;

  const voices = window.speechSynthesis.getVoices();
  const matchedVoice =
    voices.find(v => v.lang.toLowerCase() === targetCode.toLowerCase()) ||
    voices.find(v => v.lang.toLowerCase().startsWith((lang || 'en').toLowerCase()));
  if (matchedVoice) utterance.voice = matchedVoice;

  utterance.onstart = () => {
    stopVoiceBtn.hidden = false;
    voiceStateText.textContent = 'Playing audio';
  };
  utterance.onend = () => {
    stopVoiceBtn.hidden = true;
    voiceStateText.textContent = '';
  };
  utterance.onerror = () => {
    stopVoiceBtn.hidden = true;
    voiceStateText.textContent = '';
  };

  window.speechSynthesis.speak(utterance);
}

function playElderReplyAudio(audioData, fallbackText, lang) {
  stopAudioPlayback();
  if (!audioData) {
    playBrowserSpeech(fallbackText, lang);
    return;
  }

  const trimmed = String(audioData).trim();
  let src = '';
  if (/^data:audio\/(wav|mpeg|mp3|ogg|webm);base64,[A-Za-z0-9+/=]+$/i.test(trimmed)) {
    src = trimmed;
  } else if (/^[A-Za-z0-9+/=]+$/.test(trimmed)) {
    src = `data:audio/wav;base64,${trimmed}`;
  } else {
    playBrowserSpeech(fallbackText, lang);
    return;
  }

  const audio = new Audio(src);
  activeAudioEl = audio;
  stopVoiceBtn.hidden = false;
  voiceStateText.textContent = 'Playing audio';

  audio.addEventListener('ended', () => {
    activeAudioEl = null;
    stopVoiceBtn.hidden = true;
    voiceStateText.textContent = '';
  });
  audio.addEventListener('error', () => {
    activeAudioEl = null;
    playBrowserSpeech(fallbackText, lang);
  });

  audio.play().catch(() => {
    activeAudioEl = null;
    playBrowserSpeech(fallbackText, lang);
  });
}

function setLanguage(lang) {
  selectedLanguage = lang;
  document.querySelectorAll('.lang-btn').forEach(btn => {
    btn.setAttribute('aria-pressed', String(btn.dataset.lang === lang));
  });
}

function careLabelForRisk(risk) {
  if (!risk) return 'Care guidance';
  if (risk.emergency) return 'Immediate hospital care';
  const lvl = String(risk.level || '').toUpperCase();
  if (lvl === 'RED') return 'Same-day doctor visit';
  if (lvl === 'YELLOW') return 'Doctor check recommended';
  return 'Home comfort care';
}

async function doCheckin(formData) {
  isSubmitting = true;
  micBtn.disabled = true;
  document.body.classList.add('loading');
  setStatus('');
  try {
    const res = await fetch(`${API}/api/checkin`, { method: 'POST', body: formData });
    let data = null;
    try {
      data = await res.json();
    } catch {
      data = null;
    }
    if (!res.ok) {
      const fallbackMsg = res.status === 413
        ? 'Recording is too large (max 10 MB).'
        : 'Could not complete check-in. Please try again.';
      setStatus((data && data.error) || fallbackMsg);
      return;
    }
    if (!data) {
      setStatus('Unexpected server response. Please try again.');
      return;
    }
    renderResult(data);
  } catch (e) {
    setStatus('Could not reach the backend service. Please check if it is running.');
    console.error(e);
  } finally {
    isSubmitting = false;
    micBtn.disabled = false;
    document.body.classList.remove('loading');
  }
}

function fillList(el, items, fallbackText) {
  el.innerHTML = '';
  const list = Array.isArray(items) && items.length ? items : [fallbackText];
  list.forEach(item => {
    const li = document.createElement('li');
    li.textContent = String(item);
    el.appendChild(li);
  });
}

function renderResult(data) {
  const careLabel = careLabelForRisk(data.risk);

  // 1. Spoken guidance
  const replyCard = document.getElementById('elderReplyCard');
  const suggestionEl = document.getElementById('elderSuggestionText');
  currentElderText = data.elder_text || 'Please visit a doctor to be safe.';
  currentElderAudio = data.elder_audio || null;
  currentElderLang = data.language || selectedLanguage || 'en';

  suggestionEl.textContent = cleanDisplaySentence(currentElderText);
  suggestionEl.setAttribute('lang', currentElderLang);
  replyCard.hidden = false;

  playElderReplyAudio(currentElderAudio, currentElderText, currentElderLang);

  // 2. Clinic & family care sheet
  const card = document.getElementById('familyCard');
  card.hidden = false;

  const fc = data.family_card || {};
  document.getElementById('familyCareTag').textContent = careLabel;
  const rawHeadline = fc.headline || 'Care summary note';
  const cleaned = cleanHeadline(rawHeadline);
  document.getElementById('familyHeadline').textContent =
    cleaned ? cleaned.charAt(0).toUpperCase() + cleaned.slice(1) : 'Care summary note';

  fillList(
    document.getElementById('familyReasons'),
    fc.reasons || data.risk.reasons,
    'No specific risk factors noted'
  );
  fillList(
    document.getElementById('familyActions'),
    fc.what_to_do,
    'Monitor how you feel and consult a doctor if symptoms continue.'
  );
  fillList(
    document.getElementById('familyDoctorQuestions'),
    fc.doctor_questions,
    'What signs mean we should seek an in-person check-up?'
  );

  const medBox = document.getElementById('medicineBox');
  const med = fc.medicine_guidance || null;
  if (med && ((med.safe_options && med.safe_options.length) || (med.avoid && med.avoid.length))) {
    const safeGroup = document.getElementById('medSafeGroup');
    if (Array.isArray(med.safe_options) && med.safe_options.length) {
      fillList(document.getElementById('medSafeList'), med.safe_options, '');
      safeGroup.hidden = false;
    } else {
      safeGroup.hidden = true;
    }
    const avoidGroup = document.getElementById('medAvoidGroup');
    if (Array.isArray(med.avoid) && med.avoid.length) {
      fillList(document.getElementById('medAvoidList'), med.avoid, '');
      avoidGroup.hidden = false;
    } else {
      avoidGroup.hidden = true;
    }
    document.getElementById('medPharmacistCheck').textContent = med.pharmacist_check || '';
    medBox.hidden = false;
  } else {
    medBox.hidden = true;
  }

  const notStatedEl = document.getElementById('familyNotStated');
  const notStated = Array.isArray(fc.not_stated) ? fc.not_stated : data.risk.not_stated;
  if (Array.isArray(notStated) && notStated.length) {
    notStatedEl.textContent = `Not mentioned: ${notStated.join(', ')}`;
    notStatedEl.hidden = false;
  } else {
    notStatedEl.hidden = true;
  }

  const disclaimerEl = document.getElementById('familyDisclaimer');
  const englishDisclaimer = fc.disclaimer || 'This is a guide, not a diagnosis. Please see a doctor.';
  disclaimerEl.textContent = '';

  const enLine = document.createElement('span');
  enLine.className = 'disclaimer-en';
  enLine.textContent = englishDisclaimer;
  disclaimerEl.appendChild(enLine);

  if (fc.disclaimer_local && fc.disclaimer_local !== englishDisclaimer) {
    const localLine = document.createElement('span');
    localLine.className = 'disclaimer-local';
    localLine.setAttribute('lang', currentElderLang);
    localLine.textContent = fc.disclaimer_local;
    disclaimerEl.appendChild(localLine);
  }

  // 3. Collapsed technical record
  const dbg = document.getElementById('debugSection');
  dbg.hidden = false;
  document.getElementById('debugHeading').textContent = data.demo_mode
    ? 'Check-in record (demo mode)'
    : 'Check-in record';
  document.getElementById('transcript').textContent = data.transcript || '—';
  document.getElementById('detectedLang').textContent = data.language || '—';
  document.getElementById('carePathText').textContent = careLabel;

  const cats = Array.isArray(data.risk.categories) && data.risk.categories.length
    ? data.risk.categories.join(', ')
    : 'general';
  document.getElementById('riskCategories').textContent = cats;
  document.getElementById('riskReason').textContent =
    `${careLabel}: ${data.risk.reasons.join(' + ') || 'routine check-in'}`;
  document.getElementById('extractedJson').textContent = JSON.stringify(data.extracted, null, 2);

  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  replyCard.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'nearest' });
}

function pickSupportedMimeType() {
  if (typeof MediaRecorder === 'undefined') return '';
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/mp4',
    'audio/ogg;codecs=opus',
  ];
  return candidates.find(type => MediaRecorder.isTypeSupported(type)) || '';
}

function cleanupRecordingUI() {
  if (recordTimerId) { clearInterval(recordTimerId); recordTimerId = null; }
  if (autoStopTimerId) { clearTimeout(autoStopTimerId); autoStopTimerId = null; }
  if (recordingStream) {
    recordingStream.getTracks().forEach(t => t.stop());
    recordingStream = null;
  }
  micBtn.classList.remove('recording');
  micBtn.setAttribute('aria-pressed', 'false');
  micBtn.setAttribute('aria-label', 'Start voice check-in (up to 1 minute)');
  micBtnText.textContent = 'Start check-in';
  micLabel.textContent = 'Tap to speak for up to 1 minute';
  recDot.hidden = true;
  recordTimer.textContent = '0:00 / 1:00';
}

function stopRecording() {
  if (mediaRecorder && mediaRecorder.state === 'recording') {
    micLabel.textContent = 'Preparing your check-in guidance';
    mediaRecorder.stop();
  }
}

async function startRecording() {
  if (isStartingRecording || isSubmitting) return;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === 'undefined') {
    setStatus('Voice recording is not supported in this browser. Please try Chrome, Edge, or Safari.');
    return;
  }

  isStartingRecording = true;
  micBtn.disabled = true;
  stopAudioPlayback();
  setStatus('');

  try {
    recordingStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    recordedChunks = [];
    const mimeType = pickSupportedMimeType();
    mediaRecorder = mimeType
      ? new MediaRecorder(recordingStream, { mimeType })
      : new MediaRecorder(recordingStream);

    mediaRecorder.addEventListener('dataavailable', event => {
      if (event.data && event.data.size > 0) recordedChunks.push(event.data);
    });

    mediaRecorder.addEventListener('stop', async () => {
      const actualMime = (mediaRecorder && mediaRecorder.mimeType) || 'audio/webm';
      const ext = actualMime.includes('mp4') ? 'm4a' : actualMime.includes('ogg') ? 'ogg' : 'webm';
      const blob = new Blob(recordedChunks, { type: actualMime });
      cleanupRecordingUI();

      if (!blob.size) {
        setStatus('No sound was captured. Please try again.');
        return;
      }

      const formData = new FormData();
      formData.append('audio', blob, `checkin.${ext}`);
      formData.append('language', selectedLanguage);
      await doCheckin(formData);
    });

    mediaRecorder.start();
    micBtn.disabled = false;
    recordSeconds = 0;
    micBtn.classList.add('recording');
    micBtn.setAttribute('aria-pressed', 'true');
    micBtn.setAttribute('aria-label', 'Recording in progress. Tap to finish.');
    micBtnText.textContent = 'Finish';
    micLabel.textContent = 'Listening';
    recDot.hidden = false;
    recordTimer.textContent = '0:00 / 1:00';

    recordTimerId = setInterval(() => {
      recordSeconds += 1;
      const mins = Math.floor(recordSeconds / 60);
      const secs = String(recordSeconds % 60).padStart(2, '0');
      recordTimer.textContent = `${mins}:${secs} / 1:00`;
      if (recordSeconds >= MAX_RECORD_SECONDS) {
        stopRecording();
      }
    }, 1000);

    autoStopTimerId = setTimeout(stopRecording, MAX_RECORD_SECONDS * 1000);
  } catch (err) {
    cleanupRecordingUI();
    console.error('Mic error:', err);
    setStatus('Microphone permission was not granted. Please allow microphone access to record.');
  } finally {
    isStartingRecording = false;
    if (!isSubmitting) micBtn.disabled = false;
  }
}

micBtn.addEventListener('click', () => {
  if (isStartingRecording || isSubmitting) return;
  if (mediaRecorder && mediaRecorder.state === 'recording') {
    stopRecording();
  } else {
    startRecording();
  }
});

document.querySelectorAll('.lang-btn').forEach(btn => {
  btn.addEventListener('click', () => setLanguage(btn.dataset.lang));
});

replayVoiceBtn.addEventListener('click', () => {
  if (currentElderText) {
    playElderReplyAudio(currentElderAudio, currentElderText, currentElderLang);
  }
});

stopVoiceBtn.addEventListener('click', stopAudioPlayback);

const copyTimers = new WeakMap();
let lastCopyMsg = '';

function legacyCopy(text) {
  const previousFocus = document.activeElement;
  const field = Object.assign(document.createElement('textarea'), { value: text });
  field.setAttribute('readonly', '');
  field.style.cssText = 'position:fixed;inset-block-start:0;opacity:0';
  document.body.append(field);
  field.select();
  try {
    return Boolean(document.execCommand('copy'));
  } catch {
    return false;
  } finally {
    field.remove();
    previousFocus?.focus({ preventScroll: true });
  }
}

function reportCopy(button, ok) {
  const tip = button.nextElementSibling;
  clearTimeout(copyTimers.get(button));
  button.removeAttribute('data-copied');
  button.removeAttribute('data-failed');
  let message = ok ? 'Copied' : 'Copy failed';
  if (message === lastCopyMsg) message += '\u00A0';
  lastCopyMsg = message;
  if (tip) tip.textContent = '';
  void button.offsetWidth;
  button.setAttribute(ok ? 'data-copied' : 'data-failed', '');
  if (tip) {
    requestAnimationFrame(() => {
      tip.textContent = message;
    });
  }
  copyTimers.set(button, setTimeout(() => {
    button.removeAttribute('data-copied');
    button.removeAttribute('data-failed');
    if (tip) tip.textContent = '';
  }, 2000));
}

async function copyFamilyCard(button, target) {
  if (!button || !target) return;
  const text = target.innerText.trim();
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    reportCopy(button, true);
  } catch {
    reportCopy(button, legacyCopy(text));
  }
}

document.addEventListener('command', (event) => {
  if (event.command === '--copy') {
    copyFamilyCard(event.source, event.target);
  }
}, true);

if (!('commandForElement' in HTMLButtonElement.prototype)) {
  document.addEventListener('click', (event) => {
    if (event.defaultPrevented) return;
    const button = event.target.closest('button[command="--copy"]');
    if (!button) return;
    const target = document.getElementById(button.getAttribute('commandfor'));
    if (target) copyFamilyCard(button, target);
  });
}
