/* Rider console: share the rider's real GPS position from the browser while a
   run is active. watchPosition feeds updates; reports are throttled to one per
   REPORT_MS. Positions are only stored server-side on the active Delivery —
   nothing is simulated. Requires a secure context (localhost or HTTPS). */
(function () {
  "use strict";

  var box = document.querySelector("[data-live-location]");
  if (!box || !navigator.geolocation) {
    return;
  }

  var REPORT_MS = 12000; // throttle: at most one report per 12 s
  var positionUrl = box.dataset.positionUrl;
  var pakwan = window.pakwan;

  var startBtn = box.querySelector("[data-live-start]");
  var stopBtn = box.querySelector("[data-live-stop]");
  var status = box.querySelector("[data-live-status]");
  var watchId = null;
  var lastReportAt = 0;

  function say(text, isError) {
    status.hidden = false;
    status.textContent = text;
    status.style.color = isError ? "var(--red, #c0392b)" : "";
  }

  function send(lat, lon) {
    var now = Date.now();
    if (now - lastReportAt < REPORT_MS) return;
    lastReportAt = now;
    pakwan
      .fetch(positionUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ lat: lat, lon: lon }),
      })
      .then(function (response) {
        return response.json();
      })
      .then(function (payload) {
        if (payload.ok) {
          var time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
          say("Live — position sent to " + payload.number + " at " + time + " (" + lat.toFixed(4) + ", " + lon.toFixed(4) + ")");
        } else {
          say(payload.message || "Could not report the position.", true);
        }
      })
      .catch(function () {
        say("Network problem — will retry on the next position update.", true);
      });
  }

  function start() {
    if (watchId !== null) return;
    navigator.geolocation.watchPosition(
      function (pos) {
        send(pos.coords.latitude, pos.coords.longitude);
      },
      function (err) {
        if (err.code === err.PERMISSION_DENIED) {
          say("Permission denied — allow location access in your browser to share.", true);
        } else if (err.code === err.POSITION_UNAVAILABLE || err.code === err.TIMEOUT) {
          say("Location unavailable right now — retrying…", true);
        }
      },
      { enableHighAccuracy: true, maximumAge: 10000, timeout: 15000 }
    );
    watchId = 1;
    startBtn.hidden = true;
    stopBtn.hidden = false;
    say("Waiting for the first position fix…");
  }

  function stop() {
    navigator.geolocation.clearWatch(watchId);
    watchId = null;
    lastReportAt = 0;
    startBtn.hidden = false;
    stopBtn.hidden = true;
    say("Location sharing stopped.");
  }

  startBtn.addEventListener("click", start);
  stopBtn.addEventListener("click", stop);
})();
