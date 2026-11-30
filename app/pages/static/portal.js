(function () {
  var notice = document.getElementById("notice");
  if (!notice) return;
  var form = notice.querySelector("form");
  var select = document.getElementById("notice-lang");
  var audio = document.getElementById("notice-audio");
  var current = notice.getAttribute("data-current");
  var mustChoose = notice.getAttribute("data-must-choose") === "yes";
  var opener = null;

  if (location.search.indexOf("chosen=1") >= 0 && window.history.replaceState) {
    history.replaceState(null, "", location.pathname);
  }

  function showLanguage(code) {
    notice.querySelectorAll(".notice-body").forEach(function (block) {
      block.hidden = block.getAttribute("data-lang") !== code;
    });
    notice.setAttribute("aria-labelledby", "notice-heading-" + code);
    if (audio) audio.pause();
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
    if (audio) audio.pause();
    if (location.hash === "#notice" && window.history.replaceState) history.replaceState(null, "", location.pathname + location.search);
    if (opener && opener.focus) opener.focus({preventScroll: true});
  }

  function dismiss() {
    if (mustChoose || select.value !== current) {
      form.submit();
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
    if (!mustChoose && select.value === current) {
      event.preventDefault();
      close();
    }
  });

  notice.querySelector("[data-close-notice]").addEventListener("click", dismiss);

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && notice.classList.contains("is-open")) dismiss();
  });

  notice.querySelectorAll(".listen[data-clips]").forEach(function (button) {
    button.addEventListener("click", function () {
      var clips = (button.getAttribute("data-clips") || "").split(",").filter(Boolean);
      var index = 0;
      var play = function () {
        if (index >= clips.length) {
          button.classList.remove("is-playing");
          return;
        }
        audio.src = clips[index];
        index += 1;
        var attempt = audio.play();
        if (attempt && attempt.catch) attempt.catch(function () { button.classList.remove("is-playing"); });
      };
      button.classList.add("is-playing");
      audio.onended = play;
      play();
    });
  });

  if (notice.classList.contains("is-open")) {
    document.documentElement.style.overflow = "hidden";
    select.focus({preventScroll: true});
  }
})();
