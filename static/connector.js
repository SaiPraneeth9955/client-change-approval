import { api, byId, notice, run } from "./ui.js";

const form = byId("connector-form");
const requestId = new URLSearchParams(location.search).get("request");
if (!requestId) {
  form.hidden = true;
  notice("This authorization request is missing. Reconnect from Claude.", true);
}
form.addEventListener("submit", (event) => {
  event.preventDefault();
  run(event.submitter, async () => {
    const { redirect } = await api("/connector/authorize", "POST", {
      request_id: requestId, key: byId("connector-key").value,
    });
    location.assign(redirect);
  });
});
