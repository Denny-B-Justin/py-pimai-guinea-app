/* Close the language menu (a <details> element) when clicking outside it, like the original LanguageSwitcher. */
document.addEventListener("mousedown", function (event) {
  document.querySelectorAll("details.lang-switcher[open]").forEach(function (menu) {
    if (!menu.contains(event.target)) menu.removeAttribute("open");
  });
});
document.addEventListener("click", function (event) {
  var option = event.target.closest && event.target.closest(".lang-option");
  if (option) {
    var menu = option.closest("details");
    if (menu) menu.removeAttribute("open");
  }
});
