(function () {
  document.documentElement.classList.add("js");
  var configNode = document.getElementById("try-config");
  if (!configNode) return;
  var config = JSON.parse(configNode.textContent);
  var recordButton = document.getElementById("record");
  var recordLabel = document.getElementById("record-label");
  var cancelButton = document.getElementById("cancel");
  var typeButton = document.getElementById("type");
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

  function setOrb(state) {
    var orb = document.getElementById("orb");
    if (!orb) return;
    orb.classList.toggle("is-recording", state === "recording");
    orb.classList.toggle("is-playing", state === "playing");
  }

  function setRecording(on) {
    recordLabel.textContent = on ? recordLabel.getAttribute("data-stop") : recordLabel.getAttribute("data-start");
    cancelButton.hidden = !on;
    timer.hidden = !on;
    timer.classList.toggle("is-live", on);
    if (!on) timer.textContent = "0:00";
    if (on) setOrb("recording");
    else if (!audio || audio.paused) setOrb("");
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
    try {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error("mic");
    } catch (error) {
      showMicHelp();
      return;
    }
    navigator.mediaDevices.getUserMedia({audio: true}).then(function (opened) {
      var mime = pickMime();
      if (mime === null) {
        stopStream(opened);
        showMicHelp();
        return;
      }
      stream = opened;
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

  function idsOf(message) {
    return [message.id].concat(message.parts || []);
  }

  function hasStatus(messages) {
    return (messages || []).some(function (message) { return idsOf(message).indexOf("status") >= 0; });
  }

  function replays(messages) {
    return (messages || []).map(function (message) { return message.replay; }).filter(Boolean);
  }

  function replaceMain(html) {
    var doc = new DOMParser().parseFromString(html, "text/html");
    var next = doc.querySelector("main");
    var current = document.querySelector("main");
    if (next && current) current.replaceWith(document.importNode(next, true));
    var scrolled = document.querySelector("main");
    if (scrolled) scrolled.scrollTop = scrolled.scrollHeight;
  }

  function setTab(name) {
    var links = document.querySelectorAll(".tabs a");
    for (var i = 0; i < links.length; i += 1) {
      if (links[i].getAttribute("data-tab") === name) links[i].setAttribute("aria-current", "page");
      else links[i].removeAttribute("aria-current");
    }
  }

  function showTalk() {
    return fetch("/try", {credentials: "same-origin"}).then(function (response) { return response.text(); }).then(function (html) {
      replaceMain(html);
      if (location.pathname !== "/try") history.pushState({}, "", "/try");
      setTab("talk");
    });
  }

  function showApplication(url) {
    return fetch(url, {credentials: "same-origin"}).then(function (response) { return response.text(); }).then(function (html) {
      replaceMain(html);
      history.pushState({}, "", url);
      setTab("progress");
      var link = document.querySelector("[data-tab=progress]");
      if (link) link.href = url;
    });
  }

  function afterTurn(payload) {
    if (!payload || payload.saved === false) return;
    var messages = payload.messages || [];
    var urls = hasStatus(messages)
      ? messages.filter(function (message) { return idsOf(message).indexOf("status") >= 0; }).map(function (message) { return message.replay; }).filter(Boolean)
      : replays(messages);
    var next = hasStatus(messages) && payload.application ? showApplication(payload.application) : showTalk();
    next.then(function () { chain(urls); });
  }

  function showSaved(payload) {
    if (!payload || payload.saved !== true) return;
    saved.hidden = false;
    progress.hidden = true;
    afterTurn(payload);
  }

  function chain(urls) {
    var index = 0;
    setOrb(urls.length ? "playing" : "");
    var next = function () {
      if (index >= urls.length) {
        setOrb("");
        return;
      }
      audio.src = urls[index];
      index += 1;
      var playing = audio.play();
      if (playing && playing.catch) playing.catch(function () { setOrb(""); });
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
        if (response.status === 400) {
          location.href = "/try";
          throw new Error("language");
        }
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
  typeButton.addEventListener("click", function () {
    var composer = document.getElementById("composer");
    composer.classList.toggle("is-open");
    if (composer.classList.contains("is-open")) composer.querySelector("input").focus();
  });
  photo.addEventListener("change", function () {
    var file = photo.files && photo.files[0];
    photo.value = "";
    if (!file) return;
    preparePhoto(file).then(function (prepared) {
      return uploadBlob(prepared.blob, prepared.mime, prepared.name);
    }).then(showSaved);
  });
  document.addEventListener("click", function (event) {
    var node = event.target;
    while (node && node !== document) {
      if (node.id === "speak-bar") {
        toggleRecord();
        return;
      }
      if (node.getAttribute && node.getAttribute("data-replay")) {
        chain([node.getAttribute("data-replay")]);
        return;
      }
      node = node.parentNode;
    }
  });
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form || !form.action || form.getAttribute("action").indexOf("/try/") !== 0) return;
    event.preventDefault();
    var submitter = event.submitter;
    if (submitter && submitter.classList) submitter.classList.add("is-on");
    var body = new FormData(form);
    if (submitter && submitter.name) body.set(submitter.name, submitter.value);
    fetch(form.getAttribute("action"), {
      method: "POST",
      body: body,
      credentials: "same-origin",
      headers: {"X-UdyamVani": "1"}
    }).then(function (response) {
      if (!response.ok) throw new Error("send");
      return response.json();
    }).then(afterTurn).catch(function () { form.submit(); });
  });
})();
