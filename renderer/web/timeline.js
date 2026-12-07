/*
 * Quiz timeline: the ONLY place that decides when things happen in the video.
 *
 * render.py reads duration and sound events from here (via the page) and never
 * recalculates them, so the video and the audio can't drift apart.
 *
 * Layout of a video (seconds):
 *   intro (3) | question 1 | question 2 | ... | outro (3)
 * Each question:
 *   fade-in (0.5) | countdown (countdownSeconds, default 10) | reveal (3) | fade-out (0.5)
 */
(function (global) {
  "use strict";

  const INTRO = 3;
  const FADE_IN = 0.5;
  const REVEAL = 3;
  const FADE_OUT = 0.5;
  const OUTRO = 3;
  const DEFAULT_COUNTDOWN = 10;

  function build(quiz) {
    const countdown =
      (quiz.settings && quiz.settings.countdownSeconds) || DEFAULT_COUNTDOWN;
    const perQuestion = FADE_IN + countdown + REVEAL + FADE_OUT;

    const questions = quiz.questions.map((q, index) => {
      const start = INTRO + index * perQuestion;
      const countdownStart = start + FADE_IN;
      const revealAt = countdownStart + countdown;
      const fadeOutAt = revealAt + REVEAL;
      return { index, start, countdownStart, revealAt, fadeOutAt, end: start + perQuestion };
    });

    const outroStart = INTRO + questions.length * perQuestion;
    const duration = outroStart + OUTRO;

    // Sound cues: one tick per countdown second, one sting at each reveal.
    const events = [];
    for (const q of questions) {
      for (let k = 0; k < countdown; k++) {
        events.push({ type: "tick", time: q.countdownStart + k, question: q.index });
      }
      events.push({ type: "reveal", time: q.revealAt, question: q.index });
    }

    // What is on screen at time t? Pure function of t.
    function sceneAt(t) {
      t = Math.max(0, Math.min(duration, t));
      if (t < INTRO) return { kind: "intro", local: t };
      if (t >= outroStart) return { kind: "outro", local: t - outroStart };

      const index = Math.min(Math.floor((t - INTRO) / perQuestion), questions.length - 1);
      const q = questions[index];
      let phase, remaining;
      if (t < q.countdownStart) {
        phase = "fadein";
        remaining = countdown;
      } else if (t < q.revealAt) {
        phase = "countdown";
        remaining = q.revealAt - t;
      } else if (t < q.fadeOutAt) {
        phase = "reveal";
        remaining = 0;
      } else {
        phase = "fadeout";
        remaining = 0;
      }
      return { kind: "question", index, phase, remaining, local: t - q.start, timing: q };
    }

    return { countdown, perQuestion, duration, introEnd: INTRO, outroStart, questions, events, sceneAt };
  }

  global.QuizTimeline = { build, INTRO, FADE_IN, REVEAL, FADE_OUT, OUTRO, DEFAULT_COUNTDOWN };
})(window);
