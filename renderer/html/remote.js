/*
 * TV remote support, shared by the quiz pages and the site's list pages (issue #63).
 * Built into each page by renderer/html_quiz.py and renderer/site_index.py, before the page's own script.
 *
 *   - Arrow keys (a TV remote's D-pad) move the focus to the nearest button or link in that
 *     direction; OK / Enter then presses it (the browser does that part). Works on every device.
 *     With nothing focused, the first arrow press focuses the first button or link on screen.
 *     A target far off screen (e.g. the buttons below a long review list) scrolls the page
 *     part of the way instead of jumping, so everything in between can still be read.
 *   - ?tv=1 in the page address turns on TV mode: the <html> element gets class "tv" (10-foot
 *     layout in the page's CSS), and links to other pages of the site keep ?tv=1.
 *
 * window.QuizRemote = { tv, move(direction) } for the page script and the automated tests.
 */
(function () {
  "use strict";

  const tv = (function () {
    try { return new URLSearchParams(window.location.search).get("tv") === "1"; } catch (e) { return false; }
  })();
  if (tv) document.documentElement.classList.add("tv");

  // Links within the site (relative, no scheme) carry ?tv=1 so TV mode survives moving between pages.
  function keepTvInLinks(root) {
    if (!tv) return;
    (root || document).querySelectorAll("a[href]").forEach((a) => {
      const href = a.getAttribute("href");
      if (!href || href.startsWith("#") || /^[a-z][a-z0-9+.-]*:/i.test(href) || href.startsWith("//")) return;
      if (/[?&]tv=1(&|#|$)/.test(href)) return;
      const hash = href.indexOf("#");
      const path = hash < 0 ? href : href.slice(0, hash);
      const frag = hash < 0 ? "" : href.slice(hash);
      a.setAttribute("href", path + (path.includes("?") ? "&" : "?") + "tv=1" + frag);
    });
  }

  const FOCUSABLE = "a[href], button, [tabindex]:not([tabindex='-1'])";

  function visible(el) {
    if (el.disabled || el.getClientRects().length === 0) return false;
    const style = getComputedStyle(el);
    return style.visibility !== "hidden" && style.display !== "none";
  }

  function targets() {
    return Array.from(document.querySelectorAll(FOCUSABLE)).filter(visible);
  }

  const DIRS = {
    ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right",
    Up: "up", Down: "down", Left: "left", Right: "right", // older browsers' key names
  };

  // Score a candidate: distance along the direction, plus a heavy penalty for being off to the side.
  function score(from, to, dir) {
    const fx = (from.left + from.right) / 2, fy = (from.top + from.bottom) / 2;
    const tx = (to.left + to.right) / 2, ty = (to.top + to.bottom) / 2;
    let ahead, gap, side;
    if (dir === "down" || dir === "up") {
      ahead = dir === "down" ? ty - fy : fy - ty;
      gap = dir === "down" ? to.top - from.bottom : from.top - to.bottom;
      side = Math.max(0, Math.abs(tx - fx) - (from.width + to.width) / 2);
      side += Math.abs(tx - fx) * 0.1;
    } else {
      ahead = dir === "right" ? tx - fx : fx - tx;
      gap = dir === "right" ? to.left - from.right : from.left - to.right;
      side = Math.max(0, Math.abs(ty - fy) - (from.height + to.height) / 2);
      side += Math.abs(ty - fy) * 0.1;
    }
    if (ahead <= 1) return null; // not in that direction
    return Math.max(0, gap) + side * 3;
  }

  function focusOn(el) {
    el.focus({ preventScroll: true });
    el.scrollIntoView({ block: "nearest", inline: "nearest" });
  }

  // Move the focus one step in `dir` ("up", "down", "left", "right"). Returns true if it did something.
  function move(dir) {
    const all = targets();
    if (!all.length) return false;
    const current = document.activeElement;
    if (!current || !all.includes(current)) {
      // Nothing focused yet: start at the first button or link that is on screen.
      const onScreen = all.find((el) => {
        const r = el.getBoundingClientRect();
        return r.bottom > 0 && r.top < window.innerHeight;
      });
      focusOn(onScreen || all[0]);
      return true;
    }
    const from = current.getBoundingClientRect();
    let best = null, bestScore = Infinity;
    all.forEach((el) => {
      if (el === current) return;
      const s = score(from, el.getBoundingClientRect(), dir);
      if (s !== null && s < bestScore) { best = el; bestScore = s; }
    });
    const h = window.innerHeight;
    if (best && (dir === "up" || dir === "down")) {
      const r = best.getBoundingClientRect();
      const far = dir === "down" ? r.top > h * 1.5 : r.bottom < -h * 0.5;
      if (far) { window.scrollBy(0, (dir === "down" ? 1 : -1) * h * 0.6); return true; }
    }
    if (best) { focusOn(best); return true; }
    return false;
  }

  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
    const dir = DIRS[e.key];
    if (!dir) return;
    if (move(dir)) e.preventDefault();
  });

  keepTvInLinks();
  // List pages in TV mode: start on the first quiz card, so the remote has somewhere to begin.
  // (The quiz page focuses its own Play button.)
  if (tv) {
    const first = document.querySelector("a.card");
    if (first) first.focus({ preventScroll: true });
  }
  window.QuizRemote = { tv, move, keepTvInLinks };
})();
