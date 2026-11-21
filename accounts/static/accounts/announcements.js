document.addEventListener("DOMContentLoaded", () => {
  const dialog = document.querySelector("#announcement-dialog");
  const photoViewer = document.querySelector("#announcement-photo-viewer");
  const search = document.querySelector("#announcement-search");
  const noResults = document.querySelector("[data-search-empty]");
  const feedItems = [...document.querySelectorAll("[data-feed-item]")];
  const feedModeButtons = [...document.querySelectorAll("[data-feed-mode]")];
  let opener = null;
  let photoScale = 1;
  let closingFromHistory = false;

  const csrfToken = () => document.querySelector("[name=csrfmiddlewaretoken]")?.value
    || document.cookie.split("; ").find((row) => row.startsWith("csrftoken="))?.split("=")[1]
    || "";

  const setPageLocked = (locked) => {
    document.documentElement.classList.toggle("announcement-open", locked);
    document.body.classList.toggle("announcement-open", locked);
  };

  const markViewed = (postId, detail) => {
    document.querySelectorAll(`[data-post-card="${postId}"]`).forEach((card) => {
      card.classList.remove("is-new");
      card.querySelectorAll("[data-new-label]").forEach((label) => label.remove());
    });
    fetch(detail.dataset.viewUrl, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRFToken": csrfToken(), "X-Requested-With": "XMLHttpRequest" },
    }).catch(() => {
      // Keep the announcement usable if the read receipt cannot be saved.
    });
  };

  const resetDetail = (detail) => {
    const expanded = detail?.querySelector("[data-announcement-expanded]");
    const expandButton = detail?.querySelector("[data-announcement-expand]");
    if (expanded) expanded.hidden = true;
    if (expandButton) {
      expandButton.setAttribute("aria-expanded", "false");
      expandButton.querySelector("[data-expand-more]").hidden = false;
      expandButton.querySelector("[data-expand-less]").hidden = true;
    }
    dialog?.classList.remove("is-expanded");
    dialog?.querySelector(".announcement-dialog-scroll")?.scrollTo({ top: 0 });
  };

  const showPost = (postId, { updateHistory = true, source = null } = {}) => {
    if (!dialog) return;
    const detail = dialog.querySelector(`[data-post-detail="${postId}"]`);
    if (!detail) return;
    opener = source || opener || document.activeElement;
    dialog.querySelectorAll("[data-post-detail]").forEach((item) => {
      item.hidden = item !== detail;
      if (item !== detail) resetDetail(item);
    });
    resetDetail(detail);
    dialog.setAttribute("aria-labelledby", `post-title-${postId}`);
    if (!dialog.open) dialog.showModal();
    setPageLocked(true);
    markViewed(postId, detail);
    if (updateHistory) {
      const url = new URL(window.location.href);
      url.searchParams.set("post", postId);
      window.history.pushState({ announcementPost: String(postId) }, "", url);
    }
    window.setTimeout(() => dialog.querySelector("[data-announcement-close]")?.focus(), 0);
  };

  const hidePost = ({ updateHistory = true } = {}) => {
    if (!dialog?.open) return;
    const hadQuery = new URL(window.location.href).searchParams.has("post");
    dialog.close();
    dialog.querySelectorAll("[data-post-detail]").forEach((detail) => {
      detail.hidden = true;
      resetDetail(detail);
    });
    setPageLocked(false);
    opener?.focus?.();
    opener = null;
    if (updateHistory && hadQuery && !closingFromHistory) {
      if (window.history.state?.announcementPost) {
        closingFromHistory = true;
        window.history.back();
      } else {
        const url = new URL(window.location.href);
        url.searchParams.delete("post");
        window.history.replaceState({}, "", url);
      }
    }
  };

  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("[data-post-open]");
    if (trigger) {
      showPost(trigger.dataset.postOpen, { source: trigger });
      return;
    }
    if (event.target.closest("[data-announcement-close]")) {
      hidePost();
      return;
    }
    const expand = event.target.closest("[data-announcement-expand]");
    if (expand) {
      const detail = expand.closest("[data-post-detail]");
      const content = detail.querySelector("[data-announcement-expanded]");
      const willExpand = expand.getAttribute("aria-expanded") !== "true";
      content.hidden = !willExpand;
      expand.setAttribute("aria-expanded", String(willExpand));
      expand.querySelector("[data-expand-more]").hidden = willExpand;
      expand.querySelector("[data-expand-less]").hidden = !willExpand;
      dialog.classList.toggle("is-expanded", willExpand);
      return;
    }
    const photoOpen = event.target.closest("[data-photo-open]");
    if (photoOpen && photoViewer) {
      const image = photoViewer.querySelector("img");
      image.src = photoOpen.dataset.photoSrc;
      image.alt = photoOpen.dataset.photoAlt;
      photoScale = 1;
      image.style.setProperty("--photo-scale", photoScale);
      photoViewer.showModal();
      return;
    }
    if (event.target.closest("[data-photo-close]")) photoViewer?.close();
    const zoom = event.target.closest("[data-photo-zoom]");
    if (zoom && photoViewer) {
      if (zoom.dataset.photoZoom === "in") photoScale = Math.min(3, photoScale + 0.25);
      if (zoom.dataset.photoZoom === "out") photoScale = Math.max(0.75, photoScale - 0.25);
      if (zoom.dataset.photoZoom === "reset") photoScale = 1;
      photoViewer.querySelector("img")?.style.setProperty("--photo-scale", photoScale);
    }
  });

  dialog?.addEventListener("click", (event) => {
    if (event.target === dialog) hidePost();
  });
  dialog?.addEventListener("cancel", (event) => {
    event.preventDefault();
    hidePost();
  });
  photoViewer?.addEventListener("click", (event) => {
    if (event.target === photoViewer) photoViewer.close();
  });

  window.addEventListener("popstate", () => {
    const postId = new URL(window.location.href).searchParams.get("post");
    closingFromHistory = false;
    if (postId) showPost(postId, { updateHistory: false });
    else hidePost({ updateHistory: false });
  });

  if (search) {
    const cards = [...document.querySelectorAll("[data-post-card]")];
    const filterAnnouncements = () => {
      const query = search.value.trim().toLocaleLowerCase();
      let visibleCount = 0;
      cards.forEach((card) => {
        const matches = card.dataset.search.toLocaleLowerCase().includes(query);
        card.hidden = !matches;
        if (matches) visibleCount += 1;
      });
      if (noResults) noResults.hidden = query.length === 0 || visibleCount !== 0;
    };
    search.addEventListener("input", filterAnnouncements);
    filterAnnouncements();
  }

  const setFeedMode = (mode) => {
    const showAll = mode === "all";
    feedItems.forEach((item, index) => {
      item.hidden = !showAll && index > 0;
    });
    feedModeButtons.forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.feedMode === mode));
    });
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.querySelector("[data-announcement-feed]")?.scrollTo({
      top: 0,
      behavior: reducedMotion ? "auto" : "smooth",
    });
  };

  feedModeButtons.forEach((button) => {
    button.addEventListener("click", () => setFeedMode(button.dataset.feedMode));
  });

  const initialPost = new URL(window.location.href).searchParams.get("post");
  if (initialPost) showPost(initialPost, { updateHistory: false });
});
