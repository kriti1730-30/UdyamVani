(function () {
  function audio() {
    return document.getElementById("reply-audio") || document.getElementById("suno-audio");
  }
  function clipButton(node) {
    while (node && node !== document) {
      if (node.getAttribute && node.getAttribute("data-clips")) return node;
      node = node.parentNode;
    }
    return null;
  }
  document.addEventListener("click", function (event) {
    var button = clipButton(event.target);
    var player = audio();
    if (!button || !player) return;
    var clips = (button.getAttribute("data-clips") || "").split(",").filter(Boolean);
    var index = 0;
    var orb = document.getElementById("orb");
    if (orb && clips.length) orb.classList.add("is-playing");
    var play = function () {
      if (index >= clips.length) {
        if (orb) orb.classList.remove("is-playing");
        return;
      }
      player.src = clips[index];
      index += 1;
      player.play();
    };
    player.onended = play;
    play();
  });
})();
