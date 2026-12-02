/* Applies the shared look before any Portsmith page paints. */
/* Runs before the app's own scripts.
   Switches the look on before the first paint, and routes the chat's existing
   "Read aloud" voice through the on-device neural voice when one is available. */
(function () {
  // The look is always on. While designs were being compared it was a choice (Original, Upgraded
  // or Clean) kept in the browser; a choice saved back then is ignored and cleared.
  var on = true, mode = "on";
  try { localStorage.removeItem("portsmith-upgrades"); localStorage.removeItem("portsmith-titles"); } catch (e) {}
  document.documentElement.dataset.upgrades = "on";
  /* The Portsmith chat, and separately its animation, can be turned off in Settings
     (shared/chat-setting.js), and so can the moving background behind every page
     (shared/background-setting.js). Read here, before the first paint, so the chat's button never
     shows for a moment and the background's first frame is already still. A change made in another
     tab of this browser applies here too. */
  var off = function (key) { try { return localStorage.getItem(key) === "off"; } catch (e) { return false; } };
  var mark = function () {
    var root = document.documentElement;
    if (off("portsmith-chat")) root.dataset.chat = "off"; else delete root.dataset.chat;
    if (off("portsmith-chat-animation")) root.dataset.chatAnimation = "off"; else delete root.dataset.chatAnimation;
    if (off("portsmith-background-animation")) root.dataset.backgroundAnimation = "off"; else delete root.dataset.backgroundAnimation;
  };
  mark();
  addEventListener("storage", function (e) {
    var chat = e.key === null || e.key === "portsmith-chat" || e.key === "portsmith-chat-animation";
    var background = e.key === null || e.key === "portsmith-background-animation";
    if (!chat && !background) return;
    mark();
    if (chat) dispatchEvent(new Event("portsmith-chat"));
    if (background) dispatchEvent(new Event("portsmith-background"));
  });
  // A page restored by Back or Forward must not come back in its faded-out state.
  addEventListener("pageshow", function (e) { if (e.persisted) document.documentElement.classList.remove("up-leaving"); });
  /* Going from one page to another (New check, Projects, Connections, a draft): where the browser
     can carry one page into the next, it does (see "Page to page" in upgrades.css). Browsers that
     cannot keep the simpler fade in upgrades.js. Only in the Upgraded look, and never when the
     person has asked for less motion. */
  /* Turned off: frozen mid-way, the browser's blend showed both pages laid over each other
     (ghosting). Pages now hand over the same way tabs do (upgrades.js). Left here, switched off,
     with the test aid below, in case a browser offers a better way later. */
  var carry = false;
  window.__upCarry = carry && on && mode !== "clean";
  var still = function () { return !window.__upCarry || matchMedia("(prefers-reduced-motion: reduce)").matches; };
  addEventListener("pageswap", function (e) {
    if (!e.viewTransition) return;
    if (still()) { e.viewTransition.skipTransition(); return; }
    document.documentElement.classList.add("up-nav");
  });
  addEventListener("pagereveal", function (e) {
    if (!e.viewTransition) return;
    if (still()) { e.viewTransition.skipTransition(); return; }
    var root = document.documentElement, done = function () { root.classList.remove("up-nav"); };
    root.classList.add("up-nav");
    e.viewTransition.ready.catch(function () {});
    e.viewTransition.finished.then(done, done);
    /* Test aid: with "up-vt-hold" set to a time in milliseconds in this tab's session storage, the
       handover stops at that moment so it can be looked at. Never set in normal use. */
    var hold = null;
    try { hold = sessionStorage.getItem("up-vt-hold"); } catch (err) {}
    if (hold !== null) e.viewTransition.ready.then(function () {
      window.__held = document.getAnimations().filter(function (a) { return a.effect && a.effect.pseudoElement && a.effect.pseudoElement.indexOf("::view-transition") === 0; });
      window.__held.forEach(function (a) { a.pause(); a.currentTime = +hold; });
    }, function () {});
  });
  window.__upVoice = {level: 0, speaking: false};
  var real = window.speechSynthesis;
  if (!on || !real || !window.SpeechSynthesisUtterance || !window.AudioContext) return;

  var ctx, analyser, polish, playing = [], token = 0, raf = 0;
  /* Light studio polish for the tuned voices only: rumble removed, a little presence and air,
     gentle levelling. The plain voices play untouched, so the two can be compared. */
  function studio() {
    if (polish) return polish;
    var low = ctx.createBiquadFilter(); low.type = "highpass"; low.frequency.value = 78; low.Q.value = 0.7;
    var warm = ctx.createBiquadFilter(); warm.type = "peaking"; warm.frequency.value = 210; warm.Q.value = 0.9; warm.gain.value = 1.5;
    var presence = ctx.createBiquadFilter(); presence.type = "peaking"; presence.frequency.value = 3200; presence.Q.value = 0.9; presence.gain.value = 2.2;
    var air = ctx.createBiquadFilter(); air.type = "highshelf"; air.frequency.value = 8500; air.gain.value = 1.8;
    var level = ctx.createDynamicsCompressor(); level.threshold.value = -22; level.knee.value = 18; level.ratio.value = 2.6; level.attack.value = 0.006; level.release.value = 0.18;
    var out = ctx.createGain(); out.gain.value = 1.12;
    low.connect(warm); warm.connect(presence); presence.connect(air); air.connect(level); level.connect(out); out.connect(analyser);
    polish = low;
    return polish;
  }
  function choice() {
    var v = {engine: "kokoro", id: "ps_core", speed: 0.95};
    try { Object.assign(v, JSON.parse(localStorage.getItem("portsmith-voice") || "{}")); } catch (e) {}
    return v;
  }
  function meter() {
    var samples = new Uint8Array(analyser.fftSize);
    (function tick() {
      analyser.getByteTimeDomainData(samples);
      var sum = 0;
      for (var i = 0; i < samples.length; i++) { var x = (samples[i] - 128) / 128; sum += x * x; }
      window.__upVoice.level = Math.min(1, Math.sqrt(sum / samples.length) * 4.2);
      raf = requestAnimationFrame(tick);
    })();
  }
  function silence() {
    token++;
    playing.forEach(function (n) { try { n.onended = null; n.stop(); } catch (e) {} });
    playing = [];
    cancelAnimationFrame(raf);
    window.__upVoice.level = 0; window.__upVoice.speaking = false;
  }
  /* The natural voice is optional (web_api/voice.py). An empty answer means that there is none
     here, so this page stops asking. Asking needs this session's key, like every other action. */
  var natural = true, key = "";
  async function clip(v, text) {
    for (var again = false; ; again = true) {
      if (!key) {
        var state = await fetch("/api/state", {cache: "no-store", signal: AbortSignal.timeout(30000)});
        key = (await state.json()).session_token || "";
      }
      var r = await fetch("/tts", {method: "POST", signal: AbortSignal.timeout(30000),
        headers: {"Content-Type": "application/json", "X-Mission-Control-Session": key},
        body: JSON.stringify({engine: v.engine, voice: v.id, speed: v.speed, text: text})});
      if (r.status === 403 && !again) { key = ""; continue; }  // Portsmith was started again: get its new key
      if (r.status === 204) natural = false;
      if (r.status !== 200) throw new Error("voice");
      return r.arrayBuffer();
    }
  }
  /* A voice starts its tone afresh in every recording, so sentences made one by one sound like a
     list. Sentences are joined into passages. The first is short, so that speech starts soon, and
     the next ones are made while it is heard. The voice itself pauses between sentences, and
     each recording ends with a little silence, so the pause added between passages is short. */
  function passages(text) {
    var found = [], now = "", sentence = "", from = 0;
    function enough() { return now.trim().length >= 50; }
    function end(pause) {
      if (now) found.push({text: now.trim(), pause: pause, from: from});
      from += now.length; now = "";
    }
    (text.match(/\S{1,200}\s*/g) || []).forEach(function (piece) {
      var word = piece.trim(), space = piece.slice(word.length);
      sentence += piece;
      var ended = /[.!?…]["”’)\]*_`]*$/.test(word) && !/^\W*(?:e\.g|i\.e|vs|etc|mr|mrs|dr|no|\d+)\.$/i.test(word);
      var long = sentence.length > 280 || sentence.length > 200 && /[,;:–—]$/.test(word);
      if (!(space && ended) && !/\n/.test(space) && !long) return;
      join();
      if (/\n\s*\n/.test(space) && enough()) end(0.22);
    });
    function join() {
      var room = [0, 260][found.length] ?? 300;
      if (enough() && now.length + sentence.length > room) end(/[,;:–—]\s*$/.test(now) ? 0.02 : 0.08);
      now += sentence; sentence = "";
    }
    join();
    /* A few words on their own sound abrupt, so they go with the passage before them. */
    var before = found[found.length - 1], few = now.trim();
    if (before && few && few.length < 50 && before.text.length + few.length < (found.length > 1 ? 340 : 160)) {
      before.text += (before.pause > 0.1 ? "\n\n" : " ") + few; now = "";
    }
    end(0);
    return found;
  }
  function fire(u, name) { try { if (typeof u["on" + name] === "function") u["on" + name]({type: name}); } catch (e) {} }

  async function speak(u) {
    if (!natural || u.plain) { try { real.speak(u); } catch (e) { fire(u, "error"); } return; }
    var mine = ++token, v = choice(), words = String(u.text).trim(), parts = passages(words), i = 0, at = 0, ended;
    try {
      ctx = ctx || new AudioContext();
      if (ctx.state === "suspended") await ctx.resume();
      if (!analyser) { analyser = ctx.createAnalyser(); analyser.fftSize = 512; analyser.connect(ctx.destination); }
      cancelAnimationFrame(raf); meter();
      window.__upVoice.speaking = true;
      fire(u, "start");
      for (; i < parts.length; i++) {
        var buffer = await ctx.decodeAudioData(await clip(v, parts[i].text));
        if (mine !== token) return;
        var node = ctx.createBufferSource(); node.buffer = buffer;
        node.connect(String(v.id).indexOf("ps_core") === 0 ? studio() : analyser);
        at = Math.max(at, ctx.currentTime + 0.03);
        ended = new Promise(function (done) { node.onended = done; });
        node.start(at); at += buffer.duration + parts[i].pause;
        playing.push(node);
        fire(u, "boundary");
      }
      await ended;
      if (mine !== token) return;
      cancelAnimationFrame(raf);
      window.__upVoice.level = 0; window.__upVoice.speaking = false;
      fire(u, "end");
    } catch (e) {
      if (mine !== token) return;
      /* What is ready is heard to its end. Then the chat gives the rest to the browser's voice. */
      await ended;
      if (mine !== token) return;
      silence();
      if (u.onunspoken) return u.onunspoken({rest: i < parts.length ? words.slice(parts[i].from) : ""});
      try { real.speak(u); } catch (e2) { fire(u, "error"); }  // fall back to the browser voice
    }
  }
  var shim = {
    getVoices: function () { return real.getVoices(); },
    speak: function (u) { speak(u); },
    cancel: function () { silence(); try { real.cancel(); } catch (e) {} },
    pause: function () {}, resume: function () {},
    addEventListener: function () {}, removeEventListener: function () {},
    get natural() { return natural; },
    get speaking() { return window.__upVoice.speaking; }, pending: false, paused: false
  };
  try { Object.defineProperty(window, "speechSynthesis", {configurable: true, get: function () { return shim; }}); } catch (e) {}
})();
