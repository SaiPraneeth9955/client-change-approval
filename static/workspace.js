import { api, byId, days, money, node, notice, run, statusBadge } from "./ui.js";

import { openProjectSettings } from "./project-settings.js";

const workspace = byId("workspace");
const login = byId("login");
const details = byId("detail-body");
const detailTitle = byId("detail-title");
const search = byId("order-search");
const projectSelect = byId("project-select");
let project;
let orders = [];
let selected;
let selectedHash = "";
let loadNumber = 0;
let dirty = false;
let mutating = false;

function preventUnload(event) {
  event.preventDefault();
  event.returnValue = "";
}

function setDirty(value) {
  dirty = value;
  if (value) window.addEventListener("beforeunload", preventUnload);
  else window.removeEventListener("beforeunload", preventUnload);
}

function mayLeaveDraft() {
  return !mutating && (!dirty || window.confirm("Discard unsaved changes?"));
}

function showLogin() {
  loadNumber += 1;
  setDirty(false);
  orders = [];
  project = undefined;
  projectSelect.replaceChildren();
  selected = undefined;
  search.value = "";
  for (const id of ["orders", "detail-body", "evidence", "activity"]) byId(id).replaceChildren();
  workspace.hidden = true;
  byId("logout").hidden = true;
  byId("loading").hidden = true;
  login.hidden = false;
}

document.querySelector(".skip").addEventListener("click", (event) => {
  event.preventDefault();
  byId("main").focus();
});

function renderQueue() {
  const term = search.value.trim().toLowerCase();
  const matches = orders.filter((order) => `${order.title} ${order.id}`.toLowerCase().includes(term));
  byId("order-count").textContent = term ? `${matches.length} of ${orders.length}` : orders.length;
  byId("empty-orders").hidden = orders.length > 0;
  byId("no-results").hidden = !term || matches.length > 0;
  search.disabled = orders.length === 0;
  byId("orders").replaceChildren(...matches.map((order) => {
    const item = node("li", null);
    const link = node("a", null, { href: `#${order.id}` });
    if (order.id === selected) link.setAttribute("aria-current", "true");
    const meta = node("span", null, { class: "queue-meta" });
    meta.append(statusBadge(order.status), node("span", money(order.amount_cents, order.currency), { class: "amount" }));
    link.append(node("span", order.id, { class: "reference" }), node("strong", order.title), meta);
    link.addEventListener("click", (event) => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      if (order.id === selected) {
        detailTitle.focus();
        return;
      }
      if (!mayLeaveDraft()) return;
      setDirty(false);
      if (location.hash === link.hash) run(null, () => loadWorkspace(true));
      else location.hash = order.id;
    });
    item.append(link);
    return item;
  }));
}

