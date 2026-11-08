import { isLoggedIn } from "../auth-client.js";
import { $, $$, icon, themeToggle, initTransitions } from "../ui.js";

themeToggle($("#themeBtn"));
$$("[data-i]").forEach(el => el.insertAdjacentHTML("afterbegin", icon(el.dataset.i)));
$$("[data-i-after]").forEach(el => el.insertAdjacentHTML("beforeend", icon(el.dataset.iAfter)));
if (await isLoggedIn()) {
  $("#navSignIn").classList.add("hide");
  $("#navCta").textContent = "Open dashboard";
  $("#navCta").href = "/dashboard.html";
}

initTransitions();
