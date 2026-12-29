/* Dispatch board: live map of every active delivery run.
   Positions come from the rider console (real browser geolocation stored on the
   Delivery row) — nothing is simulated. Riders that have not reported yet are
   counted but drawn nowhere. Refreshes every 15 s while the tab is visible. */
(function () {
  "use strict";

  var POLL_MS = 15000;

  function escapeHtml(text) {
    var div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  function timeLabel(iso) {
    if (!iso) return "not reported yet";
    var date = new Date(iso);
    if (isNaN(date.getTime())) return "not reported yet";
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function init() {
    var el = document.getElementById("dispatch-map");
    if (!el || typeof L === "undefined") {
      return;
    }
    var url = el.dataset.positionsUrl;
    if (!url) return;

    var countChip = document.querySelector("[data-live-count]");
    var emptyNote = document.querySelector("[data-live-empty]");

    var map;
    try {
      map = L.map(el, { scrollWheelZoom: false, attributionControl: true });
L.tileLayer(
  "https://maps.geoapify.com/v1/tile/osm-carto/{z}/{x}/{y}.png?apiKey=6b154353bcf842c1aae47b4956eb5a0b",
  {
    maxZoom: 20,
    attribution:
      '&copy; OpenStreetMap contributors &copy; <a href="https://www.geoapify.com/">Geoapify</a>',
  }
).addTo(map);
      map.setView([27.7172, 85.324], 12); // Kathmandu — replaced by fitBounds on first payload
    } catch (err) {
      el.classList.add("map-offline");
      return;
    }

    var kitchenIcon = L.divIcon({
      className: "map-pin",
      iconSize: [18, 18],
      iconAnchor: [9, 9],
      popupAnchor: [0, -11],
    });
    var destIcon = L.divIcon({
      className: "map-pin map-pin--dest",
      iconSize: [18, 18],
      iconAnchor: [9, 9],
      popupAnchor: [0, -11],
    });
    var riderIcon = L.divIcon({
      className: "map-pin map-pin--rider",
      iconSize: [18, 18],
      iconAnchor: [9, 9],
      popupAnchor: [0, -11],
    });

    var kitchenMarker = null;
    var kitchenPos = null;
    var entries = {}; // delivery_id -> { rider, dest, line, data }
    var boundsSet = false;
    var failures = 0;

    function popupHtml(rider) {
      return (
        "<strong>" +
        escapeHtml(rider.rider) +
        "</strong><br>" +
        escapeHtml(rider.number) +
        " · " +
        escapeHtml(rider.status_label) +
        "<br><span>Last seen " +
        escapeHtml(timeLabel(rider.reported_at)) +
        "</span>"
      );
    }

    function drawKitchen(pos) {
      kitchenPos = pos;
      if (!kitchenMarker) {
        kitchenMarker = L.marker(pos, { icon: kitchenIcon, title: "Pakwan Central Kitchen" })
          .addTo(map)
          .bindPopup("<strong>Pakwan Central Kitchen</strong><br>Balaju, Kathmandu");
      } else {
        kitchenMarker.setLatLng(pos);
      }
    }

    function drawRider(rider) {
      var entry = entries[rider.delivery_id];
      var pos = [rider.lat, rider.lon];
      if (!entry) {
        entry = entries[rider.delivery_id] = { data: rider };
        entry.rider = L.marker(pos, { icon: riderIcon, title: rider.rider, zIndexOffset: 500 })
          .addTo(map)
          .bindPopup(popupHtml(rider));
      } else {
        entry.rider.setLatLng(pos);
        entry.rider.setPopupContent(popupHtml(rider));
        entry.data = rider;
      }
      // Destination pin + approximate path only when the address is geocoded.
      if (typeof rider.destination_lat === "number" && typeof rider.destination_lon === "number") {
        var dest = [rider.destination_lat, rider.destination_lon];
        if (!entry.dest) {
          entry.dest = L.marker(dest, { icon: destIcon, title: "Delivery address" })
            .addTo(map)
            .bindPopup(
              "<strong>" + escapeHtml(rider.number) + "</strong><br>" +
                escapeHtml(rider.rider) + " · " + escapeHtml(rider.status_label)
            );
          entry.line = L.polyline(pos, {
            color: "#F05A24",
            weight: 2,
            dashArray: "6 8",
            opacity: 0.6,
          }).addTo(map);
        } else {
          entry.dest.setLatLng(dest);
          entry.dest.setPopupContent(
            "<strong>" + escapeHtml(rider.number) + "</strong><br>" +
              escapeHtml(rider.rider) + " · " + escapeHtml(rider.status_label)
          );
          entry.line.setLatLngs([pos, dest]);
        }
      }
    }

    function removeEntry(id) {
      var entry = entries[id];
      if (!entry) return;
      if (entry.rider) map.removeLayer(entry.rider);
      if (entry.dest) map.removeLayer(entry.dest);
      if (entry.line) map.removeLayer(entry.line);
      delete entries[id];
    }

    function fitOnce(riderList) {
      if (boundsSet) return;
      var points = [];
      if (kitchenPos) points.push(kitchenPos);
      riderList.forEach(function (rider) {
        if (typeof rider.lat === "number") points.push([rider.lat, rider.lon]);
        if (typeof rider.destination_lat === "number") {
          points.push([rider.destination_lat, rider.destination_lon]);
        }
      });
      if (!points.length) return;
      if (points.length === 1) {
        map.setView(points[0], 13);
      } else {
        map.fitBounds(L.latLngBounds(points).pad(0.3));
      }
      boundsSet = true;
    }

    function render(payload) {
      if (payload.kitchen && typeof payload.kitchen.lat === "number") {
        drawKitchen([payload.kitchen.lat, payload.kitchen.lon]);
      }

      var riders = payload.riders || [];
      var seen = {};
      riders.forEach(function (rider) {
        seen[rider.delivery_id] = true;
        if (typeof rider.lat === "number" && typeof rider.lon === "number") {
          drawRider(rider);
        }
      });
      Object.keys(entries).forEach(function (id) {
        if (!seen[id]) removeEntry(id);
      });

      var active = payload.active || riders.length;
      var reporting = payload.reporting || 0;
      if (countChip) {
        countChip.textContent = reporting + " of " + active + (active === 1 ? " rider" : " riders") + " reporting";
        countChip.classList.toggle("is-live", reporting > 0);
      }
      if (emptyNote) emptyNote.hidden = reporting > 0;

      fitOnce(riders);
    }

    var inFlight = false;

    function poll() {
      if (document.hidden || inFlight) return;
      inFlight = true;
      fetch(url, { headers: { Accept: "application/json" }, credentials: "same-origin" })
        .then(function (response) {
          if (!response.ok) throw new Error("status " + response.status);
          return response.json();
        })
        .then(render)
        .catch(function () {
          if (countChip) countChip.textContent = "Live map unavailable";
        })
        .then(function () {
          inFlight = false;
        });
    }

    map.on("tileerror", function () {
      failures += 1;
      if (failures >= 3) el.classList.add("map-offline");
    });

    poll();
    window.setInterval(poll, POLL_MS);
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) poll();
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
