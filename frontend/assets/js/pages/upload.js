import { api } from "../api.js";
import { $, confirmDialog, emptyState, esc, fmtDate, handleError, icon, initApp, loadingBlock, qs, toast } from "../ui.js";

await initApp("Resumes");
if (qs("welcome")) $("#welcome").classList.remove("hide");

async function loadList() {
  $("#list").innerHTML = loadingBlock();
  try {
    const rows = await api.get("/api/resumes");
    if (!rows.length) { $("#list").innerHTML = emptyState("file", "No resumes yet", "Upload your first resume to get started."); return; }
    $("#list").innerHTML = `<div class="table-wrap"><table><thead><tr><th>Resume</th><th>Detected domain</th><th>Uploaded</th><th></th></tr></thead><tbody>
      ${rows.map(r => `<tr><td><a href="/resume.html?id=${r.id}"><b>${esc(r.title)}</b></a><div class="small muted">${esc(r.original_filename)} · ${(r.file_size / 1024).toFixed(0)} KB ${r.user_corrected ? '· <span class="badge primary">edited</span>' : ""}</div></td>
        <td>${r.detected_category ? `${esc(r.detected_category)} <span class="small muted">${Math.round(100 * r.category_confidence)}%</span>` : "—"}</td>
        <td class="small">${fmtDate(r.created_at)}</td>
        <td><div class="row" style="justify-content:flex-end"><a class="btn sm secondary" href="/analyze.html?resume=${r.id}">Analyze</a>
          <button class="btn sm ghost" data-del="${r.id}" aria-label="Delete">${icon("trash")}</button></div></td></tr>`).join("")}
      </tbody></table></div>`;
    $("#list").querySelectorAll("[data-del]").forEach(b => b.onclick = async () => {
      if (!await confirmDialog("Delete resume?", "This deletes the file, its parsed data, versions and analyses. This cannot be undone.", "Delete", true)) return;
      try { await api.del(`/api/resumes/${b.dataset.del}`); toast("Resume deleted", "success"); loadList(); } catch (e) { handleError(e); }
    });
  } catch (e) { handleError(e); }
}

async function upload(file) {
  if (!file) return;
  const ext = file.name.toLowerCase().split(".").pop();
  if (!["pdf", "docx"].includes(ext)) return toast("Please choose a PDF or DOCX file.", "error");
  if (file.size > 5 * 1024 * 1024) return toast("The file is larger than 5 MB.", "error");
  const fd = new FormData();
  fd.append("file", file);
  if ($("#title").value.trim()) fd.append("title", $("#title").value.trim());
  $("#uploadState").innerHTML = loadingBlock(`Parsing ${file.name}: extracting text, sections, skills and domain…`);
  try {
    const r = await api.upload("/api/resumes/upload", fd);
    $("#uploadState").innerHTML = `<div class="alert success">${icon("check")}<div><b>${esc(r.title)}</b> parsed: ${r.parsed.skills.length} skills,
      ${r.parsed.experience.length} experience entries, ${r.parsed.projects.length} projects.
      ${r.parse_warnings.length ? `<div class="small mt-s">${r.parse_warnings.map(esc).join("<br>")}</div>` : ""}
      <div class="row mt-s"><a class="btn sm" href="/resume.html?id=${r.id}">Review extracted data</a><a class="btn sm secondary" href="/analyze.html?resume=${r.id}">Analyze against a job</a></div></div></div>`;
    $("#title").value = "";
    loadList();
  } catch (e) {
    const code = e.detail?.code;
    $("#uploadState").innerHTML = `<div class="alert ${code === "ocr_required" ? "warning" : "danger"}">${icon("alert")}<div><b>${code === "ocr_required" ? "OCR required" : "Upload failed"}</b><div>${esc(e.message)}</div></div></div>`;
  }
}

const drop = $("#drop"), input = $("#file");
drop.onclick = () => input.click();
drop.onkeydown = e => { if (e.key === "Enter" || e.key === " ") input.click(); };
input.onchange = () => upload(input.files[0]);
["dragenter", "dragover"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("drag"); }));
["dragleave", "drop"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove("drag"); }));
drop.addEventListener("drop", e => upload(e.dataTransfer.files[0]));
loadList();
