/*
 * Quiz page: draws any instant of the quiz video from a time value.
 *
 *   Quiz.load(quizData, orientation)  -> Promise<{duration, events}>
 *   Quiz.renderFrame(t)               -> draws the frame at t seconds
 *
 * renderFrame is a pure function of t: it never reads the wall clock and sets
 * every visual property on every call, so frames can be captured in any order
 * and always come out identical.
 *
 * URL parameters:
 *   ?quiz=/library/quizzes/<ID>/quiz.json   load this quiz automatically
 *   &logo=/library/brand/logo.png           optional logo (none if absent)
 *   &orientation=horizontal|vertical  frame size (default horizontal)
 *   &preview=1                        show playback controls (preview.js)
 */
(function (global) {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const params = new URLSearchParams(location.search);

  // Font sizes in px: [largest, smallest]. Text shrinks until it fits.
  const SIZES = {
    horizontal: { question: [76, 34], choice: [48, 24] },
    vertical: { question: [84, 38], choice: [54, 26] },
  };
  const RING_CIRCUMFERENCE = 2 * Math.PI * 52; // matches r="52" in index.html
  const LOGO_OPACITY = 0.85; // corner logo: a watermark, not competing with the answers

  const stage = $("stage");
  const el = {
    intro: $("intro"),
    introTitle: $("intro-title"),
    introSubtitle: $("intro-subtitle"),
    introCount: $("intro-count"),
    question: $("question"),
    counter: $("counter"),
    timer: $("timer"),
    timerNum: $("timer-num"),
    ring: document.querySelector("#timer .progress"),
    image: $("q-image"),
    qBox: $("q-text-box"),
    qText: $("q-text"),
    tiles: Array.from(document.querySelectorAll("#choices li")),
    outro: $("outro"),
    outroSub: $("outro-sub"),
    logo: $("logo"),
    logos: Array.from(document.querySelectorAll("#stage .brand-logo")),
    error: $("error"),
  };
  el.labels = el.tiles.map((li) => li.querySelector(".label"));
  el.texts = el.tiles.map((li) => li.querySelector(".text"));
  el.ring.style.strokeDasharray = String(RING_CIRCUMFERENCE);

  // Optional logo (?logo=): shown on the intro/outro cards and in the corner.
  const logoUrl = params.get("logo");
  if (logoUrl) {
    el.logos.forEach((img) => { img.src = logoUrl; img.hidden = false; });
  } else {
    el.logos = [];
  }

  let quiz = null;
  let timeline = null;
  let orientation = "horizontal";
  let fitted = []; // per question: { question: px, choice: px }
  let shownIndex = -1;

  const clamp01 = (x) => Math.max(0, Math.min(1, x));
  const easeOut = (x) => 1 - Math.pow(1 - clamp01(x), 3);

  function setOrientation(value) {
    orientation = value === "vertical" ? "vertical" : "horizontal";
    stage.className = orientation;
  }

  function showError(message) {
    el.error.textContent = message;
    el.error.hidden = false;
    console.error(message);
  }

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error("Could not load image: " + src));
      img.src = src;
    });
  }

  // ----- putting a question on the stage ----------------------------------

  function setQuestionContent(i) {
    const q = quiz.questions[i];
    const total = quiz.questions.length;
    el.counter.innerHTML = "";
    el.counter.append("Question ");
    const b = document.createElement("b");
    b.textContent = String(i + 1);
    el.counter.append(b, " / " + total);

    el.qText.textContent = q.question;
    if (q.image) {
      el.image.src = q.image;
      el.image.hidden = false;
    } else {
      el.image.removeAttribute("src");
      el.image.hidden = true;
    }
    q.choices.forEach((c, j) => { el.labels[j].textContent = c; });

    if (fitted[i]) applySizes(fitted[i]);
  }

  function applySizes(sizes) {
    el.qText.style.fontSize = sizes.question + "px";
    el.labels.forEach((l) => { l.style.fontSize = sizes.choice + "px"; });
  }

  // ----- text fitting (runs once per question at load) --------------------

  function questionFits() {
    return el.qText.offsetHeight <= el.qBox.clientHeight &&
           el.qText.scrollWidth <= el.qText.clientWidth;
  }

  function choiceFits(j) {
    const label = el.labels[j];
    const box = el.texts[j];
    return label.offsetHeight <= box.clientHeight && label.offsetWidth <= box.clientWidth;
  }

  function largestFitting(apply, fits, [max, min]) {
    for (let px = max; px > min; px -= 2) {
      apply(px);
      if (fits()) return px;
    }
    apply(min);
    return min;
  }

  function fitQuestion(i) {
    setQuestionContent(i);
    const range = SIZES[orientation];
    const question = largestFitting(
      (px) => { el.qText.style.fontSize = px + "px"; },
      questionFits,
      range.question
    );
    // One size for all four choices so the tiles look consistent.
    const choice = largestFitting(
      (px) => el.labels.forEach((l) => { l.style.fontSize = px + "px"; }),
      () => el.labels.every((_, j) => choiceFits(j)),
      range.choice
    );
    return { question, choice };
  }

  // ----- loading -----------------------------------------------------------

  async function load(data, newOrientation) {
    el.error.hidden = true;
    quiz = data;
    setOrientation(newOrientation || orientation);
    timeline = global.QuizTimeline.build(quiz);

    el.introTitle.textContent = quiz.title;
    // Optional subtitle: shown under the title on the intro card only.
    el.introSubtitle.textContent = quiz.subtitle || "";
    el.introSubtitle.hidden = !quiz.subtitle;
    const n = quiz.questions.length;
    el.introCount.textContent = n + (n === 1 ? " question" : " questions");
    el.outroSub.textContent = quiz.title;

    // Fonts and images must be ready before measuring text or capturing frames.
    // Load both bundled fonts up front; the fallback is otherwise fetched lazily,
    // which could change text measurements or the first captured frames.
    await Promise.all([
      document.fonts.load('800 80px "Montserrat"'),
      document.fonts.load('800 80px "Noto Sans"', "αΩ⁺"),
    ]);
    await document.fonts.ready;
    await Promise.all(el.logos.map((img) => img.decode().catch(() => {
      throw new Error("Could not load the logo: " + img.getAttribute("src"));
    })));
    await Promise.all(quiz.questions.filter((q) => q.image).map((q) => loadImage(q.image)));

    fitted = [];
    fitted = quiz.questions.map((_, i) => fitQuestion(i));
    shownIndex = -1;
    renderFrame(0);
    return { duration: timeline.duration, events: timeline.events };
  }

  // ----- drawing one frame ---------------------------------------------------

  function renderFrame(t) {
    if (!timeline) return;
    const s = timeline.sceneAt(t);

    // Intro: fade in over 0.5 s, fade out over the last 0.5 s, title slides up.
    if (s.kind === "intro") {
      const end = timeline.introEnd;
      el.intro.style.opacity = String(Math.min(clamp01(s.local / 0.5), clamp01((end - s.local) / 0.5)));
      const slide = `translateY(${(1 - easeOut(s.local / 0.8)) * 40}px)`;
      el.introTitle.style.transform = slide;
      el.introSubtitle.style.transform = slide;
    } else {
      el.intro.style.opacity = "0";
    }

    // Outro: fade in.
    const outroOpacity = s.kind === "outro" ? clamp01(s.local / 0.5) : 0;
    el.outro.style.opacity = String(outroOpacity);

    // Corner logo: hidden on the intro and outro cards (they show it large), fades in
    // with the first question, stays on between questions, fades out as the outro fades in.
    let logo = 0;
    if (s.kind === "outro") logo = 1 - outroOpacity;
    if (s.kind === "question") {
      logo = s.index === 0 && s.phase === "fadein" ? easeOut(s.local / global.QuizTimeline.FADE_IN) : 1;
    }
    el.logo.style.opacity = String(LOGO_OPACITY * logo);

    if (s.kind !== "question") {
      el.question.style.opacity = "0";
      return;
    }

    if (s.index !== shownIndex) {
      setQuestionContent(s.index);
      shownIndex = s.index;
    }
    const q = quiz.questions[s.index];
    const tm = s.timing;

    // Whole question card fades in / out.
    let opacity = 1;
    if (s.phase === "fadein") opacity = easeOut(s.local / global.QuizTimeline.FADE_IN);
    if (s.phase === "fadeout") opacity = 1 - clamp01((t - tm.fadeOutAt) / global.QuizTimeline.FADE_OUT);
    el.question.style.opacity = String(opacity);

    // Countdown ring and number.
    const fraction = s.remaining / timeline.countdown;
    el.ring.style.strokeDashoffset = String(RING_CIRCUMFERENCE * (1 - fraction));
    if (s.phase === "countdown") {
      el.timerNum.textContent = String(Math.ceil(s.remaining - 1e-9));
    } else if (s.phase === "fadein") {
      el.timerNum.textContent = String(timeline.countdown);
    } else {
      el.timerNum.textContent = "";
    }
    el.timer.classList.toggle("urgent", s.phase === "countdown" && s.remaining <= 3);

    // Reveal: correct tile turns yellow with a small pop; others dim.
    const revealed = s.phase === "reveal" || s.phase === "fadeout";
    const pop = revealed ? 1 + 0.05 * easeOut((t - tm.revealAt) / 0.3) : 1;
    el.tiles.forEach((li, j) => {
      const correct = revealed && j === q.correctIndex;
      li.classList.toggle("correct", correct);
      li.classList.toggle("dim", revealed && !correct);
      li.style.transform = correct ? `scale(${pop})` : "none";
    });
  }

  // ----- checks used by tests --------------------------------------------------

  function fits() {
    return { question: questionFits(), choices: el.labels.map((_, j) => choiceFits(j)) };
  }

  // ----- automatic loading from ?quiz= ---------------------------------------------

  setOrientation(params.get("orientation"));
  let ready = Promise.resolve(null);
  const quizUrl = params.get("quiz");
  if (quizUrl) {
    ready = fetch(quizUrl)
      .then((r) => {
        if (!r.ok) throw new Error(`Could not load quiz ${quizUrl} (HTTP ${r.status})`);
        return r.json();
      })
      .then((data) => {
        // A relative image path is relative to the quiz file (e.g. an image beside quiz.json).
        const base = new URL(quizUrl, location.href);
        (data.questions || []).forEach((q) => { if (q.image) q.image = new URL(q.image, base).href; });
        return load(data);
      })
      .catch((err) => { showError(err.message); throw err; });
  }

  global.Quiz = {
    load,
    renderFrame,
    whenReady: () => ready,
    get duration() { return timeline ? timeline.duration : 0; },
    get events() { return timeline ? timeline.events : []; },
    get timeline() { return timeline; },
    get orientation() { return orientation; },
    debug: { fits, sizes: () => fitted.slice() },
  };
})(window);
