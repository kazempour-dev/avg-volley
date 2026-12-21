// Comfort for managers. Every page works without this file.

/** The rule of the server: 25 points (15 in the fifth set) and a lead of two. */
function setWinner(number, home, away) {
  const target = number === 5 ? 15 : 25;
  const high = Math.max(home, away);
  const lead = Math.abs(home - away);
  const over = (high === target && lead >= 2) || (high > target && lead === 2);
  return over ? (home > away ? "home" : "away") : null;
}

function setUpTally(form) {
  const tally = form.querySelector("[data-tally]");
  const rows = [...form.querySelectorAll("[data-set]")];
  const update = () => {
    const won = { home: 0, away: 0 };
    rows.forEach((row, index) => {
      const values = [...row.querySelectorAll("input")].map((input) => input.value);
      const winner = values.includes("") ? null : setWinner(index + 1, ...values.map(Number));
      row.classList.toggle("is-complete", winner !== null);
      if (winner) won[winner] += 1;
    });
    for (const [side, count] of Object.entries(won)) {
      const output = tally.querySelector(`[data-side=${side}]`);
      output.parentElement.classList.toggle("is-winner", count === 3);
      if (output.textContent === String(count)) continue;
      output.textContent = count;
      output.classList.remove("is-new");
      void output.offsetWidth; // restart the animation
      output.classList.add("is-new");
    }
  };
  tally.hidden = false;
  form.addEventListener("input", update);
  update();
}

/** Ask before leaving a form with unsaved changes. */
function setUpGuard(form) {
  let changed = false;
  form.addEventListener("input", () => { changed = true; });
  form.addEventListener("submit", () => { changed = false; });
  addEventListener("beforeunload", (event) => {
    if (changed) event.preventDefault();
  });
}

function setUpCopy(button) {
  if (!navigator.clipboard) return;
  button.hidden = false;
  button.addEventListener("click", async () => {
    await navigator.clipboard.writeText(document.querySelector("[data-copy-source]").textContent);
    button.textContent = button.dataset.copy;
  });
}

document.querySelectorAll("[data-score-form]").forEach(setUpTally);
document.querySelectorAll("[data-guard]").forEach(setUpGuard);
document.querySelectorAll("[data-copy]").forEach(setUpCopy);
for (const button of document.querySelectorAll("[data-confirm]")) {
  button.addEventListener("click", (event) => {
    if (!confirm(button.dataset.confirm)) event.preventDefault();
  });
}
// A guide link such as /help/#news opens that topic.
const topic = document.getElementById(location.hash.slice(1));
if (topic?.matches("details")) topic.open = true;
