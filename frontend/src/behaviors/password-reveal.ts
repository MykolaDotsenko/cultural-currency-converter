/** Let a person check a password they typed. It is hidden again before the form is sent. */
function show(button: HTMLButtonElement, shown: boolean): void {
  const input = document.getElementById(button.getAttribute("aria-controls") ?? "");
  if (!(input instanceof HTMLInputElement)) return;
  input.type = shown ? "text" : "password";
  const { show: showText, hide, showLabel, hideLabel } = button.dataset;
  button.textContent = (shown ? hide : showText) ?? "";
  button.setAttribute("aria-label", (shown ? hideLabel : showLabel) ?? "");
}

export function enhancePasswordReveal(): void {
  for (const button of document.querySelectorAll<HTMLButtonElement>(
    "[data-password-toggle][hidden]",
  )) {
    button.hidden = false;
    button.addEventListener("click", () => {
      show(button, button.textContent === button.dataset.show);
    });
    button.form?.addEventListener("submit", () => show(button, false));
  }
}
