/* ==========================================================================
   PAKWAN — search autocomplete
   Fetches dish suggestions as the user types in the search bar.
   ========================================================================== */
(function () {
  "use strict";

  const inputs = document.querySelectorAll("input[data-autocomplete]");
  if (!inputs.length) return;

  inputs.forEach(function (input) {
    const url = input.dataset.suggestionsUrl;
    const dropdown = document.getElementById("autocomplete-dropdown");
    let timeoutId = null;
    let selectedIndex = -1;

    if (!url || !dropdown) return;

    function render(suggestions) {
      dropdown.innerHTML = "";
      if (!suggestions.length) {
        dropdown.hidden = true;
        return;
      }
      suggestions.forEach(function (item, index) {
        const el = document.createElement("a");
        el.href = item.url;
        el.className = "autocomplete-item";
        el.innerHTML = `
          ${item.image ? `<img src="${item.image}" alt="">` : `<div class="autocomplete-item-image-placeholder" style="width:48px;height:48px;background:var(--line);border-radius:8px;flex:0 0 auto;"></div>`}
          <div class="autocomplete-item-info">
            <span class="autocomplete-item-name">${escapeHtml(item.name)}</span>
            <span class="autocomplete-item-brand">${escapeHtml(item.brand)}</span>
          </div>
          <span class="autocomplete-item-price">Rs. ${item.price}</span>
        `;
        if (index === selectedIndex) el.classList.add("focused");
        dropdown.appendChild(el);
      });
      dropdown.hidden = false;
    }

    function escapeHtml(text) {
      const div = document.createElement("div");
      div.textContent = text;
      return div.innerHTML;
    }

    function fetchSuggestions(term) {
      clearTimeout(timeoutId);
      timeoutId = setTimeout(function () {
        fetch(`${url}?q=${encodeURIComponent(term)}`, {
          headers: { "X-Requested-With": "XMLHttpRequest", Accept: "application/json" },
          credentials: "same-origin",
        })
          .then(function (r) { return r.json(); })
          .then(function (data) { render(data.suggestions || []); })
          .catch(function () { dropdown.hidden = true; });
      }, 150);
    }

    input.addEventListener("input", function () {
      const term = input.value.trim();
      selectedIndex = -1;
      if (term.length >= 2) fetchSuggestions(term);
      else dropdown.hidden = true;
    });

    input.addEventListener("keydown", function (e) {
      const items = dropdown.querySelectorAll(".autocomplete-item");
      if (!items.length) return;
      if (e.key === "ArrowDown") {
        e.preventDefault();
        selectedIndex = Math.min(selectedIndex + 1, items.length - 1);
        updateFocus(items);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        selectedIndex = Math.max(selectedIndex - 1, -1);
        updateFocus(items);
      } else if (e.key === "Enter") {
        e.preventDefault();
        if (selectedIndex >= 0 && items[selectedIndex]) {
          items[selectedIndex].click();
        }
      } else if (e.key === "Escape") {
        dropdown.hidden = true;
      }
    });

    function updateFocus(items) {
      items.forEach(function (el, i) {
        el.classList.toggle("focused", i === selectedIndex);
      });
    }

    // Hide dropdown when clicking outside
    document.addEventListener("click", function (e) {
      if (!input.contains(e.target) && !dropdown.contains(e.target)) {
        dropdown.hidden = true;
      }
    });
  });
})();
