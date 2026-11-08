import { api } from "../api.js";
import { $, esc, handleError, initApp, qs, resumeOptions, setBusy, toast, navigate } from "../ui.js";

await initApp("New analysis");
const list = await resumeOptions($("#resume"), qs("resume"));
if (!list.length) { toast("Upload a resume first.", "info"); setTimeout(() => navigate("/upload.html"), 1200); }

async function loadVersions() {
  const rid = $("#resume").value;
  if (!rid) return;
  const vs = await api.get(`/api/optimizer/versions?resume_id=${rid}`);
  $("#version").innerHTML = `<option value="">Original upload</option>` + vs.map(v => `<option value="${v.id}" ${String(v.id) === qs("version") ? "selected" : ""}>${esc(v.name)}</option>`).join("");
}
$("#resume").onchange = loadVersions;
await loadVersions();

const prefill = sessionStorage.getItem("resumeiq.jd");
if (prefill) { $("#jd").value = prefill; sessionStorage.removeItem("resumeiq.jd"); }
const count = () => { $("#jdCount").textContent = `${$("#jd").value.trim().split(/\s+/).filter(Boolean).length} words`; };
$("#jd").oninput = count; count();

try {
  const sub = await api.get("/api/subscriptions/current");
  const q = sub.entitlements.analyses_per_month;
  $("#quota").textContent = q.value == null ? "Unlimited analyses (Pro)" : `${q.used_this_month} of ${q.value} free analyses used this month`;
} catch { /* non-critical */ }

$("#form").onsubmit = async e => {
  e.preventDefault();
  const jd = $("#jd").value.trim();
  if (jd.split(/\s+/).length < 15) return toast("Paste a fuller job description (at least ~15 words).", "error");
  const btn = $("#go");
  setBusy(btn, true, "Analyzing… (first run loads the models)");
  try {
    const res = await api.post("/api/analysis/analyze", {
      resume_id: +$("#resume").value, version_id: $("#version").value ? +$("#version").value : null,
      job_description: jd, job_title: $("#jobTitle").value.trim() || null, company: $("#company").value.trim() || null });
    navigate(`/analysis.html?id=${res.id}`);
  } catch (err) { handleError(err); setBusy(btn, false); }
};
