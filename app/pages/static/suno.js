(function () {
  var button = document.getElementById("suno");
  var audio = document.getElementById("suno-audio");
  if (!button || !audio) return;
  button.addEventListener("click", function () {
    var clips = (button.getAttribute("data-clips") || "").split(",").filter(Boolean);
    var index = 0;
    var play = function () {
      if (index >= clips.length) return;
      audio.src = clips[index];
      index += 1;
      audio.play();
    };
    audio.onended = play;
    play();
  });
})();
