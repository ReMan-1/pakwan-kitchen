/* ==========================================================================
   PAKWAN — password visibility toggle
   * Adds an eye icon to every password input to toggle visibility
   ========================================================================== */
(function () {
  "use strict";

  const EYE_OPEN = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
  const EYE_CLOSED = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.06A9.9 9.9 0 0 1 12 16a9.9 9.9 0 0 1-5.83-3.76A18.45 18.45 0 0 1 4.06 5.06A18.45 18.45 0 0 1 12 3c7 0 11 8 11 8a9.9 9.9 0 0 1-3.76 5.83A10.05 10.05 0 0 1 12 20a10.05 10.05 0 0 1-5.94-1.94"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';

  function init() {
    document.querySelectorAll('input[type="password"]').forEach(function (input) {
      if (input.dataset.passwordToggleInit) return;
      input.dataset.passwordToggleInit = "1";

      var wrapper = document.createElement("span");
      wrapper.style.position = "relative";
      input.parentNode.insertBefore(wrapper, input);
      wrapper.appendChild(input);

      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "password-toggle";
      btn.style.position = "absolute";
      btn.style.right = "8px";
      btn.style.top = "50%";
      btn.style.transform = "translateY(-50%)";
      btn.style.background = "none";
      btn.style.border = "none";
      btn.style.cursor = "pointer";
      btn.style.padding = "4px";
      btn.style.lineHeight = "1";
      btn.innerHTML = EYE_OPEN;
      btn.setAttribute("aria-label", "Toggle password visibility");
      wrapper.appendChild(btn);

      var showing = false;
      btn.addEventListener("click", function () {
        showing = !showing;
        input.type = showing ? "text" : "password";
        btn.innerHTML = showing ? EYE_CLOSED : EYE_OPEN;
        btn.setAttribute("aria-pressed", showing ? "true" : "false");
      });
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
