/* ==========================================================================
   PAKWAN — wishlist quick-add (AJAX)
   Toggles the heart icon and shows a toast without page reload.
   ========================================================================== */
(function () {
  "use strict";

  document.querySelectorAll("form.js-wishlist-add").forEach(function (form) {
    const btn = form.querySelector('button[type="button"]');
    const heart = btn.querySelector(".ico-heart");
    const productId = btn.dataset.productId;

    form.addEventListener("submit", function (event) {
      event.preventDefault();

      const formData = new FormData();
      formData.append("product_id", productId);

      window.pakwan.fetch("/orders/wishlist/add-quick/", {
        method: "POST",
        body: formData,
        headers: {
          "X-Requested-With": "XMLHttpRequest",
          Accept: "application/json",
        },
      })
        .then(function (response) {
          if (!response.ok) throw new Error("status " + response.status);
          return response.json();
        })
        .then(function (data) {
          if (data.created) {
            heart.textContent = "♥";
            btn.classList.add("btn-wishlist-added");
            btn.title = "Remove from wishlist";
            window.pakwan.toast(data.message, "success");
          } else {
            window.pakwan.toast(data.message, "info");
          }
        })
        .catch(function () {
          window.pakwan.toast("Could not save to wishlist — please try again.", "error");
        });
    });
  });
})();
