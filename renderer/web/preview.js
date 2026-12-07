/*
 * Browser preview controls. Active only with ?preview=1.
 *
 * This is the only code that uses the real clock (to play in real time).
 * It just calls Quiz.renderFrame(t), so what you see here is exactly what
 * render.py will capture.
 *
 * Keys: Space = play/pause, Left/Right = -/+ 1 s, Home/End = start/end,
 *       PageUp/PageDown = previous/next scene.
 */
(function () {
  "use strict";

  const params = new URLSearchParams(location.search);
  if (!params.has("preview")) return;

  const $ = (id) => document.getElementById(id);
  const stage = $("stage");
  const bar = $("preview-bar");
  const playBtn = $("pv-play");
  const scrub = $("pv-scrub");
  const timeLabel = $("pv-time");
  const orientationSelect = $("pv-orientation");

  document.body.classList.add("preview");
  bar.hidden = false;
  document.title = "Quiz preview";

  let t = 0;
  let playing = false;
  let lastNow = null;

  const fmt = (s) => {
    const m = Math.floor(s / 60);
    return `${m}:${(s - m * 60).toFixed(1).padStart(4, "0")}`;
  };

  function fitStageToWindow() {
    const w = stage.offsetWidth;
    const h = stage.offsetHeight;
    const availH = window.innerHeight - bar.offsetHeight;
    const scale = Math.min(window.innerWidth / w, availH / h);
    stage.style.transform = `scale(${scale})`;
    stage.style.left = `${(window.innerWidth - w * scale) / 2}px`;
    stage.style.top = `${(availH - h * scale) / 2}px`;
  }

  function show(newT) {
    t = Math.max(0, Math.min(Quiz.duration, newT));
    Quiz.renderFrame(t);
    scrub.value = String(t);
    timeLabel.textContent = `${fmt(t)} / ${fmt(Quiz.duration)}`;
  }

  function setPlaying(on) {
    if (on && t >= Quiz.duration) t = 0;
    playing = on;
    lastNow = null;
    playBtn.innerHTML = on ? "&#10074;&#10074;" : "&#9654;";
  }

  function tick(now) {
    if (playing) {
      if (lastNow !== null) {
        const next = t + (now - lastNow) / 1000;
        if (next >= Quiz.duration) setPlaying(false);
        show(next);
      }
      lastNow = now;
    }
    requestAnimationFrame(tick);
  }

  function sceneStarts() {
    const tl = Quiz.timeline;
    return [0, ...tl.questions.map((q) => q.start), tl.outroStart];
  }

  function jump(direction) {
    const starts = sceneStarts();
    const target = direction > 0
      ? starts.find((s) => s > t + 0.01)
      : [...starts].reverse().find((s) => s < t - 0.25);
    show(target === undefined ? (direction > 0 ? Quiz.duration : 0) : target);
  }

  playBtn.addEventListener("click", () => setPlaying(!playing));
  $("pv-prev").addEventListener("click", () => jump(-1));
  $("pv-next").addEventListener("click", () => jump(1));
  scrub.addEventListener("input", () => { setPlaying(false); show(Number(scrub.value)); });

  orientationSelect.value = Quiz.orientation;
  orientationSelect.addEventListener("change", () => {
    params.set("orientation", orientationSelect.value);
    location.search = params.toString();
  });

  document.addEventListener("keydown", (e) => {
    const keys = {
      " ": () => setPlaying(!playing),
      ArrowLeft: () => show(t - 1),
      ArrowRight: () => show(t + 1),
      Home: () => show(0),
      End: () => show(Quiz.duration),
      PageUp: () => jump(-1),
      PageDown: () => jump(1),
    };
    if (keys[e.key] && e.target.tagName !== "SELECT") {
      e.preventDefault();
      keys[e.key]();
    }
  });

  window.addEventListener("resize", fitStageToWindow);

  Quiz.whenReady().then(() => {
    scrub.max = String(Quiz.duration);
    fitStageToWindow();
    show(0);
    requestAnimationFrame(tick);
  });
})();
