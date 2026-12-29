/* ==========================================================================
   PAKWAN — live order tracking
   * polls the server status endpoint every data-poll-ms
   * reloads the page the moment status or payment state changes
   ========================================================================== */
(function () {
  "use strict";

  const track = document.querySelector("[data-track]");
  if (!track) return;

  const pakwan = window.pakwan;
  const url = track.dataset.statusUrl;
  if (!url) return;

  const pollMs = parseInt(track.dataset.pollMs || "12000", 10) || 12000;
  let lastStatus = track.dataset.initialStatus || "";
  let lastPayment = track.dataset.initialPayment || "";

  function check() {
    if (document.hidden) return; // save requests while the tab is in the background
    pakwan
      .fetch(url, { method: "GET" })
      .then(function (response) {
        if (!response.ok) throw new Error("status " + response.status);
        return response.json();
      })
      .then(function (payload) {
        const statusChanged = payload.status && payload.status !== lastStatus;
        const paymentChanged =
          (payload.payment_status || "") !== lastPayment && payload.payment_status !== undefined;

        if (statusChanged || paymentChanged) {
          const statusLabels = {
            "new": "New order placed",
            "accepted": "Order accepted",
            "preparing": "Your food is being prepared",
            "ready": "Order is ready",
            "dispatched": "Order has been dispatched",
            "out_for_delivery": "Your order is out for delivery",
            "delivered": "Order delivered",
            "cancelled": "Order cancelled",
          };
          const label = statusLabels[payload.status] || "Order status updated";
          window.pakwan.toast(label, "success");
          window.setTimeout(function () {
            window.location.reload();
          }, 1500);
          return;
        }
        // same state — keep the "updated" label fresh
        const eta = track.querySelector("[data-eta]");
        if (eta && payload.eta_minutes) eta.textContent = "~" + payload.eta_minutes + " min";
        // let the map script follow the rider's live position (if any)
        window.dispatchEvent(new CustomEvent("pakwan:track-poll", { detail: payload }));
      })
      .catch(function () {
        /* transient network errors are ignored — next tick retries */
      });
  }

  window.setInterval(check, pollMs);
})();
