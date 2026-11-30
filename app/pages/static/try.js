(function () {
  var configNode = document.getElementById("try-config");
  if (!configNode) return;
  var config = JSON.parse(configNode.textContent);
  var body = document.body;
  var recordButton = document.getElementById("record");
  var recordLabel = document.getElementById("record-label");
  var caption = document.querySelector("[data-record-caption]");
  var cancelButton = document.getElementById("cancel");
  var recBar = document.getElementById("rec");
  var wave = document.getElementById("rec-wave");
  var timer = document.getElementById("timer");
  var silent = document.getElementById("silent");
  var progress = document.getElementById("progress");
  var progressBar = document.getElementById("progress-bar");
  var photo = document.getElementById("photo");
  var audio = document.getElementById("reply-audio");
  var thread = document.getElementById("thread");
  var typing = document.getElementById("typing");
  var composer = document.getElementById("composer");
  var input = document.getElementById("text");
  var sendButton = document.getElementById("send");
  var demoButton = document.getElementById("demo-paper");
  var botTemplate = document.getElementById("tpl-bot");
  var meTemplate = document.getElementById("tpl-me");
  var recorder = null;
  var stream = null;
  var pieces = [];
  var started = 0;
  var timerId = 0;
  var cancelled = false;
  var meter = null;
  var busy = false;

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
    scrollDown();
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

  function scrollDown() {
    window.scrollTo({top: document.documentElement.scrollHeight, behavior: "smooth"});
  }

  // Recording

  function stopStream(live) {
    (live ? live.getTracks() : []).forEach(function (track) { track.stop(); });
  }

  function setRecording(on) {
    var label = on ? recordLabel.getAttribute("data-stop") : recordLabel.getAttribute("data-start");
    recordLabel.textContent = label;
    if (caption) caption.textContent = label;
    body.classList.toggle("is-recording", on);
    recBar.hidden = !on;
    cancelButton.hidden = !on;
    if (!on) timer.textContent = "0:00";
  }

  function startMeter(live) {
    var Context = window.AudioContext || window.webkitAudioContext;
    if (!Context || !wave) return;
    try {
      var context = new Context();
      var analyser = context.createAnalyser();
      analyser.fftSize = 64;
      context.createMediaStreamSource(live).connect(analyser);
      var bars = wave.querySelectorAll("i");
      var levels = new Uint8Array(analyser.frequencyBinCount);
      meter = {context: context, frame: 0};
      var draw = function () {
        analyser.getByteFrequencyData(levels);
        for (var i = 0; i < bars.length; i += 1) {
          var value = levels[(i * 2) % levels.length] / 255;
          bars[i].style.height = Math.max(12, Math.round(value * 100)) + "%";
        }
        meter.frame = requestAnimationFrame(draw);
      };
      draw();
    } catch (error) { meter = null; }
  }

  function stopMeter() {
    if (!meter) return;
    cancelAnimationFrame(meter.frame);
    try { meter.context.close(); } catch (error) { /* already closed */ }
    meter = null;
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
    if (busy) return;
    cancelled = false;
    silent.hidden = true;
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
      startMeter(stream);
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
    stopMeter();
    var mime = (recorder && recorder.mimeType) || "audio/webm";
    var blob = new Blob(pieces, {type: mime});
    stopStream(stream);
    setRecording(false);
    var seconds = (Date.now() - started) / 1000;
    if (cancelled) return;
    if (seconds < config.ui.min_recording_seconds) {
      silent.hidden = false;
      scrollDown();
      return;
    }
    silent.hidden = true;
    var mine = addMine("", "mic");
    waiting(true);
    uploadBlob(blob, mime, mime.indexOf("mp4") >= 0 ? "note.mp4" : "note.webm")
      .then(function (payload) { showSaved(payload, mine); })
      .catch(function () { waiting(false); });
  }

  // Thread

  function icon(name) {
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "ic ic-inline");
    svg.setAttribute("aria-hidden", "true");
    var use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", "#i-" + name);
    svg.appendChild(use);
    return svg;
  }

  function lastIsBot() {
    var last = thread.lastElementChild;
    return !!(last && last.classList.contains("msg-bot"));
  }

  function spendOptions() {
    thread.querySelectorAll(".options").forEach(function (form) { form.classList.add("is-spent"); });
  }

  function addMine(text, kind) {
    var node = meTemplate.content.firstElementChild.cloneNode(true);
    var line = node.querySelector(".msg-text");
    if (kind) line.appendChild(icon(kind));
    line.appendChild(document.createTextNode(text || "…"));
    thread.appendChild(node);
    scrollDown();
    return node;
  }

  function fillMine(node, text) {
    if (!node) return;
    var line = node.querySelector(".msg-text");
    var last = line.lastChild;
    if (last && last.nodeType === 3) last.nodeValue = text || "…";
  }

  function addBot(message) {
    var node = botTemplate.content.firstElementChild.cloneNode(true);
    if (!lastIsBot()) node.classList.add("msg-lead");
    node.querySelector(".msg-text").textContent = message.text || "";
    var replay = node.querySelector(".replay");
    if (message.replay) {
      replay.setAttribute("data-replay", message.replay);
      replay.hidden = false;
    }
    var options = message.options || [];
    if (options.length) {
      var form = document.createElement("form");
      form.className = "options";
      form.method = "post";
      form.action = "/try/send";
      options.forEach(function (option) {
        var button = document.createElement("button");
        button.className = "option";
        button.type = "submit";
        button.name = "reply";
        button.value = option.id;
        button.textContent = option.title;
        form.appendChild(button);
      });
      node.querySelector(".msg-body").appendChild(form);
    }
    thread.appendChild(node);
  }

  function waiting(on) {
    busy = on;
    typing.hidden = !on;
    if (on) scrollDown();
  }

  function showReplies(payload) {
    waiting(false);
    var messages = (payload && payload.messages) || [];
    messages.forEach(addBot);
    scrollDown();
    chain(messages.map(function (message) { return message.replay; }).filter(Boolean));
  }

  function showSaved(payload, mine) {
    progress.hidden = true;
    if (!payload || payload.saved !== true) {
      waiting(false);
      return;
    }
    fillMine(mine, payload.heard);
    showReplies(payload);
  }

  // Sending text, taps and the demo paper without reloading the page

  function post(url, fields) {
    var form = new FormData();
    Object.keys(fields).forEach(function (key) { form.set(key, fields[key]); });
    return fetch(url, {method: "POST", body: form, credentials: "same-origin", headers: {"Accept": "application/json"}})
      .then(function (response) {
        if (!response.ok) throw new Error("send");
        return response.json();
      });
  }

  function say(url, fields, shown, kind, fallback) {
    if (busy) return;
    spendOptions();
    var mine = addMine(shown, kind);
    waiting(true);
    post(url, fields).then(function (payload) {
      fillMine(mine, payload.heard || shown);
      showReplies(payload);
    }).catch(function () {
      waiting(false);
      fallback();
    });
  }

  demoButton.addEventListener("click", function (event) {
    event.preventDefault();
    say("/try/demo-paper", {}, demoButton.textContent.trim(), "paper", function () {
      document.getElementById("demo-form").submit();
    });
  });

  composer.addEventListener("submit", function (event) {
    event.preventDefault();
    var text = input.value.trim();
    if (!text) return;
    input.value = "";
    sendButton.disabled = true;
    say("/try/send", {text: text}, text, "", function () {
      input.value = text;
      composer.submit();
    });
  });

  input.addEventListener("input", function () { sendButton.disabled = !input.value.trim(); });

  thread.addEventListener("click", function (event) {
    var option = event.target.closest(".option");
    if (option) {
      event.preventDefault();
      if (busy) return;
      option.classList.add("is-chosen");
      var form = option.form;
      say("/try/send", {reply: option.value}, option.textContent.trim(), "", function () {
        var hidden = document.createElement("input");
        hidden.type = "hidden";
        hidden.name = "reply";
        hidden.value = option.value;
        form.appendChild(hidden);
        form.submit();
      });
      return;
    }
    var replay = event.target.closest(".replay");
    if (replay) {
      audio.onended = null;
      playOne(replay.getAttribute("data-replay"), replay);
    }
  });

  // Voice replies, one after another

  var playing = null;

  function mark(button) {
    if (playing) playing.classList.remove("is-playing");
    playing = button || null;
    if (playing) playing.classList.add("is-playing");
  }

  function playOne(url, button) {
    audio.src = url;
    mark(button || thread.querySelector('.replay[data-replay="' + url + '"]'));
    var attempt = audio.play();
    if (attempt && attempt.catch) attempt.catch(function () { mark(null); });
  }

  function chain(urls) {
    var index = 0;
    var next = function () {
      if (index >= urls.length) {
        mark(null);
        return;
      }
      var url = urls[index];
      index += 1;
      playOne(url);
    };
    audio.onended = next;
    next();
  }

  audio.addEventListener("pause", function () { if (audio.ended || audio.currentTime === 0) return; mark(null); });

  // Upload in pieces, resumable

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

  function uploadBlob(blob, mime, filename) {
    var messageId = newId();
    var total = Math.max(1, Math.ceil(blob.size / config.chunkBytes));
    var done = {};
    var attempts = 0;
    function sendIndex(index) {
      var piece = blob.slice(index * config.chunkBytes, (index + 1) * config.chunkBytes);
      var form = new FormData();
      form.set("message_id", messageId);
      form.set("index", String(index));
      form.set("total", String(total));
      form.set("mime", mime);
      form.set("filename", filename);
      form.set("chunk", piece, filename);
      return fetch("/try/upload", {method: "POST", body: form, credentials: "same-origin"}).then(function (response) {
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
          .then(function (status) {
            done = {};
            (status.received_indexes || []).forEach(function (index) { done[index] = true; });
            if (status.saved === true) return status;
            return step();
          });
      });
    }
    return step();
  }

  // Photos and PDFs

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
  document.querySelectorAll("[data-record]").forEach(function (button) {
    button.addEventListener("click", toggleRecord);
  });
  cancelButton.addEventListener("click", cancelRecording);
  photo.addEventListener("change", function () {
    var file = photo.files && photo.files[0];
    photo.value = "";
    if (!file || busy) return;
    spendOptions();
    var mine = addMine(file.name || "", "paper");
    waiting(true);
    preparePhoto(file).then(function (prepared) {
      return uploadBlob(prepared.blob, prepared.mime, prepared.name);
    }).then(function (payload) {
      if (payload) payload.heard = payload.heard || file.name;
      showSaved(payload, mine);
    }).catch(function () { waiting(false); });
  });

  if (thread.children.length) window.scrollTo(0, document.documentElement.scrollHeight);
})();
