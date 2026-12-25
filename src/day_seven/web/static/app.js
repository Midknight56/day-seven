// Show a working state while a form is sent, so a second click does nothing.
document.addEventListener("submit", function (event) {
  var form = event.target;
  if (!(form instanceof HTMLFormElement)) return;
  // A button that is switched off sends nothing, so the button that was pressed (its name and value) goes along as a hidden field.
  var pressed = event.submitter;
  if (pressed && pressed.name) {
    var carry = document.createElement("input");
    carry.type = "hidden"; carry.name = pressed.name; carry.value = pressed.value;
    form.appendChild(carry);
  }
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
