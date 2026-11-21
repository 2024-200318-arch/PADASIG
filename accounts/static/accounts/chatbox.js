(() => {
  const root = document.querySelector("[data-chatbox]");
  if (!root || !document.body.classList.contains("portal-page")) return;

  const launcher = root.querySelector("[data-chatbox-open]");
  const closeButton = root.querySelector("[data-chatbox-close]");
  const panel = root.querySelector("[data-chatbox-panel]");
  const prompt = root.querySelector("[data-chatbox-prompt]");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let hasPrompted = false;
  let promptTimer;
  let fadeTimer;

  function hidePrompt(immediate = false) {
    window.clearTimeout(promptTimer);
    window.clearTimeout(fadeTimer);
    if (prompt.hidden) return;
    if (immediate || reducedMotion) {
      prompt.hidden = true;
      prompt.classList.remove("is-visible", "is-leaving");
      return;
    }
    prompt.classList.add("is-leaving");
    fadeTimer = window.setTimeout(() => {
      prompt.hidden = true;
      prompt.classList.remove("is-visible", "is-leaving");
    }, 240);
  }

  function showPrompt() {
    if (hasPrompted || !panel.hidden) return;
    hasPrompted = true;
    prompt.hidden = false;
    prompt.classList.add("is-visible");
    launcher.classList.add("is-scroll-floating");
    window.setTimeout(() => launcher.classList.remove("is-scroll-floating"), reducedMotion ? 0 : 2600);
    promptTimer = window.setTimeout(() => hidePrompt(), 4200);
  }

  function openPanel() {
    hidePrompt(true);
    panel.hidden = false;
    launcher.setAttribute("aria-expanded", "true");
    closeButton.focus();
  }

  function closePanel() {
    panel.hidden = true;
    launcher.setAttribute("aria-expanded", "false");
    launcher.focus();
  }

  launcher.addEventListener("click", () => panel.hidden ? openPanel() : closePanel());
  closeButton.addEventListener("click", closePanel);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !panel.hidden) closePanel();
  });

  const workspace = document.querySelector(".portal-workspace");
  const scrollTarget = workspace || window;
  let previousScrollTop = workspace ? workspace.scrollTop : window.scrollY;
  scrollTarget.addEventListener("scroll", () => {
    const currentScrollTop = workspace ? workspace.scrollTop : window.scrollY;
    if (currentScrollTop > previousScrollTop + 6 && currentScrollTop > 20) showPrompt();
    previousScrollTop = currentScrollTop;
  }, { passive: true });
})();
