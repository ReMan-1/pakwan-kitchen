/* ==========================================================================
   Pakwan chat widget — floating assistant.
   Talks to the server-side engine (apps.chat): every answer is a live DB
   lookup for menu, prices, promos, slots or the signed-in user's orders.
   ========================================================================== */
(function () {
  "use strict";

  const root = document.querySelector("[data-chat-root]");
  if (!root) return;

  const START_URL = root.dataset.startUrl;
  const MESSAGE_URL = root.dataset.messageUrl;
  const panel = root.querySelector("[data-chat-panel]");
  const log = root.querySelector("[data-chat-log]");
  const chipsEl = root.querySelector("[data-chat-chips]");
  const form = root.querySelector("[data-chat-form]");
  const input = root.querySelector("[data-chat-text]");
  const toggles = root.querySelectorAll("[data-chat-toggle]");

  let opened = false;
  let sending = false;

  /* ------------------------------------------------------------------ */
  function csrfToken() {
    const row = document.cookie.split("; ").find((r) => r.startsWith("csrftoken="));
    return row ? row.split("=")[1] : "";
  }

  function esc(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  /* Minimal markdown: **bold** -> <strong>, after escaping. */
  function rich(text) {
    return esc(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  }

  function el(tag, className, html) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (html !== undefined) node.innerHTML = html;
    return node;
  }

  function addBubble(role, html) {
    const msg = el("div", `chat-msg chat-${role}`, html);
    log.appendChild(msg);
    log.scrollTop = log.scrollHeight;
    return msg;
  }

  function renderAnswer(data) {
    addBubble("bot", rich(data.reply || "…"));
    if (data.cards && data.cards.length) {
      const grid = el("div", "chat-cards");
      for (const card of data.cards) {
        const sold = card.sold_out ? " · sold out" : "";
        const veg = card.veg ? " · veg" : "";
        grid.appendChild(
          el("a", "chat-card",
            `<strong>${esc(card.name)}</strong>` +
            `<span>${esc(card.brand)}${veg}</span>` +
            `<em>Rs. ${esc(card.price)}${sold}</em>`)
        );
        const link = grid.lastChild;
        link.href = card.url;
      }
      log.appendChild(grid);
    }
    if (data.link && data.link.href) {
      log.appendChild(
        el("a", "btn btn-ghost btn-sm chat-more", esc(data.link.label || "Open"))
      ).href = data.link.href;
    }
    renderChips(data.chips || []);
    log.scrollTop = log.scrollHeight;
  }

  function renderChips(chips) {
    chipsEl.innerHTML = "";
    for (const chip of chips) {
      const btn = el("button", "chat-chip", esc(chip));
      btn.type = "button";
      btn.addEventListener("click", () => send(chip));
      chipsEl.appendChild(btn);
    }
  }

  /* ------------------------------------------------------------------ */
  async function send(text) {
    if (sending || !text) return;
    sending = true;
    addBubble("user", esc(text));
    input.value = "";
    const typing = addBubble("bot", '<span class="chat-typing"><i></i><i></i><i></i></span>');
    try {
      const res = await fetch(MESSAGE_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
        body: JSON.stringify({ message: text }),
      });
      const data = await res.json();
      typing.remove();
      if (!data.reply) throw new Error("no reply");
      renderAnswer(data);
    } catch (err) {
      typing.innerHTML = "Connection hiccup — please try again.";
      sending = false;
      return;
    }
    sending = false;
    input.focus();
  }

  /* ------------------------------------------------------------------ */
  async function open() {
    panel.hidden = false;
    toggles.forEach((t) => t.setAttribute("aria-expanded", "true"));
    if (!opened) {
      opened = true;
      try {
        const res = await fetch(START_URL, { headers: { Accept: "application/json" } });
        renderAnswer(await res.json());
      } catch (err) {
        addBubble("bot", "Hi! Ask me about the menu, offers or your orders.");
      }
    }
    input.focus();
  }

  function close() {
    panel.hidden = true;
    toggles.forEach((t) => t.setAttribute("aria-expanded", "false"));
  }

  toggles.forEach((btn) =>
    btn.addEventListener("click", () => (panel.hidden ? open() : close()))
  );

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const text = input.value.trim();
    if (text) send(text);
  });

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      const text = input.value.trim();
      if (text) send(text);
    }
  });
})();
