/* ==========================================================================
   PAKWAN — cart page
   * quantity changes PATCH the cart via fetch and refresh totals in place
   * remove / clear reload (session-cart refs are indexes — stay authoritative)
   * promo apply / clear via fetch with live summary refresh
   ========================================================================== */
(function () {
  "use strict";

  const summary = document.querySelector("[data-cart-summary]");
  if (!summary && !document.querySelector(".cart-lines")) return;

  const pakwan = window.pakwan;
  let timer = null;

  function setSummary(payload) {
    if (!summary || !payload) return;
    const map = {
      "[data-subtotal]": payload.subtotal,
      "[data-discount]": payload.discount,
      "[data-delivery]": payload.delivery_fee,
      "[data-total]": payload.total,
    };
    Object.keys(map).forEach(function (selector) {
      const node = summary.querySelector(selector);
      if (node && map[selector] !== undefined) node.textContent = map[selector];
    });
    const count = summary.querySelector("[data-cart-count]");
    if (count && typeof payload.count === "number") count.textContent = payload.count;
    /* free-delivery meter */
    const wrap = summary.querySelector("[data-free-delivery]");
    if (wrap && payload.free_delivery_unlocked !== undefined) {
      wrap.classList.toggle("is-unlocked", payload.free_delivery_unlocked);
    }
    const fill = summary.querySelector("[data-fdp-fill]");
    if (fill && typeof payload.free_delivery_percent === "number") {
      fill.style.width = payload.free_delivery_percent + "%";
    }
    const remaining = summary.querySelector("[data-fdp-remaining]");
    if (remaining && payload.free_delivery_remaining !== undefined) {
      remaining.textContent = payload.free_delivery_unlocked
        ? "Rs. 0"
        : "Rs. " + payload.free_delivery_remaining;
    }
    pakwan.syncCart(payload);
  }

  function applyLines(payload) {
    if (!payload || !payload.lines) return;
    document.querySelectorAll(".cart-line[data-ref]").forEach(function (line) {
      const ref = line.dataset.ref;
      const fresh = payload.lines.find(function (l) { return String(l.ref) === String(ref); });
      if (!fresh) {
        line.remove();
        return;
      }
      const total = line.querySelector("[data-line-total]");
      if (total) total.textContent = fresh.line_total;
      const input = line.querySelector("input[type=number]");
      if (input && String(fresh.qty) !== String(input.value)) input.value = fresh.qty;
      line.classList.toggle("is-soldout", !fresh.is_available);
    });
  }

  function pushUpdate(ref, qty, input) {
    const body = new URLSearchParams({ ref: ref, qty: String(qty) });
    pakwan
      .fetch("/orders/cart/update/", { method: "POST", body: body })
      .then(function (response) {
        return response.json().then(function (payload) {
          return { ok: response.ok, payload: payload };
        });
      })
      .then(function (result) {
        if (result.ok) {
          applyLines(result.payload);
          setSummary(result.payload);
        } else {
          pakwan.toast(result.payload.message, "error");
          // restore the server's quantity for this line
          const fresh = (result.payload.lines || []).find(function (l) { return String(l.ref) === String(ref); });
          if (input && fresh) input.value = fresh.qty;
        }
      })
      .catch(function () {
        pakwan.toast("Network problem — please try again.", "error");
      });
  }

  /* ---- quantity steppers --------------------------------------------------- */
  document.querySelectorAll("[data-cart-stepper]").forEach(function (stepper) {
    const input = stepper.querySelector("input[type=number]");
    if (!input) return;
    const ref = stepper.dataset.cartStepper;
    input.addEventListener("change", function () {
      const qty = parseInt(input.value, 10);
      if (isNaN(qty)) return;
      window.clearTimeout(timer);
      timer = window.setTimeout(function () {
        pushUpdate(ref, qty, input);
      }, 350);
    });
  });

  /* ---- remove / clear ------------------------------------------------------- */
  document.querySelectorAll("form.js-cart-action").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      const action = form.dataset.action || "remove";
      const body = new URLSearchParams();
      if (action === "remove") body.set("ref", form.dataset.ref || "");
      pakwan
        .fetch(form.action, { method: "POST", body: body })
        .then(function (response) {
          return response.json().then(function (payload) {
            return { ok: response.ok, payload: payload };
          });
        })
        .then(function (result) {
          pakwan.toast(result.payload.message, result.ok ? "success" : "error");
          pakwan.syncCart(result.payload);
          if (result.ok) window.location.reload();
        })
        .catch(function () {
          pakwan.toast("Network problem — please try again.", "error");
        });
    });
  });

  /* ---- promo code ------------------------------------------------------------ */
  const promoForm = document.querySelector("form.js-promo-apply");
  if (promoForm) {
    promoForm.addEventListener("submit", function (event) {
      event.preventDefault();
      const submitter = event.submitter;
      const url = submitter && submitter.formAction ? submitter.formAction : promoForm.action;
      pakwan
        .fetch(url, { method: "POST", body: new FormData(promoForm) })
        .then(function (response) {
          return response.json().then(function (payload) {
            return { ok: response.ok, payload: payload };
          });
        })
        .then(function (result) {
          pakwan.toast(result.payload.message, result.ok ? "success" : "error");
          setSummary(result.payload);
          if (result.ok && submitter && submitter.classList.contains("js-promo-clear-link")) {
            window.location.reload(); // code removed → restore empty input
          }
        })
        .catch(function () {
          pakwan.toast("Network problem — please try again.", "error");
        });
    });
  }
})();
