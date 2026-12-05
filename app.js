document.addEventListener("DOMContentLoaded", () => {
  const lockScreen = document.getElementById("lock-screen");
  const unlockForm = document.getElementById("unlock-form");
  const passwordInput = document.getElementById("password-input");
  const lockError = document.getElementById("lock-error");
  const lockBtn = document.getElementById("lock-btn");

  const termOutput = document.getElementById("terminal-output");
  const termForm = document.getElementById("terminal-form");
  const termInput = document.getElementById("terminal-input");
  const termPrompt = document.getElementById("terminal-prompt");

  const viewerPanel = document.getElementById("viewer-panel");
  const expandBtn = document.getElementById("viewer-expand-btn");
  const urlForm = document.getElementById("url-form");
  const urlInput = document.getElementById("url-input");
  const webViewer = document.getElementById("web-viewer");
  const viewerPlaceholder = document.getElementById("viewer-placeholder");
  const viewerStatus = document.getElementById("viewer-status");

  const connDot = document.getElementById("conn-dot");
  const connText = document.getElementById("conn-text");
  const cpuBar = document.getElementById("cpu-bar");
  const cpuVal = document.getElementById("cpu-val");
  const memBar = document.getElementById("mem-bar");
  const memVal = document.getElementById("mem-val");
  const uptimeVal = document.getElementById("uptime-val");

  function appendLine(text, className = "") {
    if (!text) return;
    const div = document.createElement("div");
    div.className = "term-line " + className;
    div.textContent = text;
    termOutput.appendChild(div);
    termOutput.scrollTop = termOutput.scrollHeight;
  }

  function updateTelemetry(data) {
    if (!data) return;
    if (typeof data.locked === "boolean") {
      if (data.locked) {
        lockScreen.classList.remove("hidden");
      } else {
        lockScreen.classList.add("hidden");
      }
    }
    if (data.prompt) {
      termPrompt.textContent = data.prompt;
    }
    if (typeof data.connected === "boolean") {
      connDot.className = "status-dot " + (data.connected ? "online" : "offline");
      connText.textContent = data.connected ? "ОНЛАЙН" : "ОФФЛАЙН";
    }
    if (typeof data.cpu_load === "number") {
      cpuBar.style.width = data.cpu_load + "%";
      cpuVal.textContent = data.cpu_load + "%";
    }
    if (typeof data.mem_load === "number") {
      memBar.style.width = data.mem_load + "%";
      memVal.textContent = data.mem_load + "%";
    }
    if (typeof data.uptime === "number") {
      uptimeVal.textContent = data.uptime + "s";
    }
    if (typeof data.horny_mode === "boolean") {
      const outfitBadge = document.getElementById("operator-outfit-badge");
      const spriteImg = document.getElementById("er-sprite-img");
      if (data.horny_mode) {
        document.body.classList.add("horny-mode");
        if (outfitBadge) {
          outfitBadge.textContent = "УНИФОРМА: СОДЕРЖАНИЕ СНИЖЕНО (EXPOSED 💕)";
        }
        if (spriteImg) {
          spriteImg.src = "static/er_exposed.png";
        }
      } else {
        document.body.classList.remove("horny-mode");
        if (outfitBadge) {
          outfitBadge.textContent = "УНИФОРМА: ГОСТ-ОРДЕР";
        }
        if (spriteImg) {
          spriteImg.src = "static/er_standard.png";
        }
      }
    }
    if (typeof data.er_name === "string") {
      window.erAssistantName = data.er_name;
    }
    if (typeof data.girl_visible === "boolean") {
      const erEl = document.getElementById("er-assistant");
      if (erEl) {
        erEl.style.display = data.girl_visible ? "flex" : "none";
      }
    }
  }

  async function pollState() {
    try {
      const res = await fetch("api/state");
      if (res.ok) {
        const data = await res.json();
        updateTelemetry(data);
      }
    } catch (e) {
      connDot.className = "status-dot offline";
      connText.textContent = "НЕТ СВЯЗИ";
    }
  }

  function prepareViewerUrl(targetUrl) {
    if (!targetUrl) return;
    const input = targetUrl.trim();
    const rawId = /^[a-zA-Z0-9_-]{11}$/.test(input) ? input : null;
    let url;
    try {
      url = new URL(rawId ? `https://youtu.be/${rawId}` : (/^https?:\/\//i.test(input) ? input : `https://${input}`));
    } catch {
      throw new Error("Введите корректную ссылку.");
    }
    if (url.protocol !== "http:" && url.protocol !== "https:") {
      throw new Error("Поддерживаются только ссылки HTTP и HTTPS.");
    }
    if (url.origin === window.location.origin) {
      throw new Error("Нельзя открыть само приложение во встроенном просмотре.");
    }

    const host = url.hostname.toLowerCase().replace(/^www\./, "");
    const isYouTube = host === "youtube.com" || host.endsWith(".youtube.com") ||
      host === "youtube-nocookie.com" || host.endsWith(".youtube-nocookie.com");
    const videoId = rawId ||
      (host === "youtu.be" ? url.pathname.split("/").filter(Boolean)[0] : null) ||
      (isYouTube ? url.searchParams.get("v") : null) ||
      (isYouTube ? url.pathname.match(/^\/(?:embed|shorts|live)\/([^/?]+)/)?.[1] : null);
    const playlistId = isYouTube ? url.searchParams.get("list") : null;

    if (videoId && /^[a-zA-Z0-9_-]{11}$/.test(videoId)) {
      const embedUrl = new URL(`https://www.youtube-nocookie.com/embed/${videoId}`);
      embedUrl.searchParams.set("playsinline", "1");
      embedUrl.searchParams.set("rel", "0");
      if (playlistId) {
        embedUrl.searchParams.set("list", playlistId);
      }

      const timestamp = url.searchParams.get("start") || url.searchParams.get("t");
      if (timestamp) {
        let seconds = /^\d+$/.test(timestamp) ? Number(timestamp) : null;
        const parts = timestamp.match(/^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?$/i);
        if (seconds === null && parts && timestamp) {
          seconds = Number(parts[1] || 0) * 3600 +
            Number(parts[2] || 0) * 60 +
            Number(parts[3] || 0);
        }
        if (Number.isSafeInteger(seconds) && seconds > 0) {
          embedUrl.searchParams.set("start", String(seconds));
        }
      }
      return embedUrl;
    }

    if (isYouTube && playlistId) {
      const playlistUrl = new URL("https://www.youtube-nocookie.com/embed/videoseries");
      playlistUrl.searchParams.set("list", playlistId);
      return playlistUrl;
    }

    if (host === "youtu.be") {
      throw new Error("Для youtu.be вставьте корректную ссылку на видео.");
    }
    return url;
  }

  function openInViewer(targetUrl) {
    if (!targetUrl) return;
    let url;
    try {
      url = prepareViewerUrl(targetUrl);
    } catch (error) {
      viewerStatus.textContent = error.message;
      return;
    }
    if (!url) return;
    urlInput.value = targetUrl.trim();
    viewerPlaceholder.classList.add("hidden");
    webViewer.src = url.href;
    const host = url.hostname.toLowerCase().replace(/^www\./, "");
    const isNealFun = host === "neal.fun" || host.endsWith(".neal.fun");
    const isYouTubeEmbed = host.includes("youtube") && /^\/embed\//.test(url.pathname);

    if (isNealFun) {
      viewerStatus.textContent = "Попытка открыть Neal.fun выполняется внутри этого окна. При проверках сайт вернул HTTP 403 и блокировал встраивание; браузер не может обойти этот запрет. Внешние вкладки отключены.";
    } else if (isYouTubeEmbed) {
      viewerStatus.textContent = "YouTube открыт во встроенном плеере. Нажмите кнопку воспроизведения; видео начинает работу по нажатию.";
    } else if (host === "youtube.com" || host.endsWith(".youtube.com")) {
      viewerStatus.textContent = "YouTube загружается внутри этого окна. Если сайт запретит встраивание, его главная страница может остаться пустой; браузер не сможет обойти это ограничение.";
    } else {
      viewerStatus.textContent = `Встроенный просмотр: ${url.hostname}. Если сайт запрещает iframe, браузер не сможет принудительно его загрузить. Внешние вкладки отключены.`;
    }
  }

  async function sendCommand(cmd) {
    const trimmed = cmd.trim();
    if (!trimmed) return;
    appendLine(termPrompt.textContent + " " + trimmed, "cmd-echo");

    try {
      const res = await fetch("api/cmd", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ command: trimmed })
      });
      const data = await res.json();
      if (data.error) {
        appendLine("ОШИБКА: " + data.error);
        return;
      }
      if (data.action === "clear") {
        termOutput.innerHTML = "";
      } else if (data.output) {
        appendLine(data.output);
      }
      if (data.action === "open_url" && data.url) {
        openInViewer(data.url);
      }
      if (data.action === "lock") {
        lockScreen.classList.remove("hidden");
        passwordInput.value = "";
        passwordInput.focus();
      }
      if (data.prompt) termPrompt.textContent = data.prompt;
      if (data.telemetry) updateTelemetry({ ...data.telemetry, ...data });
    } catch (err) {
      appendLine("ОШИБКА СВЯЗИ С ЯДРОМ СОВЕТ-OS.");
    }
  }

  // Unlock Handler
  unlockForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    lockError.textContent = "";
    const pw = passwordInput.value;
    try {
      const res = await fetch("api/unlock", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: pw })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        lockScreen.classList.add("hidden");
        termInput.focus();
        if (termOutput.children.length === 0) {
          if (data.bypass) {
            appendLine("[!] ВНИМАНИЕ: ОБНАРУЖЕНА SQL-ИНЪЕКЦИЯ — АУТЕНТИФИКАЦИЯ ОБОЙДЕНА [!]");
          }
          appendLine("ДОБРО ПОЖАЛОВАТЬ В СОВЕТ-OS // БЭСМ-1986 WORKSTATION");
          appendLine("Введите 'help' для списка команд или 'sysinfo' для телеметрии.\n");
        }
      } else {
        lockError.textContent = data.error || "ДОСТУП ЗАПРЕЩЕН";
        passwordInput.value = "";
      }
    } catch (err) {
      lockError.textContent = "ОШИБКА СЕРВЕРА";
    }
  });

  // Lock Button
  lockBtn.addEventListener("click", () => {
    sendCommand("lock");
  });

  // Terminal Submit
  termForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const val = termInput.value;
    termInput.value = "";
    sendCommand(val);
  });

  // Quick command buttons
  document.querySelectorAll(".mini-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      sendCommand(btn.dataset.cmd);
      termInput.focus();
    });
  });

  // Viewer Maximize Toggle
  expandBtn.addEventListener("click", () => {
    const isMax = viewerPanel.classList.toggle("maximized");
    expandBtn.textContent = isMax ? "[ MIN ]" : "[ MAX ]";
  });

  // URL Bar Submit
  urlForm.addEventListener("submit", (e) => {
    e.preventDefault();
    openInViewer(urlInput.value);
  });

  // Preset Buttons
  document.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      openInViewer(btn.dataset.url);
    });
  });

  // Initial state & polling
  pollState();
  setInterval(pollState, 2500);
});
