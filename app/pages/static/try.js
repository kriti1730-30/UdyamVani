(function () {
  var configNode = document.getElementById("try-config");
  if (!configNode) return;
  var config = JSON.parse(configNode.textContent);
  var recordButton = document.getElementById("record");
  var recordLabel = document.getElementById("record-label");
  var cancelButton = document.getElementById("cancel");
  var timer = document.getElementById("timer");
  var silent = document.getElementById("silent");
  var saved = document.getElementById("saved");
  var progress = document.getElementById("progress");
  var progressBar = document.getElementById("progress-bar");
  var photo = document.getElementById("photo");
  var audio = document.getElementById("reply-audio");
  var recorder = null;
  var stream = null;
  var pieces = [];
  var started = 0;
  var timerId = 0;
  var cancelled = false;

  function pickMime() {
    var order = ["audio/webm;codecs=opus", "audio/mp4"];
    if (typeof MediaRecorder === "undefined" || !MediaRecorder.isTypeSupported) return null;
    for (var i = 0; i < order.length; i += 1) {
      if (MediaRecorder.isTypeSupported(order[i])) return order[i];
    }
    return null;
  }

  function showMicHelp() {
    document.getElementById("mic-help").hidden = false;
    document.getElementById("open-chrome").href = chromeHref();
  }

  function chromeHref() {
    var scheme = location.protocol.replace(":", "");
    var path = location.host + location.pathname + location.search;
    if (/Android/i.test(navigator.userAgent)) {
      return "intent://" + path + "#Intent;scheme=" + scheme + ";package=com.android.chrome;end";
    }
    return location.href;
  }

  function formatTime(seconds) {
    var whole = Math.floor(seconds);
    var minutes = Math.floor(whole / 60);
    var rest = whole % 60;
    return minutes + ":" + (rest < 10 ? "0" : "") + rest;
  }

  function stopStream(live) {
    (live ? live.getTracks() : []).forEach(function (track) { track.stop(); });
  }

  function setRecording(on) {
    recordLabel.textContent = on ? recordLabel.getAttribute("data-stop") : recordLabel.getAttribute("data-start");
    cancelButton.hidden = !on;
  }

  function tick() {
    var seconds = (Date.now() - started) / 1000;
    timer.textContent = formatTime(seconds);
    if (seconds >= config.ui.max_recording_seconds && recorder && recorder.state === "recording") recorder.stop();
  }

  function toggleRecord() {
    if (recorder && recorder.state === "recording") {
      recorder.stop();
      return;
    }
    cancelled = false;
    var live;
    try {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error("mic");
    } catch (error) {
      showMicHelp();
      return;
    }
    navigator.mediaDevices.getUserMedia({audio: true}).then(function (opened) {
      live = opened;
      var mime = pickMime();
      if (mime === null) {
        stopStream(live);
        showMicHelp();
        return;
      }
      stream = live;
      pieces = [];
      recorder = new MediaRecorder(stream, {mimeType: mime});
      recorder.ondataavailable = function (event) { if (event.data && event.data.size) pieces.push(event.data); };
      recorder.onstop = onStop;
      recorder.start();
      started = Date.now();
      setRecording(true);
      timerId = setInterval(tick, 200);
    }).catch(function () { showMicHelp(); });
  }

  function cancelRecording() {
    cancelled = true;
    if (recorder && recorder.state === "recording") recorder.stop();
    else setRecording(false);
  }

  function onStop() {
    clearInterval(timerId);
    var mime = (recorder && recorder.mimeType) || "audio/webm";
    var blob = new Blob(pieces, {type: mime});
    stopStream(stream);
    setRecording(false);
    var seconds = (Date.now() - started) / 1000;
    if (cancelled) return;
    if (seconds < config.ui.min_recording_seconds) {
      silent.hidden = false;
      return;
    }
    silent.hidden = true;
    uploadBlob(blob, mime, mime.indexOf("mp4") >= 0 ? "note.mp4" : "note.webm").then(showSaved);
  }

  function newId() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return "m" + Math.random().toString(16).slice(2) + Date.now().toString(16);
  }

  function showProgress(received, total) {
    var percent = total ? Math.round((received / total) * 100) : 0;
    progress.hidden = false;
    progress.setAttribute("aria-valuenow", String(percent));
    progressBar.style.width = percent + "%";
  }

  function showSaved(payload) {
    if (!payload || payload.saved !== true) return;
    saved.hidden = false;
    progress.hidden = true;
    chain((payload.messages || []).map(function (message) { return message.replay; }).filter(Boolean));
  }

  function chain(urls) {
    var index = 0;
    var next = function () {
      if (index >= urls.length) return;
      audio.src = urls[index];
      index += 1;
      audio.play();
    };
    audio.onended = next;
    next();
  }

  function uploadBlob(blob, mime, filename) {
    var messageId = newId();
    var total = Math.max(1, Math.ceil(blob.size / config.chunkBytes));
    var done = {};
    var attempts = 0;
    function sendIndex(index) {
      var piece = blob.slice(index * config.chunkBytes, (index + 1) * config.chunkBytes);
      var body = new FormData();
      body.set("message_id", messageId);
      body.set("index", String(index));
      body.set("total", String(total));
      body.set("mime", mime);
      body.set("filename", filename);
      body.set("chunk", piece, filename);
      return fetch("/try/upload", {method: "POST", body: body, credentials: "same-origin"}).then(function (response) {
        if (!response.ok) throw new Error("upload");
        return response.json();
      });
    }
    function missing() {
      for (var index = 0; index < total; index += 1) if (!done[index]) return index;
      return -1;
    }
    function step() {
      var index = missing();
      if (index < 0) return Promise.resolve(null);
      attempts += 1;
      if (attempts > total * 3) return Promise.resolve(null);
      return sendIndex(index).then(function (result) {
        done[index] = true;
        showProgress(result.received, result.total);
        if (result.saved === true) return result;
        return step();
      }).catch(function () {
        return fetch("/try/upload?message_id=" + encodeURIComponent(messageId), {credentials: "same-origin"})
          .then(function (response) { return response.json(); })
          .then(function (body) {
            done = {};
            (body.received_indexes || []).forEach(function (index) { done[index] = true; });
            if (body.saved === true) return body;
            return step();
          });
      });
    }
    return step();
  }

  function isHeic(file) {
    var type = (file.type || "").toLowerCase();
    var name = (file.name || "").toLowerCase();
    return type === "image/heic" || type === "image/heif" || name.endsWith(".heic") || name.endsWith(".heif");
  }

  function isImage(file) {
    var type = (file.type || "").toLowerCase();
    var name = (file.name || "").toLowerCase();
    return type.indexOf("image/") === 0 || isHeic(file) || /\.(jpe?g|png|gif|webp|heic|heif)$/.test(name);
  }

  function fittedSize(width, height, maxSide) {
    var longSide = Math.max(width, height);
    var scale = longSide > maxSide ? maxSide / longSide : 1;
    return {width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale))};
  }

  function preparePhoto(file) {
    if (!isImage(file)) return Promise.resolve({blob: file, mime: file.type || "application/octet-stream", name: file.name || "upload.bin"});
    var draw = function (source) {
      var size = fittedSize(source.width, source.height, config.ui.photo_max_long_side_px);
      var canvas = document.createElement("canvas");
      canvas.width = size.width;
      canvas.height = size.height;
      canvas.getContext("2d").drawImage(source, 0, 0, size.width, size.height);
      return new Promise(function (resolve) {
        canvas.toBlob(function (blob) {
          resolve(blob ? {blob: blob, mime: "image/jpeg", name: "photo.jpg"} : {blob: file, mime: file.type, name: file.name});
        }, "image/jpeg", config.ui.photo_jpeg_quality);
      });
    };
    if (window.createImageBitmap) {
      return createImageBitmap(file, {imageOrientation: "from-image"}).then(draw).catch(function () {
        return loadImage(file).then(draw).catch(function () {
          return {blob: file, mime: file.type || "image/jpeg", name: file.name || "photo.jpg"};
        });
      });
    }
    return loadImage(file).then(draw);
  }

  function loadImage(file) {
    return new Promise(function (resolve, reject) {
      var image = new Image();
      var url = URL.createObjectURL(file);
      image.onload = function () { URL.revokeObjectURL(url); resolve(image); };
      image.onerror = function () { URL.revokeObjectURL(url); reject(new Error("image")); };
      image.src = url;
    });
  }

  recordButton.addEventListener("click", toggleRecord);
  cancelButton.addEventListener("click", cancelRecording);
  photo.addEventListener("change", function () {
    var file = photo.files && photo.files[0];
    photo.value = "";
    if (!file) return;
    preparePhoto(file).then(function (prepared) {
      return uploadBlob(prepared.blob, prepared.mime, prepared.name);
    }).then(showSaved);
  });
  document.querySelectorAll(".replay").forEach(function (button) {
    button.addEventListener("click", function () {
      audio.onended = null;
      audio.src = button.getAttribute("data-replay");
      audio.play();
    });
  });
})();
