(() => {
  const root = document.querySelector("[data-chatbox]");
  if (!root || !document.body.classList.contains("portal-page")) return;

  const launcher = root.querySelector("[data-chatbox-open]");
  const prompt = root.querySelector("[data-chatbox-prompt]");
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
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let busy = false;
  let requestNumber = 0;
  let activeController = null;
  let activeRequest = null;
  let restoringHistory = false;
  let scrollPersistTimer = null;
  let promptRequested = false;
  let promptStarted = false;
  let promptCompleted = false;
  let promptTimer = null;
  let promptFadeTimer = null;
  const workspace = document.querySelector(".portal-workspace");
  const desktopWorkspace = window.matchMedia("(min-width: 761px)");
  const pageScrollTarget = () => desktopWorkspace.matches && workspace ? workspace : window;
  const pageScrollTop = () => pageScrollTarget() === window ? window.scrollY : workspace.scrollTop;
  let pageScrollReady = false;
  let lastPageScrollTop = 0;
  let scrollIntentStart = null;
  let lastTouchY = null;

  // Save display preferences in this tab before navigation can race a session write.
  // Conversation history and authorization remain on the server.
  const viewStateKey = "padasig-assistant-view";
  const viewScope = root.dataset.viewScope;
  let viewState = {};
  if (viewScope) {
    try {
      const saved = JSON.parse(sessionStorage.getItem(viewStateKey));
      if (saved?.scope === viewScope) viewState = saved;
      else sessionStorage.removeItem(viewStateKey);
    } catch (_) { /* Portal session state remains available. */ }
  }
  const rememberView = (change) => {
    if (!viewScope) return;
    viewState = { ...viewState, ...change, scope: viewScope };
    try { sessionStorage.setItem(viewStateKey, JSON.stringify(viewState)); }
    catch (_) { /* The current page can still use its in-memory state. */ }
  };

  const setIcons = () => window.lucide?.createIcons?.({ attrs: { "stroke-width": 2 } });
  const scrollToLatest = () => {
    if (restoringHistory) return;
    window.requestAnimationFrame(() => {
      conversation.scrollTop = conversation.scrollHeight;
    });
  };
  const createElement = (tag, className, text) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  };
  const focusableElements = () => [...panel.querySelectorAll(
    'button:not([disabled]), a[href], textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
  )].filter((element) => !element.hidden && element.offsetParent !== null);

  const postAction = (payload, { keepalive = false } = {}) => fetch(root.dataset.endpoint, {
    method: "POST",
    credentials: "same-origin",
    keepalive,
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken, "X-Requested-With": "XMLHttpRequest" },
    body: JSON.stringify(payload),
  });

  const persistOpenState = (isOpen) => {
    rememberView({ isOpen });
    postAction(
      { action: "set_open", is_open: isOpen },
      { keepalive: true },
    ).catch(() => {});
  };

  const completePromptAnimation = () => {
    if (promptCompleted) return;
    promptCompleted = true;
    rememberView({ prompted: { ...viewState.prompted, [root.dataset.page]: true } });
    postAction({
      action: "complete_prompt",
      page: root.dataset.page,
    }, { keepalive: true }).catch(() => {});
  };

  function hidePrompt(immediate = false) {
    window.clearTimeout(promptTimer);
    window.clearTimeout(promptFadeTimer);
    if (promptStarted) completePromptAnimation();
    if (prompt.hidden) return;
    if (immediate || reducedMotion) {
      prompt.hidden = true;
      prompt.classList.remove("is-visible", "is-leaving");
      return;
    }
    prompt.classList.add("is-leaving");
    promptFadeTimer = window.setTimeout(() => {
      prompt.hidden = true;
      prompt.classList.remove("is-visible", "is-leaving");
    }, 240);
  }

  function showPrompt() {
    if (!promptRequested || promptStarted || !panel.hidden) return false;
    promptStarted = true;
    prompt.hidden = false;
    prompt.classList.remove("is-leaving");
    void prompt.offsetWidth;
    prompt.classList.add("is-visible");
    const promptText = prompt.querySelector("span");
    if (reducedMotion) completePromptAnimation();
    else promptText.addEventListener("animationend", completePromptAnimation, { once: true });
    promptTimer = window.setTimeout(() => hidePrompt(), 4200);
    return true;
  }

  function armDownwardScrollIntent() {
    if (!pageScrollReady || !promptRequested || promptStarted || !panel.hidden) return;
    if (scrollIntentStart === null) scrollIntentStart = lastPageScrollTop;
  }

  function openPanel({ focus = true, persist = true, animate = true } = {}) {
    hidePrompt(true);
    panel.hidden = false;
    panel.classList.remove("is-user-opening");
    if (animate && !reducedMotion) {
      void panel.offsetWidth;
      panel.classList.add("is-user-opening");
      panel.addEventListener("animationend", () => panel.classList.remove("is-user-opening"), { once: true });
    }
    launcher.setAttribute("aria-expanded", "true");
    launcher.setAttribute("aria-label", root.dataset.closeLabel);
    document.body.classList.add("chatbox-is-open");
    if (persist) persistOpenState(true);
    if (focus) window.setTimeout(() => input.focus(), 0);
  }

  function closePanel({ persist = true, focus = true } = {}) {
    panel.hidden = true;
    panel.classList.remove("is-user-opening");
    launcher.setAttribute("aria-expanded", "false");
    launcher.setAttribute("aria-label", root.dataset.openLabel);
    document.body.classList.remove("chatbox-is-open");
    if (persist) persistOpenState(false);
    if (focus) launcher.focus();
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

  function renderInterrupted(entry) {
    const row = appendMessage("user", entry.text || "");
    const bubble = row.querySelector(".chatbox-bubble");
    bubble.append(createElement("p", "chatbox-interrupted-note", root.dataset.interruptedMessage));
    const retry = createElement("button", "chatbox-retry-button", root.dataset.retryLabel);
    retry.type = "button";
    retry.dataset.chatboxRetry = JSON.stringify(entry.payload || {});
    retry.dataset.chatboxRetryLabel = entry.text || "";
    bubble.append(retry);
  }

  function renderHistory(history) {
    if (!history?.length) return;
    conversation.innerHTML = "";
    history.forEach((entry) => {
      if (entry.role === "assistant" && entry.response) renderResponse(entry.response);
      if (entry.role === "user") {
        if (entry.status === "interrupted") renderInterrupted(entry);
        else appendMessage("user", entry.text || "");
      }
    });
    setIcons();
    scrollToLatest();
  }

  async function requestChat(payload, userLabel = "") {
    if (busy) return;
    if (userLabel) appendMessage("user", userLabel);
    const currentRequest = ++requestNumber;
    const requestId = window.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    activeController?.abort();
    activeController = new AbortController();
    activeRequest = { requestId, payload, userLabel };
    setBusy(true);
    try {
      const response = await fetch(root.dataset.endpoint, {
        method: "POST",
        credentials: "same-origin",
        signal: activeController.signal,
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken, "X-Requested-With": "XMLHttpRequest" },
        body: JSON.stringify({ ...payload, request_id: requestId, user_label: userLabel }),
      });
      const data = await response.json().catch(() => ({}));
      if (currentRequest !== requestNumber) return;
      if (!response.ok) throw new Error(data.cancelled ? root.dataset.interruptedMessage : (data.message || root.dataset.errorMessage));
      renderResponse(data);
    } catch (error) {
      if (error.name !== "AbortError" && currentRequest === requestNumber) {
        renderResponse({ message: error.message || root.dataset.errorMessage });
      }
    } finally {
      if (currentRequest === requestNumber) {
        setBusy(false);
        activeController = null;
        activeRequest = null;
        if (!document.hidden && !panel.hidden) input.focus();
      }
    }
  }

  root.addEventListener("click", (event) => {
    const retryButton = event.target.closest("[data-chatbox-retry]");
    if (retryButton) {
      let retryPayload = {};
      try { retryPayload = JSON.parse(retryButton.dataset.chatboxRetry); } catch (_) { return; }
      const label = retryButton.dataset.chatboxRetryLabel || "";
      retryButton.closest(".chatbox-message")?.remove();
      requestChat(retryPayload, label);
      return;
    }
    const intentButton = event.target.closest("[data-chatbox-intent]");
    if (intentButton) requestChat({ intent: intentButton.dataset.chatboxIntent }, intentButton.textContent.trim());
  });
  launcher.addEventListener("click", () => panel.hidden ? openPanel() : closePanel());
  closeButton.addEventListener("click", closePanel);
  clearButton.addEventListener("click", async () => {
    if (busy) return;
    ++requestNumber;
    activeController?.abort();
    try {
      const response = await postAction({ action: "clear" });
      if (!response.ok) throw new Error();
      conversation.innerHTML = initialMarkup;
      rememberView({ scrollTop: 0 });
      input.value = "";
      setBusy(false);
      setIcons();
      scrollToLatest();
    } catch (_) {
      renderResponse({ message: root.dataset.errorMessage });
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
  conversation.addEventListener("scroll", () => {
    if (restoringHistory || panel.hidden) return;
    rememberView({ scrollTop: conversation.scrollTop });
    window.clearTimeout(scrollPersistTimer);
    scrollPersistTimer = window.setTimeout(() => {
      postAction({ action: "set_scroll", scroll_top: conversation.scrollTop }).catch(() => {});
    }, 350);
  }, { passive: true });
  const onWheel = (event) => {
    if (event.currentTarget !== pageScrollTarget() || panel.contains(event.target)) return;
    if (event.deltaY > 0) armDownwardScrollIntent();
    else if (event.deltaY < 0) scrollIntentStart = null;
  };
  const onTouchStart = (event) => {
    if (event.currentTarget === pageScrollTarget()) lastTouchY = event.touches[0]?.clientY ?? null;
  };
  const onTouchMove = (event) => {
    if (event.currentTarget !== pageScrollTarget() || panel.contains(event.target)) return;
    const touchY = event.touches[0]?.clientY;
    if (lastTouchY !== null && touchY !== undefined && touchY < lastTouchY) armDownwardScrollIntent();
    if (touchY !== undefined) lastTouchY = touchY;
  };
  const onPageScroll = (event) => {
    // Window scroll events target the document. Nested scrollers target the workspace.
    const activeScroller = pageScrollTarget();
    if (activeScroller === window ? event.target !== document : event.target !== workspace) return;
    const currentScrollTop = pageScrollTop();
    lastPageScrollTop = currentScrollTop;
    if (!pageScrollReady || scrollIntentStart === null) return;
    if (currentScrollTop < scrollIntentStart) {
      scrollIntentStart = null;
      return;
    }
    if (currentScrollTop - scrollIntentStart >= 20 && showPrompt()) scrollIntentStart = null;
  };
  for (const target of [window, workspace].filter(Boolean)) {
    target.addEventListener("wheel", onWheel, { passive: true });
    target.addEventListener("touchstart", onTouchStart, { passive: true });
    target.addEventListener("touchmove", onTouchMove, { passive: true });
    target.addEventListener("scroll", onPageScroll, { passive: true });
  }
  desktopWorkspace.addEventListener("change", () => {
    lastPageScrollTop = pageScrollTop();
    scrollIntentStart = null;
  });
  document.addEventListener("keydown", (event) => {
    const isPageScrollKey = ["ArrowDown", "PageDown", "End", " "].includes(event.key);
    const isTypingTarget = event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement;
    if (isPageScrollKey && !isTypingTarget && panel.hidden) armDownwardScrollIntent();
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

  window.addEventListener("pagehide", () => {
    window.clearTimeout(scrollPersistTimer);
    window.clearTimeout(promptTimer);
    window.clearTimeout(promptFadeTimer);
    if (promptStarted) completePromptAnimation();
    if (!panel.hidden && !restoringHistory) {
      rememberView({ scrollTop: conversation.scrollTop });
      postAction({
        action: "set_scroll",
        scroll_top: conversation.scrollTop,
      }, { keepalive: true }).catch(() => {});
    }
    if (!activeRequest) return;
    ++requestNumber;
    activeController?.abort();
    postAction({
      action: "cancel",
      request_id: activeRequest.requestId,
      payload: activeRequest.payload,
      user_label: activeRequest.userLabel,
    }, { keepalive: true }).catch(() => {});
    activeRequest = null;
    activeController = null;
    setBusy(false);
  });

  async function initializeChatbox() {
    setIcons();
    restoringHistory = true;
    let restoredScrollTop = 0;
    try {
      const response = await postAction({ action: "state", page: root.dataset.page });
      if (!response.ok) return;
      const state = await response.json();
      renderHistory(state.history);
      const savedScroll = viewState.scrollTop ?? state.scroll_top;
      restoredScrollTop = Number.isFinite(savedScroll) ? Math.max(0, savedScroll) : 0;
      if (viewState.isOpen ?? state.is_open) openPanel({ focus: false, persist: false, animate: false });
      else closePanel({ focus: false, persist: false });
      if (state.play_mascot_animation) {
        const completeMascotAnimation = () => postAction({
          action: "complete_mascot",
          page: root.dataset.page,
        }, { keepalive: true }).catch(() => {});
        if (reducedMotion) completeMascotAnimation();
        else {
          launcher.classList.add("is-session-welcome");
          launcher.addEventListener("animationend", () => {
            launcher.classList.remove("is-session-welcome");
            completeMascotAnimation();
          }, { once: true });
        }
      }
      promptRequested = Boolean(state.play_prompt_animation && !viewState.prompted?.[root.dataset.page]);
    } catch (_) {
      // The static welcome remains usable if session state cannot be restored.
    } finally {
      window.requestAnimationFrame(() => {
        conversation.scrollTop = restoredScrollTop;
        restoringHistory = false;
        root.classList.remove("is-restoring");
        window.requestAnimationFrame(() => {
          lastPageScrollTop = pageScrollTop();
          scrollIntentStart = null;
          pageScrollReady = true;
        });
      });
    }
  }

  initializeChatbox();
})();
