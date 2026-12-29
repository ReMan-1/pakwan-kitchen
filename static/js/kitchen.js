/* ==========================================================================
   PAKWAN — live kitchen queue board
   * renders order cards from the JSON feed (no server-rendered duplicates)
   * polls the feed every 10 s (skips background tabs)
   * status actions + staff assignment POST straight to the kitchen endpoints
   * filter chips (status) and a sync clock
   ========================================================================== */
(function () {
  "use strict";

  const board = document.getElementById("queueBoard");
  if (!board) return;

  const pakwan = window.pakwan;
  const feedUrl = board.dataset.feedUrl;
  const actionBase = board.dataset.actionBase || "/kitchen/orders/";
  const assignBase = board.dataset.assignBase || actionBase;
  const staffTemplate = document.getElementById("staffOptions");
  const recentList = document.getElementById("recentList");
  const clock = document.querySelector("[data-queue-clock]");

  const POLL_MS = 10000;
  let activeFilter = "all";
  let cached = null;

  /* kitchen_order_action expects an action verb, the feed exposes a status */
  const ACTION_VERB = {
    accepted: "accept",
    preparing: "prepare",
    ready: "ready",
    dispatched: "dispatch",
    delivered: "deliver",
    cancelled: "cancel",
  };

  function fmtTime(iso) {
    const date = new Date(iso);
    if (isNaN(date.getTime())) return "";
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function esc(value) {
    return pakwan.escapeHtml(value);
  }

  function money(value) {
    const num = parseFloat(value);
    return "Rs. " + (isNaN(num) ? value : num.toFixed(2));
  }

  /* ------------------------------------------------------------------ cards */
  function card(order) {
    const priorityBadge =
      order.priority && order.priority !== "normal"
        ? '<span class="badge badge-amber prio-' + esc(order.priority) + '">' + esc(order.priority_label) + "</span>"
        : "";
    const paymentBadge = order.payment_method
      ? '<span class="badge pay-' + esc(order.payment_status || "pending") + '">' +
        esc(order.payment_method) + (order.payment_status ? " · " + esc(order.payment_status) : "") + "</span>"
      : "";

    const items = (order.items || [])
      .map(function (item) {
        return (
          '<div class="qi"><span>' +
          esc(item.qty) + " × " + esc(item.name) +
          ' <small>' + esc(item.brand) + (item.options ? " · " + esc(item.options) : "") + "</small></span>" +
          "<span>" + money(item.line_total) + "</span></div>"
        );
      })
      .join("");

    const actions = (order.next_actions || [])
      .map(function (action) {
        const verb = ACTION_VERB[action.value] || action.value;
        const cls = action.value === "cancelled" ? "btn-ghost" : "btn-primary";
        return (
          '<form class="js-queue-action" data-order="' + esc(order.id) + '" data-action="' + esc(verb) + '">' +
          '<button class="btn ' + cls + ' btn-sm" type="submit">' + esc(action.label) + "</button></form>"
        );
      })
      .join("");

    return (
      '<article class="queue-card' + (order.status === "cancelled" ? " is-cancelled" : "") + '" data-order-card="' + esc(order.id) + '">' +
      '<div class="queue-card-head">' +
      "<strong>" + esc(order.number) + "</strong>" + priorityBadge +
      '<span class="badge status-' + esc(order.status) + '">' + esc(order.status_label) + "</span>" +
      '<span class="badge">' + esc(order.order_type_label) + "</span>" +
      '<span class="time">' + fmtTime(order.created_at) + "</span>" +
      "</div>" +
      '<p class="queue-meta"><strong>' + esc(order.customer) + "</strong> · " + esc(order.phone) +
      (order.address ? " · " + esc(order.address) : "") + "</p>" +
      (order.slot ? '<p class="queue-meta">Window: ' + esc(order.slot) + "</p>" : "") +
      (order.notes ? '<p class="queue-meta">Note: ' + esc(order.notes) + "</p>" : "") +
      (order.assigned_to ? '<p class="queue-meta">Assigned: ' + esc(order.assigned_to) + "</p>" : "") +
      '<div class="queue-items">' + (items || '<p class="queue-meta">No items recorded.</p>') + "</div>" +
      '<div class="queue-foot"><span>Total <strong>' + money(order.total) + "</strong>" +
      (order.eta_minutes ? " · ETA ~" + esc(order.eta_minutes) + " min" : "") + "</span>" + paymentBadge + "</div>" +
      '<div class="queue-actions">' + (actions || '<span class="badge">No further moves</span>') + "</div>" +
      '<div class="queue-assign js-assign" data-order="' + esc(order.id) + '">' +
      '<select aria-label="Assign staff for ' + esc(order.number) + '">' +
      '<option value="">— assign —</option>' +
      '<option value="me">Myself</option>' +
      (staffTemplate ? staffTemplate.innerHTML : "") +
      "</select>" +
      '<input type="number" min="1" max="180" placeholder="ETA min" aria-label="ETA minutes for ' + esc(order.number) + '">' +
      '<select aria-label="Priority for ' + esc(order.number) + '">' +
      '<option value="">Priority…</option>' +
      '<option value="normal">Normal</option><option value="high">High</option><option value="urgent">Urgent</option>' +
      "</select>" +
      '<button class="btn btn-dark btn-sm" type="button">Save</button>' +
      "</div>" +
      "</article>"
    );
  }

  function recentCard(order) {
    return (
      '<article class="queue-card">' +
      '<div class="queue-card-head"><strong>' + esc(order.number) + "</strong>" +
      '<span class="badge status-' + esc(order.status) + '">' + esc(order.status_label) + "</span>" +
      '<span class="time">' + fmtTime(order.created_at) + "</span></div>" +
      '<p class="queue-meta">' + esc(order.customer) + " · " + esc(order.order_type_label) + "</p>" +
      '<div class="queue-foot"><span><strong>' + money(order.total) + "</strong></span>" +
      (order.payment_method ? '<span class="badge pay-' + esc(order.payment_status || "pending") + '">' + esc(order.payment_method) + "</span>" : "") +
      "</div></article>"
    );
  }

  /* ---------------------------------------------------------------- render */
  function render() {
    if (!cached) return;

    const orders = cached.orders || [];
    const visible = activeFilter === "all" ? orders : orders.filter(function (o) { return o.status === activeFilter; });
    board.innerHTML = visible.length
      ? visible.map(card).join("")
      : '<p class="empty-state">No orders in this view right now — the board updates automatically.</p>';

    if (recentList) {
      const recent = cached.recent || [];
      recentList.innerHTML = recent.length
        ? recent.map(recentCard).join("")
        : '<p class="muted">No closed orders yet.</p>';
    }

    document.querySelectorAll("[data-queue-filter]").forEach(function (chip) {
      const status = chip.dataset.queueFilter;
      const label = status.charAt(0).toUpperCase() + status.slice(1);
      const count = status === "all"
        ? orders.length
        : (cached.counts && cached.counts[status]) || orders.filter(function (o) { return o.status === status; }).length;
      chip.textContent = label + (count ? " (" + count + ")" : "");
      chip.classList.toggle("active", status === activeFilter);
    });
  }

  /* --------------------------------------------------------------- polling */
  function syncClock() {
    if (!clock) return;
    if (clock.dataset.syncedAt) {
      const seconds = Math.round((Date.now() - Number(clock.dataset.syncedAt)) / 1000);
      clock.textContent = "Updated " + new Date(Number(clock.dataset.syncedAt)).toLocaleTimeString() + " · " + seconds + "s ago";
    } else {
      clock.textContent = "syncing…";
    }
  }

  function loadFeed() {
    if (document.hidden) return;
    pakwan
      .fetch(feedUrl, { method: "GET" })
      .then(function (response) {
        if (!response.ok) throw new Error("feed " + response.status);
        return response.json();
      })
      .then(function (payload) {
        cached = payload;
        render();
        if (clock) {
          clock.dataset.syncedAt = String(Date.now());
          syncClock();
        }
      })
      .catch(function () {
        if (clock) clock.textContent = "Feed offline — retrying…";
      });
  }

  document.querySelectorAll("[data-queue-filter]").forEach(function (chip) {
    chip.addEventListener("click", function () {
      activeFilter = chip.dataset.queueFilter || "all";
      render();
    });
  });

  window.setInterval(syncClock, 1000);
  loadFeed();
  window.setInterval(loadFeed, POLL_MS);

  /* -------------------------------------------------------------- mutations */
  board.addEventListener("submit", function (event) {
    const form = event.target.closest("form.js-queue-action");
    if (!form) return;
    event.preventDefault();
    submitAction(form.dataset.order, form.dataset.action);
  });

  board.addEventListener("click", function (event) {
    const save = event.target.closest(".js-assign button[type=button]");
    if (!save) return;
    const row = save.closest(".js-assign");
    const selects = row.querySelectorAll("select");
    const staffId = selects[0].value;
    const priority = selects[1].value;
    const eta = row.querySelector('input[type=number]').value;
    submitAssign(row.dataset.order, { staff_id: staffId, eta_minutes: eta, priority: priority });
  });

  function submitAction(orderId, action) {
    const body = new URLSearchParams({ action: action });
    pakwan
      .fetch(actionBase + orderId + "/action/", { method: "POST", body: body })
      .then(function (response) {
        return response.json().then(function (payload) {
          return { ok: response.ok, payload: payload };
        });
      })
      .then(function (result) {
        pakwan.toast(result.payload.message, result.ok ? "success" : "error");
        loadFeed();
      })
      .catch(function () {
        pakwan.toast("Network problem — the move was not applied.", "error");
      });
  }

  function submitAssign(orderId, fields) {
    if (!fields.staff_id && !fields.eta_minutes && !fields.priority) {
      pakwan.toast("Pick staff, an ETA or a priority first.", "warning");
      return;
    }
    const body = new URLSearchParams();
    Object.keys(fields).forEach(function (key) {
      if (fields[key]) body.set(key, fields[key]);
    });
    pakwan
      .fetch(assignBase + orderId + "/assign/", { method: "POST", body: body })
      .then(function (response) {
        return response.json().then(function (payload) {
          return { ok: response.ok, payload: payload };
        });
      })
      .then(function (result) {
        pakwan.toast(result.payload.message, result.ok ? "success" : "error");
        loadFeed();
      })
      .catch(function () {
        pakwan.toast("Network problem — assignment not saved.", "error");
      });
  }
})();
