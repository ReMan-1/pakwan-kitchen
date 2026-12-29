/* ==========================================================================
   PAKWAN — shared front-end helpers (loaded on every page)
   * CSRF-aware fetch          * toast messages       * cart badge
   * quick-add forms           * quantity steppers    * confirm dialogs
   * mobile nav toggle
   ========================================================================== */
(function () {
  "use strict";

  /* ---- CSRF -------------------------------------------------------------- */
  function getCookie(name) {
    const row = document.cookie.split("; ").find(function (c) {
      return c.startsWith(name + "=");
    });
    return row ? decodeURIComponent(row.split("=").slice(1).join("=")) : "";
  }

  /**
   * fetch wrapper for same-origin POST/GET that Django can verify:
   *  - sends X-CSRFToken (unsafe methods)
   *  - sends X-Requested-With + Accept: application/json (server answers JSON)
   */
  function csrfFetch(url, options) {
    options = options || {};
    const headers = Object.assign(
      {
        "X-Requested-With": "XMLHttpRequest",
        Accept: "application/json",
      },
      options.headers || {}
    );
    if (!["GET", "HEAD", "OPTIONS"].includes((options.method || "GET").toUpperCase())) {
      headers["X-CSRFToken"] = getCookie("csrftoken");
    }
    return fetch(url, Object.assign({}, options, { headers: headers, credentials: "same-origin" }));
  }

  /* ---- toasts ------------------------------------------------------------ */
  function toastHost() {
    let host = document.querySelector("[data-toasts]");
    if (!host) {
      host = document.createElement("div");
      host.setAttribute("data-toasts", "");
      host.className = "toasts";
      document.body.appendChild(host);
    }
    return host;
  }

  function toast(message, kind, ms) {
    if (!message) return;
    const host = toastHost();
    const node = document.createElement("div");
    node.className = "toast toast-" + (kind || "info");
    node.textContent = message;
    const close = document.createElement("button");
    close.className = "toast-close";
    close.setAttribute("aria-label", "Dismiss");
    close.textContent = "×";
    close.addEventListener("click", function () {
      node.remove();
    });
    node.appendChild(close);
    host.appendChild(node);
    const ttl = ms || (kind === "error" ? 6500 : 4200);
    window.setTimeout(function () {
      node.remove();
    }, ttl);
  }

  /* ---- server-rendered toasts: close + auto-dismiss ---------------------- */
  document.querySelectorAll("[data-toasts] .toast").forEach(function (node) {
    const close = node.querySelector(".toast-close");
    if (close) close.addEventListener("click", function () { node.remove(); });
    window.setTimeout(function () { node.remove(); }, 5000);
  });

  /* ---- cart badge -------------------------------------------------------- */
  function updateCartBadges(count) {
    if (count === null || count === undefined) return;
    document.querySelectorAll("[data-cart-badge]").forEach(function (badge) {
      badge.textContent = count;
      /* restart the pop animation whenever the count changes */
      badge.classList.remove("is-updated");
      void badge.offsetWidth; // reflow to retrigger the CSS animation
      badge.classList.add("is-updated");
    });
  }

  /** Any payload with a `count` (cart endpoints) refreshes the header badge. */
  function syncCartFromPayload(payload) {
    if (payload && typeof payload.count === "number") updateCartBadges(payload.count);
  }

  /* ---- quick add (menu cards) -------------------------------------------- */
  document.querySelectorAll("form.js-quick-add").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      const button = form.querySelector("button[type=submit]");
      if (button) button.disabled = true;
      csrfFetch(form.action, { method: "POST", body: new FormData(form) })
        .then(function (response) {
          return response.json().then(function (payload) {
            return { ok: response.ok, payload: payload };
          });
        })
        .then(function (result) {
          toast(result.payload.message, result.ok ? "success" : "error");
          syncCartFromPayload(result.payload);
          if (button) button.disabled = false;
        })
        .catch(function () {
          toast("Network problem — please try again.", "error");
          if (button) button.disabled = false;
        });
    });
  });

  /* ---- quantity steppers -------------------------------------------------- */
  document.querySelectorAll("[data-stepper]").forEach(function (stepper) {
    const input = stepper.querySelector("input[type=number]");
    if (!input) return;
    stepper.querySelectorAll("button[data-step]").forEach(function (button) {
      button.addEventListener("click", function () {
        const min = parseInt(input.min || "1", 10);
        const max = parseInt(input.max || "99", 10);
        const current = parseInt(input.value || String(min), 10) || min;
        const next = Math.min(max, Math.max(isNaN(min) ? 1 : min, current + parseInt(button.dataset.step, 10)));
        if (next === current && current === min) return;
        input.value = String(next);
        input.dispatchEvent(new Event("change", { bubbles: true }));
        input.dispatchEvent(new Event("input", { bubbles: true }));
      });
    });
  });

  /* ---- confirm-before-submit forms ---------------------------------------- */
  document.querySelectorAll("form.js-confirm").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      const question = form.dataset.confirm || "Are you sure?";
      if (!window.confirm(question)) event.preventDefault();
    });
  });

  /* ---- mobile nav ---------------------------------------------------------- */
  const navToggle = document.getElementById("navToggle");
  const mainNav = document.getElementById("mainNav");
  if (navToggle && mainNav) {
    navToggle.addEventListener("click", function () {
      const open = mainNav.classList.toggle("open");
      navToggle.setAttribute("aria-expanded", open ? "true" : "false");
      navToggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
    });
  }

  /* ---- promo countdown pills (offers page) ---------------------------------- */
  document.querySelectorAll("[data-countdown]").forEach(function (node) {
    const raw = node.getAttribute("data-countdown");
    if (!raw) return;
    const end = new Date(raw + "T23:59:59");
    if (isNaN(end.getTime())) return;
    function tick() {
      const diff = end.getTime() - Date.now();
      if (diff <= 0) {
        node.textContent = "Last day!";
        return;
      }
      const d = Math.floor(diff / 86400000);
      const h = Math.floor((diff % 86400000) / 3600000);
      const m = Math.floor((diff % 3600000) / 60000);
      node.textContent = "Ends in " + (d ? d + "d " : "") + h + "h " + m + "m";
    }
    tick();
    window.setInterval(tick, 30000);
  });

  /* ---- celebration confetti (delivered tracking page) ----------------------- */
  document.querySelectorAll("[data-confetti]").forEach(function (zone) {
    const colors = ["#0b5cd5", "#d97706", "#1f9d55", "#1d4ed8", "#c2447f", "#e9b44c"];
    for (let i = 0; i < 80; i++) {
      const piece = document.createElement("span");
      piece.className = "confetti-piece";
      piece.style.left = Math.random() * 100 + "%";
      piece.style.background = colors[i % colors.length];
      piece.style.width = 5 + Math.random() * 7 + "px";
      piece.style.height = 8 + Math.random() * 9 + "px";
      piece.style.animationDelay = Math.random() * 0.9 + "s";
      piece.style.animationDuration = 2.1 + Math.random() * 2 + "s";
      piece.style.transform = "rotate(" + Math.random() * 360 + "deg)";
      if (Math.random() > 0.6) piece.style.borderRadius = "50%";
      zone.appendChild(piece);
      window.setTimeout(function () { piece.remove(); }, 5200);
    }
  });

  /* ---- frosted-glass header on scroll ---------------------------------------- */
  const header = document.querySelector(".site-header");
  if (header) {
    const updateHeader = function () {
      header.classList.toggle("is-scrolled", window.scrollY > 10);
    };
    updateHeader();
    window.addEventListener("scroll", updateHeader, { passive: true });
  }

  /* ---- scroll reveal --------------------------------------------------------- */
  document.documentElement.classList.add("js");
  const revealEls = document.querySelectorAll(".reveal, .product-grid.staggered");
  if ("IntersectionObserver" in window && revealEls.length) {
    const revealObserver = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          revealObserver.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08, rootMargin: "0px 0px -6% 0px" });
    revealEls.forEach(function (el) { revealObserver.observe(el); });
  } else {
    revealEls.forEach(function (el) { el.classList.add("is-visible"); });
  }

  /* ---- light / dark theme -------------------------------------------------- */
  document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const root = document.documentElement;
      const dark = root.getAttribute("data-theme") === "dark";
      if (dark) {
        root.removeAttribute("data-theme");
        try { localStorage.setItem("pakwan-theme", "light"); } catch (e) { /* private mode */ }
      } else {
        root.setAttribute("data-theme", "dark");
        try { localStorage.setItem("pakwan-theme", "dark"); } catch (e) { /* private mode */ }
      }
    });
  });

  /* ---- public helpers ------------------------------------------------------ */
  window.pakwan = {
    csrfToken: getCookie("csrftoken"),
    fetch: csrfFetch,
    toast: toast,
    updateCartBadges: updateCartBadges,
    syncCart: syncCartFromPayload,
    escapeHtml: function (value) {
      return String(value === null || value === undefined ? "" : value)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
    },
  };
})();

