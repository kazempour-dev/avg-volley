// Motion and live details of the public site. The HTML is complete without
// this file; every effect is skipped when the visitor prefers less motion.
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Run `callback` once, when the element first enters the screen. */
function whenVisible(element, callback) {
  const observer = new IntersectionObserver((entries) => {
    if (!entries.some((entry) => entry.isIntersecting)) return;
    observer.disconnect();
    callback(element);
  }, { threshold: 0.15 });
  observer.observe(element);
}

const belowFold = (element) => element.getBoundingClientRect().top > innerHeight * 0.9;

function setUpReveal() {
  for (const element of document.querySelectorAll("[data-reveal]")) {
    if (!belowFold(element)) continue;
    element.classList.add("will-reveal");
    whenVisible(element, () => {
      element.classList.add("is-revealed");
      element.classList.remove("will-reveal");
    });
  }
}

function countUp(element) {
  const target = Number(element.textContent);
  if (!Number.isInteger(target) || target < 1) return;
  const duration = 380;
  const start = performance.now();
  const step = (now) => {
    const progress = Math.min((now - start) / duration, 1);
    element.textContent = Math.round(target * progress);
    if (progress < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function setUpScores() {
  for (const board of document.querySelectorAll("[data-score]")) {
    board.classList.add("is-armed");
    whenVisible(board, () => {
      board.classList.add("is-shown");
      board.classList.remove("is-armed");
    });
  }
  for (const number of document.querySelectorAll("[data-count]")) whenVisible(number, countUp);
}

function setUpCountdown() {
  const root = document.querySelector("[data-countdown]");
  if (!root) return;
  const target = Date.parse(root.dataset.countdown);
  const units = Object.fromEntries([...root.querySelectorAll("[data-unit]")].map((node) => [node.dataset.unit, node]));
  const update = () => {
    const left = Math.floor((target - Date.now()) / 1000);
    if (left < 0) {
      root.hidden = true;
      return;
    }
    const values = {
      days: Math.floor(left / 86400), hours: Math.floor(left / 3600) % 24,
      minutes: Math.floor(left / 60) % 60, seconds: left % 60,
    };
    for (const [unit, value] of Object.entries(values)) {
      const node = units[unit];
      if (node.textContent === String(value)) continue;
      node.textContent = value;
      if (unit === "seconds") continue;
      node.classList.remove("is-tick");
      void node.offsetWidth; // restart the animation
      node.classList.add("is-tick");
    }
    root.hidden = false;
    setTimeout(update, 1000 - (Date.now() % 1000));
  };
  update();
}

function setUpRally() {
  const rally = document.querySelector("[data-rally]");
  const serve = rally?.querySelector("[data-serve]");
  if (!serve) return;
  serve.hidden = false;
  serve.addEventListener("click", () => {
    rally.classList.remove("is-playing");
    void rally.offsetWidth;
    rally.classList.add("is-playing");
  });
}

function setUpPlayers() {
  for (const card of document.querySelectorAll("[data-flip]")) {
    const button = card.querySelector(".player__flip");
    const back = card.querySelector(".player__back");
    card.classList.add("is-ready");
    button.hidden = false;
    back.setAttribute("aria-hidden", "true");
    button.addEventListener("click", () => {
      const flipped = card.classList.toggle("is-flipped");
      button.setAttribute("aria-pressed", String(flipped));
      back.setAttribute("aria-hidden", String(!flipped));
    });
  }
}

function setUpShare() {
  for (const button of document.querySelectorAll("[data-share]")) {
    if (!navigator.share && !navigator.clipboard) continue;
    button.hidden = false;
    button.addEventListener("click", async () => {
      const data = { title: document.title, url: location.href };
      try {
        if (navigator.share) {
          await navigator.share(data);
        } else {
          await navigator.clipboard.writeText(data.url);
          button.textContent = button.dataset.copied;
        }
      } catch {
        // The visitor closed the share sheet.
      }
    });
  }
}

const print = document.querySelector("[data-print]");
if (print) {
  print.hidden = false;
  print.addEventListener("click", () => window.print());
}

setUpCountdown();
setUpPlayers();
setUpShare();
if (!calm) {
  setUpReveal();
  setUpScores();
  setUpRally();
}
