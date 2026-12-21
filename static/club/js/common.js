// Shared by the public site and the panel. Everything works without it.
for (const select of document.querySelectorAll("[data-autosubmit]")) {
  select.addEventListener("change", () => select.form.submit());
}

const header = document.querySelector("[data-nav]");
const toggle = header?.querySelector(".nav-toggle");
if (toggle && header.querySelector("#site-nav").childElementCount) {
  toggle.hidden = false;
  header.classList.add("is-collapsible");
  const setOpen = (open) => {
    header.classList.toggle("is-open", open);
    toggle.setAttribute("aria-expanded", String(open));
  };
  toggle.addEventListener("click", () => setOpen(!header.classList.contains("is-open")));
  header.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && header.classList.contains("is-open")) {
      setOpen(false);
      toggle.focus();
    }
  });
}