/* ==========================================================================
   PAKWAN — cart drawer & quick view
   ========================================================================== */
(function () {
  "use strict";

  const cartDrawer = document.getElementById("cartDrawer");
  const cartDrawerOverlay = document.getElementById("cartDrawerOverlay");
  const cartDrawerClose = document.querySelector(".cart-drawer-close");
  const cartDrawerItems = document.getElementById("cartDrawerItems");
  const cartDrawerTotal = document.getElementById("cartDrawerTotal");
  const cartTrigger = document.querySelector("[data-cart-drawer-trigger]");
  const quickViewModal = document.getElementById("quickViewModal");
  const qvClose = document.getElementById("qvClose");
  const qvPanel = document.querySelector(".qv-panel");
  const qvMedia = document.getElementById("qvMedia");
  const qvBrand = document.getElementById("qvBrand");
  const qvTitle = document.getElementById("qvTitle");
  const qvRating = document.getElementById("qvRating");
  const qvPrice = document.getElementById("qvPrice");
  const qvOptions = document.getElementById("qvOptions");
  const qvQtyInput = document.getElementById("qvQty");
  const qvAddToCart = document.getElementById("qvAddToCart");
  const qvCancel = document.getElementById("qvCancel");

  /* ---- cart drawer -------------------------------------------------------- */
  function openCartDrawer() {
    if (cartDrawer) cartDrawer.classList.add("is-open");
    if (cartDrawerOverlay) cartDrawerOverlay.classList.add("is-visible");
    refreshCartDrawer();
  }

  function closeCartDrawer() {
    if (cartDrawer) cartDrawer.classList.remove("is-open");
    if (cartDrawerOverlay) cartDrawerOverlay.classList.remove("is-visible");
  }

  if (cartTrigger) cartTrigger.addEventListener("click", function (e) {
    e.preventDefault();
    openCartDrawer();
  });
  if (cartDrawerClose) cartDrawerClose.addEventListener("click", closeCartDrawer);
  if (cartDrawerOverlay) cartDrawerOverlay.addEventListener("click", closeCartDrawer);

  /* ---- cart drawer rendering ---------------------------------------------- */
  async function refreshCartDrawer() {
    if (!cartDrawerItems) return;
    try {
      const res = await pakwan.fetch("/orders/cart/", { method: "GET" });
      const html = await res.text();
      // extract cart lines and total from the cart page HTML
      const temp = document.createElement("div");
      temp.innerHTML = html;
      const lines = temp.querySelectorAll(".cart-line[data-ref]");
      const summary = temp.querySelector("[data-cart-summary]");
      const totalNode = summary ? summary.querySelector("[data-total]") : null;

      cartDrawerItems.innerHTML = "";
      if (lines.length === 0) {
        cartDrawerItems.innerHTML = '<div class="cart-drawer-empty"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 3l18 18"/><path d="M20 22l3.5-3.5L22 15.5l-3.5-3.5"/><path d="M2 22l3.5-3.5L7 15.5l3.5 3.5"/></svg><p>Your cart is empty</p></div>';
        if (cartDrawerTotal) cartDrawerTotal.textContent = "Rs. 0";
        return;
      }
      lines.forEach(function (line) {
        const item = document.createElement("div");
        item.className = "cart-drawer-item";
        const img = line.querySelector("img") || document.createElement("img");
        const nameNode = line.querySelector(".product-name a") || line.querySelector(".product-name");
        const priceNode = line.querySelector(".price");
        const qtyInput = line.querySelector("input[type=number]");
        item.innerHTML = `
          <img src="${img ? img.src : ''}" alt="${nameNode ? nameNode.textContent : ''}" loading="lazy" style="width:64px;height:48px;object-fit:cover;border-radius:8px">
          <div class="cart-drawer-item-info">
            <div class="cart-drawer-item-name">${nameNode ? nameNode.textContent.trim() : 'Item'}</div>
            <div class="cart-drawer-item-options">${line.querySelector('.options') ? line.querySelector('.options').textContent.trim() : ''}</div>
          </div>
          <div class="cart-drawer-item-qty">
            <button type="button" data-step="-1">−</button>
            <input type="number" value="${qtyInput ? qtyInput.value : 1}" min="1" max="99">
            <button type="button" data-step="1">+</button>
          </div>
          <div class="cart-drawer-item-price">${priceNode ? priceNode.textContent : ''}</div>
        `;
        cartDrawerItems.appendChild(item);
      });
      if (cartDrawerTotal && totalNode) cartDrawerTotal.textContent = totalNode.textContent;
    } catch (e) {
      cartDrawerItems.innerHTML = '<div class="cart-drawer-empty"><p>Unable to load cart</p></div>';
    }
  }

  /* ---- quick view modal --------------------------------------------------- */
  function openQuickView(product) {
    if (!quickViewModal) return;
    qvBrand.textContent = product.brand || "";
    qvTitle.textContent = product.name || "";
    qvPrice.textContent = "Rs. " + (product.price || "0");
    const media = qvMedia.querySelector("img");
    if (media && product.image) media.src = product.image;

    // build options
    qvOptions.innerHTML = "";
    if (product.option_groups) {
      product.option_groups.forEach(function (group) {
        const groupEl = document.createElement("div");
        groupEl.className = "qv-option-group";
        groupEl.innerHTML = '<label class="qv-option-label">' + escapeHtml(group.name) + '</label><div class="qv-option-pills"></div>';
        const pills = groupEl.querySelector(".qv-option-pills");
        group.options.forEach(function (opt) {
          const pill = document.createElement("button");
          pill.type = "button";
          pill.className = "qv-option-pill";
          pill.textContent = opt.name + (opt.price_delta ? " +Rs. " + opt.price_delta : "");
          pill.dataset.option = opt.name;
          pill.dataset.delta = opt.price_delta || 0;
          pill.addEventListener("click", function () {
            pills.querySelectorAll(".qv-option-pill").forEach(function (p) { p.classList.remove("selected"); });
            pill.classList.add("selected");
          });
          if (opt.is_default) pill.classList.add("selected");
          pills.appendChild(pill);
        });
        qvOptions.appendChild(groupEl);
      });
    } else {
      qvOptions.innerHTML = '<p style="font-size:.8rem;color:var(--muted);">No options available</p>';
    }

    qvQtyInput.value = 1;
    quickViewModal.classList.add("is-open");
    document.body.style.overflow = "hidden";
  }

  function closeQuickView() {
    if (!quickViewModal) return;
    quickViewModal.classList.remove("is-open");
    document.body.style.overflow = "";
  }

  if (qvClose) qvClose.addEventListener("click", closeQuickView);
  if (qvCancel) qvCancel.addEventListener("click", closeQuickView);
  quickViewModal.addEventListener("click", function (e) {
    if (e.target === quickViewModal) closeQuickView();
  });

  /* ---- quick view button on product cards --------------------------------- */
  document.querySelectorAll("button.btn-quick-view").forEach(function (btn) {
    btn.addEventListener("click", function (e) {
      e.preventDefault();
      e.stopPropagation();
      const product = {
        name: btn.dataset.productName,
        brand: btn.dataset.productBrand,
        price: btn.dataset.productPrice,
        image: btn.dataset.productImage,
        featured: btn.dataset.productFeatured === "true",
        option_groups: [], // quick view shows no options by default; add from product detail if needed
      };
      openQuickView(product);
    });
  });

  /* ---- quick add buttons with animation ---------------------------------- */
  document.querySelectorAll("form.js-quick-add").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      const button = form.querySelector("button[type=submit]");
      const productCard = form.closest(".product-card");
      const productName = productCard ? productCard.querySelector(".product-name a")?.textContent : "";
      const productPrice = productCard ? productCard.querySelector(".price")?.textContent : "";
      const productImage = productCard ? productCard.querySelector(".product-media img")?.src : "";
      const productBrand = productCard ? productCard.querySelector(".brand-chip")?.textContent : "";

      if (button) {
        button.classList.add("is-adding");
        button.textContent = "Adding…";
      }
      console.log("Quick add URL:", form.action);

      csrfFetch(form.action, { method: "POST", body: new FormData(form) })
        .then(function (response) {
          return response.json().then(function (payload) {
            return { ok: response.ok, payload: payload };
          });
        })
        .then(function (result) {
          if (result.ok) {
            pakwan.toast(result.payload.message, "success");
            pakwan.syncCart(result.payload);
            openCartDrawer();
            // reset button
            button.classList.remove("is-adding");
            button.textContent = "Add";
          } else {
            pakwan.toast(result.payload.message, "error");
            button.classList.remove("is-adding");
            button.textContent = "Add";
          }
        })
        .catch(function () {
          pakwan.toast("Network problem — please try again.", "error");
          if (button) {
            button.classList.remove("is-adding");
            button.textContent = "Add";
          }
        });
    });
  });

  /* ---- quick add from quick view modal ---------------------------------- */
  if (qvAddToCart) {
    qvAddToCart.addEventListener("click", function () {
      const qty = parseInt(qvQtyInput.value, 10) || 1;
      const selectedPills = qvOptions.querySelectorAll(".qv-option-pill.selected");
      const optionIds = Array.from(selectedPills).map(function (p) { return p.dataset.option || ""; });
      const body = new URLSearchParams();
      body.set("qty", String(qty));
      optionIds.forEach(function (id, i) { body.append("option_ids[]", id); });

      qvAddToCart.disabled = true;
      qvAddToCart.textContent = "Adding…";

      pakwan.fetch("/cart/add/", { method: "POST", body: body })
        .then(function (response) {
          return response.json().then(function (payload) {
            return { ok: response.ok, payload: payload };
          });
        })
        .then(function (result) {
          qvAddToCart.disabled = false;
          qvAddToCart.textContent = "Add to Cart";
          if (result.ok) {
            pakwan.toast(result.payload.message, "success");
            pakwan.syncCart(result.payload);
            openCartDrawer();
            closeQuickView();
          } else {
            pakwan.toast(result.payload.message, "error");
          }
        })
        .catch(function () {
          qvAddToCart.disabled = false;
          qvAddToCart.textContent = "Add to Cart";
          pakwan.toast("Network problem — please try again.", "error");
        });
    });
  }

  /* ---- quantity stepper in quick view ---------------------------------- */
  if (qvQtyInput) {
    qvQtyInput.addEventListener("change", function () {
      const min = parseInt(qvQtyInput.min || "1", 10);
      const max = parseInt(qvQtyInput.max || "99", 10);
      let current = parseInt(qvQtyInput.value || String(min), 10) || min;
      current = Math.min(max, Math.max(min, current));
      qvQtyInput.value = String(current);
    });
  }
})();
