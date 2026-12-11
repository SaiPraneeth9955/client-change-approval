export const byId = (id) => document.getElementById(id);
export const statuses = {
  draft: "Draft",
  shared: "Awaiting client",
  approved: "Approved",
  changes_requested: "Changes requested",
};

export function money(cents, currency = "USD") {
  return new Intl.NumberFormat("en-US", { style: "currency", currency }).format(cents / 100);
}

export function days(value) {
  return value === 0 ? "No additional days" : `+${value} ${value === 1 ? "day" : "days"}`;
}

export function node(tag, value, attributes = {}) {
  const element = document.createElement(tag);
  if (value !== null) element.textContent = value;
  for (const [name, attr] of Object.entries(attributes)) element.setAttribute(name, attr);
  return element;
}

export function statusBadge(status) {
  return node("span", statuses[status], { class: "status", "data-status": status });
}

export function notice(message = "", error = false) {
  byId("notice").textContent = message;
  byId("notice").classList.toggle("error", error);
}

export async function api(path, method = "GET", body, headers = {}) {
  const options = { method, headers: { ...headers } };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const data = await response.json().catch(() => null);
  if (response.ok && data) return data;
  const detail = data?.detail;
  const fields = Array.isArray(detail) && detail.map((item) => `${item.loc.at(-1)}: ${item.msg}`).join(". ");
  const error = new Error(typeof detail === "string" ? detail : fields || "Request failed. Try again.");
  error.status = response.status;
  throw error;
}

export async function run(button, action) {
  if (button) button.disabled = true;
  try {
    await action();
  } catch (error) {
    notice(error.message || "Request failed. Try again.", true);
  } finally {
    if (button) button.disabled = false;
  }
}
