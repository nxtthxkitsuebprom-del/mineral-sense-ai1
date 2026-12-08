/* Mineral Sense AI - Gemini Soil Advisor แบบแสดงตลอดเวลา */
(() => {
  const section = document.getElementById("soil-gemini-advisor");
  if (!section || section.dataset.initialized === "true") return;
  section.dataset.initialized = "true";

  const statusEl = document.getElementById("gemini-soil-status");
  const log = document.getElementById("gemini-chat-log");
  const form = document.getElementById("gemini-chat-form");
  const input = document.getElementById("gemini-chat-input");
  const send = document.getElementById("gemini-chat-send");
  const voiceControls = document.createElement("div");
  voiceControls.className = "gemini-voice-controls";
  voiceControls.innerHTML = '<button type="button" class="gemini-voice-button" data-voice-mic aria-pressed="false">🎙️ พูดถาม AI</button><button type="button" class="gemini-voice-button secondary" data-voice-reply aria-pressed="false">🔊 อ่านคำตอบ: ปิด</button><button type="button" class="gemini-voice-button secondary" data-voice-stop>หยุดเสียง</button><span class="gemini-voice-status" data-voice-status role="status" aria-live="polite">กดไมโครโฟนเพื่อพูดถาม AI</span>';
  form.insertAdjacentElement("afterend", voiceControls);
  const micButton = voiceControls.querySelector("[data-voice-mic]");
  const voiceReplyButton = voiceControls.querySelector("[data-voice-reply]");
  const stopVoiceButton = voiceControls.querySelector("[data-voice-stop]");
  const voiceStatus = voiceControls.querySelector("[data-voice-status]");
  const SpeechRecognitionAPI = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognition = null;
  let listening = false;
  let voiceReplyEnabled = false;
  let voiceSilenceTimer = null;
  let voiceTranscript = "";
  let voiceSubmitted = false;

  function setVoiceStatus(message) {
    if (voiceStatus) voiceStatus.textContent = message;
  }

  function clearVoiceSilenceTimer() {
    if (voiceSilenceTimer) {
      clearTimeout(voiceSilenceTimer);
      voiceSilenceTimer = null;
    }
  }

  function submitVoiceQuestionAfterSilence() {
    clearVoiceSilenceTimer();
    if (voiceSubmitted || !voiceTranscript.trim()) return;
    voiceSubmitted = true;
    input.value = voiceTranscript.trim();
    if (recognition && listening) {
      try { recognition.stop(); } catch (_) {}
    }
    listening = false;
    micButton.textContent = "🎙️ พูดถาม AI";
    micButton.setAttribute("aria-pressed", "false");
    setVoiceStatus("หยุดพูดครบ 5 วินาทีแล้ว กำลังส่งคำถามให้ AI...");
    form.requestSubmit();
  }

  function restartVoiceSilenceTimer() {
    clearVoiceSilenceTimer();
    voiceSilenceTimer = setTimeout(submitVoiceQuestionAfterSilence, 5000);
    setVoiceStatus("รับข้อความแล้ว · ระบบจะส่งให้อัตโนมัติเมื่อหยุดพูดครบ 5 วินาที");
  }

  function speakReply(text) {
    if (!voiceReplyEnabled || !("speechSynthesis" in window)) return;
    const spoken = String(text || "").replace(/\\*\\*/g, "").replace(/[`#*_>]/g, " ").replace(/\\s+/g, " ").trim();
    if (!spoken) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(spoken);
    utterance.lang = "th-TH";
    utterance.rate = 0.95;
    utterance.pitch = 1;
    utterance.onstart = () => setVoiceStatus("กำลังอ่านคำตอบของ AI...");
    utterance.onend = () => setVoiceStatus("อ่านคำตอบเสร็จแล้ว · กดไมโครโฟนเพื่อถามต่อ");
    utterance.onerror = () => setVoiceStatus("อ่านเสียงไม่สำเร็จ เบราว์เซอร์อาจไม่รองรับเสียงภาษาไทย");
    window.speechSynthesis.speak(utterance);
  }

  if (!SpeechRecognitionAPI) {
    micButton.disabled = true;
    micButton.title = "เบราว์เซอร์นี้ไม่รองรับการแปลงเสียงเป็นข้อความ";
    setVoiceStatus("การรับเสียงพูดไม่รองรับในเบราว์เซอร์นี้ · แนะนำ Google Chrome");
  } else {
    micButton.addEventListener("click", () => {
      if (listening && recognition) {
        // หยุดฟังด้วยตนเอง: หากมีข้อความแล้ว จะเริ่มนับช่วงเงียบ 5 วินาทีต่อ
        try { recognition.stop(); } catch (_) {}
        return;
      }
      clearVoiceSilenceTimer();
      voiceTranscript = "";
      voiceSubmitted = false;
      input.value = "";
      try {
        recognition = new SpeechRecognitionAPI();
        recognition.lang = "th-TH";
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.maxAlternatives = 1;
        recognition.onstart = () => {
          listening = true;
          micButton.textContent = "⏹️ หยุดฟัง";
          micButton.setAttribute("aria-pressed", "true");
          setVoiceStatus("กำลังฟัง... พูดคำถามได้ต่อเนื่อง ระบบจะรอ 5 วินาทีหลังหยุดพูดก่อนส่ง");
        };
        recognition.onresult = event => {
          let combined = "";
          for (let index = 0; index < event.results.length; index += 1) {
            const result = event.results[index];
            if (result && result[0]?.transcript) combined += result[0].transcript + " ";
          }
          const transcript = combined.trim();
          if (!transcript) return;
          voiceTranscript = transcript;
          input.value = transcript;
          restartVoiceSilenceTimer();
        };
        recognition.onerror = event => {
          const messages = {
            "not-allowed": "ยังไม่ได้รับอนุญาตใช้ไมโครโฟน กรุณาอนุญาตในเบราว์เซอร์",
            "no-speech": "ยังไม่ได้ยินเสียงพูด กรุณาพูดคำถามแล้วลองใหม่",
            "audio-capture": "ไม่พบไมโครโฟนที่ใช้งานได้",
            "network": "การรับเสียงขัดข้อง กรุณาตรวจสอบเครือข่าย"
          };
          if (event.error === "no-speech" && voiceTranscript.trim()) {
            restartVoiceSilenceTimer();
          } else {
            clearVoiceSilenceTimer();
            setVoiceStatus(messages[event.error] || "รับเสียงไม่สำเร็จ กรุณาลองใหม่");
          }
        };
        recognition.onend = () => {
          listening = false;
          micButton.textContent = "🎙️ พูดถาม AI";
          micButton.setAttribute("aria-pressed", "false");
          // บางเบราว์เซอร์หยุด SpeechRecognition เองเมื่อเว้นช่วงพูด
          // จึงคงตัวจับเวลาไว้ และส่งเมื่อครบ 5 วินาทีจากผลเสียงล่าสุด
          if (voiceTranscript.trim() && !voiceSubmitted && !voiceSilenceTimer) {
            restartVoiceSilenceTimer();
          }
        };
        recognition.start();
      } catch (_) {
        clearVoiceSilenceTimer();
        setVoiceStatus("เปิดไมโครโฟนไม่สำเร็จ กรุณาลองใหม่");
      }
    });
  }

  voiceReplyButton.addEventListener("click", () => {
    voiceReplyEnabled = !voiceReplyEnabled;
    voiceReplyButton.textContent = voiceReplyEnabled ? "🔊 อ่านคำตอบ: เปิด" : "🔊 อ่านคำตอบ: ปิด";
    voiceReplyButton.setAttribute("aria-pressed", String(voiceReplyEnabled));
    if (!voiceReplyEnabled && "speechSynthesis" in window) window.speechSynthesis.cancel();
    setVoiceStatus(voiceReplyEnabled ? "เปิดการอ่านคำตอบภาษาไทยแล้ว" : "ปิดการอ่านคำตอบแล้ว");
  });
  stopVoiceButton.addEventListener("click", () => {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    clearVoiceSilenceTimer();
    voiceTranscript = "";
    voiceSubmitted = true;
    if (listening && recognition) {
      try { recognition.abort(); } catch (_) {}
    }
    listening = false;
    micButton.textContent = "🎙️ พูดถาม AI";
    micButton.setAttribute("aria-pressed", "false");
    setVoiceStatus("หยุดการฟังและยกเลิกคำถามเสียงแล้ว");
  });
  const cropInput = document.getElementById("gemini-crop");
  let history = [];
  let busy = false;
  let lastSubmittedMessage = "";
  let lastSubmittedAt = 0;
  const quickButtons = Array.from(section.querySelectorAll("[data-gemini-q]"));

  function appendInline(parent, text) {
    // Render only a small safe Markdown subset; never inject model text as HTML.
    const tick = String.fromCharCode(96);
    let source = String(text);
    // If the model accidentally leaves bold markers unclosed, don't show raw **.
    for (const line of source.split("\n")) {
      const count = (line.match(/\*\*/g) || []).length;
      if (count % 2 !== 0) source = source.replace(line, line.replace(/\*\*/g, ""));
    }
    const parts = source.split(/(\*\*[^*]+\*\*|\x60[^\x60]+\x60)/g);
    for (const part of parts) {
      if (!part) continue;
      if (part.startsWith("**") && part.endsWith("**")) {
        const strong = document.createElement("strong");
        strong.textContent = part.slice(2, -2);
        parent.appendChild(strong);
      } else if (part.startsWith(tick) && part.endsWith(tick)) {
        const code = document.createElement("code");
        code.textContent = part.slice(1, -1);
        parent.appendChild(code);
      } else {
        parent.appendChild(document.createTextNode(part));
      }
    }
  }

  function renderAssistantMessage(el, text) {
    el.replaceChildren();
    const lines = String(text ?? "").replace(/\r/g, "").split("\n");
    let list = null;
    let listType = "";
    const closeList = () => { list = null; listType = ""; };

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line) { closeList(); continue; }
      const bullet = line.match(/^(?:[-*•])\s+(.+)$/);
      const numbered = line.match(/^\d+[.)]\s+(.+)$/);
      if (bullet || numbered) {
        const type = bullet ? "ul" : "ol";
        if (!list || listType !== type) {
          closeList();
          list = document.createElement(type);
          el.appendChild(list);
          listType = type;
        }
        const item = document.createElement("li");
        appendInline(item, (bullet || numbered)[1]);
        list.appendChild(item);
        continue;
      }
      closeList();
      const heading = line.match(/^#{1,3}\s+(.+)$/);
      const block = document.createElement(heading ? "div" : "p");
      if (heading) block.className = "gemini-answer-heading";
      appendInline(block, heading ? heading[1] : line);
      el.appendChild(block);
    }
  }

  function addMessage(text, role) {
    const el = document.createElement("div");
    const isAssistant = role !== "user";
    el.className = "gemini-message " + (isAssistant ? "assistant" : "user");
    if (isAssistant) renderAssistantMessage(el, text);
    else el.textContent = String(text ?? "");
    log.appendChild(el);
    log.scrollTop = log.scrollHeight;
    return el;
  }

  // ใช้เฉพาะผลตรวจที่ API ส่งมาจริง ไม่มีการเติมค่าจำลอง
  async function getLatestSoilData() {
    const response = await fetch("/api/data", {
      method: "GET", credentials: "same-origin", cache: "no-store"
    });
    if (!response.ok) throw new Error("อ่านผลตรวจจากเครื่องไม่สำเร็จ");
    const data = await response.json();
    const results = Array.isArray(data.results) ? data.results : [];
    const values = {};

    for (const key of ["pH", "N", "P", "K"]) {
      const item = results.find(row => row && row.type === key);
      if (!item || item.value === undefined || item.value === null || item.value === "") continue;
      const numeric = Number(item.value);
      if (!Number.isFinite(numeric)) continue;
      values[key] = {
        value: numeric,
        unit: item.unit || null,
        level: item.level || null,
        color_hex: item.color_hex || null,
        captured_at: item.captured_at || data.captured_at || null
      };
    }

    const available = Object.keys(values);
    const soilData = {
      values,
      available,
      complete: ["pH", "N", "P", "K"].every(key => Object.prototype.hasOwnProperty.call(values, key)),
      live: Boolean(data.live),
      captured_at: data.captured_at || null
    };
    statusEl.textContent = available.length
      ? `ได้รับผลตรวจจากเครื่องจริง ${available.length}/4 ค่า: ${available.join(", ")}${soilData.complete ? " · ครบแล้ว" : " · ยังรอค่าที่เหลือ"}`
      : "ยังไม่มีผลตรวจจากกล้อง · คุณสามารถถาม Gemini เรื่องดินทั่วไปได้";
    statusEl.dataset.hasData = available.length ? "true" : "false";
    return soilData;
  }

  async function refreshSoilStatus() {
    try {
      await getLatestSoilData();
    } catch (_) {
      statusEl.textContent = "ยังเชื่อมต่อข้อมูลผลตรวจไม่ได้ · ถามเรื่องดินทั่วไปได้";
      statusEl.dataset.hasData = "false";
    }
  }

  async function submitMessage(value) {
    const message = String(value || "").trim();
    if (!message || busy) return false;
    const now = Date.now();
    if (message === lastSubmittedMessage && now - lastSubmittedAt < 2500) return false;
    lastSubmittedMessage = message;
    lastSubmittedAt = now;
    busy = true;
    send.disabled = true;
    input.disabled = true;
    quickButtons.forEach(button => { button.disabled = true; });
    addMessage(message, "user");
    const pending = addMessage("กำลังวิเคราะห์คำถามและผลตรวจจากเครื่อง...", "assistant");

    try {
      // Backend อ่านค่าจาก camera_live_values โดยตรง จึงไม่ต้องเรียก /api/data ซ้ำก่อนแชต
      const response = await fetch("/api/chat", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message,
          history: history.slice(-4),
          crop: cropInput ? cropInput.value.trim() : ""
        })
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok || !data.ok) throw new Error(data.error || "ไม่สามารถรับคำตอบจาก Gemini ได้");
      renderAssistantMessage(pending, data.reply || "Gemini ไม่ได้ส่งข้อความตอบกลับ");
      history.push(
        { role: "user", text: message },
        { role: "model", text: data.reply || "Gemini ไม่ได้ส่งข้อความตอบกลับ" }
      );
      history = history.slice(-4);
      return true;
    } catch (error) {
      pending.textContent = "ขออภัย: " + (error.message || "เกิดข้อผิดพลาด");
      return false;
    } finally {
      busy = false;
      send.disabled = false;
      input.disabled = false;
      quickButtons.forEach(button => { button.disabled = false; });
      input.focus();
      log.scrollTop = log.scrollHeight;
    }
  }

  // Enter ส่งข้อความทันที; Shift+Enter ใช้ขึ้นบรรทัดใหม่
  input.addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      if (!busy) form.requestSubmit();
    }
  });

  form.addEventListener("submit", event => {
    event.preventDefault();
    const message = input.value;
    submitMessage(message).then(success => {
      // ล้างช่องเมื่อส่งสำเร็จเท่านั้น; หากล้มเหลวให้ข้อความเดิมคงอยู่
      if (success && input.value === message) input.value = "";
    });
  });
  quickButtons.forEach(button => {
    button.addEventListener("click", () => submitMessage(button.dataset.geminiQ));
  });

  refreshSoilStatus();
  window.setInterval(refreshSoilStatus, 10000);
})();
