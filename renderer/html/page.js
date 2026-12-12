/*
 * Interactive quiz page (built into one HTML file by renderer/html_quiz.py).
 *
 * Flow: start -> one question at a time -> score -> optional review.
 *   - Each question has a countdown (data.countdownSeconds, 10 s on the site); running out counts
 *     as wrong. ?countdown=N in the page address overrides it for that visit (3 to 60 s).
 *   - Answer choices are shuffled on every attempt; questions keep their written order.
 *   - Keys: 1-4 or A-D answer, Enter / Space goes on, M mutes. Arrow keys / a TV remote's D-pad
 *     move between the buttons and OK presses one (remote.js, which also handles ?tv=1).
 *   - Watch mode (the Watch button, or ?watch=1 to start straight away): hands-free, like the
 *     videos. Each countdown runs out, the answer is shown for WATCH_REVEAL seconds, then the next
 *     question comes up by itself. Nothing is scored.
 * The countdown only advances while the page is visible, so switching tabs pauses it.
 *
 * window.QuizPage exposes the state for the automated tests.
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const data = JSON.parse($("quiz-data").textContent);
  const questions = data.questions;
  const total = questions.length;
  const COUNTDOWN_MIN = 3, COUNTDOWN_MAX = 60; // same range as settings.countdownSeconds
  const COUNTDOWN = countdownFromAddress() || data.countdownSeconds;

  // ?countdown=N (whole seconds, COUNTDOWN_MIN..COUNTDOWN_MAX); anything else is ignored.
  function countdownFromAddress() {
    let raw = null;
    try { raw = new URLSearchParams(window.location.search).get("countdown"); } catch (e) { return 0; }
    if (raw === null || !/^\s*\d+\s*$/.test(raw)) return 0;
    const n = Number(raw);
    return n >= COUNTDOWN_MIN && n <= COUNTDOWN_MAX ? n : 0;
  }
  const WATCH_REVEAL = 4; // seconds the answer stays up in watch mode before moving on
  const TV = !!(window.QuizRemote && window.QuizRemote.tv);
  const WATCH_ON_LOAD = (function () {
    try { return new URLSearchParams(window.location.search).get("watch") === "1"; } catch (e) { return false; }
  })();
  const RING = 2 * Math.PI * 52; // matches r="52" in the timer's SVG
  const LETTERS = "ABCD";
  const MUTE_KEY = "quiz-games:muted";

  const screens = ["start", "question", "end", "review"].map($);
  const el = {
    counter: $("counter"),
    scoreNow: $("score-now"),
    timer: $("timer"),
    timerNum: $("timer-num"),
    ring: document.querySelector("#timer .progress"),
    image: $("q-image"),
    qText: $("q-text"),
    choices: $("choices"),
    after: $("after"),
    verdict: $("verdict"),
    source: $("source"),
    citation: $("citation"),
    next: $("next-btn"),
    mute: $("mute-btn"),
  };
  el.ring.style.strokeDasharray = String(RING);

  // ----- static text -------------------------------------------------------------

  // Logo: logo.png beside this page, shown only once it has loaded (missing -> stays hidden).
  if (data.logo) {
    document.querySelectorAll(".brand-logo").forEach((img) => {
      img.addEventListener("load", () => { img.hidden = false; });
      img.src = data.logo;
    });
  }
  // Score screen: on to the quiz's group page (or the site's home page).
  if (data.more) {
    $("more-link").textContent = data.more.label;
    $("more-link").href = data.more.href;
    $("more-link").hidden = false;
    if (window.QuizRemote) window.QuizRemote.keepTvInLinks($("end"));
  }
  if (data.credit) { $("credit").textContent = data.credit; $("credit").hidden = false; }
  $("start-title").textContent = data.title;
  if (data.subtitle) { $("start-subtitle").textContent = data.subtitle; $("start-subtitle").hidden = false; }
  if (data.attribution) { $("start-attribution").textContent = data.attribution; $("start-attribution").hidden = false; }
  $("start-info").textContent =
    `${total} ${total === 1 ? "question" : "questions"} · ${COUNTDOWN} seconds each`;

  // ----- state ---------------------------------------------------------------------

  let state = null; // { index, order: [[shown->original]], answers: [original index | -1 timeout], watch }
  let elapsed = 0;  // seconds spent on the current question
  let held = 0;     // watch mode: seconds the current answer has been shown
  let lastFrame = null;
  let rafId = null;
  let answered = false;
  let lastTick = 0;

  function shuffled(n) {
    const a = Array.from({ length: n }, (_, i) => i);
    for (let i = n - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [a[i], a[j]] = [a[j], a[i]];
    }
    return a;
  }

  function show(name) {
    screens.forEach((s) => { s.hidden = s.id !== name; });
    window.scrollTo(0, 0);
  }

  function score() {
    return state.answers.filter((a, i) => a === questions[i].correctIndex).length;
  }

  // ----- sound (synthesised, like renderer/audio.py) ----------------------------------

  let muted = false;
  try { muted = localStorage.getItem(MUTE_KEY) === "1"; } catch (e) { /* storage blocked: default on */ }
  let audio = null;

  function setMuted(value) {
    muted = value;
    el.mute.setAttribute("aria-pressed", String(muted));
    el.mute.title = muted ? "Sound off (M to unmute)" : "Sound on (M to mute)";
    try { localStorage.setItem(MUTE_KEY, muted ? "1" : "0"); } catch (e) { /* ignore */ }
  }

  function ensureAudio() {
    // Browsers only allow sound after a click, so this runs from the Start button.
    if (audio) return audio;
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return null;
    try { audio = new Ctx(); } catch (e) { audio = null; }
    return audio;
  }

  // Sum of sine partials [freq Hz, amplitude] with an exponential fade, starting `delay` s from now.
  function tone(partials, seconds, decay, delay, type) {
    if (muted || !audio) return;
    const t0 = audio.currentTime + (delay || 0);
    const gain = audio.createGain();
    gain.gain.setValueAtTime(0, t0);
    gain.gain.linearRampToValueAtTime(1, t0 + 0.002);
    gain.gain.setTargetAtTime(0, t0 + 0.002, decay);
    gain.connect(audio.destination);
    partials.forEach(([freq, amp]) => {
      const osc = audio.createOscillator();
      const g = audio.createGain();
      osc.type = type || "sine";
      osc.frequency.value = freq;
      g.gain.value = amp;
      osc.connect(g).connect(gain);
      osc.start(t0);
      osc.stop(t0 + seconds);
    });
  }

  const sounds = {
    tick: () => tone([[1800, 0.35], [3600, 0.12], [900, 0.10]], 0.06, 0.012),
    correct: () => [1046.5, 1318.5, 1568.0, 2093.0].forEach((f, k) =>
      tone([[f, 0.22], [f * 2, 0.05]], 0.9 - k * 0.07, 0.25, k * 0.07)),
    wrong: () => [[311.1, 0], [233.1, 0.16]].forEach(([f, d]) =>
      tone([[f, 0.18], [f * 1.5, 0.04]], 0.45, 0.12, d, "triangle")),
  };
  function play(name) { try { sounds[name](); } catch (e) { /* sound is optional */ } }

  // ----- quiz flow -----------------------------------------------------------------------

  function startQuiz(watch) {
    const ctx = ensureAudio();
    if (ctx && ctx.state === "suspended") ctx.resume();
    state = { index: 0, order: questions.map((q) => shuffled(q.choices.length)), answers: [], watch: !!watch };
    show("question");
    showQuestion();
  }

  function showQuestion() {
    const i = state.index;
    const q = questions[i];
    answered = false;
    el.counter.innerHTML = "";
    const b = document.createElement("b");
    b.textContent = String(i + 1);
    el.counter.append("Question ", b, ` / ${total}`);
    updateScoreNow();

    el.qText.textContent = q.question;
    if (q.image) { el.image.src = q.image; el.image.hidden = false; }
    else { el.image.removeAttribute("src"); el.image.hidden = true; }

    el.choices.innerHTML = "";
    state.order[i].forEach((original, shown) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "choice";
      btn.dataset.index = String(original);
      const letter = document.createElement("span");
      letter.className = "letter";
      letter.textContent = LETTERS[shown];
      const text = document.createElement("span");
      text.textContent = q.choices[original];
      btn.append(letter, text);
      btn.addEventListener("click", () => answer(original));
      btn.disabled = state.watch; // watching: nobody answers
      el.choices.append(btn);
    });

    el.after.hidden = true;
    el.timer.hidden = false;
    elapsed = 0;
    lastTick = 0;
    drawTimer();
    lastFrame = null;
    cancelAnimationFrame(rafId);
    rafId = requestAnimationFrame(frame);
    // Nothing is focused, so a stray Enter can't pick an answer; keys 1-4 / A-D answer.
    if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();
  }

  function updateScoreNow() {
    el.scoreNow.innerHTML = "";
    if (state.watch) { el.scoreNow.textContent = "Watching"; return; }
    const b = document.createElement("b");
    b.textContent = String(score());
    el.scoreNow.append("Score ", b);
  }

  function frame(now) {
    // A long gap means the tab was hidden; don't count that time against the player.
    const dt = lastFrame === null ? 0 : Math.min((now - lastFrame) / 1000, 0.25);
    lastFrame = now;
    if (answered) {
      // Only watch mode keeps the clock going after the reveal: on to the next question.
      if (!state.watch) return;
      held += dt;
      if (held >= WATCH_REVEAL) { next(); return; }
      rafId = requestAnimationFrame(frame);
      return;
    }
    elapsed += dt;
    const second = Math.floor(elapsed);
    if (second > lastTick && elapsed < COUNTDOWN) { lastTick = second; play("tick"); }
    if (elapsed >= COUNTDOWN) { elapsed = COUNTDOWN; drawTimer(); answer(-1); return; }
    drawTimer();
    rafId = requestAnimationFrame(frame);
  }

  function drawTimer() {
    const remaining = Math.max(0, COUNTDOWN - elapsed);
    el.ring.style.strokeDashoffset = String(RING * (1 - remaining / COUNTDOWN));
    el.timerNum.textContent = String(Math.ceil(remaining - 1e-9));
    el.timer.classList.toggle("urgent", remaining <= 3);
  }

  function answer(original) {
    if (answered) return;
    if (state.watch && original !== -1) return; // watching: only the countdown reveals the answer
    answered = true;
    cancelAnimationFrame(rafId);
    const i = state.index;
    const q = questions[i];
    if (!state.watch) state.answers[i] = original;
    const right = original === q.correctIndex;

    el.choices.querySelectorAll(".choice").forEach((btn) => {
      const idx = Number(btn.dataset.index);
      btn.disabled = true;
      btn.classList.toggle("correct", idx === q.correctIndex);
      btn.classList.toggle("wrong", idx === original && !right);
      btn.classList.toggle("dim", idx !== q.correctIndex && idx !== original);
    });
    if (state.watch) {
      el.verdict.textContent = `Answer: ${LETTERS[state.order[i].indexOf(q.correctIndex)]}`;
      el.verdict.className = "good";
    } else {
      el.verdict.textContent = right ? "Correct!" : original === -1 ? "Time's up!" : "Not quite";
      el.verdict.className = right ? "good" : "bad";
    }
    // A TV can't usefully open a web page from here, so TV mode leaves the link out.
    if (q.source && !TV) { el.source.href = q.source; el.source.hidden = false; }
    else { el.source.hidden = true; }
    // No web link: say where the answer can be checked, as plain text.
    el.citation.textContent = (q.source && !TV) || !q.citation ? "" : `Source: ${q.citation}`;
    el.citation.hidden = !el.citation.textContent;
    el.next.textContent = i + 1 < total ? "Next question" : "See your score";
    el.after.hidden = false;
    updateScoreNow();
    play(state.watch || right ? "correct" : "wrong");
    el.next.focus({ preventScroll: true });
    el.after.scrollIntoView({ block: "nearest" });
    if (state.watch) { held = 0; rafId = requestAnimationFrame(frame); }
  }

  function next() {
    if (!answered) return;
    if (state.index + 1 < total) {
      state.index += 1;
      showQuestion();
    } else {
      showEnd();
    }
  }

  function showEnd() {
    cancelAnimationFrame(rafId);
    const watched = state.watch;
    document.querySelector("#end .eyebrow").textContent = watched ? "Quiz complete" : "Your score";
    $("final-score").hidden = watched;
    $("final-percent").hidden = watched;
    $("review-btn").hidden = watched;
    $("watch-again-btn").hidden = !watched;
    $("again-btn").textContent = watched ? "Play it yourself" : "Try again";
    if (watched) {
      $("final-message").textContent = `That was all ${total} ${total === 1 ? "question" : "questions"}. Play it yourself to get a score!`;
      show("end");
      $("again-btn").focus({ preventScroll: true });
      return;
    }
    const s = score();
    const pct = Math.round((100 * s) / total);
    const big = $("final-score");
    big.innerHTML = "";
    const of = document.createElement("span");
    of.textContent = ` / ${total}`;
    big.append(String(s), of);
    $("final-percent").textContent = `${pct}% correct`;
    $("final-message").textContent =
      pct === 100 ? "Perfect score!" : pct >= 80 ? "Excellent!" : pct >= 60 ? "Well done!" :
      pct >= 40 ? "Good effort. Try again to beat it!" : "Keep practising and try again!";
    show("end");
    $("again-btn").focus({ preventScroll: true });
  }

  function showReview() {
    $("review-score").textContent = `Score ${score()} / ${total}`;
    const list = $("review-list");
    list.innerHTML = "";
    questions.forEach((q, i) => {
      const picked = state.answers[i];
      const right = picked === q.correctIndex;
      const li = document.createElement("li");
      li.className = "r-item";
      const h = document.createElement("h3");
      const num = document.createElement("span");
      num.className = "r-num";
      num.textContent = `${i + 1}.`;
      const tag = document.createElement("span");
      tag.className = "r-tag " + (right ? "good" : "bad");
      tag.textContent = right ? "Correct" : picked === -1 ? "Time ran out" : "Wrong";
      h.append(num, q.question, tag);
      const ul = document.createElement("ul");
      ul.className = "r-choices";
      state.order[i].forEach((original, shown) => {
        const c = document.createElement("li");
        c.textContent = `${LETTERS[shown]}. ${q.choices[original]}`;
        if (original === q.correctIndex) c.className = "correct";
        else if (original === picked) c.className = "wrong";
        ul.append(c);
      });
      li.append(h, ul);
      if (q.source && !TV) {
        const a = document.createElement("a");
        a.className = "r-note";
        a.href = q.source;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.textContent = "Source";
        li.append(a);
      } else if (q.citation) {
        const p = document.createElement("p");
        p.className = "r-note";
        p.textContent = `Source: ${q.citation}`;
        li.append(p);
      }
      list.append(li);
    });
    show("review");
  }

  // ----- controls -------------------------------------------------------------------------

  $("start-btn").addEventListener("click", () => startQuiz(false));
  $("watch-btn").addEventListener("click", () => startQuiz(true));
  $("watch-again-btn").addEventListener("click", () => startQuiz(true));
  el.next.addEventListener("click", next);
  $("again-btn").addEventListener("click", () => startQuiz(false));
  $("review-again-btn").addEventListener("click", () => startQuiz(false));
  $("review-btn").addEventListener("click", showReview);
  $("review-back-btn").addEventListener("click", () => show("end"));
  el.mute.addEventListener("click", () => { ensureAudio(); setMuted(!muted); });
  setMuted(muted);

  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const key = e.key.toLowerCase();
    if (key === "m") { ensureAudio(); setMuted(!muted); return; }
    if ($("question").hidden || !state) return;
    if (!answered) {
      if (state.watch) return;
      let shown = "1234".indexOf(key);
      if (shown < 0) shown = "abcd".indexOf(key);
      const order = state.order[state.index];
      if (shown >= 0 && shown < order.length) { e.preventDefault(); answer(order[shown]); }
    } else if ((key === "enter" || key === " ") &&
               (document.activeElement === el.next || !document.activeElement || document.activeElement === document.body)) {
      // Enter goes on, unless the remote has moved to another button (then OK presses that one).
      e.preventDefault();
      next();
    }
  });

  // Sound can only start after a click or key press; ?watch=1 starts before either, so the first one turns it on.
  function wakeAudio() {
    const ctx = ensureAudio();
    if (ctx && ctx.state === "suspended") ctx.resume();
  }
  document.addEventListener("keydown", wakeAudio, { once: true });
  document.addEventListener("pointerdown", wakeAudio, { once: true });

  if (WATCH_ON_LOAD) startQuiz(true);
  else if (TV) $("start-btn").focus({ preventScroll: true }); // the remote starts on Play

  window.QuizPage = {
    get state() { return state; },
    get elapsed() { return elapsed; },
    get muted() { return muted; },
    score: () => (state ? score() : 0),
    data,
  };
})();
