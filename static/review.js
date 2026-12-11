import { api, byId, days, money, node, notice, run, statuses } from "./ui.js";

const token = location.hash.slice(1) || location.pathname.split("/")[2];
const path = "/api/review";
const headers = { Authorization: "Bearer " + (token || "") };
const form = byId("decision-form");
let review;

function render(order) {
  review = order;
  byId("review").hidden = false;
  byId("reference").textContent = `${order.id} · Revision ${order.revision}`;
  byId("title").textContent = order.title;
  byId("project").textContent = `${order.client} · ${order.project}`;
  byId("amount").textContent = money(order.amount_cents, order.currency);
  byId("schedule").textContent = days(order.days);
  byId("status").textContent = statuses[order.status];
  byId("deliverables").textContent = order.deliverables;
  form.hidden = order.status !== "shared";
  const decision = byId("decision");
  decision.hidden = !order.decision_name;
  decision.replaceChildren(node("h2", "Recorded decision"), node("p", `${statuses[order.status]} by ${order.decision_name}`));
  if (order.decision_note) decision.append(node("p", order.decision_note, { class: "preserve" }));
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!event.submitter) return;
  const controls = [...form.querySelectorAll("button")];
  controls.forEach((control) => { control.disabled = true; });
  run(null, async () => {
    try {
      const order = await api(path + "/decision", "POST", {
        revision: review.revision, decision: event.submitter.value,
        name: byId("name").value, note: byId("note").value,
      }, headers);
      render(order);
      notice("Your decision has been recorded.");
    } catch (error) {
      if (error.status === 409) render(await api(path, "GET", undefined, headers));
      if (error.status === 404) byId("review").hidden = true;
      throw error;
    } finally {
      controls.forEach((control) => { control.disabled = false; });
    }
  });
});
run(null, async () => {
  render(await api(path, "GET", undefined, headers));
  notice();
});
