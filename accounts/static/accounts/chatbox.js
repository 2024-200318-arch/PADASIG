(() => {
  const root = document.querySelector("[data-chatbox]");
  if (!root || !document.body.classList.contains("portal-page")) return;

  const launcher = root.querySelector("[data-chatbox-open]");
  const panel = root.querySelector("[data-chatbox-panel]");
  const closeButton = root.querySelector("[data-chatbox-close]");
  const clearButton = root.querySelector("[data-chatbox-clear]");
  const conversation = root.querySelector("[data-chatbox-conversation]");
  const form = root.querySelector("[data-chatbox-form]");
  const input = root.querySelector("[data-chatbox-input]");
  const sendButton = root.querySelector("[data-chatbox-send]");
  const typing = root.querySelector("[data-chatbox-typing]");
  const csrfToken = form.querySelector("[name=csrfmiddlewaretoken]").value;
  const initialMarkup = conversation.innerHTML;
  let busy = false;
  let requestNumber = 0;
  let activeController = null;

  const setIcons = () => window.lucide?.createIcons?.({ attrs: { "stroke-width": 2 } });
  const scrollToLatest = () => window.requestAnimationFrame(() => {
    conversation.scrollTop = conversation.scrollHeight;
  });
  const createElement = (tag, className, text) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  };
  const focusableElements = () => [...panel.querySelectorAll(
    'button:not([disabled]), a[href], textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
  )].filter((element) => !element.hidden && element.offsetParent !== null);

  function openPanel() {
    panel.hidden = false;
    launcher.setAttribute("aria-expanded", "true");
    launcher.setAttribute("aria-label", root.dataset.closeLabel);
    document.body.classList.add("chatbox-is-open");
    window.setTimeout(() => input.focus(), 0);
  }

  function closePanel() {
    panel.hidden = true;
    launcher.setAttribute("aria-expanded", "false");
    launcher.setAttribute("aria-label", root.dataset.openLabel);
    document.body.classList.remove("chatbox-is-open");
    launcher.focus();
  }

  function setBusy(value) {
    busy = value;
    input.disabled = value;
    sendButton.disabled = value || !input.value.trim();
    clearButton.disabled = value;
    typing.hidden = !value;
    root.querySelectorAll("[data-chatbox-intent]").forEach((button) => { button.disabled = value; });
    if (value) scrollToLatest();
  }

  function appendMessage(role, text) {
    const row = createElement("div", `chatbox-message chatbox-message-${role}`);
    row.append(createElement("span", "chatbox-sr-only", `${role === "user" ? root.dataset.youLabel : root.dataset.assistantLabel}:`));
    const bubble = createElement("div", "chatbox-bubble");
    bubble.append(createElement("p", "", text));
    row.append(bubble);
    conversation.append(row);
    scrollToLatest();
    return row;
  }

  function renderAnnouncement(card) {
    const article = createElement("article", "chatbox-card chatbox-announcement-card");
    if (card.poster_url && !card.compact) {
      const image = createElement("img", "chatbox-announcement-poster");
      image.src = card.poster_url;
      image.alt = "";
      image.loading = "lazy";
      article.append(image);
    }
    const body = createElement("div", "chatbox-card-body");
    if (card.benefit_program) body.append(createElement("p", "chatbox-card-eyebrow", card.benefit_program));
    body.append(createElement("h3", "", card.title));
    const meta = createElement("dl", "chatbox-card-meta");
    [[root.dataset.publishedLabel, card.publication_date], [root.dataset.payoutLabel, card.payout_date], [root.dataset.amountLabel, card.amount]].forEach(([label, value]) => {
      if (!value) return;
      const group = createElement("div");
      group.append(createElement("dt", "", label), createElement("dd", "", value));
      meta.append(group);
    });
    body.append(meta);
    const link = createElement("a", "chatbox-card-action", document.documentElement.lang === "fil" ? "Tingnan ang anunsiyo" : "See post");
    link.href = card.detail_url;
    const arrow = createElement("i");
    arrow.dataset.lucide = "arrow-right";
    arrow.setAttribute("aria-hidden", "true");
    link.append(arrow);
    body.append(link);
    article.append(body);
    return article;
  }

  function renderInclusion(card) {
    const article = createElement("article", `chatbox-card chatbox-inclusion-card is-${card.status}`);
    const icon = createElement("i");
    icon.dataset.lucide = card.status === "included" ? "circle-check" : card.status === "not_listed" ? "circle-minus" : "circle-help";
    icon.setAttribute("aria-hidden", "true");
    const copy = createElement("div");
    copy.append(createElement("h3", "", card.title), createElement("p", "", card.announcement_title));
    article.append(icon, copy);
    return article;
  }

  function renderRequirements(card) {
    const article = createElement("article", "chatbox-card chatbox-requirements-card");
    article.append(createElement("h3", "", card.title));
    card.groups.forEach((group) => {
      const section = createElement("section", "chatbox-requirement-group");
      section.append(createElement("h4", "", group.label));
      if (!group.items.length) {
        section.append(createElement("p", "chatbox-card-muted", group.empty_message || root.dataset.emptyRequirements));
      } else {
        const list = createElement("ul");
        group.items.forEach((item) => {
          const listItem = createElement("li");
          listItem.append(createElement("span", "", item.name));
          if (item.reference_url) {
            const link = createElement("a", "", document.documentElement.lang === "fil" ? "Tingnan ang halimbawa" : "View example");
            link.href = item.reference_url;
            link.target = "_blank";
            link.rel = "noopener";
            listItem.append(link);
          }
          list.append(listItem);
        });
        section.append(list);
      }
      article.append(section);
    });
    return article;
  }

  function renderPayout(card) {
    const article = createElement("article", "chatbox-card chatbox-payout-card");
    article.append(createElement("h3", "", card.title));
    const list = createElement("dl", "chatbox-payout-list");
    card.rows.forEach((row) => {
      const group = createElement("div");
      const icon = createElement("i");
      const iconNames = { date: "calendar-days", time: "clock-3", venue: "map-pin", amount: "banknote", deadline: "calendar-clock" };
      icon.dataset.lucide = iconNames[row.key] || "info";
      icon.setAttribute("aria-hidden", "true");
      const copy = createElement("div");
      copy.append(createElement("dt", "", row.label), createElement("dd", row.value ? "" : "chatbox-card-muted", row.value || row.missing_message));
      group.append(icon, copy);
      list.append(group);
    });
    article.append(list);
    return article;
  }

  function renderAssistance(card) {
    const link = createElement("a", "chatbox-card chatbox-assistance-card");
    link.href = card.tel_url;
    const icon = createElement("i");
    icon.dataset.lucide = "headphones";
    icon.setAttribute("aria-hidden", "true");
    const copy = createElement("span");
    copy.append(createElement("strong", "", "OSCA Help Desk"), createElement("span", "", card.phone));
    link.append(icon, copy);
    return link;
  }

  function renderCard(card) {
    if (card.type === "announcement") return renderAnnouncement(card);
    if (card.type === "inclusion") return renderInclusion(card);
    if (card.type === "requirements") return renderRequirements(card);
    if (card.type === "payout") return renderPayout(card);
    if (card.type === "assistance") return renderAssistance(card);
    return null;
  }

  function renderActions(actions) {
    if (!actions?.length) return null;
    const wrapper = createElement("div", "chatbox-follow-ups");
    wrapper.setAttribute("aria-label", document.documentElement.lang === "fil" ? "Mga susunod na tanong" : "Suggested follow-up questions");
    actions.forEach((action) => {
      if (action.url) {
        const link = createElement("a", "", action.label);
        link.href = action.url;
        wrapper.append(link);
      } else {
        const button = createElement("button", "", action.label);
        button.type = "button";
        button.dataset.chatboxIntent = action.intent;
        wrapper.append(button);
      }
    });
    return wrapper;
  }

  function renderResponse(data) {
    const row = appendMessage("assistant", data.message || root.dataset.errorMessage);
    const bubble = row.querySelector(".chatbox-bubble");
    (data.cards || []).forEach((card) => {
      const cardElement = renderCard(card);
      if (cardElement) bubble.append(cardElement);
    });
    const actions = renderActions(data.suggested_actions);
    if (actions) bubble.append(actions);
    setIcons();
    scrollToLatest();
  }

  async function requestChat(payload, userLabel = "") {
    if (busy) return;
    if (userLabel) appendMessage("user", userLabel);
    const currentRequest = ++requestNumber;
    activeController?.abort();
    activeController = new AbortController();
    setBusy(true);
    try {
      const response = await fetch(root.dataset.endpoint, {
        method: "POST",
        credentials: "same-origin",
        signal: activeController.signal,
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken, "X-Requested-With": "XMLHttpRequest" },
        body: JSON.stringify(payload),
      });
      const data = await response.json().catch(() => ({}));
      if (currentRequest !== requestNumber) return;
      if (!response.ok) throw new Error(data.message || root.dataset.errorMessage);
      renderResponse(data);
    } catch (error) {
      if (error.name !== "AbortError" && currentRequest === requestNumber) renderResponse({ message: error.message || root.dataset.errorMessage });
    } finally {
      if (currentRequest === requestNumber) {
        setBusy(false);
        activeController = null;
        input.focus();
      }
    }
  }

  root.addEventListener("click", (event) => {
    const intentButton = event.target.closest("[data-chatbox-intent]");
    if (intentButton) requestChat({ intent: intentButton.dataset.chatboxIntent }, intentButton.textContent.trim());
  });
  launcher.addEventListener("click", () => panel.hidden ? openPanel() : closePanel());
  closeButton.addEventListener("click", closePanel);
  clearButton.addEventListener("click", async () => {
    if (busy) return;
    ++requestNumber;
    activeController?.abort();
    conversation.innerHTML = initialMarkup;
    input.value = "";
    setBusy(false);
    setIcons();
    try {
      await fetch(root.dataset.endpoint, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken, "X-Requested-With": "XMLHttpRequest" },
        body: JSON.stringify({ action: "clear" }),
      });
    } catch (_) {
      // The visible conversation is still safely reset if the server is offline.
    }
    input.focus();
  });
  input.addEventListener("input", () => {
    sendButton.disabled = busy || !input.value.trim();
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 112)}px`;
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submitMessage();
    }
  });

  function submitMessage() {
    const message = input.value.trim();
    if (!message || busy) return;
    input.value = "";
    input.style.height = "auto";
    requestChat({ message }, message);
  }

  sendButton.addEventListener("click", submitMessage);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    submitMessage();
  });
  document.addEventListener("keydown", (event) => {
    if (panel.hidden) return;
    if (event.key === "Escape") {
      event.preventDefault();
      closePanel();
      return;
    }
    if (event.key !== "Tab") return;
    const focusable = focusableElements();
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });
  setIcons();
})();