async function loadWorkspace(focusDetail = false) {
  const generation = ++loadNumber;
  const params = new URLSearchParams(location.search);
  const requested = location.hash.slice(1);
  if (!params.has("project") && requested.startsWith("CO-")) params.set("order", requested);
  let data;
  try {
    data = await api(`/api/workspace?${params}`);
  } catch (error) {
    if (generation !== loadNumber) return;
    if (error.status === 401) {
      showLogin();
      return;
    }
    byId("loading").hidden = true;
    throw error;
  }
  if (generation !== loadNumber) return;
  project = data.project;
  projectSelect.replaceChildren(...data.projects.map(({ project_code, project_name }) => (
    node("option", `${project_name} · ${project_code}`, { value: project_code })
  )));
  projectSelect.value = project.project_code;
  orders = data.orders;
  selected = orders.find(({ id }) => id === requested)?.id ?? orders[0]?.id;
  selectedHash = selected ? `#${selected}` : "";
  if (!requested && selected) history.replaceState(null, "", selectedHash);
  login.hidden = true;
  byId("loading").hidden = true;
  workspace.hidden = false;
  byId("logout").hidden = false;
  byId("project-code").textContent = project.project_code;
  byId("project-title").textContent = project.project_name;
  byId("project-client").textContent = project.client;
  const total = orders.filter(({ status }) => status === "approved").reduce((sum, order) => sum + order.amount_cents, 0);
  byId("approved-total").textContent = money(total, project.currency);
  byId("scope-meta").textContent = `v${project.scope_version} · ${money(project.rate_cents, project.currency)}/hr`;
  byId("clauses").replaceChildren(...Object.entries(project.clauses).flatMap(([id, description]) => [node("dt", `Clause ${id}`), node("dd", description)]));

  renderQueue();
  setDirty(false);
  if (!selected || focusDetail) {
    details.replaceChildren();
    byId("order-ref").hidden = true;
    byId("order-status").replaceChildren();
    byId("progress").replaceChildren();
    byId("evidence").hidden = true;
    byId("activity").hidden = true;
  }
  if (!selected) {
    detailTitle.textContent = "No change orders yet";
    const guide = node("ol", null, { class: "empty-guide" });
    guide.append(node("li", `Ask Claude to check scope for ${project.project_code} and create a priced draft.`),
      node("li", "Refresh the list to open and edit the draft."),
      node("li", "Share a saved revision to collect a client decision."));
    details.append(guide);
    return;
  }
  if (focusDetail || !details.childElementCount) detailTitle.textContent = "Loading change order…";
  try {
    const order = await api(`/api/orders/${selected}`);
    if (generation === loadNumber) {
      renderOrder(order);
      if (focusDetail) detailTitle.focus();
    }
  } catch (error) {
    if (generation !== loadNumber) return;
    if (error.status === 401) showLogin();
    else throw error;
  }
}

function fact(label, value) {
  const group = node("div", null);
  group.append(node("dt", label), node("dd", value));
  return group;
}

function field(form, label, name, value, attributes = {}, tag = "input") {
  const id = "edit-" + name;
  const input = node(tag, null, { ...attributes, id, name, required: "" });
  input.value = value;
  form.append(node("label", label, { for: id }), input);
  return input;
}

function button(label, action, attributes = {}) {
  const control = node("button", label, { type: "button", ...attributes });
  control.addEventListener("click", () => run(control, action));
  return control;
}

async function change(path, method, data, message, form) {
  if (mutating) return;
  mutating = true;
  const controls = [...(form?.elements ?? [])].filter((element) => !element.disabled);
  controls.forEach((element) => { element.disabled = true; });
  try {
    await api(path, method, data);
    setDirty(false);
    await loadWorkspace();
    if (!workspace.hidden) {
      notice(message);
      detailTitle.focus({ preventScroll: true });
    }
  } catch (error) {
    if (error.status === 401) showLogin();
    throw error;
  } finally {
    controls.forEach((element) => { element.disabled = false; });
    mutating = false;
  }
}

