const chatBox = document.getElementById('chat-box');
const userInput = document.getElementById('user-input');
const sendBtn = document.getElementById('send-btn');
const themeSelect = document.getElementById('theme-select');
const voiceBtn = document.getElementById('voice-btn');
const readBtn = document.getElementById('read-btn');
const clearBtn = document.getElementById('clear-btn');
const inputForm = document.getElementById('input-form');

const isChatPage = !!chatBox;
let recognition;
let listening = false;
const speechSupport = window.SpeechRecognition || window.webkitSpeechRecognition;
if (speechSupport && isChatPage) {
  recognition = new speechSupport();
  recognition.lang = 'en-US';
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;
  recognition.addEventListener('result', (event) => {
    const transcript = event.results[0][0].transcript;
    if (transcript) {
      userInput.value = transcript;
      sendMessage();
    }
  });
  recognition.addEventListener('end', () => {
    listening = false;
    voiceBtn.classList.remove('active');
    voiceBtn.textContent = '🎙️ Voice';
  });
}

const saved = localStorage.getItem('mm_theme') || 'light';
if (saved !== 'light') document.body.className = saved;
if (themeSelect) {
  themeSelect.value = saved;
  themeSelect.addEventListener('change', (e) => {
    const v = e.target.value;
    document.body.className = v === 'light' ? '' : v;
    localStorage.setItem('mm_theme', v);
  });
}

if (isChatPage) {
  clearBtn.addEventListener('click', () => {
    chatBox.innerHTML = '';
    appendBotMessage({ text: 'Hello 👋 Ask me about health topics or use voice commands.' });
  });

  voiceBtn.addEventListener('click', () => {
    if (!recognition) {
      appendBotMessage({ text: 'Voice commands are not supported by this browser.' });
      return;
    }
    if (!listening) {
      listening = true;
      voiceBtn.classList.add('active');
      voiceBtn.textContent = '🛑 Stop';
      recognition.start();
    } else {
      listening = false;
      recognition.stop();
    }
  });

  inputForm.addEventListener('submit', sendMessage);
}

function appendUserMessage(text) {
  const bubble = document.createElement('div');
  bubble.className = 'user-message';
  bubble.textContent = text;
  chatBox.appendChild(bubble);
  chatBox.scrollTop = chatBox.scrollHeight;
}

function appendBotMessage(payload) {
  const bubble = document.createElement('div');
  bubble.className = 'bot-message';
  let html = (payload.text || '').replace(/\n/g, '<br>');

  // If there's an image, show it first so it's prominent on the screen
  if (payload.wiki_image) {
    const img = document.createElement('img');
    img.src = payload.wiki_image;
    img.alt = payload.wiki_title || 'Wiki image';
    img.className = 'bot-image';
    bubble.appendChild(img);
  }

  const content = document.createElement('div');
  content.className = 'bot-text';
  content.innerHTML = html;
  bubble.appendChild(content);

  if (payload.wiki_url) {
    const link = document.createElement('a');
    link.href = payload.wiki_url;
    link.target = '_blank';
    link.rel = 'noopener';
    link.className = 'wiki-link';
    link.textContent = `Read more on Wikipedia`;
    bubble.appendChild(link);
  }

  // Add a Read button so text-to-speech only runs when requested
  if (window.speechSynthesis) {
    const rb = document.createElement('button');
    rb.type = 'button';
    rb.className = 'read-btn control-btn';
    rb.textContent = '🔊 Read';
    rb.addEventListener('click', () => {
      if (window.speechSynthesis && window.speechSynthesis.speaking) {
        stopSpeaking();
      } else {
        speakText(html, rb);
      }
    });
    bubble.appendChild(rb);
  }

  chatBox.appendChild(bubble);
  chatBox.scrollTop = chatBox.scrollHeight;
}

let currentUtterance = null;

function stopSpeaking() {
  if (!window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  currentUtterance = null;
  if (readBtn) readBtn.textContent = '🔊 Read';
  document.querySelectorAll('.read-btn').forEach(b => b.textContent = '🔊 Read');
}

function speakText(text, button = null) {
  if (!window.speechSynthesis) return;
  if (window.speechSynthesis.speaking) {
    stopSpeaking();
    return;
  }

  const utterance = new SpeechSynthesisUtterance(text.replace(/<br>/g, ' '));
  utterance.lang = 'en-US';

  utterance.onend = () => {
    currentUtterance = null;
    if (button) button.textContent = '🔊 Read';
    if (readBtn) readBtn.textContent = '🔊 Read';
  };

  utterance.onerror = () => {
    currentUtterance = null;
    if (button) button.textContent = '🔊 Read';
    if (readBtn) readBtn.textContent = '🔊 Read';
  };

  currentUtterance = utterance;
  if (button) button.textContent = '⏹ Stop';
  if (readBtn) readBtn.textContent = '⏹ Stop';

  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
}

async function sendMessage() {
  const text = userInput.value.trim();
  if (!text) return;
  appendUserMessage(text);
  userInput.value = '';

  const typing = document.createElement('div');
  typing.className = 'bot-message typing';
  typing.textContent = 'Thinking...';
  chatBox.appendChild(typing);
  chatBox.scrollTop = chatBox.scrollHeight;

  try {
    const response = await fetch('/get', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text }),
    });

    typing.remove();

    if (!response.ok) {
      const err = await response.json().catch(() => null);
      appendBotMessage({ text: err?.response || '⚠️ Server error occurred. Please try again later.', speak: false });
      return;
    }

    const data = await response.json();
    appendBotMessage({
      text: data.response || 'I could not find an answer.',
      wiki_image: data.wiki_image,
      wiki_url: data.wiki_url,
      wiki_title: data.wiki_title,
    });
  } catch (error) {
    typing.remove();
    console.error(error);
    appendBotMessage({ text: '⚠️ Network error. Please check your connection.', speak: false });
  }
}

if (isChatPage) {
  appendBotMessage({ text: 'Hello 👋 Ask me about health topics or use voice commands.' });

  if (readBtn) {
    readBtn.addEventListener('click', () => {
      const bots = chatBox.querySelectorAll('.bot-message .bot-text');
      if (!bots || bots.length === 0) return;
      const last = bots[bots.length - 1];
      if (window.speechSynthesis && window.speechSynthesis.speaking) {
        stopSpeaking();
      } else {
        speakText(last.innerHTML, readBtn);
      }
    });
  }
}
