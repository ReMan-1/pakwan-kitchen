/* ==========================================================================
   PAKWAN — checkout page
   * unconfigured payment gateways are disabled (server also refuses them)
   * delivery windows refresh from /orders/slots/ (live capacity)
   * pickup mode hides delivery fields and zeroes the delivery fee display
   ========================================================================== */
(function () {
  "use strict";

  const root = document.querySelector(".checkout-layout");
  const form = document.getElementById("checkoutForm");
  if (!root || !form) return;

  const pakwan = window.pakwan;
  const esewaReady = root.dataset.esewaReady === "1";
  const khaltiReady = root.dataset.khaltiReady === "1";
  const summary = document.querySelector("[data-checkout-summary]");

  const deliverySpan = summary ? summary.querySelector("[data-delivery]") : null;
  const totalSpan = summary ? summary.querySelector("[data-total]") : null;
  const subtotal = parseFloat((summary ? summary.dataset.subtotal : "0") || "0");
  const discount = parseFloat((summary ? summary.dataset.discount : "0") || "0");
  const serverFee = deliverySpan ? parseFloat(deliverySpan.textContent) || 0 : 0;

  /* ---- payment gateways ----------------------------------------------------- */
  function disableGateway(value) {
    const input = form.querySelector('input[name="payment_method"][value="' + value + '"]');
    if (!input) return;
    input.disabled = true;
    const label = input.closest("label");
    if (label) {
      label.style.opacity = ".45";
      label.title = "Not configured on the server — ask the administrator to add merchant keys.";
    }
    if (input.checked) {
      input.checked = false;
      const cod = form.querySelector('input[name="payment_method"][value="cod"]');
      if (cod) cod.checked = true;
      pakwan.toast(value.toUpperCase() + " is not configured — Cash on Delivery selected.", "warning", 6000);
    }
  }

  if (!esewaReady) disableGateway("esewa");
  if (!khaltiReady) disableGateway("khalti");

  const note = form.querySelector("[data-gateway-note]");
  if (note) {
    const missing = [];
    if (!esewaReady) missing.push("eSewa");
    if (!khaltiReady) missing.push("Khalti");
    if (missing.length) {
      note.textContent = missing.join(" and ") + " is not configured on this server (missing merchant keys), so only Cash on Delivery can be used.";
    }
  }

  /* ---- delivery windows ------------------------------------------------------ */
  const slotSelect = form.querySelector('select[name="slot"]');
  const slotGrid = document.querySelector(".slot-grid");
  const currentSlot = slotSelect ? slotSelect.value : "";

  function renderSlotGrid(payload) {
    if (!slotGrid) return;
    slotGrid.textContent = "";
    if (!payload.slots.length) {
      slotGrid.textContent = "No delivery windows available — try pickup or check back soon";
      return;
    }
    payload.slots.forEach(function (slot) {
      const label = document.createElement("label");
      label.className = "slot-option" + (!slot.remaining ? " slot-disabled" : "");
      const input = document.createElement("input");
      input.type = "radio";
      input.name = "slot";
      input.value = String(slot.id);
      if (!slot.remaining) input.disabled = true;
      label.appendChild(input);
      const content = document.createElement("div");
      content.className = "slot-content";
      content.innerHTML = `
        <span class="slot-date">${slot.date_label || slot.date}</span>
        <span class="slot-time">${slot.label}</span>
        <span class="slot-remaining">${slot.remaining} left</span>
      `;
      label.appendChild(content);
      label.addEventListener("click", function () {
        if (!slot.remaining) return;
        slotSelect.value = String(slot.id);
        slotGrid.querySelectorAll(".slot-option").forEach(function (l) {
          l.classList.remove("selected");
        });
        label.classList.add("selected");
      });
      slotGrid.appendChild(label);
    });
  }

  function refreshSlots() {
    if (!slotSelect || !root.dataset.slotsUrl) return;
    pakwan
      .fetch(root.dataset.slotsUrl, { method: "GET" })
      .then(function (response) {
        return response.json();
      })
      .then(function (payload) {
        const selected = slotSelect.value || currentSlot;
        slotSelect.textContent = "";
        if (!payload.slots.length) {
          const option = document.createElement("option");
          option.value = "";
          option.textContent = "No delivery windows available — try pickup or check back soon";
          slotSelect.appendChild(option);
          slotGrid.textContent = "No delivery windows available — try pickup or check back soon";
          return;
        }
        payload.slots.forEach(function (slot) {
          const option = document.createElement("option");
          option.value = String(slot.id);
          option.textContent = slot.label + " · " + slot.remaining + " left";
          slotSelect.appendChild(option);
        });
        if (selected && payload.slots.some(function (slot) { return String(slot.id) === String(selected); })) {
          slotSelect.value = selected;
        }
        // Render grid if it exists
        if (slotGrid) {
          slotGrid.textContent = "";
          payload.slots.forEach(function (slot) {
            const label = document.createElement("label");
            label.className = "slot-option" + (!slot.remaining ? " slot-disabled" : "");
            const input = document.createElement("input");
            input.type = "radio";
            input.name = "slot";
            input.value = String(slot.id);
            if (!slot.remaining) input.disabled = true;
            label.appendChild(input);
            const content = document.createElement("div");
            content.className = "slot-content";
            content.innerHTML = `
              <span class="slot-date">${slot.date_label || slot.date}</span>
              <span class="slot-time">${slot.label}</span>
              <span class="slot-remaining">${slot.remaining} left</span>
            `;
            label.appendChild(content);
            label.addEventListener("click", function () {
              if (!slot.remaining) return;
              slotSelect.value = String(slot.id);
              slotGrid.querySelectorAll(".slot-option").forEach(function (l) {
                l.classList.remove("selected");
              });
              label.classList.add("selected");
            });
            slotGrid.appendChild(label);
          });
          // Restore selection if previously selected
          if (selected && slotSelect.value === String(selected)) {
            const label = slotGrid.querySelector(`label input[value="${selected}"]`).closest("label");
            if (label) label.classList.add("selected");
          }
        }
      })
      .catch(function () {
        /* keep the server-rendered options on network failure */
      });
  }

  refreshSlots();
  window.setInterval(refreshSlots, 60000);

  /* ---- pickup vs delivery ------------------------------------------------------ */
  const deliveryOnlyFields = form.querySelectorAll("[data-delivery-only]");
  const orderTypeInputs = form.querySelectorAll('input[name="order_type"]');

  function refreshTotalsFor(orderType) {
    if (!deliverySpan || !totalSpan) return;
    const fee = orderType === "pickup" ? 0 : serverFee;
    deliverySpan.textContent = fee.toFixed(2);
    totalSpan.textContent = (subtotal - discount + fee).toFixed(2);
  }

  function syncDeliveryFields() {
    let selected = "delivery";
    orderTypeInputs.forEach(function (input) {
      if (input.checked) selected = input.value;
    });
    const isDelivery = selected !== "pickup";
    deliveryOnlyFields.forEach(function (field) {
      field.style.display = isDelivery ? "" : "none";
      field.querySelectorAll("input, select").forEach(function (control) {
        control.disabled = !isDelivery;
      });
    });
    refreshTotalsFor(selected);
  }

  orderTypeInputs.forEach(function (input) {
    input.addEventListener("change", syncDeliveryFields);
  });
  syncDeliveryFields();

  /* ---- saved address selection ------------------------------------------------ */
  const savedRadios = form.querySelectorAll('input[name="saved_address"]');
  const addressField = form.querySelector('textarea[name="delivery_address"]');
  const nameField = form.querySelector('input[name="customer_name"]');
  const phoneField = form.querySelector('input[name="phone"]');

  if (savedRadios.length && addressField) {
    function applyAddress() {
      savedRadios.forEach(function (radio) {
        if (!radio.checked) return;
        const value = radio.value;
        if (value === "new") return;
        addressField.value = radio.dataset.address || "";
        if (nameField && !nameField.value) nameField.value = radio.dataset.name || "";
        if (phoneField && !phoneField.value) phoneField.value = radio.dataset.phone || "";
      }
      addressField.dispatchEvent(new Event("input"));
    }
    savedRadios.forEach(function (radio) {
      radio.addEventListener("change", applyAddress);
    });
    applyAddress();
  }
})();
