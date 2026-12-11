import { api, byId, node } from "./ui.js";

const dialog = byId("project-dialog");
const form = byId("project-form");
const fields = byId("scope-fields");
const add = byId("add-clause");
const save = byId("project-save");
const message = byId("project-form-message");
let nextId = 0;
let currentProject;
let onSaved;
let saving = false;
let edited = false;

function rowControl(group, label, tag, attributes, text = null) {
  const wrapper = node("div", null);
  const control = node(tag, text, attributes);
  wrapper.append(node("label", label, { for: attributes.id }), control);
  group.append(wrapper);
  return control;
}

function updateClauseControls() {
  const rows = [...fields.children];
  add.disabled = rows.length >= 30;
  for (const [index, row] of rows.entries()) {
    row.querySelector("legend").textContent = `Clause ${index + 1}`;
    row.querySelector("button").disabled = rows.length === 1;
  }
}

function appendClause(clause = { id: "", kind: "Included", text: "" }) {
  const suffix = ++nextId;
  const row = node("fieldset", null, { class: "scope-row" });
  row.append(node("legend", ""));
  const id = rowControl(row, "Clause ID", "input", {
    id: `clause-id-${suffix}`, name: "clause_id", maxlength: 16,
    pattern: "[A-Za-z0-9][A-Za-z0-9._\\-]{0,15}", required: "",
  });
  const kind = rowControl(row, "Type", "select", { id: `clause-kind-${suffix}`, name: "clause_kind" });
  kind.append(node("option", "Inclusion", { value: "Included" }), node("option", "Exclusion", { value: "Excluded" }));
  const text = rowControl(row, "Clause description", "textarea", {
    id: `clause-text-${suffix}`, name: "clause_text", minlength: 3, maxlength: 1200, rows: 2, required: "",
  });
  id.value = clause.id;
  kind.value = clause.kind;
  text.value = clause.text;
  const remove = node("button", "Remove clause", { type: "button", class: "quiet" });
  remove.addEventListener("click", () => {
    row.remove();
    edited = true;
    updateClauseControls();
    add.focus();
  });
  row.append(remove);
  fields.append(row);
  updateClauseControls();
  return id;
}

export function openProjectSettings(project, callback) {
  currentProject = project;
  onSaved = callback;
  form.reset();
  fields.replaceChildren();
  const code = byId("config-code");
  code.disabled = Boolean(project);
  byId("project-code-field").hidden = Boolean(project);
  byId("project-dialog-title").textContent = project ? "Project settings" : "New project";
  byId("project-version").textContent = project ? `${project.project_code} · Scope v${project.scope_version}` : "PROJECT CONFIGURATION";
  byId("config-name").value = project?.project_name ?? "";
  byId("config-client").value = project?.client ?? "";
  byId("config-rate").value = project ? (project.rate_cents / 100).toFixed(2) : "";
  for (const clause of project?.scope_clauses ?? [undefined]) appendClause(clause);
  save.textContent = project ? "Save settings" : "Create project";
  message.textContent = project ? "Changes create a new scope version. Existing orders retain their terms." : "";
  message.classList.remove("error");
  edited = false;
  dialog.showModal();
  (project ? byId("config-name") : code).focus();
}

function mayClose() {
  return !saving && (!edited || window.confirm("Discard unsaved project settings?"));
}

byId("project-cancel").addEventListener("click", () => { if (mayClose()) dialog.close(); });
dialog.addEventListener("cancel", (event) => { if (!mayClose()) event.preventDefault(); });
form.addEventListener("input", () => { edited = true; });
add.addEventListener("click", () => {
  edited = true;
  appendClause().focus();
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (saving) return;
  const data = new FormData(form);
  const [dollars, cents = ""] = data.get("rate").split(".");
  const project = currentProject;
  const payload = {
    project_name: data.get("project_name").trim(),
    client: data.get("client").trim(),
    rate_cents: Number(dollars) * 100 + Number(cents.padEnd(2, "0")),
    scope_clauses: [...fields.children].map((row) => ({
      id: row.querySelector("[name=clause_id]").value.trim(),
      kind: row.querySelector("[name=clause_kind]").value,
      text: row.querySelector("[name=clause_text]").value.trim(),
    })),
  };
  if (project) payload.scope_version = project.scope_version;
  else payload.project_code = data.get("project_code");
  const controls = [...form.elements].filter((control) => !control.disabled);
  controls.forEach((control) => { control.disabled = true; });
  saving = true;
  message.classList.remove("error");
  message.textContent = "Saving project…";
  try {
    const stored = await api(project ? `/api/projects/${project.project_code}` : "/api/projects", project ? "PUT" : "POST", payload);
    edited = false;
    dialog.close();
    await onSaved(stored, Boolean(project));
  } catch (error) {
    if (!dialog.open) {
      byId("notice").textContent = error.message;
      byId("notice").classList.add("error");
      return;
    }
    message.textContent = error.message || "Project could not be saved.";
    message.classList.add("error");
  } finally {
    controls.forEach((control) => { control.disabled = false; });
    saving = false;
  }
});
