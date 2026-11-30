/* Shared by every page: Listen buttons, the copy-link button and the language popup.
   Without JavaScript the popup still works: it is a form, and the header button opens it
   through #notice. */
(function () {
  "use strict";

  // A link to one paper (/dashboard#paper-D3, from the chat's scheme card) opens that paper.
  function openTarget() {
    var id = decodeURIComponent((window.location.hash || "").slice(1));
    var target = id ? document.getElementById(id) : null;
    if (target && target.tagName === "DETAILS") target.open = true;
  }
  openTarget();
  window.addEventListener("hashchange", openTarget);

  // Listen: play a button's clips one after another; a second tap stops.

  document.querySelectorAll("button[data-clips]").forEach(function (button) {
    var player = document.getElementById(button.getAttribute("data-player") || "suno-audio");
    if (!player) return;
    button.addEventListener("click", function () {
      if (button.classList.contains("is-playing")) {
        player.onended = null;
        player.pause();
        button.classList.remove("is-playing");
        return;
      }
      document.querySelectorAll("button[data-clips].is-playing").forEach(function (other) { other.classList.remove("is-playing"); });
      var clips = (button.getAttribute("data-clips") || "").split(",").filter(Boolean);
      var index = 0;
      var play = function () {
        if (index >= clips.length) {
          button.classList.remove("is-playing");
          player.onended = null;
          return;
        }
        player.src = clips[index];
        index += 1;
        var attempt = player.play();
        if (attempt && attempt.catch) attempt.catch(function () { button.classList.remove("is-playing"); });
      };
      button.classList.add("is-playing");
      player.onended = play;
      play();
    });
  });

  // Copy the helper's link.

  document.querySelectorAll("[data-copy]").forEach(function (button) {
    button.addEventListener("click", function () {
      var link = new URL(button.getAttribute("data-copy"), location.href).href;
      var label = button.querySelector("span");
      var done = function () {
        if (label) {
          if (!button.hasAttribute("data-label")) button.setAttribute("data-label", label.textContent);
          label.textContent = button.getAttribute("data-copied");
        }
        button.classList.add("is-done");
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(link).then(done).catch(function () { window.prompt("", link); });
      } else {
        window.prompt("", link);
      }
    });
  });

  // The language popup.

  var notice = document.getElementById("notice");
  if (!notice) return;
  var form = notice.querySelector("form");
  var card = notice.querySelector(".notice-card");
  var select = document.getElementById("notice-lang");
  var audio = document.getElementById("notice-audio");
  var current = notice.getAttribute("data-current");
  var mustChoose = notice.getAttribute("data-must-choose") === "yes";
  var opener = null;
  var submitting = false;

  // ?chosen=1 only says "do not open it right after choosing"; a refresh opens it again.
  if (window.history.replaceState && /[?&]chosen=1/.test(location.search)) {
    var params = new URLSearchParams(location.search);
    params.delete("chosen");
    var rest = params.toString();
    history.replaceState(null, "", location.pathname + (rest ? "?" + rest : "") + location.hash);
  }

  function stopNoticeAudio() {
    if (!audio) return;
    audio.onended = null;
    audio.pause();
    notice.querySelectorAll(".is-playing").forEach(function (button) { button.classList.remove("is-playing"); });
  }

  function showLanguage(code) {
    notice.querySelectorAll(".notice-body").forEach(function (block) {
      block.hidden = block.getAttribute("data-lang") !== code;
    });
    notice.setAttribute("aria-labelledby", "notice-heading-" + code);
    stopNoticeAudio();
  }

  function isOpen() {
    return notice.classList.contains("is-open") || location.hash === "#notice";
  }

  function open(from) {
    opener = from || document.activeElement;
    select.value = current;
    showLanguage(current);
    notice.classList.add("is-open");
    document.documentElement.style.overflow = "hidden";
    select.focus({preventScroll: true});
  }

  function close() {
    notice.classList.remove("is-open");
    document.documentElement.style.overflow = "";
    stopNoticeAudio();
    if (location.hash === "#notice" && window.history.replaceState) history.replaceState(null, "", location.pathname + location.search);
    if (opener && opener.focus) opener.focus({preventScroll: true});
  }

  function submit() {
    if (submitting) return;
    submitting = true;
    HTMLFormElement.prototype.submit.call(form);
  }

  // Close, Escape and the backdrop: on the first visit, or after another language was picked,
  // closing saves the language shown; otherwise it only closes.
  function dismiss() {
    if (mustChoose || select.value !== current) {
      submit();
      return;
    }
    close();
  }

  document.querySelectorAll("[data-open-notice]").forEach(function (trigger) {
    trigger.addEventListener("click", function (event) {
      event.preventDefault();
      open(trigger);
    });
  });

  select.addEventListener("change", function () { showLanguage(select.value); });

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var via = event.submitter;
    if (via && via.hasAttribute("data-dismiss")) {
      dismiss();
      return;
    }
    if (!mustChoose && select.value === current) {
      close();
      return;
    }
    submit();
  });

  notice.querySelector("[data-close-notice]").addEventListener("click", dismiss);

  document.addEventListener("keydown", function (event) {
    if (!isOpen()) return;
    if (event.key === "Escape") {
      event.preventDefault();
      dismiss();
      return;
    }
    if (event.key !== "Tab") return;
    var items = Array.prototype.filter.call(
      card.querySelectorAll("select, button, a[href], input:not([type=hidden])"),
      function (item) { return !item.disabled && item.offsetParent !== null; }
    );
    if (!items.length) return;
    var first = items[0];
    var last = items[items.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });

  if (location.hash === "#notice") {
    notice.classList.add("is-open");
  }
  if (notice.classList.contains("is-open")) {
    document.documentElement.style.overflow = "hidden";
    select.focus({preventScroll: true});
  }
})();