function editForm(order, path) {
  const form = node("form", null, { class: "edit-form" });
  form.append(node("h3", "Draft terms"));
  const title = field(form, "Title", "title", order.title, { minlength: 3, maxlength: 120 });
  const deliverables = field(form, "Deliverables", "deliverables", order.deliverables, { rows: 3, minlength: 3, maxlength: 3000 }, "textarea");
  const estimate = node("div", null, { class: "estimate" });
  const hoursGroup = node("div", null);
  const daysGroup = node("div", null);
  const hours = field(hoursGroup, "Estimated hours", "hours", order.hours, { type: "number", min: 1, max: 1000, step: 1 });
  const extraDays = field(daysGroup, "Additional days", "days", order.days, { type: "number", min: 0, max: 365, step: 1 });
  estimate.append(hoursGroup, daysGroup);
  const price = node("output", "", { for: hours.id, class: "amount" });
  const breakdown = node("div", null, { class: "pricing" });
  const priceLabel = node("span", "Saved fee");
  breakdown.append(priceLabel, price, node("small", `${money(order.rate_cents, order.currency)} / hour`));
  const save = node("button", "Save changes", { type: "submit" });
  const share = button("Share saved revision", () => change(path + "/share", "POST", { revision: order.revision },
    "Revision shared. The private client link is ready to copy.", form));
  const actions = node("div", null, { class: "actions" });
  actions.append(save, share);
  const hint = node("p", "", { class: "action-hint", role: "status" });
  form.append(estimate, breakdown, actions, hint);
  const update = () => {
    const edited = title.value !== order.title || deliverables.value !== order.deliverables
      || hours.valueAsNumber !== order.hours || extraDays.valueAsNumber !== order.days;
    setDirty(edited);
    priceLabel.textContent = edited ? "Estimated fee" : "Saved fee";
    price.textContent = hours.validity.valid ? money(hours.valueAsNumber * order.rate_cents, order.currency) : "—";
    save.disabled = !edited;
    share.disabled = edited;
    save.classList.toggle("primary", edited);
    share.classList.toggle("primary", !edited);
    hint.textContent = edited ? "Unsaved changes. Save before sharing." : "Sharing locks the saved terms for client review.";
  };
  form.addEventListener("input", update);
  update();
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!dirty || mutating) return;
    run(save, () => change(path, "PUT", {
      revision: order.revision, title: title.value, deliverables: deliverables.value,
      hours: hours.valueAsNumber, days: extraDays.valueAsNumber,
    }, "Changes saved.", form));
  });
  return form;
}

function reviewActions(order, path) {
  const section = node("section", null, { class: "review-actions" });
  const actions = node("div", null, { class: "actions" });
  const masked = node("p", "Hidden by default", { class: "private-link" });
  const toggle = node("button", "Show link", { type: "button", "aria-expanded": "false", "aria-controls": "review-link" });
  const field = node("input", null, { id: "review-link", readonly: "", type: "url", "aria-label": "Client review link", hidden: "" });
  const reveal = (visible) => {
    field.hidden = !visible;
    field.value = visible ? order.review_url : "";
    toggle.textContent = visible ? "Hide link" : "Show link";
    toggle.setAttribute("aria-expanded", String(visible));
    masked.hidden = visible;
  };
  toggle.addEventListener("click", () => reveal(field.hidden));
  actions.append(button("Copy link", async () => {
    try {
      await navigator.clipboard.writeText(order.review_url);
      notice("Client review link copied.");
    } catch {
      reveal(true);
      field.focus();
      field.select();
      notice("Clipboard unavailable. Copy the selected private link.", true);
    }
  }, { class: "primary" }), button("Open client review", () => {
    window.open(order.review_url, "_blank", "noopener,noreferrer");
  }), toggle);
  if (order.status === "shared" || order.status === "changes_requested") {
    actions.append(button("Reopen as draft", async () => {
      if (window.confirm("Reopen this order and deactivate the current review link?")) {
        await change(path + "/withdraw", "POST", { revision: order.revision }, "Order reopened. The previous link is inactive.");
      }
    }, { class: "quiet" }));
  }
  section.append(node("h3", "Private client review"), masked, field, actions);
  return section;
}

function renderProgress(status) {
  const step = { draft: 0, shared: 1, approved: 2, changes_requested: 2 }[status];
  const list = node("ol", null, { class: "progress", "aria-label": "Review progress" });
  for (const [index, label] of ["Draft terms", "Client review", "Decision"].entries()) {
    const item = node("li", label);
    if (index === step) item.setAttribute("aria-current", "step");
    if (index < step) item.classList.add("complete");
    list.append(item);
  }
  byId("progress").replaceChildren(list);
}

