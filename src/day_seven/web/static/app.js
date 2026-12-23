// Show a working state while a form is sent, so a second click does nothing.
document.addEventListener("submit", function (event) {
  var form = event.target;
  if (!(form instanceof HTMLFormElement)) return;
  form.classList.add("busy");
  form.querySelectorAll("button[type=submit]").forEach(function (b) { b.disabled = true; });
});

// Show the whole name of a chosen file. The browser's own box cuts a long name.
document.addEventListener("change", function (event) {
  var input = event.target;
  if (!(input instanceof HTMLInputElement) || !input.dataset.nameTarget) return;
  var out = document.getElementById(input.dataset.nameTarget);
  if (out) out.textContent = input.files && input.files.length ? "Chosen: " + input.files[0].name : "No file chosen.";
});
