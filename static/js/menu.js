/* ==========================================================================
   PAKWAN — product detail page
   * live line total from option price deltas × quantity
   * submit the add-to-cart form via fetch (server still validates choices)
   ========================================================================== */
(function () {
  "use strict";

  const form = document.getElementById("productAddForm");
  if (!form) return;

  const basePrice = parseFloat(form.dataset.basePrice || "0");
  const lineTotal = form.querySelector("[data-line-total]");
  const qtyInput = form.querySelector('input[name="qty"]');

  function currentQty() {
    const qty = parseInt(qtyInput ? qtyInput.value : "1", 10);
    return isNaN(qty) || qty < 1 ? 1 : qty;
  }

  function selectedDelta() {
    let delta = 0;
    form.querySelectorAll('input[type=radio]:checked, input[type=checkbox]:checked').forEach(function (input) {
      if (input.dataset.delta !== undefined) delta += parseFloat(input.dataset.delta || "0");
    });
    return delta;
  }

  function recalc() {
    if (!lineTotal) return;
    const total = (basePrice + selectedDelta()) * currentQty();
    lineTotal.textContent = "Rs. " + total.toFixed(total % 1 ? 2 : 0);
  }

  form.addEventListener("change", recalc);
  form.addEventListener("input", recalc);
  recalc();

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    if (button) button.disabled = true;
    window.pakwan
      .fetch(form.action, { method: "POST", body: new FormData(form) })
      .then(function (response) {
        return response.json().then(function (payload) {
          return { ok: response.ok, payload: payload };
        });
      })
      .then(function (result) {
        window.pakwan.toast(result.payload.message, result.ok ? "success" : "error");
        window.pakwan.syncCart(result.payload);
        if (result.ok) {
          const badge = document.querySelector("[data-cart-badge]");
          if (badge) {
            badge.animate(
              [{ transform: "scale(1)" }, { transform: "scale(1.35)" }, { transform: "scale(1)" }],
              { duration: 260, easing: "ease-out" }
            );
          }
        }
        if (button) button.disabled = false;
      })
      .catch(function () {
        window.pakwan.toast("Network problem — please try again.", "error");
        if (button) button.disabled = false;
      });
  });
})();
