function formatCarnetInput(value) {
  const cleaned = String(value || "")
    .toUpperCase()
    .replace(/[^A-Z0-9]/g, "")
    .slice(0, 9);

  if (!cleaned) {
    return "";
  }

  const parts = [cleaned.slice(0, 4)];
  if (cleaned.length > 4) {
    parts.push(cleaned.slice(4, 6));
  }
  if (cleaned.length > 6) {
    parts.push(cleaned.slice(6, 9));
  }
  return parts.filter(Boolean).join("-");
}

function formatNameInput(value) {
  return String(value || "")
    .replace(/[^A-Za-zÀ-ÿÑñ\s]/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .split(" ")
    .filter(Boolean)
    .map((part) => part.slice(0, 1).toUpperCase() + part.slice(1).toLowerCase())
    .join(" ");
}

function syncCarnetField(field) {
  const formatted = formatCarnetInput(field.value);
  if (field.value !== formatted) {
    const cursorAtEnd = field.selectionStart === field.value.length;
    field.value = formatted;
    if (cursorAtEnd) {
      field.setSelectionRange(formatted.length, formatted.length);
    }
  }

  const mirrorId = field.dataset.carnetMirror;
  if (mirrorId) {
    const mirror = document.getElementById(mirrorId);
    if (mirror) {
      mirror.value = formatted;
    }
  }
}

function syncNameField(field) {
  const formatted = formatNameInput(field.value);
  if (field.value !== formatted) {
    field.value = formatted;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-carnet-input]").forEach((field) => {
    syncCarnetField(field);
    field.addEventListener("input", () => syncCarnetField(field));
    field.addEventListener("blur", () => syncCarnetField(field));
  });

  document.querySelectorAll("[name='first_name'], [name='last_name']").forEach((field) => {
    field.addEventListener("blur", () => syncNameField(field));
  });

  document.querySelectorAll("form[data-submit-state]").forEach((form) => {
    form.addEventListener("submit", () => {
      const submit = form.querySelector("button[type='submit']");
      if (!submit) {
        return;
      }

      submit.disabled = true;
      submit.dataset.originalLabel = submit.textContent || "";
      submit.textContent = submit.dataset.loadingLabel || "Please wait...";
    });
  });
});