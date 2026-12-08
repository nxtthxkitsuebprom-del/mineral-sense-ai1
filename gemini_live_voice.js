import { GoogleGenAI } from "https://esm.sh/@google/genai@3.2.0";

(() => {
  const startButton = document.getElementById("gemini-live-start");
  const stopButton = document.getElementById("gemini-live-stop");
  const muteButton = document.getElementById("gemini-live-mute");
  const status = document.getElementById("gemini-live-status");
  const indicator = document.querySelector("[data-live-indicator]");
  const livePanel = document.getElementById("gemini-live-panel");
  const transcript = document.getElementById("gemini-live-transcript");
  const cropInput = document.getElementById("gemini-crop");
  if (!startButton || !stopButton || !status || !transcript) return;

  let liveSession = null;
  let microphoneStream = null;
  let inputContext = null;
  let outputContext = null;
  let mediaSource = null;
  let processor = null;
  let silentGain = null;
  let activeSources = new Set();
  let nextPlaybackTime = 0;
  let connecting = false;
  let userTurn = null;
  let assistantTurn = null;

  const STATE_LABELS = {
    ready: "พร้อมให้บริการ",
    connecting: "กำลังเชื่อมต่อ",
    busy: "กำลังเชื่อมต่อ",
    listening: "กำลังฟังคุณ",
    live: "กำลังฟังคุณ",
    speaking: "Gemini กำลังตอบ",
    interrupted: "คุณพูดแทรกได้",
    muted: "ปิดไมโครโฟน",
    error: "การเชื่อมต่อมีปัญหา"
  };
  const setStatus = (message, state = "ready") => {
    status.textContent = message;
    const label = STATE_LABELS[state] || STATE_LABELS.ready;
    if (indicator) {
      indicator.innerHTML = "<i aria-hidden='true'></i> " + label;
      indicator.dataset.state = state;
    }
    if (livePanel) livePanel.dataset.state = state;
  };

  function addTranscript(text, role) {
    const row = document.createElement("p");
    row.className = "gemini-live-line " + role;
    const label = document.createElement("b");
    label.textContent = role === "user" ? "คุณ: " : "Gemini: ";
    const content = document.createElement("span");
    content.textContent = text;
    row.append(label, content);
    transcript.appendChild(row);
    transcript.scrollTop = transcript.scrollHeight;
    return content;
  }

  function decodeBase64(base64) {
    const binary = atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
    return bytes;
  }

  function floatToPcm16Base64(floatSamples) {
    const pcm = new Int16Array(floatSamples.length);
    for (let i = 0; i < floatSamples.length; i += 1) {
      const sample = Math.max(-1, Math.min(1, floatSamples[i]));
      pcm[i] = sample < 0 ? sample * 32768 : sample * 32767;
    }
    let binary = "";
    const bytes = new Uint8Array(pcm.buffer);
    const chunkSize = 0x8000;
    for (let i = 0; i < bytes.length; i += chunkSize) {
      binary += String.fromCharCode(...bytes.subarray(i, i + chunkSize));
    }
    return btoa(binary);
  }

  function resampleTo16k(input, inputRate) {
    if (inputRate === 16000) return input;
    const ratio = inputRate / 16000;
    const outputLength = Math.max(1, Math.floor(input.length / ratio));
    const output = new Float32Array(outputLength);
    for (let i = 0; i < outputLength; i += 1) {
      const start = Math.floor(i * ratio);
      const end = Math.min(input.length, Math.floor((i + 1) * ratio));
      let sum = 0;
      let count = 0;
      for (let j = start; j < Math.max(start + 1, end); j += 1) {
        sum += input[Math.min(j, input.length - 1)];
        count += 1;
      }
      output[i] = sum / count;
    }
    return output;
  }

  function stopPlayback() {
    for (const source of activeSources) {
      try { source.stop(); } catch (_) {}
      try { source.disconnect(); } catch (_) {}
    }
    activeSources.clear();
    if (outputContext) nextPlaybackTime = outputContext.currentTime;
  }

  function playPcm(base64) {
    if (!outputContext) return;
    const bytes = decodeBase64(base64);
    const sampleCount = Math.floor(bytes.byteLength / 2);
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const buffer = outputContext.createBuffer(1, sampleCount, 24000);
    const channel = buffer.getChannelData(0);
    for (let i = 0; i < sampleCount; i += 1) {
      channel[i] = view.getInt16(i * 2, true) / 32768;
    }
    const source = outputContext.createBufferSource();
    source.buffer = buffer;
    source.connect(outputContext.destination);
    const startAt = Math.max(outputContext.currentTime + 0.025, nextPlaybackTime);
    source.start(startAt);
    nextPlaybackTime = startAt + buffer.duration;
    activeSources.add(source);
    source.onended = () => {
      activeSources.delete(source);
      try { source.disconnect(); } catch (_) {}
      if (activeSources.size === 0 && liveSession) {
        setStatus("กำลังฟังคุณอยู่ พูดถามต่อได้เลย", "listening");
      }
    };
  }

  async function openSession() {
    const response = await fetch("/api/live-token", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ crop: cropInput ? cropInput.value.trim() : "" })
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || !data.ok || !data.token) {
      throw new Error(data.error || "ไม่สามารถขอโทเคนจาก Gemini ได้");
    }

    const ai = new GoogleGenAI({
      apiKey: data.token,
      httpOptions: { apiVersion: "v1alpha" }
    });

    liveSession = await ai.live.connect({
      model: data.model || "gemini-3.1-flash-live-preview",
      config: { responseModalities: ["AUDIO"] },
      callbacks: {
        onopen: () => setStatus("เชื่อมต่อ Gemini แล้ว กำลังรอรับเสียงจากคุณ", "listening"),
        onmessage: (message) => {
          const content = message.serverContent;
          if (!content) return;

          if (content.interrupted) {
            stopPlayback();
            setStatus("Gemini หยุดเสียงตอบกลับแล้ว กำลังฟังคุณพูดต่อ", "interrupted");
          }

          if (content.inputTranscription && content.inputTranscription.text) {
            const text = content.inputTranscription.text;
            if (!userTurn) userTurn = addTranscript("", "user");
            userTurn.textContent += text;
            transcript.scrollTop = transcript.scrollHeight;
            setStatus("กำลังรับฟังคำถามของคุณ", "listening");
          }

          if (content.outputTranscription && content.outputTranscription.text) {
            const text = content.outputTranscription.text;
            if (!assistantTurn) assistantTurn = addTranscript("", "assistant");
            assistantTurn.textContent += text;
            transcript.scrollTop = transcript.scrollHeight;
            setStatus("Gemini กำลังตอบกลับด้วยเสียง", "speaking");
          }

          if (content.modelTurn && Array.isArray(content.modelTurn.parts)) {
            for (const part of content.modelTurn.parts) {
              if (part.inlineData && part.inlineData.data) {
                setStatus("Gemini กำลังตอบกลับด้วยเสียง · พูดแทรกได้ตลอดเวลา", "speaking");
                playPcm(part.inlineData.data);
              }
            }
          }

          if (content.turnComplete) {
            userTurn = null;
            assistantTurn = null;
            if (activeSources.size === 0) {
              setStatus("กำลังฟังคุณอยู่ พูดถามต่อได้เลย", "listening");
            } else {
              setStatus("Gemini กำลังตอบกลับด้วยเสียง", "speaking");
            }
          }
        },
        onerror: (error) => {
          console.error("Gemini Live error", error);
          setStatus("การเชื่อมต่อเสียงมีปัญหา กรุณาหยุดและเริ่มใหม่", "error");
        },
        onclose: () => {
          if (liveSession) setStatus("การเชื่อมต่อกับ Gemini สิ้นสุดแล้ว", "ready");
        }
      }
    });
  }

  async function startMicrophone() {
    microphoneStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true
      }
    });
    inputContext = new AudioContext();
    outputContext = new AudioContext({ sampleRate: 24000 });
    await inputContext.resume();
    await outputContext.resume();

    mediaSource = inputContext.createMediaStreamSource(microphoneStream);
    processor = inputContext.createScriptProcessor(4096, 1, 1);
    silentGain = inputContext.createGain();
    silentGain.gain.value = 0;
    processor.onaudioprocess = (event) => {
      if (!liveSession) return;
      const samples = event.inputBuffer.getChannelData(0);
      let energy = 0;
      for (let i = 0; i < samples.length; i += 1) energy += samples[i] * samples[i];
      const level = Math.min(1, Math.sqrt(energy / Math.max(1, samples.length)) * 5);
      if (livePanel) {
        livePanel.style.setProperty("--voice-level", level.toFixed(3));
        livePanel.style.setProperty("--orb-scale", (1 + level * 0.08).toFixed(3));
      }
      const pcm16 = resampleTo16k(samples, inputContext.sampleRate);
      liveSession.sendRealtimeInput({
        audio: {
          data: floatToPcm16Base64(pcm16),
          mimeType: "audio/pcm;rate=16000"
        }
      });
    };
    mediaSource.connect(processor);
    processor.connect(silentGain);
    silentGain.connect(inputContext.destination);
  }

  async function stopConversation() {
    const oldSession = liveSession;
    liveSession = null;
    if (oldSession) {
      try { oldSession.sendRealtimeInput({ audioStreamEnd: true }); } catch (_) {}
      try { oldSession.close(); } catch (_) {}
    }
    stopPlayback();
    if (processor) {
      processor.onaudioprocess = null;
      try { processor.disconnect(); } catch (_) {}
      processor = null;
    }
    if (mediaSource) {
      try { mediaSource.disconnect(); } catch (_) {}
      mediaSource = null;
    }
    if (silentGain) {
      try { silentGain.disconnect(); } catch (_) {}
      silentGain = null;
    }
    if (microphoneStream) {
      microphoneStream.getTracks().forEach(track => track.stop());
      microphoneStream = null;
    }
    if (inputContext) {
      try { await inputContext.close(); } catch (_) {}
      inputContext = null;
    }
    if (outputContext) {
      try { await outputContext.close(); } catch (_) {}
      outputContext = null;
    }
    userTurn = null;
    assistantTurn = null;
    connecting = false;
    startButton.disabled = false;
    stopButton.disabled = true;
    if (muteButton) {
      muteButton.disabled = true;
      muteButton.setAttribute("aria-pressed", "false");
      muteButton.innerHTML = "<span>🎤</span> ปิดไมโครโฟน";
    }
    if (livePanel) {
      livePanel.style.setProperty("--voice-level", ".18");
      livePanel.style.setProperty("--orb-scale", "1");
    }
    setStatus("การสนทนาสิ้นสุดแล้ว กดเริ่มเพื่อสนทนาใหม่", "ready");
  }

  startButton.addEventListener("click", async () => {
    if (connecting || liveSession) return;
    connecting = true;
    startButton.disabled = true;
    stopButton.disabled = false;
    setStatus("กำลังขอสิทธิ์ไมโครโฟนและเชื่อมต่อ Gemini Live...", "busy");
    try {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        throw new Error("เบราว์เซอร์ไม่รองรับไมโครโฟน หรือเว็บไซต์ต้องเปิดผ่าน HTTPS");
      }
      await openSession();
      await startMicrophone();
      connecting = false;
      if (muteButton) muteButton.disabled = false;
      setStatus("เชื่อมต่อแล้ว กำลังฟังคุณอยู่ พูดภาษาไทยได้เลย", "listening");
    } catch (error) {
      console.error("Unable to start Gemini Live", error);
      await stopConversation();
      setStatus(error.message || "เริ่มสนทนาด้วยเสียงไม่สำเร็จ", "error");
    }
  });

  if (muteButton) {
    muteButton.addEventListener("click", () => {
      if (!microphoneStream) return;
      const tracks = microphoneStream.getAudioTracks();
      const shouldMute = tracks.some(track => track.enabled);
      tracks.forEach(track => { track.enabled = !shouldMute; });
      muteButton.setAttribute("aria-pressed", String(shouldMute));
      muteButton.innerHTML = shouldMute
        ? "<span>🔇</span> เปิดไมโครโฟน"
        : "<span>🎤</span> ปิดไมโครโฟน";
      setStatus(
        shouldMute ? "ปิดไมโครโฟนแล้ว · Gemini จะยังคงเชื่อมต่ออยู่" : "เปิดไมโครโฟนแล้ว · พูดต่อได้เลย",
        shouldMute ? "muted" : "listening"
      );
    });
  }

  stopButton.addEventListener("click", stopConversation);
  window.addEventListener("pagehide", () => {
    if (microphoneStream) microphoneStream.getTracks().forEach(track => track.stop());
    if (liveSession) {
      try { liveSession.close(); } catch (_) {}
    }
  });
})();
