document.addEventListener("DOMContentLoaded", () => {
  // ---- per-visitor session (no cookies, works inside Replit's preview iframe) ----
  let SID;
  try { SID = sessionStorage.getItem("sovietos_sid"); } catch (e) { SID = null; }
  if (!SID) {
    SID = Array.from(crypto.getRandomValues(new Uint8Array(16)))
      .map((b) => b.toString(16).padStart(2, "0")).join("");
    try { sessionStorage.setItem("sovietos_sid", SID); } catch (e) { /* memory only */ }
  }
  function api(path, opts = {}) {
    opts.headers = Object.assign({ "X-Session": SID }, opts.headers || {});
    return fetch(path, opts);
  }
  let lastActivitySentAt = 0;
  function recordActivity() {
    const lock = document.getElementById("lock-screen");
    if (lock && !lock.classList.contains("hidden")) return;
    const now = Date.now();
    if (now - lastActivitySentAt < 15000) return;
    lastActivitySentAt = now;
    api("/__sos/api/activity", { method: "POST" }).catch(() => {});
  }
  ["pointerdown", "pointermove", "keydown", "touchstart", "wheel"].forEach((eventName) => {
    document.addEventListener(eventName, recordActivity, { passive: true });
  });

  // =====================================================================
  //  FLOPPA CAT controller: blink, talk, salute, hop between perches, hearts
  // =====================================================================
  const er = (() => {
    const dock = document.getElementById("er-assistant");
    const body = document.getElementById("er-body");
    const speech = document.getElementById("er-speech");
    const fx = document.getElementById("er-fx");
    const noop = { say() {}, salute() {}, setBlush() {}, setVisible() {}, act() {}, setSleeping() {}, isSleeping: () => false };
    if (!dock || !body) return noop;

    const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let phrases = [
      "Смотрю сюда! (^◡^)", "Классный код! ☆", "Ура, товарищ! ♡",
      "Всё работает! ♫", "Мяу~ (◕ω◕)", "Партия гордится тобой! ★", "Чай? Чай! ☕"
    ];
    let frame = 0, talking = false, speakTimer = null, talkTimer = null, hearts = null, perchIdx = 0;
    let sleeping = false, zzzTimer = null, actTimer = null;

    const setFrame = (f) => { frame = f; body.dataset.frame = String(f); };
    const size = () => ({ w: dock.offsetWidth, h: dock.offsetHeight });

    // ---- perches (safe spots along the screen edges) ----
    function perches() {
      const { w, h } = size();
      const W = window.innerWidth, H = window.innerHeight, m = 12;
      return [
        { x: W - w - m, y: H - h - m, side: "left" },            // bottom-right (home)
        { x: Math.round(W / 2 - w / 2), y: H - h - m, side: "left" }, // bottom-centre
        { x: W - w - m, y: 64, side: "left" },                    // right, under the top bar
        { x: m, y: H - h - m, side: "right" },                    // bottom-left
      ];
    }
    function goTo(i, instant) {
      const p = perches()[i % 4];
      perchIdx = i % 4;
      dock.classList.toggle("bubble-right", p.side === "right");
      if (instant || reduced) {
        dock.style.transition = "none";
        dock.style.left = p.x + "px"; dock.style.top = p.y + "px";
        void dock.offsetWidth; dock.style.transition = "";
        return;
      }
      dock.classList.add("moving");
      dock.style.left = p.x + "px"; dock.style.top = p.y + "px";
      setTimeout(() => dock.classList.remove("moving"), 950);
    }

    // ---- speech + mouth animation ----
    function say(msg, ms = 2600) {
      if (!msg) return;
      speech.textContent = msg;
      dock.classList.add("speaking");
      clearTimeout(speakTimer); clearInterval(talkTimer);
      talking = true;
      let t = 0;
      talkTimer = setInterval(() => { setFrame(t++ % 2 ? 0 : 2); }, 140);
      speakTimer = setTimeout(() => {
        dock.classList.remove("speaking");
        clearInterval(talkTimer); talking = false; setFrame(0);
      }, ms);
    }

    // ---- salute ----
    function salute(msg) {
      dock.classList.remove("saluting"); void dock.offsetWidth;
      dock.classList.add("saluting");
      setTimeout(() => dock.classList.remove("saluting"), 1450);
      burst("★", "star", 4);
      say(msg || "Служу Советскому Союзу! ★", 2800);
    }

    // ---- hearts / stars ----
    function burst(ch, cls, n) {
      if (reduced) return;
      for (let i = 0; i < n; i++) {
        const s = document.createElement("span");
        s.textContent = ch; if (cls) s.className = cls;
        s.style.left = (20 + Math.random() * 60) + "%";
        s.style.animationDelay = (i * 0.15) + "s";
        fx.appendChild(s);
        setTimeout(() => s.remove(), 2200 + i * 150);
      }
    }
    function setBlush(on) {
      dock.classList.toggle("blush", on);
      clearInterval(hearts);
      if (on) { burst("♥", "", 3); hearts = setInterval(() => burst("♥", "", 1), 1600); }
    }
    function setVisible(v) {
      const was = dock.classList.contains("on");
      dock.classList.toggle("on", v);
      if (v && !was) {
        goTo(perchIdx, true);
        setTimeout(() => say((window.sosLanguage === "eng" ? "Hello! I am " : "Привет! Я ") + (window.erAssistantName || "Floppa") + "! (^◡^)", 3000), 300);
      }
    }

    // ---- blinking ----
    (function blinkLoop() {
      setTimeout(() => {
        if (!talking) { setFrame(1); setTimeout(() => { if (!talking) setFrame(0); }, 140); }
        blinkLoop();
      }, 2200 + Math.random() * 3200);
    })();

    // ---- fade when the mouse is over him (he never blocks clicks anyway) ----
    window.addEventListener("mousemove", (e) => {
      const r = dock.getBoundingClientRect();
      const over = e.clientX > r.left - 10 && e.clientX < r.right + 10 && e.clientY > r.top - 10 && e.clientY < r.bottom + 10;
      dock.classList.toggle("ghost", over);
    });
    window.addEventListener("resize", () => goTo(perchIdx, true));

    // ---- idle: hop to another perch and chat ----
    setInterval(() => {
      if (!dock.classList.contains("on") || document.hidden || sleeping || dock.classList.contains("playing")) return;
      if (Math.random() > 0.55) {
        goTo(perchIdx + 1 + Math.floor(Math.random() * 3));
        setTimeout(() => say(phrases[Math.floor(Math.random() * phrases.length)]), 1000);
      }
    }, 12000);

    goTo(0, true);

    // ---- interactions (floppa pet / feed / play / dance / sleep / wake / mood, or click him) ----
    function playClass(cls, ms) {
      clearTimeout(actTimer);
      ["purring", "eating", "dancing", "playing"].forEach((c) => dock.classList.remove(c));
      void dock.offsetWidth;
      dock.classList.add(cls);
      actTimer = setTimeout(() => dock.classList.remove(cls), ms);
    }
    function setSleeping(v) {
      v = !!v;
      if (v === sleeping) return;
      sleeping = v;
      dock.classList.toggle("sleeping", v);
      clearInterval(zzzTimer);
      if (v) { burst("z", "zzz", 1); zzzTimer = setInterval(() => burst("z", "zzz", 1), 1800); }
    }
    function act(name, d) {
      if (!dock.classList.contains("on")) return;
      d = d || {};
      const line = d.say || "";
      switch (name) {
        case "pet":
          playClass("purring", 2200); burst("♥", "", 4); say(line, 2400); break;
        case "feed":
          playClass("eating", 2200); burst(d.emoji || "🐟", "food", 3); say(line, 2600); break;
        case "dance":
          playClass("dancing", 2600); burst("♫", "", 4); burst("★", "star", 2); say(line, 2600); break;
        case "play": {
          playClass("playing", 4600); say(line, 2400);
          const home = perchIdx;
          [1, 2, 3].forEach((step, i) => setTimeout(() => { goTo(home + step); burst("🧶", "food", 1); }, 700 + i * 1000));
          setTimeout(() => { goTo(home); burst("♥", "", 2); }, 4000);
          break;
        }
        case "sleep": setSleeping(true); say(line, 2200); break;
        case "wake": setSleeping(false); burst("★", "star", 2); say(line, 2600); break;
        default: say(line, 2600);
      }
    }

    function setLanguage(lang) {
      phrases = lang === "eng"
        ? ["Looking over here! (^◡^)", "Nice code! ☆", "Hooray, comrade! ♡", "Everything works! ♫", "Meow~ (◕ω◕)", "The party is proud of you! ★", "Tea? Tea! ☕"]
        : ["Смотрю сюда! (^◡^)", "Классный код! ☆", "Ура, товарищ! ♡", "Всё работает! ♫", "Мяу~ (◕ω◕)", "Партия гордится тобой! ★", "Чай? Чай! ☕"];
    }
    return { say, salute, setBlush, setVisible, setLanguage, act, setSleeping, isSleeping: () => sleeping, isOn: () => dock.classList.contains("on"), rect: () => dock.getBoundingClientRect() };
  })();

  const lockScreen = document.getElementById("lock-screen");
  const unlockForm = document.getElementById("unlock-form");
  const passwordInput = document.getElementById("password-input");
  const lockError = document.getElementById("lock-error");
  const lockBtn = document.getElementById("lock-btn");
  const googleLoginBtn = document.getElementById("google-login-btn");
  const googleLogoutBtn = document.getElementById("google-logout-btn");
  const googleAccountLabel = document.getElementById("google-account-label");
  let googleOauthConfigured = false;

  const termOutput = document.getElementById("terminal-output");
  const termForm = document.getElementById("terminal-form");
  const termInput = document.getElementById("terminal-input");
  const termPrompt = document.getElementById("terminal-prompt");
  const floppaChatWindow = document.getElementById("floppa-chat-window");
  const floppaChatLog = document.getElementById("floppa-chat-log");
  const floppaChatForm = document.getElementById("floppa-chat-form");
  const floppaChatInput = document.getElementById("floppa-chat-input");
  const floppaChatStatus = document.getElementById("floppa-chat-status");
  const floppaChatSend = document.getElementById("floppa-chat-send");
  let floppaChatMessages = [];
  let floppaChatBusy = false;

  const viewerPanel = document.getElementById("viewer-panel");
  const expandBtn = document.getElementById("viewer-expand-btn");
  const urlForm = document.getElementById("url-form");
  const urlInput = document.getElementById("url-input");
  const viewerFrames = [document.getElementById("web-viewer-1"), document.getElementById("web-viewer-2")];
  let webViewer = viewerFrames[0];
  const viewerPlaceholder = document.getElementById("viewer-placeholder");
  const placeholderTitle = viewerPlaceholder.querySelector("div:not(.placeholder-icon)");
  const placeholderSubtitle = viewerPlaceholder.querySelector("small");
  let lastConnectedState = null;
  let activeLanguage = "rus";
  let languagePreferenceSynced = false;
  const LANGUAGE_KEY = "sos_language";

  function applyLanguage(language) {
    activeLanguage = language === "eng" ? "eng" : "rus";
    window.sosLanguage = activeLanguage;
    document.documentElement.lang = activeLanguage === "eng" ? "en" : "ru";
    const en = activeLanguage === "eng";
    const set = (selector, value) => { const el = document.querySelector(selector); if (el) el.textContent = value; };
    const labels = document.querySelectorAll(".tele-label");
    [en ? "CONNECTION:" : "СВЯЗЬ:", en ? "CPU:" : "ЦП (CPU):", en ? "RAM:" : "ОЗУ (MEM):", en ? "UPTIME:" : "АПТАЙМ:"]
      .forEach((value, i) => { if (labels[i]) labels[i].textContent = value; });
    document.title = en ? "SOVIET-OS // BESM-1986 WORKSTATION" : "СОВЕТ-OS // БЭСМ-1986 WORKSTATION";
    const lockEmblem = document.querySelector(".lock-emblem");
    if (lockEmblem) lockEmblem.textContent = en ? "★ SOVIET-OS // BESM-1986 ★" : "★ СОВЕТ-OS // БЭСМ-1986 ★";
    const brand = document.querySelector(".brand");
    if (brand) brand.innerHTML = '<span class="star">★</span> ' + (en ? "SOVIET-OS" : "СОВЕТ-OS") + ' <span class="ver">v1.986</span>';
    const lockSubtitle = document.querySelector(".lock-subtitle");
    const lockHint = document.querySelector(".lock-hint");
    const unlockButton = unlockForm.querySelector("button");
    if (lockSubtitle) lockSubtitle.textContent = en ? "TERMINAL COMPUTING COMPLEX" : "ТЕРМИНАЛЬНЫЙ ВЫЧИСЛИТЕЛЬНЫЙ КОМПЛЕКС";
    if (lockHint) lockHint.textContent = en ? "OPERATOR AUTHENTICATION REQUIRED" : "ТРЕБУЕТСЯ АВТОРИЗАЦИЯ ОПЕРАТОРА";
    passwordInput.placeholder = en ? "ACCESS CODE (1986)" : "КОД ДОСТУПА (1986)";
    if (unlockButton) unlockButton.textContent = en ? "UNLOCK" : "ВХОД";
    set(".terminal-panel .panel-header > span", en ? "[ TERMINAL // TTY0 ]" : "[ ТЕРМИНАЛ // TTY0 ]");
    set(".viewer-panel .panel-header > span", en ? "[ VIEWER // INTERNAL GATEWAY ]" : "[ VIEWER // ВНУТРЕННИЙ ШЛЮЗ ]");
    termInput.placeholder = en ? "Enter a command (help, sysinfo, open youtube.com)..." : "Введите команду (help, sysinfo, open youtube.com/watch?v=...)...";
    urlInput.placeholder = en ? "Enter an address or search query…" : "Введите адрес или поисковый запрос…";
    const urlButton = urlForm.querySelector("button[type=submit]");
    if (urlButton) urlButton.textContent = en ? "OPEN" : "ОТКРЫТЬ";
    const presetLabel = document.querySelector(".viewer-presets > span");
    if (presetLabel) presetLabel.textContent = en ? "Quick access:" : "Быстрый доступ:";
    const presets = document.querySelectorAll(".preset-btn");
    const presetTexts = en ? ["Wiki: Space", "Wiki: BESM", "⌂ Home", "▶ YouTube: channels", "neal.fun"]
                           : ["Wiki: Космос", "Wiki: БЭСМ", "⌂ Главная", "▶ YouTube: каналы", "neal.fun"];
    presets.forEach((button, i) => { if (presetTexts[i]) button.textContent = presetTexts[i]; });
    const crtButton = document.getElementById("crt-btn");
    if (crtButton) { crtButton.textContent = en ? "[ CRT ]" : "[ ЭЛТ ]"; crtButton.title = en ? "CRT effect on the whole screen (crt command)" : "ЭЛТ-эффект на всём экране (команда crt)"; }
    if (googleLoginBtn) { googleLoginBtn.textContent = en ? "[ GOOGLE LOGIN ]" : "[ ВХОД GOOGLE ]"; googleLoginBtn.title = en ? "Sign in using Google's secure OAuth page" : "Войти через защищённую страницу Google OAuth"; }
    if (googleLogoutBtn) googleLogoutBtn.textContent = en ? "[ LOGOUT ]" : "[ ВЫЙТИ ]";
    if (lockBtn) { lockBtn.textContent = en ? "[ LOCK ]" : "[ БЛОК ]"; lockBtn.title = en ? "Lock workstation" : "Заблокировать"; }
    const back = document.getElementById("viewer-back-btn"), forward = document.getElementById("viewer-forward-btn");
    const fx = document.getElementById("viewer-fx-btn"), reload = document.getElementById("viewer-reload-btn");
    const external = document.getElementById("viewer-ext-btn"), maximize = document.getElementById("viewer-expand-btn");
    if (back) back.title = en ? "Back" : "Назад";
    if (forward) forward.title = en ? "Forward" : "Вперёд";
    if (fx) fx.title = en ? "CRT effect over VIEWER (viewerfx command)" : "ЭЛТ-эффект поверх VIEWER (команда viewerfx)";
    if (reload) reload.title = en ? "Reload" : "Перезагрузить";
    if (external) external.title = en ? "Open in a new tab" : "Открыть в новой вкладке";
    if (maximize) maximize.title = en ? "Maximize viewer" : "Развернуть VIEWER";
    if (maximize) maximize.textContent = maximize.classList.contains("maximized") ? "[ MIN ]" : "[ MAX ]";
    const msgToggle = document.getElementById("msg-toggle-btn");
    const msgClose = document.getElementById("messenger-close");
    const msgClear = document.getElementById("messenger-clear");
    const msgSend = document.getElementById("messenger-send");
    const msgInput = document.getElementById("messenger-input");
    const msgTo = document.getElementById("messenger-to-label");
    const msgFoot = document.getElementById("messenger-foot");
    if (msgToggle) { msgToggle.textContent = en ? "[ MSG ]" : "[ ЧАТ ]"; msgToggle.title = en ? "Open local messenger" : "Открыть локальный мессенджер"; }
    if (msgClose) msgClose.setAttribute("aria-label", en ? "Close messenger" : "Закрыть мессенджер");
    if (msgClear) msgClear.textContent = en ? "[ CLEAR ]" : "[ ОЧИСТИТЬ ]";
    if (msgSend) msgSend.textContent = en ? "[ SEND ]" : "[ ОТПРАВИТЬ ]";
    if (msgInput) msgInput.placeholder = en ? "Write a message…" : "Напишите сообщение…";
    if (msgTo) msgTo.textContent = en ? "TO" : "КОМУ";
    if (msgFoot) msgFoot.textContent = en ? "LAST 40 MESSAGES · CLEARS WHEN BROWSER TAB CLOSES" : "ПОСЛЕДНИЕ 40 СООБЩЕНИЙ · ОЧИСТКА ПРИ ЗАКРЫТИИ ВКЛАДКИ БРАУЗЕРА";
    const floppaToggle = document.getElementById("floppa-ai-toggle");
    const floppaClose = document.getElementById("floppa-chat-close");
    const floppaSend = document.getElementById("floppa-chat-send");
    if (floppaToggle) { floppaToggle.textContent = en ? "[ FLOPPA AI ]" : "[ ФЛОППА AI ]"; floppaToggle.title = en ? "Open chat with Floppa AI" : "Открыть чат с Floppa AI"; }
    if (floppaClose) floppaClose.setAttribute("aria-label", en ? "Close Floppa chat" : "Закрыть чат Floppa");
    if (floppaSend) floppaSend.textContent = en ? "[ SEND ]" : "[ ОТПРАВИТЬ ]";
    if (floppaChatInput) floppaChatInput.placeholder = en ? "Write to Floppa…" : "Напиши Флоппе…";
    if (floppaChatStatus) floppaChatStatus.textContent = en ? "GEMINI-POWERED MASCOT CHAT" : "ЧАТ С МАСКОТОМ НА GEMINI";
    const outfitBadge = document.getElementById("operator-outfit-badge");
    if (outfitBadge) outfitBadge.textContent = document.body.classList.contains("horny-mode")
      ? (en ? "UNIFORM: BLUSH 💕" : "УНИФОРМА: СМУЩЕНИЕ 💕 (BLUSH)")
      : (en ? "UNIFORM: GOST ISSUE" : "УНИФОРМА: ГОСТ-ОРДЕР");
    if (connText) connText.textContent = en ? (lastConnectedState === false ? "OFFLINE" : "ONLINE") : (lastConnectedState === false ? "ОФФЛАЙН" : "ОНЛАЙН");
    if (placeholderTitle && !currentViewerUrl) placeholderTitle.textContent = en ? "SIGNAL GATE STANDBY" : "ШЛЮЗ ОЖИДАНИЯ СИГНАЛА";
    if (placeholderSubtitle && !currentViewerUrl) placeholderSubtitle.textContent = en ? "Videos and pages open inside this window." : "Все видео и страницы открываются строго внутри этого окна";
    er.setLanguage(activeLanguage);
    if (typeof updateViewerTabLabels === "function") updateViewerTabLabels();
    if (typeof refreshMessengerIdentity === "function") refreshMessengerIdentity();
  }

  function saveLanguagePreference(language) {
    const normalized = language === "eng" ? "eng" : "rus";
    languagePreferenceSynced = true;
    applyLanguage(normalized);
    try { localStorage.setItem(LANGUAGE_KEY, normalized); } catch (e) { /* storage disabled */ }
  }

  function syncLanguagePreference(data) {
    if (!data || !data.language) return;
    let saved = "";
    try { saved = localStorage.getItem(LANGUAGE_KEY) || ""; } catch (e) { /* storage disabled */ }
    const desired = saved === "eng" || saved === "rus" ? saved : (data.language === "eng" ? "eng" : "rus");
    if (!languagePreferenceSynced) {
      applyLanguage(desired);
      if (data.locked === false) {
        // Mark preference sync before the async command returns, so a stale poll
        // cannot overwrite a user's explicit lang_set command.
        languagePreferenceSynced = true;
        if (desired !== data.language) runSilent("lang_set " + desired).catch(() => {});
        else { try { localStorage.setItem(LANGUAGE_KEY, desired); } catch (e) { /* storage disabled */ } }
      }
      return;
    }
    applyLanguage(data.language);
    try { localStorage.setItem(LANGUAGE_KEY, data.language); } catch (e) { /* storage disabled */ }
  }
  function syncViewerTheme() {
    const payload = {
      type: "sos-viewer-theme",
      theme: document.body.getAttribute("data-theme") || "green",
      horny_mode: document.body.classList.contains("horny-mode")
    };
    viewerFrames.forEach((frame) => {
      try { if (frame && frame.contentWindow) frame.contentWindow.postMessage(payload, window.location.origin); }
      catch (e) { /* Cross-origin content intentionally keeps its own styling. */ }
    });
  }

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

  function appendLink(label, url) {
    const div = document.createElement("div");
    div.className = "term-line";
    const a = document.createElement("a");
    a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer";
    a.textContent = label + " ↗"; a.style.color = "inherit";
    div.appendChild(a);
    termOutput.appendChild(div);
    termOutput.scrollTop = termOutput.scrollHeight;
  }

  function updateTelemetry(data) {
    if (!data) return;
    syncLanguagePreference(data);
    if (typeof data.google_oauth_configured === "boolean") {
      googleOauthConfigured = data.google_oauth_configured;
      if (googleLoginBtn) googleLoginBtn.title = googleOauthConfigured
        ? "Sign in with Google using OAuth in this browser"
        : "Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to enable Google sign-in";
    }
    if (googleLoginBtn && Object.prototype.hasOwnProperty.call(data, "google_account")) {
      const account = data.google_account;
      if (account && account.email) {
        googleLoginBtn.classList.add("hidden");
        googleAccountLabel.textContent = "GOOGLE: " + (account.email || account.name);
        googleAccountLabel.classList.remove("hidden");
        googleLogoutBtn.classList.remove("hidden");
      } else {
        googleLoginBtn.classList.remove("hidden");
        googleAccountLabel.classList.add("hidden");
        googleLogoutBtn.classList.add("hidden");
      }
    }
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
      connText.textContent = activeLanguage === "eng" ? (data.connected ? "ONLINE" : "OFFLINE") : (data.connected ? "ОНЛАЙН" : "ОФФЛАЙН");
      if (!data.connected && lastConnectedState !== false && !currentViewerUrl.startsWith("https://calc.sovietos/")) {
        resetViewerTabs(true);
        placeholderTitle.textContent = activeLanguage === "eng" ? "CONNECTION DISABLED" : "СОЕДИНЕНИЕ ОТКЛЮЧЕНО";
        placeholderSubtitle.textContent = activeLanguage === "eng" ? "Run connect in the terminal to restore internet access." : "Введите connect в терминале, чтобы снова пользоваться интернетом.";
      } else if (data.connected && lastConnectedState === false) {
        placeholderTitle.textContent = activeLanguage === "eng" ? "SIGNAL GATE STANDBY" : "ШЛЮЗ ОЖИДАНИЯ СИГНАЛА";
        placeholderSubtitle.textContent = activeLanguage === "eng" ? "Videos and pages open inside this window." : "Все видео и страницы открываются строго внутри этого окна";
      }
      lastConnectedState = data.connected;
    }
    if (data.locked === true) {
      resetViewerTabs(false);
      placeholderTitle.textContent = activeLanguage === "eng" ? "WORKSTATION LOCKED" : "РАБОЧАЯ СТАНЦИЯ ЗАБЛОКИРОВАНА";
      placeholderSubtitle.textContent = activeLanguage === "eng" ? "Enter the password to continue." : "Введите пароль, чтобы продолжить.";
    } else if (!data.connected && !currentViewerUrl) {
      placeholderTitle.textContent = activeLanguage === "eng" ? "CONNECTION DISABLED" : "СОЕДИНЕНИЕ ОТКЛЮЧЕНО";
      placeholderSubtitle.textContent = activeLanguage === "eng" ? "Run connect in the terminal to restore internet access." : "Введите connect в терминале, чтобы снова пользоваться интернетом.";
    } else if (data.connected && !currentViewerUrl) {
      placeholderTitle.textContent = activeLanguage === "eng" ? "SIGNAL GATE STANDBY" : "ШЛЮЗ ОЖИДАНИЯ СИГНАЛА";
      placeholderSubtitle.textContent = activeLanguage === "eng" ? "Videos and pages open inside this window." : "Все видео и страницы открываются строго внутри этого окна";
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
      uptimeVal.textContent = data.uptime + (activeLanguage === "eng" ? "s" : "с");
    }
    if (typeof data.horny_mode === "boolean") {
      const outfitBadge = document.getElementById("operator-outfit-badge");
      const wasHorny = document.body.classList.contains("horny-mode");
      document.body.classList.toggle("horny-mode", data.horny_mode);
      if (outfitBadge) {
        outfitBadge.textContent = data.horny_mode
          ? (activeLanguage === "eng" ? "UNIFORM: BLUSH 💕" : "УНИФОРМА: СМУЩЕНИЕ 💕 (BLUSH)")
          : (activeLanguage === "eng" ? "UNIFORM: GOST ISSUE" : "УНИФОРМА: ГОСТ-ОРДЕР");
      }
      if (data.horny_mode !== wasHorny) er.setBlush(data.horny_mode);
    }
    if (typeof data.er_name === "string") {
      window.erAssistantName = data.er_name;
    }
    if (typeof data.girl_visible === "boolean") {
      er.setVisible(data.girl_visible);
    }
    if (typeof data.pet_sleeping === "boolean") er.setSleeping(data.pet_sleeping);
    if (typeof data.crt === "boolean") document.body.classList.toggle("no-crt", !data.crt);
    if (typeof data.viewer_fx === "boolean") {
      document.body.classList.toggle("viewer-clean", !data.viewer_fx);
      updateFxHole();
    }
    if (typeof data.theme === "string") document.body.setAttribute("data-theme", data.theme);
    syncViewerTheme();
    syncAccountOnUnlock(data);
  }

  // Cut a hole in the scanline/vignette overlays over the VIEWER when viewer effects are off
  function updateFxHole() {
    const overlays = document.querySelectorAll(".crt-scanlines, .crt-vignette");
    const wrap = document.querySelector(".iframe-wrapper");
    const clean = document.body.classList.contains("viewer-clean") && !document.body.classList.contains("no-crt");
    overlays.forEach((o) => {
      if (!clean || !wrap) { o.style.clipPath = ""; return; }
      const r = wrap.getBoundingClientRect();
      const W = window.innerWidth, H = window.innerHeight;
      o.style.clipPath = "path(evenodd, 'M0 0H" + W + "V" + H + "H0Z M" + r.left + " " + r.top +
        "H" + r.right + "V" + r.bottom + "H" + r.left + "Z')";
    });
  }
  window.addEventListener("resize", updateFxHole);
  if (window.ResizeObserver) {
    const w = document.querySelector(".iframe-wrapper");
    if (w) new ResizeObserver(updateFxHole).observe(w);
  }

  let lastCmdDoneAt = 0;
  async function pollState() {
    try {
      const startedAt = Date.now();
      const res = await api("/__sos/api/state");
      if (res.ok) {
        const data = await res.json();
        if (startedAt < lastCmdDoneAt) return;   // stale: a command changed the state while this poll was in flight
        updateTelemetry(data);
      }
    } catch (e) {
      connDot.className = "status-dot offline";
      connText.textContent = "НЕТ СВЯЗИ";
    }
  }

  let currentViewerUrl = "";
  let viewerHistory = [];
  let viewerHistoryIndex = -1;
  let activeViewerTab = 0;
  let viewerTabs = [
    { url: "", history: [], historyIndex: -1 },
    { url: "", history: [], historyIndex: -1 }
  ];
  const HOME_URL = "https://home.sovietos/";
  const YT_DIRECTORY = "https://www.youtube.com/?sos_channels=1";
  const CALC_URL = "https://calc.sovietos/";
  const browserAliases = {
    home: HOME_URL, youtube: YT_DIRECTORY, yt: YT_DIRECTORY,
    calc: CALC_URL, calculator: CALC_URL, graph: CALC_URL + "?mode=graph",
    google: "https://www.google.com/", duckduckgo: "https://duckduckgo.com/", ddg: "https://duckduckgo.com/",
    wikipedia: "https://en.wikipedia.org/", wiki: "https://en.wikipedia.org/",
    reddit: "https://old.reddit.com/", github: "https://github.com/",
    hn: "https://news.ycombinator.com/", hackernews: "https://news.ycombinator.com/",
    neal: "https://neal.fun/", archive: "https://archive.org/", bbc: "https://www.bbc.com/",
    roblox: "https://www.roblox.com/", minecraft: "https://www.minecraft.net/"
  };
  function resolveBrowserInput(value) {
    const raw = String(value || "").trim();
    if (!raw) return "";
    if (/^https?:\/\/\S+$/i.test(raw)) return raw;
    if (/^[a-zA-Z0-9_-]{11}$/.test(raw) && (/[0-9_-]/.test(raw) || /[A-Z]/.test(raw.slice(1)))) {
      return "https://www.youtube.com/watch?v=" + raw;
    }
    if (browserAliases[raw.toLowerCase()]) return browserAliases[raw.toLowerCase()];
    const wiki = raw.match(/^(?:wiki|wikipedia)\s+(.+)$/i);
    if (wiki) return "https://en.wikipedia.org/w/index.php?search=" + encodeURIComponent(wiki[1].trim());
    if (/^(localhost|(?:[a-z0-9-]+\.)+[a-z]{2,})(?::\d+)?(?:[/?#]\S*)?$/i.test(raw)) return "https://" + raw;
    return "https://html.duckduckgo.com/html/?q=" + encodeURIComponent(raw);
  }
  function displayUrl(url) { return /^https:\/\/(home|calc)\.sovietos\/?(\?.*)?$/i.test(url) ? "" : url; }
  function setActiveViewerFrame() {
    webViewer = viewerFrames[activeViewerTab];
    viewerFrames.forEach((frame, index) => frame.classList.toggle("active", index === activeViewerTab));
  }
  function updateViewerTabLabels() {
    const en = activeLanguage === "eng";
    viewerTabs.forEach((tab, index) => {
      const button = document.getElementById("viewer-tab-" + (index + 1));
      if (!button) return;
      let label = en ? "NEW TAB" : "НОВАЯ ВКЛАДКА";
      if (tab.url) {
        try { label = new URL(tab.url).hostname.replace(/^www\./, "").slice(0, 20); }
        catch (e) { label = en ? "OPEN PAGE" : "ОТКРЫТАЯ СТРАНИЦА"; }
      }
      button.textContent = "[ " + (index + 1) + " ] " + label;
      button.classList.toggle("active", index === activeViewerTab);
      button.setAttribute("aria-selected", index === activeViewerTab ? "true" : "false");
    });
    const hint = document.getElementById("viewer-tab-hint");
    if (hint) hint.textContent = en ? "SWITCH · 2 TABS" : "SWITCH · 2 ВКЛАДКИ";
  }
  function syncActiveViewerTab() {
    const tab = viewerTabs[activeViewerTab];
    tab.url = currentViewerUrl;
    tab.history = viewerHistory;
    tab.historyIndex = viewerHistoryIndex;
    updateViewerTabLabels();
  }
  function updateViewerNavButtons() {
    if (backBtn) backBtn.disabled = viewerHistoryIndex <= 0;
    if (forwardBtn) forwardBtn.disabled = viewerHistoryIndex < 0 || viewerHistoryIndex >= viewerHistory.length - 1;
  }
  function rememberViewerUrl(url) {
    if (!url) return;
    if (viewerHistory[viewerHistoryIndex] !== url) {
      viewerHistory = viewerHistory.slice(0, viewerHistoryIndex + 1);
      viewerHistory.push(url);
      viewerHistoryIndex = viewerHistory.length - 1;
    }
    syncActiveViewerTab();
    updateViewerNavButtons();
  }
  function viewerFrameUrl(url, index) {
    return "/__sos/api/proxy?sid=" + encodeURIComponent(SID) + "&entry=1&tab=" + (index + 1) + "&url=" + encodeURIComponent(url);
  }
  function openInViewer(targetUrl, options = {}) {
    const cleanUrl = resolveBrowserInput(targetUrl);
    if (!cleanUrl) return;
    setActiveViewerFrame();
    urlInput.value = displayUrl(cleanUrl);
    viewerPlaceholder.classList.add("hidden");
    currentViewerUrl = cleanUrl;
    if (options.remember !== false) rememberViewerUrl(cleanUrl);
    else syncActiveViewerTab();
    webViewer.src = viewerFrameUrl(cleanUrl, activeViewerTab);
  }
  function switchViewerTab(requestedTab) {
    const next = requestedTab === 1 || requestedTab === 2
      ? requestedTab - 1
      : (1 - activeViewerTab);
    if (next === activeViewerTab) { updateViewerTabLabels(); return; }
    syncActiveViewerTab();
    activeViewerTab = next;
    setActiveViewerFrame();
    const tab = viewerTabs[activeViewerTab];
    currentViewerUrl = tab.url;
    viewerHistory = tab.history;
    viewerHistoryIndex = tab.historyIndex;
    urlInput.value = displayUrl(tab.url);
    viewerPlaceholder.classList.toggle("hidden", !!tab.url);
    if (!tab.url) {
      placeholderTitle.textContent = activeLanguage === "eng" ? "NEW VIEWER TAB" : "НОВАЯ ВКЛАДКА VIEWER";
      placeholderSubtitle.textContent = activeLanguage === "eng" ? "Open a page in this tab, or type switch to return." : "Откройте страницу в этой вкладке или введите switch для возврата.";
    }
    updateViewerNavButtons();
    updateViewerTabLabels();
    syncViewerTheme();
  }
  function resetViewerTabs(preserveCalc) {
    viewerTabs = viewerTabs.map((tab) => preserveCalc && /^https:\/\/calc\.sovietos\//i.test(tab.url)
      ? tab : { url: "", history: [], historyIndex: -1 });
    if (!viewerTabs[activeViewerTab].url && viewerTabs[1 - activeViewerTab].url) activeViewerTab = 1 - activeViewerTab;
    viewerTabs.forEach((tab, index) => {
      if (!tab.url) viewerFrames[index].src = "about:blank";
    });
    setActiveViewerFrame();
    currentViewerUrl = viewerTabs[activeViewerTab].url;
    viewerHistory = viewerTabs[activeViewerTab].history;
    viewerHistoryIndex = viewerTabs[activeViewerTab].historyIndex;
    if (currentViewerUrl && !/^about:blank$/.test(webViewer.src)) {
      // Leave the live page untouched so an offline calculator can remain open.
    } else if (currentViewerUrl) {
      webViewer.src = viewerFrameUrl(currentViewerUrl, activeViewerTab);
    } else {
      webViewer.src = "about:blank";
    }
    urlInput.value = displayUrl(currentViewerUrl);
    viewerPlaceholder.classList.toggle("hidden", !!currentViewerUrl);
    updateViewerNavButtons();
    updateViewerTabLabels();
  }

  function attachFrameActivity(frame) {
    try {
      const frameDoc = frame.contentDocument;
      if (!frameDoc || frameDoc.__sosActivityHooked) return;
      frameDoc.__sosActivityHooked = true;
      ["pointerdown", "pointermove", "keydown", "touchstart", "wheel", "input"].forEach((eventName) => {
        frameDoc.addEventListener(eventName, recordActivity, { passive: true });
      });
    } catch (e) { /* Truly cross-origin pages cannot expose their document. */ }
  }
  viewerFrames.forEach((frame, frameIndex) => {
    frame.addEventListener("load", () => {
      attachFrameActivity(frame);
      try {
        const remote = frame.contentWindow.__SOVIETOS_URL || "";
        if (remote) {
          viewerTabs[frameIndex].url = remote;
          if (frameIndex === activeViewerTab) {
            currentViewerUrl = remote;
            urlInput.value = displayUrl(remote);
            viewerHistory = viewerTabs[frameIndex].history;
            viewerHistoryIndex = viewerTabs[frameIndex].historyIndex;
            rememberViewerUrl(remote);
          } else updateViewerTabLabels();
        }
      } catch (e) { /* A page that escaped the proxy cannot expose its address. */ }
      syncViewerTheme();
    });
  });
  window.addEventListener("message", (event) => {
    const frameIndex = viewerFrames.findIndex((frame) => frame.contentWindow === event.source);
    if (frameIndex < 0 || event.origin !== window.location.origin) return;
    const data = event.data;
    if (!data || typeof data !== "object") return;
    if (data.type === "sos-viewer-ready") { syncViewerTheme(); return; }
    if (data.type !== "sos-viewer-navigation" || typeof data.url !== "string") return;
    try {
      const next = new URL(data.url);
      if (next.protocol !== "http:" && next.protocol !== "https:") return;
      viewerTabs[frameIndex].url = next.href;
      if (frameIndex === activeViewerTab) {
        currentViewerUrl = next.href;
        urlInput.value = displayUrl(next.href);
        viewerHistory = viewerTabs[frameIndex].history;
        viewerHistoryIndex = viewerTabs[frameIndex].historyIndex;
        rememberViewerUrl(next.href);
      } else updateViewerTabLabels();
    } catch (e) { /* Ignore malformed messages. */ }
  });

  // ---- accounts: name + password, stored only in this browser (localStorage) ----
  // Passwords are kept as salted PBKDF2-SHA256 hashes. This protects the saved settings from casual
  // snooping on the same browser; nothing is sent to or kept on the server, and clearing the browser's
  // site data deletes the accounts.
  const ACC_KEY = "sos_accounts_v1", ACTIVE_KEY = "sos_active_account";
  const ACC_NAME_RE = /^[A-Za-z0-9_\-А-Яа-яЁё]{3,20}$/;
  const SETTING_KEYS = ["theme", "crt", "viewer_fx", "girl_visible", "er_name", "horny_mode", "language"];
  let applyingSettings = false, settingsInit = false, settingsReady = false;
  // After each unlock, restore the logged-in account's saved settings once; only then start saving changes
  // (otherwise a fresh server session's defaults would overwrite what was saved).
  function syncAccountOnUnlock(data) {
    if (data.locked === true) { settingsInit = false; settingsReady = false; return; }
    if (data.locked !== false || settingsInit) return;
    settingsInit = true;
    const rec = accDb()[activeAccount().toLowerCase()];
    if (rec) applySettings(rec.settings).finally(() => { settingsReady = true; });
    else settingsReady = true;
  }
  function accDb() { try { return JSON.parse(localStorage.getItem(ACC_KEY) || "{}") || {}; } catch (e) { return {}; } }
  function accWrite(db) { localStorage.setItem(ACC_KEY, JSON.stringify(db)); }
  function activeAccount() { try { return localStorage.getItem(ACTIVE_KEY) || ""; } catch (e) { return ""; } }

  // Local shared messenger: sessionStorage is scoped to this browser tab and is discarded on tab close.
  const MESSENGER_KEY = "sos_messenger_session_v1";
  const messengerWindow = document.getElementById("messenger-window");
  const messengerLog = document.getElementById("messenger-log");
  const messengerForm = document.getElementById("messenger-form");
  const messengerInput = document.getElementById("messenger-input");
  const messengerRecipient = document.getElementById("messenger-recipient");
  function loadMessengerMessages() {
    try {
      const saved = JSON.parse(sessionStorage.getItem(MESSENGER_KEY) || "[]");
      return Array.isArray(saved)
        ? saved.filter((message) => message && typeof message.text === "string" && typeof message.from === "string" && typeof message.to === "string").slice(-40)
        : [];
    } catch (e) { return []; }
  }
  let messengerMessages = loadMessengerMessages();
  function saveMessengerMessages() {
    messengerMessages = messengerMessages.slice(-40);
    try { sessionStorage.setItem(MESSENGER_KEY, JSON.stringify(messengerMessages)); } catch (e) { /* private mode: memory-only fallback */ }
  }
  // Closing or reloading this workstation tab clears the temporary chat history.
  window.addEventListener("pagehide", (event) => {
    if (!event.persisted) { try { sessionStorage.removeItem(MESSENGER_KEY); } catch (e) { /* ignore */ } }
  });
  function messengerName() { return activeAccount() || (activeLanguage === "eng" ? "GUEST" : "ГОСТЬ"); }
  function refreshMessengerIdentity() {
    const en = activeLanguage === "eng";
    const identity = document.getElementById("messenger-identity");
    if (identity) identity.textContent = (en ? "SIGNED IN AS " : "АККАУНТ: ") + messengerName();
    const heading = document.querySelector(".messenger-head strong");
    if (heading) heading.textContent = en ? "★ MSG // LOCAL LINE" : "★ ЧАТ // ЛОКАЛЬНАЯ ЛИНИЯ";
    if (messengerRecipient) {
      const previous = messengerRecipient.value || "*";
      const names = Object.values(accDb()).map((record) => record && record.name).filter(Boolean);
      messengerRecipient.innerHTML = "";
      const all = document.createElement("option"); all.value = "*"; all.textContent = en ? "ALL LOCAL ACCOUNTS" : "ВСЕ ЛОКАЛЬНЫЕ АККАУНТЫ"; messengerRecipient.appendChild(all);
      names.forEach((name) => {
        const option = document.createElement("option"); option.value = name; option.textContent = name;
        messengerRecipient.appendChild(option);
      });
      messengerRecipient.value = ["*", ...names].includes(previous) ? previous : "*";
    }
    renderMessenger();
  }
  function renderMessenger() {
    if (!messengerLog) return;
    const me = messengerName();
    messengerLog.textContent = "";
    const visible = messengerMessages.filter((message) => message.to === "*" || message.from === me || message.to === me);
    if (!visible.length) {
      const empty = document.createElement("div");
      empty.className = "messenger-empty";
      empty.textContent = activeLanguage === "eng"
        ? "No messages yet. Choose an account or ALL LOCAL ACCOUNTS and send a message."
        : "Сообщений пока нет. Выберите аккаунт или ВСЕХ и отправьте сообщение.";
      messengerLog.appendChild(empty);
      return;
    }
    visible.forEach((message) => {
      const bubble = document.createElement("article");
      bubble.className = "messenger-message" + (message.from === me ? " mine" : "");
      const meta = document.createElement("div"); meta.className = "meta";
      const sender = document.createElement("span"); sender.textContent = message.from + " → " + (message.to === "*" ? (activeLanguage === "eng" ? "ALL" : "ВСЕМ") : message.to);
      const time = document.createElement("time"); time.textContent = message.time || "";
      meta.append(sender, time);
      const body = document.createElement("div"); body.className = "body"; body.textContent = message.text;
      bubble.append(meta, body); messengerLog.appendChild(bubble);
    });
    messengerLog.scrollTop = messengerLog.scrollHeight;
  }
  // While a chat window is open, drop the Floppa mascot beneath it (it used to be drawn over the SEND button).
  function syncChatOpenClass() {
    const open = [messengerWindow, document.getElementById("floppa-chat-window")].some((w) => w && !w.classList.contains("hidden"));
    document.body.classList.toggle("chat-open", open);
  }
  function showMessenger(show) {
    if (!messengerWindow) return;
    messengerWindow.classList.toggle("hidden", !show);
    syncChatOpenClass();
    if (show) { refreshMessengerIdentity(); if (messengerInput) messengerInput.focus(); }
  }
  function addMessengerMessage(text) {
    const clean = String(text || "").trim().slice(0, 500);
    if (!clean) return;
    messengerMessages.push({
      from: messengerName(), to: messengerRecipient ? (messengerRecipient.value || "*") : "*",
      text: clean, time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    });
    saveMessengerMessages(); renderMessenger();
  }
  const messengerToggle = document.getElementById("msg-toggle-btn");
  if (messengerToggle) messengerToggle.addEventListener("click", () => showMessenger(messengerWindow.classList.contains("hidden")));
  const messengerClose = document.getElementById("messenger-close");
  if (messengerClose) messengerClose.addEventListener("click", () => showMessenger(false));
  const messengerClear = document.getElementById("messenger-clear");
  if (messengerClear) messengerClear.addEventListener("click", () => { messengerMessages = []; saveMessengerMessages(); renderMessenger(); });
  if (messengerForm) messengerForm.addEventListener("submit", (event) => {
    event.preventDefault(); addMessengerMessage(messengerInput.value); messengerInput.value = ""; messengerInput.focus();
  });
  refreshMessengerIdentity();

  function renderFloppaChat() {
    if (!floppaChatLog) return;
    floppaChatLog.textContent = "";
    if (!floppaChatMessages.length) {
      const empty = document.createElement("div");
      empty.className = "floppa-chat-empty";
      empty.textContent = activeLanguage === "eng" ? "Hi! I'm Floppa. Ask me something. (^◡^)" : "Привет! Я Флоппа. Спроси меня о чём-нибудь. (^◡^)";
      floppaChatLog.appendChild(empty);
      return;
    }
    floppaChatMessages.forEach((message) => {
      const bubble = document.createElement("article");
      bubble.className = "floppa-chat-message " + (message.role === "user" ? "user" : "assistant");
      const label = document.createElement("span");
      label.className = "label";
      label.textContent = message.role === "user" ? (activeLanguage === "eng" ? "YOU" : "ТЫ") : "FLOPPA";
      const text = document.createElement("span"); text.textContent = message.text;
      bubble.append(label, text); floppaChatLog.appendChild(bubble);
    });
    if (floppaChatBusy) {
      const pending = document.createElement("div"); pending.className = "floppa-chat-empty";
      pending.textContent = activeLanguage === "eng" ? "Floppa is thinking…" : "Флоппа думает…";
      floppaChatLog.appendChild(pending);
    }
    floppaChatLog.scrollTop = floppaChatLog.scrollHeight;
  }
  function showFloppaChat(show) {
    if (!floppaChatWindow) return;
    floppaChatWindow.classList.toggle("hidden", !show);
    if (typeof syncChatOpenClass === "function") syncChatOpenClass();
    if (show) {
      renderFloppaChat();
      if (floppaChatInput) floppaChatInput.focus();
      api("/__sos/api/floppa/status").then((response) => response.json()).then((data) => {
        if (floppaChatStatus) floppaChatStatus.textContent = data.configured
          ? (activeLanguage === "eng" ? "GEMINI ONLINE · " : "GEMINI ПОДКЛЮЧЁН · ") + (data.model || "")
          : (activeLanguage === "eng" ? "AI NOT CONFIGURED · SET GEMINI_API_KEY ON SERVER" : "AI НЕ НАСТРОЕН · ДОБАВЬ GEMINI_API_KEY НА СЕРВЕРЕ");
      }).catch(() => {});
    }
  }
  async function askFloppa(rawText) {
    const text = String(rawText || "").trim().slice(0, 1200);
    if (!text || floppaChatBusy) return;
    showFloppaChat(true);
    floppaChatMessages.push({ role: "user", text });
    floppaChatMessages = floppaChatMessages.slice(-20);
    floppaChatBusy = true;
    if (floppaChatInput) floppaChatInput.value = "";
    if (floppaChatSend) floppaChatSend.disabled = true;
    renderFloppaChat();
    try {
      const response = await api("/__sos/api/floppa", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: floppaChatMessages.slice(-10), language: activeLanguage })
      });
      const data = await response.json();
      if (!response.ok || !data.reply) throw new Error(data.error || (activeLanguage === "eng" ? "Floppa could not reply." : "Флоппа не смог ответить."));
      floppaChatMessages.push({ role: "model", text: data.reply });
      floppaChatMessages = floppaChatMessages.slice(-20);
      er.say(data.reply.slice(0, 100), 3800);
    } catch (error) {
      floppaChatMessages.push({ role: "model", text: (activeLanguage === "eng" ? "[SYSTEM] " : "[СИСТЕМА] ") + (error && error.message ? error.message : String(error)) });
    } finally {
      floppaChatBusy = false;
      if (floppaChatSend) floppaChatSend.disabled = false;
      renderFloppaChat();
      if (floppaChatInput) floppaChatInput.focus();
    }
  }
  const floppaToggleButton = document.getElementById("floppa-ai-toggle");
  const floppaCloseButton = document.getElementById("floppa-chat-close");
  if (floppaToggleButton) floppaToggleButton.addEventListener("click", () => showFloppaChat(floppaChatWindow.classList.contains("hidden")));
  if (floppaCloseButton) floppaCloseButton.addEventListener("click", () => showFloppaChat(false));
  if (floppaChatForm) floppaChatForm.addEventListener("submit", (event) => {
    event.preventDefault(); askFloppa(floppaChatInput.value);
  });

  const b64 = (buf) => btoa(String.fromCharCode.apply(null, new Uint8Array(buf)));
  const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
  async function hashPassword(password, saltB64) {
    if (!window.crypto || !crypto.subtle) throw new Error("нужен HTTPS (WebCrypto недоступен)");
    const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveBits"]);
    const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: unb64(saltB64), iterations: 200000 }, key, 256);
    return b64(bits);
  }
  function currentSettings(data) {
    const out = {};
    SETTING_KEYS.forEach((k) => { if (data[k] !== undefined) out[k] = data[k]; });
    return out;
  }
  function persistSettings(data) {
    const name = activeAccount();
    if (!name || !settingsReady || applyingSettings || !data || typeof data.theme !== "string") return;
    const db = accDb(), rec = db[name.toLowerCase()];
    if (!rec) return;
    const snap = Object.assign({}, rec.settings || {}, currentSettings(data));
    if (JSON.stringify(snap) !== JSON.stringify(rec.settings || {})) {
      rec.settings = snap;
      try { accWrite(db); } catch (e) { /* storage full or blocked */ }
    }
  }
  async function runSilent(command) {
    const res = await api("/__sos/api/cmd", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ command }) });
    const data = await res.json();
    if (data && data.telemetry) updateTelemetry(data.telemetry);
  }
  async function applySettings(st) {
    applyingSettings = true;
    try {
      if (!st) return;
      if (typeof st.language === "string" && ["eng", "rus"].includes(st.language)) await runSilent("lang_set " + st.language);
      if (typeof st.theme === "string") await runSilent("theme " + st.theme);
      if (typeof st.crt === "boolean") await runSilent("crt " + (st.crt ? "on" : "off"));
      if (typeof st.viewer_fx === "boolean") await runSilent("viewerfx " + (st.viewer_fx ? "on" : "off"));
      if (typeof st.er_name === "string" && st.er_name) await runSilent("setname " + st.er_name);
      if (typeof st.girl_visible === "boolean") await runSilent("floppa " + (st.girl_visible ? "on" : "off"));
      if (typeof st.horny_mode === "boolean") await runSilent("horny " + (st.horny_mode ? "on" : "off"));
    } finally { applyingSettings = false; }
  }
  async function handleAccountCommand(cmdline) {
    const [cmd, ...args] = cmdline.trim().split(/\s+/);
    const c = cmd.toLowerCase(), db = accDb(), active = activeAccount();
    const say = (t) => appendLine("[УЧЁТ] " + t);
    try {
      if (c === "register") {
        if (args.length !== 2) return say("Использование: register <имя> <пароль>   (имя 3–20 символов, пароль 6–64)");
        if (active) return say("Вы уже вошли как " + active + ". Сначала: logout");
        const [name, pw] = args;
        if (!ACC_NAME_RE.test(name)) return say("Имя: 3–20 символов (буквы, цифры, _ и -).");
        if (pw.length < 6 || pw.length > 64) return say("Пароль: от 6 до 64 символов.");
        if (db[name.toLowerCase()]) return say("Такое имя уже занято в этом браузере.");
        const salt = b64(crypto.getRandomValues(new Uint8Array(16)));
        db[name.toLowerCase()] = { name, salt, hash: await hashPassword(pw, salt), settings: {} };
        accWrite(db);
        localStorage.setItem(ACTIVE_KEY, name);
        refreshMessengerIdentity();
        settingsInit = settingsReady = true;   // skip the on-unlock restore: this session is already the source of truth
        const st = await api("/__sos/api/state").then((r) => r.json());
        persistSettings(st);
        return say("Учётная запись «" + name + "» создана, вы вошли. Тема, ЭЛТ и Floppa сохраняется автоматически — в этом браузере.");
      }
      if (c === "login") {
        if (args.length !== 2) return say("Использование: login <имя> <пароль>");
        const rec = db[args[0].toLowerCase()];
        const ok = rec && (await hashPassword(args[1], rec.salt)) === rec.hash;
        if (!ok) return say("Неверное имя или пароль.");
        localStorage.setItem(ACTIVE_KEY, rec.name);
        refreshMessengerIdentity();
        settingsInit = true;
        await applySettings(rec.settings);
        settingsReady = true;
        return say("Добро пожаловать, " + rec.name + ". Сохранённые настройки загружены.");
      }
      if (c === "logout") {
        if (!active) return say("Вы не вошли в учётную запись.");
        localStorage.removeItem(ACTIVE_KEY);
        refreshMessengerIdentity();
        return say(active + ": выход выполнен.");
      }
      if (c === "passwd") {
        if (!active) return say("Сначала войдите: login <имя> <пароль>");
        if (args.length !== 2) return say("Использование: passwd <старый пароль> <новый пароль>");
        const rec = db[active.toLowerCase()];
        if ((await hashPassword(args[0], rec.salt)) !== rec.hash) return say("Старый пароль неверен.");
        if (args[1].length < 6 || args[1].length > 64) return say("Пароль: от 6 до 64 символов.");
        rec.salt = b64(crypto.getRandomValues(new Uint8Array(16)));
        rec.hash = await hashPassword(args[1], rec.salt);
        accWrite(db);
        return say("Пароль изменён.");
      }
      return say(active
        ? "Вы вошли как " + active + ". Настройки сохраняются автоматически в этом браузере."
        : "Гость. register <имя> <пароль> — создать; login <имя> <пароль> — войти. Данные хранятся только в этом браузере.");
    } catch (e) {
      say("Ошибка: " + (e && e.message ? e.message : e));
    }
  }

  // ---- Floppa reacts to commands and to being clicked ----
  function handleFloppaAct(data) {
    if (typeof data.pet_sleeping === "boolean") { if (data.act === "sleep" || data.act === "wake") { /* act() flips it */ } else er.setSleeping(data.pet_sleeping); }
    er.act(data.act, data);
  }
  let petClickBusy = false;
  document.addEventListener("click", (event) => {
    if (petClickBusy || !er.isOn()) return;
    const lock = document.getElementById("lock-screen");
    if (lock && !lock.classList.contains("hidden")) return;
    if (event.target.closest && event.target.closest("button,a,input,select,textarea,label,summary,[contenteditable],.messenger-window,.floppa-chat-window,.lock-overlay,iframe")) return;
    const r = er.rect();
    if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) return;
    petClickBusy = true; setTimeout(() => { petClickBusy = false; }, 700);
    api("/__sos/api/cmd", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ command: "floppa pet" }) })
      .then((res) => res.json())
      .then((data) => { if (data && data.telemetry) updateTelemetry(data.telemetry); if (data && data.action === "floppa_act") handleFloppaAct(data); })
      .catch(() => {});
  });

  async function sendCommand(cmd) {
    const trimmed = cmd.trim();
    if (!trimmed) return;
    // never echo passwords on screen
    const shown = trimmed.replace(/^(register|login)\s+(\S+)\s+.*$/i, "$1 $2 ***").replace(/^passwd\s+.*$/i, "passwd *** ***");
    appendLine(termPrompt.textContent + " " + shown, "cmd-echo");
    if (/^(register|login|logout|account|passwd)(\s|$)/i.test(trimmed)) { await handleAccountCommand(trimmed); return; }

    try {
      const res = await api("/__sos/api/cmd", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ command: trimmed })
      });
      const data = await res.json();
      if (data.action === "language" && (data.language === "eng" || data.language === "rus")) {
        saveLanguagePreference(data.language);
      }
      if (data.error) {
        appendLine((activeLanguage === "eng" ? "ERROR: " : "ОШИБКА: ") + data.error);
        return;
      }
      if (data.action === "clear") {
        termOutput.innerHTML = "";
      } else if (data.output) {
        appendLine(data.output);
      }
      if (data.action === "open_url" && data.url) {
        openInViewer(data.url);
        er.say(activeLanguage === "eng" ? "Tuning in! 📺" : "Включаю эфир! 📺");
      }
      if (data.action === "switch_tab") switchViewerTab(data.tab || null);
      if (data.action === "open_messenger") showMessenger(true);
      if (data.action === "close_messenger") showMessenger(false);
      if (data.action === "clear_messenger") { messengerMessages = []; saveMessengerMessages(); renderMessenger(); }
      if (data.action === "open_floppa_chat") showFloppaChat(true);
      if (data.action === "floppa_ask") askFloppa(data.prompt || "");
      if (data.action === "er_salute") er.salute();
      if (data.action === "floppa_act") handleFloppaAct(data);
      if (data.action === "er_say" && data.text) er.say(data.text, 3500);
      if (data.action === "open_external" && data.url) {
        const w = window.open(data.url, "_blank", "noopener");
        if (!w) appendLink("Открыть: " + data.url, data.url);   // popup blocked -> clickable link
      }
      if (data.action === "update_er_name") er.say("Теперь меня зовут " + data.er_name + "! ♡");
      if (data.action === "horny_on") er.say("Ой... я краснею! (⁄ ⁄>⁄ ▽ ⁄<⁄ ⁄)", 3000);
      if (data.action === "horny_off") er.say("Фух, снова по уставу! ★");
      if (data.action === "lock") {
        lockScreen.classList.remove("hidden");
        passwordInput.value = "";
        passwordInput.focus();
      }
      if (data.prompt) termPrompt.textContent = data.prompt;
      if (data.telemetry) { updateTelemetry(data.telemetry); persistSettings(data.telemetry); }
      if (data.action === "language" && currentViewerUrl && currentViewerUrl.includes("sos_channels=1")) {
        openInViewer(currentViewerUrl, { remember: false });
      }
      lastCmdDoneAt = Date.now();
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
      const res = await api("/__sos/api/unlock", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: pw })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        lockScreen.classList.add("hidden");
        termInput.focus();
        er.salute("Добро пожаловать, товарищ! ★");
        if (termOutput.children.length === 0) {
          appendLine("ДОБРО ПОЖАЛОВАТЬ В СОВЕТ-OS // БЭСМ-1986 WORKSTATION");
          appendLine("Введите 'help' для списка команд или 'sysinfo' для телеметрии.\n");
        }
      } else {
        lockError.textContent = data.error || (activeLanguage === "eng" ? "ACCESS DENIED" : "ДОСТУП ЗАПРЕЩЕН");
        passwordInput.value = "";
      }
    } catch (err) {
      lockError.textContent = activeLanguage === "eng" ? "SERVER ERROR" : "ОШИБКА СЕРВЕРА";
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

  // Effect buttons run the same commands as the terminal
  const crtBtn = document.getElementById("crt-btn");
  const vfxBtn = document.getElementById("viewer-fx-btn");
  if (crtBtn) crtBtn.addEventListener("click", () => sendCommand("crt toggle"));
  if (vfxBtn) vfxBtn.addEventListener("click", () => sendCommand("viewerfx toggle"));

  // Viewer navigation controls (the iframe is served from our own proxy origin).
  const reloadBtn = document.getElementById("viewer-reload-btn");
  const backBtn = document.getElementById("viewer-back-btn");
  const forwardBtn = document.getElementById("viewer-forward-btn");
  const extBtn = document.getElementById("viewer-ext-btn");
  if (reloadBtn) reloadBtn.addEventListener("click", () => {
    if (currentViewerUrl) openInViewer(currentViewerUrl, { remember: false });
  });
  if (backBtn) backBtn.addEventListener("click", () => {
    if (viewerHistoryIndex > 0) {
      viewerHistoryIndex -= 1;
      syncActiveViewerTab();
      updateViewerNavButtons();
      openInViewer(viewerHistory[viewerHistoryIndex], { remember: false });
    }
  });
  if (forwardBtn) forwardBtn.addEventListener("click", () => {
    if (viewerHistoryIndex < viewerHistory.length - 1) {
      viewerHistoryIndex += 1;
      syncActiveViewerTab();
      updateViewerNavButtons();
      openInViewer(viewerHistory[viewerHistoryIndex], { remember: false });
    }
  });
  if (extBtn) extBtn.addEventListener("click", () => { if (currentViewerUrl) window.open(currentViewerUrl, "_blank", "noopener"); });

  document.querySelectorAll("[data-viewer-tab]").forEach((button) => {
    button.addEventListener("click", () => switchViewerTab(Number(button.dataset.viewerTab) + 1));
  });
  updateViewerNavButtons();
  updateViewerTabLabels();

  // URL Bar Submit
  urlForm.addEventListener("submit", (e) => {
    e.preventDefault();
    openInViewer(urlInput.value);
  });

  // Preset Buttons
  document.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.dataset.newtab) {
        window.open(btn.dataset.newtab, "_blank", "noopener");   // bookmark to the site itself
      } else {
        openInViewer(btn.dataset.url);
      }
    });
  });

  // Floppa reacts when you hover the main areas (throttled)
  let lastHover = 0;
  [[urlForm, "Ищу в сети! 🔍", "Searching the web! 🔍"], [document.querySelector(".terminal-panel"), "Пиши командочки! 💻", "Type a command! 💻"], [viewerPanel, "Смотрю эфир! 📺", "Watching the signal! 📺"]]
    .forEach(([el, msgRu, msgEn]) => {
      if (!el) return;
      el.addEventListener("mouseenter", () => {
        if (Date.now() - lastHover > 8000) { lastHover = Date.now(); er.say(activeLanguage === "eng" ? msgEn : msgRu); }
      });
    });

  if (googleLoginBtn) googleLoginBtn.addEventListener("click", () => {
    if (!googleOauthConfigured) {
      appendLine("GOOGLE OAUTH НЕ НАСТРОЕН. Добавьте GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET и GOOGLE_REDIRECT_URI в переменные окружения сервера.");
      appendLine("Callback URL: https://ВАШ-ДОМЕН/__sos/oauth/google/callback");
      return;
    }
    const authUrl = "/__sos/api/google/login?sid=" + encodeURIComponent(SID);
    const authWindow = window.open(authUrl, "_blank");
    if (authWindow) {
      try { authWindow.opener = null; } catch (e) { /* Browser may make opener read-only. */ }
    } else {
      appendLink("OPEN GOOGLE SIGN-IN", authUrl);
    }
  });
  if (googleLogoutBtn) googleLogoutBtn.addEventListener("click", async () => {
    try {
      await api("/__sos/api/google/logout", { method: "POST" });
      appendLine("GOOGLE: Сеанс аккаунта отключён от СОВЕТ-OS.");
      pollState();
    } catch (e) { appendLine("Не удалось выйти из Google."); }
  });
  const callbackParams = new URLSearchParams(window.location.search);
  if (callbackParams.get("google") === "connected") appendLine("GOOGLE: Аккаунт успешно подключён через OAuth.");
  if (callbackParams.has("google_error")) appendLine("GOOGLE: Вход не завершён (" + callbackParams.get("google_error") + "). Проверьте OAuth settings и попробуйте снова.");
  if (callbackParams.has("google") || callbackParams.has("google_error")) {
    history.replaceState({}, "", window.location.pathname);
  }

  // Apply the browser-saved preference immediately; the backend is synchronized after unlock.
  try { const savedLang = localStorage.getItem(LANGUAGE_KEY); if (savedLang === "eng" || savedLang === "rus") applyLanguage(savedLang); } catch (e) { /* storage disabled */ }

  // Initial state & polling
  pollState();
  setInterval(pollState, 2500);
});
