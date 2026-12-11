import { api, byId, days, money, node, notice, run, statuses } from "./ui.js";

const workspace = byId("workspace");
const login = byId("login");
const details = byId("detail-body");
let project;
let selected;
let loadNumber = 0;

function showLogin() {
  loadNumber += 1;
  workspace.hidden = true;
  byId("logout").hidden = true;
  login.hidden = false;
}

async function loadWorkspace() {
  const generation = ++loadNumber;
  let data;
  try {
    data = await api("/api/workspace");
  } catch (error) {
    if (generation !== loadNumber) return;
    if (error.status === 401) {
      showLogin();
      return;
    }
    throw error;
  }
  if (generation !== loadNumber) return;
  project = data.project;
  login.hidden = true;
  workspace.hidden = false;
  byId("logout").hidden = false;
  byId("project-code").textContent = `Project ${project.project_code}`;
  byId("project-title").textContent = project.project_name;
  byId("project-client").textContent = project.client;
  const total = data.orders.filter(({ status }) => status === "approved").reduce((sum, order) => sum + order.amount_cents, 0);
  byId("approved-total").textContent = money(total, project.currency);
  byId("scope-meta").textContent = `Version ${project.scope_version} · ${money(project.rate_cents, project.currency)}/hour`;
  byId("clauses").replaceChildren(...Object.entries(project.clauses).flatMap(([id, description]) => [node("dt", `Clause ${id}`), node("dd", description)]));

  const requested = location.hash.slice(1);
  selected = data.orders.find(({ id }) => id === requested)?.id ?? data.orders[0]?.id;
  byId("empty-orders").hidden = data.orders.length > 0;
  byId("orders").replaceChildren(...data.orders.map((order) => {
    const item = node("li", null);
    const link = node("a", null, { href: `#${order.id}` });
    if (order.id === selected) link.setAttribute("aria-current", "true");
    link.append(node("strong", order.title), node("span", `${statuses[order.status]} · ${money(order.amount_cents, order.currency)}`));
    item.append(link);
    return item;
  }));
  details.replaceChildren();
  byId("detail-title").textContent = selected ? "Loading change order…" : "No change orders yet";
  if (!selected) return;
  const order = await api(`/api/orders/${selected}`);
  if (generation === loadNumber) renderOrder(order);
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

function button(label, action, primary = false) {
  const control = node("button", label, { type: "button", class: primary ? "primary" : "" });
  control.addEventListener("click", () => run(control, action));
  return control;
}

async function change(path, method, data, message) {
  await api(path, method, data);
  await loadWorkspace();
  notice(message);
}

function editForm(order, path) {
  const form = node("form", null);
  form.append(node("h3", "Edit draft"));
  const title = field(form, "Title", "title", order.title, { minlength: 3, maxlength: 120 });
  const deliverables = field(form, "Deliverables", "deliverables", order.deliverables, { rows: 4, minlength: 3, maxlength: 3000 }, "textarea");
  const estimate = node("div", null, { class: "estimate" });
  const hoursGroup = node("div", null);
  const daysGroup = node("div", null);
  const hours = field(hoursGroup, "Estimated hours", "hours", order.hours, { type: "number", min: 1, max: 1000, step: 1 });
  const extraDays = field(daysGroup, "Additional days", "days", order.days, { type: "number", min: 0, max: 365, step: 1 });
  estimate.append(hoursGroup, daysGroup);
  const draftPrice = node("output", "", { for: hours.id });
  const updateEstimate = () => {
    draftPrice.textContent = hours.validity.valid ? `Estimated fee: ${money(hours.valueAsNumber * order.rate_cents, order.currency)}` : "";
  };
  hours.addEventListener("input", updateEstimate);
  updateEstimate();
  const save = node("button", "Save changes", { class: "primary", type: "submit" });
  const share = button("Share saved revision", () => change(path + "/share", "POST", { revision: order.revision }, "Revision shared. Copy the client review link below."));
  const actions = node("div", null, { class: "actions" });
  actions.append(save, share);
  form.append(estimate, draftPrice, actions);
  form.addEventListener("input", () => {
    const edited = title.value !== order.title || deliverables.value !== order.deliverables
      || hours.valueAsNumber !== order.hours || extraDays.valueAsNumber !== order.days;
    share.disabled = edited;
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    run(save, () => change(path, "PUT", {
      revision: order.revision, title: title.value, deliverables: deliverables.value,
      hours: hours.valueAsNumber, days: extraDays.valueAsNumber,
    }, "Changes saved."));
  });
  return form;
}

function renderOrder(order) {
  const path = `/api/orders/${order.id}`;
  byId("detail-title").textContent = order.title;
  const facts = node("dl", null, { class: "facts" });
  facts.append(fact("Status", statuses[order.status]), fact("Fee", money(order.amount_cents, order.currency)), fact("Schedule", days(order.days)));
  const evidence = node("section", null, { class: "evidence" });
  evidence.append(node("h3", `Scope v${order.scope_version} · Clause ${order.clause_id}`), node("p", order.clause_text), node("p", order.rationale, { class: "preserve" }));
  details.replaceChildren(node("p", `${order.id} · Revision ${order.revision}`), facts,
    node("h3", "Original request"), node("p", order.request_text, { class: "preserve" }), evidence);
  if (order.status === "draft") {
    details.append(editForm(order, path));
  } else {
    details.append(node("h3", "Deliverables"), node("p", order.deliverables, { class: "preserve" }));
  }
  if (order.review_url) {
    const link = node("input", null, { id: "review-link", readonly: "", type: "url", value: order.review_url });
    const actions = node("div", null, { class: "actions" });
    actions.append(node("a", "Open client review", { href: order.review_url, target: "_blank", rel: "noopener noreferrer" }));
    if (navigator.clipboard) {
      actions.append(button("Copy link", async () => {
        await navigator.clipboard.writeText(link.value);
        notice("Client review link copied.");
      }));
    }
    if (order.status === "shared" || order.status === "changes_requested") {
      actions.append(button("Reopen as draft", async () => {
        if (window.confirm("Reopen this order and deactivate the current review link?")) {
          await change(path + "/withdraw", "POST", { revision: order.revision }, "Order reopened. The previous link is inactive.");
        }
      }));
    }
    details.append(node("label", "Client review link", { for: link.id }), link, actions);
  }
  const list = node("ol", null, { class: "history" });
  for (const event of order.events) {
    const item = node("li", null);
    const timestamp = new Date(event.created_at).toLocaleString();
    item.append(node("strong", event.action), node("div", `${event.actor} · Revision ${event.revision} · ${timestamp}`), node("small", event.detail));
    list.append(item);
  }
  details.append(node("h3", "Activity history"), list);
}

byId("login-form").addEventListener("submit", (event) => {
  event.preventDefault();
  run(event.submitter, async () => {
    const password = byId("password");
    await api("/api/login", "POST", { password: password.value });
    password.value = "";
    await loadWorkspace();
    notice();
  });
});
byId("logout").addEventListener("click", (event) => run(event.currentTarget, async () => {
  await api("/api/logout", "POST", {});
  showLogin();
  notice("Signed out.");
}));
byId("refresh").addEventListener("click", (event) => run(event.currentTarget, async () => {
  await loadWorkspace();
  if (!workspace.hidden) notice("Change orders refreshed.");
}));
window.addEventListener("hashchange", () => run(null, async () => {
  notice();
  await loadWorkspace();
}));
run(null, loadWorkspace);
