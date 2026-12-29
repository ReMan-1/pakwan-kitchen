/* Contact page: Leaflet map of the Pakwan central kitchen (OpenStreetMap tiles).
   Tiles need an internet connection — after repeated failures the container gets
   .map-offline and a styled fallback with the address shows instead. */
(function () {
  "use strict";

  var KITCHEN = [27.7360, 85.3025]; // Balaju, Kathmandu

  function init() {
    var el = document.getElementById("kitchen-map");
    if (!el || typeof L === "undefined") {
      return;
    }
    try {
      var map = L.map(el, {
        scrollWheelZoom: false, // don't hijack page scrolling
        attributionControl: true,
      });
      map.setView(KITCHEN, 15);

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
      L.marker(KITCHEN, { icon: pin, title: "Pakwan Central Kitchen" })
        .addTo(map)
        .bindPopup(
          "<strong>Pakwan Central Kitchen</strong><br>" +
            "Balaju, Kathmandu 44600<br>Open daily 10:00–21:00"
        )
        .openPopup();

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
