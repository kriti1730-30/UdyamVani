(function () {
  var sheet = document.getElementById("sheet");
  if (!sheet) return;
  var key = sheet.getAttribute("data-cache-key");
  if (!key) return;
  try {
    if (!navigator.onLine) {
      var saved = localStorage.getItem(key);
      if (saved) sheet.innerHTML = saved;
    }
  } catch (error) { /* storage unavailable */ }
  try {
    localStorage.setItem(key, sheet.innerHTML);
  } catch (error) { /* storage unavailable */ }
})();
