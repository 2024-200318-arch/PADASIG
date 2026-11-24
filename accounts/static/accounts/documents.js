(() => {
  const dialog = document.getElementById("requirement-image-dialog");
  if (!dialog) return;

  const title = dialog.querySelector("#requirement-image-title");
  const image = dialog.querySelector("[data-requirement-image-preview]");
  const closeButton = dialog.querySelector("[data-requirement-image-close]");

  document.querySelectorAll("[data-requirement-image]").forEach((button) => {
    button.addEventListener("click", () => {
      title.textContent = button.dataset.requirementTitle;
      image.src = button.dataset.requirementImage;
      image.alt = `${dialog.dataset.referenceLabel}: ${button.dataset.requirementTitle}`;
      dialog.showModal();
      closeButton.focus();
    });
  });

  closeButton.addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener("close", () => {
    image.removeAttribute("src");
    image.alt = "";
  });
})();