function renderContext(order) {
  const evidence = byId("evidence");
  const activity = byId("activity");
  const request = node("details", null, { class: "original-request" });
  request.append(node("summary", "Original request"), node("p", order.request_text, { class: "preserve" }));
  evidence.replaceChildren(node("h3", "Scope evidence"), node("p", `Clause ${order.clause_id} · Scope v${order.scope_version}`, { class: "reference" }),
    node("p", order.clause_text), node("p", order.rationale, { class: "preserve rationale" }), request);
  const list = node("ol", null, { class: "history" });
  for (const event of order.events) {
    const item = node("li", null);
    const timestamp = new Date(event.created_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
    item.append(node("strong", event.action), node("span", `${event.actor} · Rev ${event.revision}`),
      node("time", timestamp, { datetime: event.created_at }), node("small", event.detail));
    list.append(item);
  }
  activity.replaceChildren(node("h3", "Activity history"), list);
  evidence.hidden = false;
  activity.hidden = false;
}

function renderOrder(order) {
  const path = `/api/orders/${order.id}`;
  detailTitle.textContent = order.title;
  byId("order-ref").textContent = `${order.id} / REVISION ${order.revision}`;
  byId("order-ref").hidden = false;
  byId("order-status").replaceChildren(statusBadge(order.status));
  renderProgress(order.status);
  if (order.status === "draft") {
    details.replaceChildren(editForm(order, path));
  } else {
    const facts = node("dl", null, { class: "facts" });
    facts.append(fact("Locked fee", money(order.amount_cents, order.currency)), fact("Schedule impact", days(order.days)));
    details.replaceChildren(facts, node("h3", "Shared deliverables"), node("p", order.deliverables, { class: "preserve" }));
    if (order.review_url) details.append(reviewActions(order, path));
  }
  renderContext(order);
}

byId("login-form").addEventListener("submit", (event) => {
  event.preventDefault();
  run(event.submitter, async () => {
    const password = byId("password");
    await api("/api/login", "POST", { password: password.value });
    password.value = "";
    await loadWorkspace(true);
    if (!workspace.hidden) notice();
  });
});
byId("logout").addEventListener("click", (event) => run(event.currentTarget, async () => {
  if (!mayLeaveDraft()) return;
  await api("/api/logout", "POST", {});
  showLogin();
  byId("password").focus();
  notice("Signed out.");
}));
byId("refresh").addEventListener("click", (event) => run(event.currentTarget, async () => {
  if (!mayLeaveDraft()) return;
  details.inert = true;
  try {
    await loadWorkspace();
  } finally {
    details.inert = false;
  }
  if (!workspace.hidden) notice("Change orders refreshed.");
}));
search.addEventListener("input", renderQueue);

function navigateProject(code) {
  const url = new URL(location.href);
  url.searchParams.set("project", code);
  url.hash = "";
  history.replaceState(null, "", url);
}

projectSelect.addEventListener("change", () => run(null, async () => {
  if (!mayLeaveDraft()) {
    projectSelect.value = project.project_code;
    return;
  }
  notice();
  search.value = "";
  setDirty(false);
  navigateProject(projectSelect.value);
  details.inert = true;
  byId("project-edit").disabled = true;
  try {
    await loadWorkspace(true);
  } finally {
    details.inert = false;
    byId("project-edit").disabled = false;
  }
}));

async function projectSaved(stored, existing) {
  if (!existing) {
    search.value = "";
    navigateProject(stored.project_code);
  }
  setDirty(false);
  await loadWorkspace(!existing);
  notice(existing ? `Project settings saved · Scope v${stored.scope_version}.` : "Project created.");
}

byId("project-new").addEventListener("click", () => {
  if (mayLeaveDraft()) openProjectSettings(null, projectSaved);
});
byId("project-edit").addEventListener("click", () => {
  if (project && mayLeaveDraft()) openProjectSettings(project, projectSaved);
});
window.addEventListener("hashchange", (event) => run(null, async () => {
  const hash = new URL(event.newURL).hash;
  if (hash === "#main" || (selected && hash === selectedHash)) return;
  if (!mayLeaveDraft()) {
    history.replaceState(null, "", location.pathname + location.search + selectedHash);
    return;
  }
  notice();
  await loadWorkspace(true);
}));
run(null, loadWorkspace);
