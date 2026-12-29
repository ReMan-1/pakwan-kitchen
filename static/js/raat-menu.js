/* ==========================================================================
   PAKWAN — Raat Bhari Kitchen menu
   * Add to cart with quantity controls (fetch to cart API)
   * Live cart badge update via pakwan.syncCart
   * Search filter on the Raat Bhari menu page
   ========================================================================== */
(function () {
  "use strict";

  const pakwan = window.pakwan;
  if (!pakwan) return;

  /* ---- quantity controls --------------------------------------------------- */
  document.querySelectorAll(".raat-card-actions").forEach(function (actions) {
    const minusBtn = actions.querySelector(".raat-qty-minus");
    const input = actions.querySelector(".raat-qty-input");
    const addBtn = actions.querySelector(".raat-add-to-cart");

    minusBtn.addEventListener("click", function () {
      let qty = parseInt(input.value, 10) || 1;
      if (qty > 1) input.value = qty - 1;
    });

    addBtn.addEventListener("click", function () {
      const card = addBtn.closest(".raat-menu-card");
      if (!card) return;
      const productId = card.dataset.productId;
      const qty = parseInt(input.value, 10) || 1;

      addBtn.classList.add("is-adding");
      addBtn.disabled = true;

      const body = new URLSearchParams({ product_id: productId, qty: String(qty) });
      pakwan.fetch("/cart/add/", { method: "POST", body: body })
        .then(function (response) {
          return response.json().then(function (payload) {
            return { ok: response.ok, payload: payload };
          });
        })
        .then(function (result) {
          addBtn.classList.remove("is-adding");
          addBtn.disabled = false;
          if (result.ok) {
            pakwan.toast("Added to cart", "success");
            pakwan.syncCart(result.payload);
            input.value = 1;
          } else {
            pakwan.toast(result.payload.message || "Could not add to cart.", "error");
          }
        })
        .catch(function () {
          addBtn.classList.remove("is-adding");
          addBtn.disabled = false;
          pakwan.toast("Network problem — please try again.", "error");
        });
    });
  });

  /* ---- search filtering on the menu page ---------------------------------- */
  const searchInput = document.querySelector(".raat-menu-search input[type=search]");
  const searchForm = document.querySelector(".raat-menu-search");
  if (searchInput && searchForm) {
    searchInput.addEventListener("input", function () {
      const term = searchInput.value.toLowerCase().trim();
      document.querySelectorAll(".raat-menu-card").forEach(function (card) {
        const name = card.dataset.productName || "";
        const match = term === "" || name.toLowerCase().includes(term);
        card.style.display = match ? "" : "none";
      });
    });
  }

})();
