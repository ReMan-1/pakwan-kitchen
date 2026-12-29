/* Tracking page: Leaflet route preview from the central kitchen to the
   delivery address. Coordinates are geocoded server-side (Nominatim, cached
   on the order). The dashed line is an approximate path — not live GPS.
   Tiles need internet; repeated tile failures switch to a styled fallback. */
(function () {
  "use strict";

  function escapeHtml(text) {
    var div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  function init() {
    var el = document.getElementById("route-map");
    if (!el || typeof L === "undefined") {
      return;
    }
    try {
      var kitchen = el.dataset.kitchen.split(",").map(Number);
      var delivery = el.dataset.delivery ? el.dataset.delivery.split(",").map(Number) : null;
      var rider = el.dataset.rider ? el.dataset.rider.split(",").map(Number) : null;
      var address = el.dataset.address || "";
      var riderMarker = null;
      var boundsSet = false;

      var map = L.map(el, { scrollWheelZoom: false, attributionControl: true });
     L.tileLayer(
  "https://maps.geoapify.com/v1/tile/osm-carto/{z}/{x}/{y}.png?apiKey=6b154353bcf842c1aae47b4956eb5a0b",
  {
    maxZoom: 20,
    attribution:
      '&copy; OpenStreetMap contributors &copy; <a href="https://www.geoapify.com/">Geoapify</a>',
  }
).addTo(map);

      var pin = L.divIcon({
        className: "map-pin",
        iconSize: [18, 18],
        iconAnchor: [9, 9],
        popupAnchor: [0, -11],
      });
      L.marker(kitchen, { icon: pin, title: "Pakwan Central Kitchen" })
        .addTo(map)
        .bindPopup("<strong>Pakwan Central Kitchen</strong><br>Your order leaves from here");

      if (delivery) {
        var destPin = L.divIcon({
          className: "map-pin map-pin--dest",
          iconSize: [18, 18],
          iconAnchor: [9, 9],
          popupAnchor: [0, -11],
        });
        L.marker(delivery, { icon: destPin, title: "Delivery address" })
          .addTo(map)
          .bindPopup("<strong>Delivery address</strong><br>" + escapeHtml(address));
        L.polyline([kitchen, delivery], {
          color: "#F05A24",
          weight: 3,
          dashArray: "8 8",
          opacity: 0.85,
        }).addTo(map);
      }

      function ensureBounds() {
        if (boundsSet) return;
        var points = rider ? [kitchen, rider] : [kitchen];
        if (delivery) points.push(delivery);
        map.fitBounds(L.latLngBounds(points).pad(0.35));
        boundsSet = true;
      }

      var riderPin = L.divIcon({
        className: "map-pin map-pin--rider",
        iconSize: [18, 18],
        iconAnchor: [9, 9],
        popupAnchor: [0, -11],
      });

      function showRider(pos) {
        if (!riderMarker) {
          riderMarker = L.marker(pos, { icon: riderPin, title: "Rider", zIndexOffset: 500 })
            .addTo(map)
            .bindPopup("<strong>Your rider</strong><br>Live position from the rider's console");
          ensureBounds();
        } else {
          riderMarker.setLatLng(pos);
        }
      }

      if (rider) showRider(rider);
      else ensureBounds();

      // Live updates: tracking.js broadcasts every status poll.
      window.addEventListener("pakwan:track-poll", function (event) {
        var pos = event.detail && event.detail.rider_position;
        if (!pos || typeof pos.lat !== "number") return;
        showRider([pos.lat, pos.lon]);
        var line = document.querySelector("[data-rider-line]");
        var seen = document.querySelector("[data-rider-seen]");
        if (line) line.hidden = false;
        if (seen && pos.reported_at) {
          var time = new Date(pos.reported_at);
          seen.textContent = "— last seen " + time.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
        }
      });

      var failures = 0;
      map.on("tileerror", function () {
        failures += 1;
        if (failures >= 3) {
          el.classList.add("map-offline");
        }
      });
    } catch (err) {
      el.classList.add("map-offline");
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
