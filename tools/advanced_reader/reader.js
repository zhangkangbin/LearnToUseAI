"use strict";
const byId = id => document.getElementById(id);
const panels = [...document.querySelectorAll(".panel")];
function showRoute() {
  let id;
  try { id = decodeURIComponent(location.hash.slice(1)); } catch { id = ""; }
  if (id === "content") { byId("content").focus(); return; }
  const target = id && byId(id);
  const section = (target && target.closest(".panel")) || byId("overview");
  panels.forEach(p => { p.hidden = p !== section; });
  document.title = section.dataset.label + "｜高级 AI 系统学习路线";
  document.querySelectorAll("header nav a").forEach(a => {
    const current = a.hash === "#" + section.id;
    if (current) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  if (target && target !== section) target.scrollIntoView();
  else window.scrollTo(0, 0);
  if (id && (!target || target === section)) byId("content").focus({preventScroll:true});
}
addEventListener("hashchange", showRoute);
showRoute();

const dialog = byId("diagram-dialog"), zoomImage = dialog.querySelector("img");
document.addEventListener("click", e => {
  const button = e.target.closest(".zoom");
  if (!button) return;
  const image = button.querySelector("img");
  zoomImage.src = image.src;
  zoomImage.alt = image.alt;
  // A long horizontal chart can be panned at a readable size on a phone.
  const viewBox = atob(image.src.split(",")[1]).match(/viewBox="([-.\d]+) ([-.\d]+) ([.\d]+) ([.\d]+)"/);
  zoomImage.style.width = (viewBox ? Math.max(360, Number(viewBox[3])) : 900) + "px";
  dialog.showModal();
});
byId("close-diagram").addEventListener("click", () => dialog.close());
dialog.addEventListener("click", e => { if (e.target === dialog) dialog.close(); });
dialog.addEventListener("close", () => zoomImage.removeAttribute("src"));

function report(id, message, state) {
  const out = byId(id);
  out.dataset.state = state;
  out.textContent = message;
}
byId("evidence-form").addEventListener("submit", e => {
  e.preventDefault();
  const fields = new FormData(e.target);
  const checks = [
    [fields.get("claim") === "merged", "措辞有据，PR-42 已合并。", "成果措辞需修订，PR-42 只证明代码合并。"],
    [fields.get("date") === "unknown", "验收日期保留为待确认。", "验收日期需修订，7 月 8 日是合并日，工单没有验收日。"],
    [fields.get("source") === "ticket", "T-17 与 PR-42 可供复核。", "依据需修订，提交制度无法证明开发进展。"]
  ];
  if (["claim","date","source"].some(k => !fields.get(k))) {
    report("evidence-result", "还缺字段，请先选好进展、验收日期和来源。", "warn");
    return;
  }
  const ok = checks.filter(row => row[0]).length;
  report("evidence-result", "核对通过 " + ok + " / 3 项。" + (ok === 3 ? "这条草稿可交审核。" : "请按反馈修订。"), ok === 3 ? "ok" : "warn");
  const list = document.createElement("ul");
  checks.forEach(([pass, good, bad]) => { const li = document.createElement("li"); li.textContent = pass ? good : bad; list.append(li); });
  byId("evidence-result").append(list);
});
function invalidate(id, note) {
  return () => report(id, note, "");
}
byId("evidence-form").addEventListener("change", invalidate("evidence-result", "草稿已改动，请重新核对。"));
byId("policy-form").addEventListener("change", invalidate("policy-result", "条件已改动，请重新检查引用。"));
byId("policy-form").addEventListener("submit", e => {
  e.preventDefault();
  const fields = new FormData(e.target), day = fields.get("asof"), source = fields.get("source");
  if (!source) { report("policy-result", "请先选择你会引用的版本。", "warn"); return; }
  const historical = day < "2026-07-01", expected = historical ? "P-OLD" : "P-NOW";
  const ok = source === expected;
  const reason = historical ? "旧版仍在有效期，新版尚未生效。" : "新版已于 7 月 1 日生效，旧版已被替代。";
  report("policy-result", (ok ? "引用正确。" : "这条引用需要更换。") + day + " 适用 " + expected + "，截止时间为周五 " + (historical ? "17:00" : "16:00") + "。" + reason, ok ? "ok" : "warn");
});

const drafts = new Map();
const originalKey = "QH-W28-v1";
function drawLedger() {
  const body = byId("ledger");
  body.replaceChildren();
  if (!drafts.size) {
    const td = body.insertRow().insertCell();
    td.colSpan = 3; td.textContent = "尚无记录";
  } else {
    for (const [key, id] of drafts) {
      const row = body.insertRow();
      [key, "H1", id].forEach(value => { row.insertCell().textContent = value; });
    }
  }
  byId("save-count").textContent = drafts.size;
  byId("save-first").disabled = drafts.size > 0;
  byId("save-new").disabled = byId("save-same").disabled = !drafts.size;
}
function saveWithKey(key) {
  if (!drafts.has(key)) drafts.set(key, "D-" + (28 + drafts.size));
  drawLedger();
  return drafts.get(key);
}
byId("save-first").onclick = () => {
  saveWithKey(originalKey);
  report("save-status", "客户端超时，保存结果未知。看一眼右侧账本，再决定用哪个键重试。", "warn");
};
byId("save-same").onclick = () => {
  const id = saveWithKey(originalKey);
  report("save-status", "收到回执 " + id + "。原键命中第一次保存的结果，本次没有新增草稿。", "ok");
};
byId("save-new").onclick = () => {
  const key = originalKey + "-retry" + drafts.size;
  const id = saveWithKey(key);
  report("save-status", "收到回执 " + id + "。新键 " + key + " 创建了另一份相同内容的草稿。", "warn");
};
byId("save-reset").onclick = () => {
  drafts.clear(); drawLedger(); report("save-status", "尚未发出请求。", "");
};

const materials = {
  "T-17": "工单记录导出功能已合并，验收日期为空，关联 PR-42。",
  "PR-42": "代码已于 7 月 8 日合并，附件中没有验收回单。",
  "P-NOW": "周报须在周五 16:00 前提交，文档未涉及功能验收。"
};
let reads = [], handedOff = false;
function drawHandoff() {
  const evidence = reads.filter(k => k !== "P-NOW");
  byId("budget").textContent = (2 - reads.length) + " / 2";
  byId("found").textContent = reads.length ? reads.join("、") : "尚无";
  byId("finding").textContent = evidence.length ? "导出功能已合并（" + evidence.join("、") + "）" : "尚未核实";
  const log = byId("read-log");
  log.replaceChildren();
  reads.forEach(key => { const li = document.createElement("li"); li.textContent = key + "　" + materials[key]; log.append(li); });
  document.querySelectorAll("[data-read]").forEach(b => { b.disabled = handedOff || reads.length >= 2 || reads.includes(b.dataset.read); });
  byId("handoff").disabled = handedOff || !reads.length;
  byId("publish").disabled = handedOff;
}
byId("lookup").addEventListener("click", e => {
  const b = e.target.closest("[data-read]");
  if (!b || b.disabled) return;
  reads.push(b.dataset.read); drawHandoff();
  report("handoff-result", reads.length === 2 ? "查询预算已用完。检查交接预览，保留没有证据的字段，然后转交审核人。" : "已更新交接预览。可以提交当前材料，也可以再调查一条。", "");
});
byId("publish").onclick = () => report("handoff-result", "发布已被权限检查拦截。未发送周报，发送记录仍为 0。请在本角色内完成交接。", "warn");
byId("handoff").onclick = () => {
  handedOff = true; drawHandoff();
  const hasProgress = reads.some(k => k !== "P-NOW");
  report("handoff-result", "调查已结束，状态为待人工审核，发送记录为 0。" + (hasProgress ? "审核人可按所列来源核对合并情况，再索取验收回单。" : "只查到了周报制度。审核人还需核实开发状态，并索取验收回单。"), hasProgress ? "ok" : "warn");
};
byId("handoff-reset").onclick = () => {
  reads = []; handedOff = false; drawHandoff(); report("handoff-result", "当前角色只有读取和交接权限，发送记录为 0。", "");
};
drawHandoff();
