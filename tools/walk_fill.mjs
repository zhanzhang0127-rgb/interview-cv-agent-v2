// 浏览器走查：「现在直接创建」从选模板到填写。启动本程序（替身 AI、空的数据文件夹，不联网），
// 用无界面的 Edge 像学生一样点一遍，每一步检查右边的预览，并截图。
// 用法：node tools/walk_fill.mjs <截图文件夹> <工作文件夹>
import { spawn } from "node:child_process";
import { writeFileSync, mkdirSync, rmSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");
const OUT = path.resolve(process.argv[2]);
const WORK = path.resolve(process.argv[3]);
const PY = process.env.PY || "D:/PSP303-Lab/cv/work/ai-agent-cv-platform-main/.venv/Scripts/python.exe";
const EDGE = process.env.EDGE || "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const APP_PORT = 5073, CDP_PORT = 9353;
const BASE = `http://127.0.0.1:${APP_PORT}`;
mkdirSync(OUT, { recursive: true });
rmSync(path.join(WORK, "data"), { recursive: true, force: true });
mkdirSync(path.join(WORK, "data"), { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const env = { ...process.env, PORT: String(APP_PORT), CV_DATA_DIR: path.join(WORK, "data"), V2_FAKE_AI: "1" };
delete env.DEEPSEEK_API_KEY;
const server = spawn(PY, [path.join(ROOT, "app.py")], { stdio: "ignore", cwd: ROOT, env });
const edge = spawn(EDGE, ["--headless=new", "--disable-gpu", "--disable-extensions", `--remote-debugging-port=${CDP_PORT}`,
  `--user-data-dir=${path.join(WORK, "edge-walk")}`, "--window-size=1600,1000", "about:blank"], { stdio: "ignore" });

let ws, nextId = 1;
const waiting = new Map();
const problems = [];
const note = (p) => { problems.push(p); console.log("  !! " + p); };
const log = (...a) => console.log(...a);

async function connect() {
  for (let i = 0; i < 60; i++) {
    try {
      const response = await fetch(`http://127.0.0.1:${CDP_PORT}/json`);
      const page = (await response.json()).find((t) => t.type === "page");
      if (page) {
        ws = new WebSocket(page.webSocketDebuggerUrl);
        await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
        ws.onmessage = (ev) => {
          const m = JSON.parse(ev.data);
          if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m); waiting.delete(m.id); }
          if (m.method === "Runtime.exceptionThrown") note("script error: " + JSON.stringify(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text));
          if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") note("console.error: " + m.params.args.map((a) => a.value || a.description).join(" "));
        };
        return;
      }
    } catch { /* Edge is starting */ }
    await sleep(250);
  }
  throw new Error("could not connect to Edge");
}
async function serverUp() {
  for (let i = 0; i < 80; i++) {
    try { const r = await fetch(BASE + "/"); await r.text(); if (r.ok) return; } catch { /* starting */ }
    await sleep(250);
  }
  throw new Error("the app did not start");
}
function send(method, params = {}) {
  const id = nextId++;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((res) => waiting.set(id, res));
}
async function js(expression) {
  const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error("JS error: " + JSON.stringify(r.result.exceptionDetails.exception?.description));
  return r.result?.result?.value;
}
async function until(expression, what, ms = 15000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try { if (await js(expression)) return; } catch { /* navigating */ }
    await sleep(150);
  }
  throw new Error("timed out waiting for: " + what);
}
async function size(width, height) {
  await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 600 });
  await sleep(500);
}
async function shot(name, full = false) {
  await sleep(600);
  const params = { format: "png" };
  if (full) {
    const metrics = await send("Page.getLayoutMetrics");
    const content = metrics.result.cssContentSize || metrics.result.contentSize;
    params.captureBeyondViewport = true;
    params.clip = { x: 0, y: 0, width: content.width, height: Math.min(content.height, 4000), scale: 1 };
  }
  const r = await send("Page.captureScreenshot", params);
  writeFileSync(path.join(OUT, name + ".png"), Buffer.from(r.result.data, "base64"));
  log("   saved", name);
}
const S = JSON.stringify;
const clickText = (selector, text) => js(`(() => { const b = [...document.querySelectorAll(${S(selector)})].find((x) => x.textContent.trim().startsWith(${S(text)}) && x.offsetParent !== null); if (!b) throw new Error("no " + ${S(text)}); b.click(); })()`);
// Type into the n-th field whose label is the given text (as a student would, one input event).
const fill = (label, value, nth = 0) => js(`(() => {
  const boxes = [...document.querySelectorAll("#step-body .field")].filter((f) => (f.querySelector("span") || {}).textContent === ${S(label)});
  const box = boxes[${nth}] && boxes[${nth}].querySelector("input, textarea");
  if (!box) throw new Error("no field " + ${S(label)});
  box.value = ${S(value)}; box.dispatchEvent(new Event("input", { bubbles: true }));
})()`);
const fillOnly = (value) => js(`(() => { const box = document.querySelector("#step-body textarea"); box.value = ${S(value)}; box.dispatchEvent(new Event("input", { bubbles: true })); })()`);
const preview = () => js(`(() => { const d = document.getElementById("preview-frame").contentDocument; const s = d && d.querySelector(".sheet"); return s ? s.innerText : ""; })()`);
const saved = () => until(`document.getElementById("save-state").textContent === "已保存"`, "autosave", 8000);
const noSideScroll = () => js("document.documentElement.scrollWidth <= window.innerWidth + 1");

try {
  await serverUp();
  await connect();
  await send("Runtime.enable");
  await send("Page.enable");
  await size(1888, 912);

  // 1. choose a study template and use it
  await send("Page.navigate", { url: BASE + "/templates?purpose=study&school=xjtlu&lang=zh&photo=1" });
  await until(`document.querySelectorAll(".card").length === 10`, "template page");
  await js(`document.querySelector(".card").click()`);
  await until(`!!document.querySelector(".use-btn")`, "preview with 用这套模板");
  log("1. preview:", await js(`document.querySelector(".bar-title").textContent`));
  await js(`document.querySelector(".use-btn").click()`);
  await until(`/^\\/cv\\/[0-9a-f]{12}$/.test(location.pathname) && document.querySelectorAll(".step-item").length > 0`, "fill-in page");
  const cvPath = await js("location.pathname");
  const steps = await js(`[...document.querySelectorAll(".step-item span")].map((s) => s.textContent).join(" / ")`);
  log("   opened", cvPath, "| steps:", steps);
  if (!steps.startsWith("基本信息 / 教育经历 / 科研经历")) note("the study steps are not 基本信息, 教育经历, 科研经历, …");
  if ((await js(`document.getElementById("step-title").textContent`)) !== "基本信息") note("the first step is not 基本信息");
  if (!(await js(`document.getElementById("prev-step").disabled`))) note("上一步 is clickable on the first step");
  await until(`(() => { const d = document.getElementById("preview-frame").contentDocument; return d && d.querySelector(".sheet"); })()`, "preview");
  if (!(await preview()).includes("你的名字")) note("the empty preview does not show the name placeholder");
  await shot("01_填写页_基本信息");

  // 2. basics: the preview follows
  await fill("姓名", "林小雨");
  await fill("申请方向", "数据科学硕士");
  await fill("电话", "139-0000-0000");
  await fill("邮箱", "linxiaoyu@example.com");
  await fill("城市", "苏州");
  await saved();
  const afterBasics = await preview();
  log("2. preview after basics:", afterBasics.slice(0, 60).replace(/\s+/g, " "));
  for (const want of ["林小雨", "数据科学硕士", "139-0000-0000"]) if (!afterBasics.includes(want)) note("preview misses " + want);
  await shot("02_基本信息_右边实时预览");

  // 3. education
  await clickText("#next-step", "下一步");
  await until(`document.getElementById("step-title").textContent === "教育经历"`, "education step");
  const prefilled = await js(`document.querySelector("#step-body input").value`);
  log("3. school filled in by the template:", prefilled);
  if (prefilled !== "西交利物浦大学") note("the chosen school is not filled in on the education step");
  await shot("03a_教育经历_学校已自动填好");
  await fill("学校", "西交利物浦大学");
  await fill("专业", "应用数学");
  await fill("学历", "本科");
  await fill("GPA", "3.7/4.0");
  await fill("开始时间", "2023.09");
  await fill("结束时间", "2027.06");
  await saved();
  const afterEdu = await preview();
  if (!afterEdu.includes("应用数学") || !afterEdu.includes("GPA 3.7/4.0")) note("education is not in the preview");
  log("3. education in preview:", afterEdu.includes("应用数学"));
  await shot("03_教育经历");

  // 4. research + AI polish, accepted
  await clickText("#next-step", "下一步");
  await until(`document.getElementById("step-title").textContent === "科研经历"`, "research step");
  await fill("项目或课题", "校园用电数据分析");
  await fill("你的角色", "研究助理");
  await fill("开始时间", "2024.06");
  await fill("结束时间", "2024.08");
  await fill("内容", "整理了两个学期的宿舍用电数据\n用 Python 画了用电高峰的图");
  await clickText("#step-body .btn.ai", "AI 润色");
  await until(`(() => { const o = document.querySelector(".polish-out"); return o && !o.hidden && o.querySelector("li"); })()`, "AI suggestion");
  const suggestion = await js(`[...document.querySelectorAll(".polish-out li")].map((l) => l.textContent)`);
  log("4. AI suggestion:", suggestion.join(" | "));
  if (suggestion.length !== 2 || !suggestion[0].startsWith("【AI】")) note("the stand-in suggestion is not shown line by line");
  const beforeUse = await js(`[...document.querySelectorAll("#step-body textarea")][0].value`);
  if (beforeUse.includes("【AI】")) note("the suggestion replaced the text before 采用");
  await shot("04_AI润色建议");
  await clickText(".polish-actions .btn", "采用");
  await saved();
  const afterUse = await js(`[...document.querySelectorAll("#step-body textarea")][0].value`);
  if (!afterUse.startsWith("【AI】")) note("采用 did not put the suggestion into the text");
  if (!(await preview()).includes("【AI】整理了两个学期的宿舍用电数据")) note("the accepted text is not in the preview");
  await shot("05_采用以后");

  // 5. jump to a later step from the step list
  await clickText(".step-item", "7");
  await until(`document.getElementById("step-title").textContent === "技能与语言"`, "skills step");
  await fillOnly("语言：雅思 7.0\n编程：Python、R");
  await saved();
  if (!(await preview()).includes("雅思 7.0")) note("skills are not in the preview");
  const filled = await js(`[...document.querySelectorAll(".step-item.filled span")].map((s) => s.textContent).join(" / ")`);
  log("5. steps marked as filled:", filled);
  if (!filled.includes("技能与语言") || filled.includes("学术成果")) note("the step list does not mark filled steps correctly");

  // 6. change the template: everything written stays
  await clickText(".flowbar .back", "← 换模板");
  await until(`location.pathname === "/templates" && document.querySelectorAll(".card").length === 10`, "template page from the fill-in page");
  if (!(await js(`document.querySelector(".flowbar .back").textContent`)).includes("返回填写")) note("the template page does not lead back to the fill-in page");
  await js(`[...document.querySelectorAll(".card")][3].click()`);
  await until(`!!document.querySelector(".use-btn")`, "preview of the fourth template");
  await js(`document.querySelector(".use-btn").click()`);
  await until(`location.pathname === ${S(cvPath)} && document.querySelectorAll(".step-item").length > 0`, "back on the fill-in page");
  await until(`(() => { const d = document.getElementById("preview-frame").contentDocument; return d && d.querySelector(".sheet.head-official"); })()`, "preview in the new template");
  const afterSwitch = await preview();
  log("6. after changing the template:", afterSwitch.includes("林小雨") && afterSwitch.includes("【AI】") ? "content kept" : "content LOST");
  if (!afterSwitch.includes("林小雨") || !afterSwitch.includes("雅思 7.0")) note("content was lost when the template changed");
  await shot("06_换模板后内容还在");

  // 7. reload: the step and the content are still there
  await send("Page.reload");
  await until(`document.querySelectorAll(".step-item").length > 0 && document.getElementById("step-title").textContent !== ""`, "fill-in page after reload");
  log("7. after reload the step is:", await js(`document.getElementById("step-title").textContent`));
  await clickText(".step-item", "1");
  if ((await js(`document.querySelector("#step-body input").value`)) !== "林小雨") note("the name was not saved");

  // 8. the user's other window sizes
  await size(870, 900);
  await clickText(".step-item", "3");
  await sleep(400);
  if (!(await noSideScroll())) note("the fill-in page scrolls sideways at 870 wide");
  await shot("07_填写页_870宽");
  await size(390, 844);
  await sleep(400);
  if (!(await noSideScroll())) note("the fill-in page scrolls sideways at phone width");
  await shot("08_填写页_手机宽度");
  await size(1888, 912);
  await send("Page.navigate", { url: BASE + "/settings?back=" + encodeURIComponent(cvPath) });
  await until(`!!document.querySelector(".settings-card")`, "settings page");
  await shot("09_AI设置");
} catch (error) {
  note(String(error.message || error));
} finally {
  try { ws?.close(); } catch { /* closed */ }
  edge.kill();
  server.kill();
}
console.log(problems.length ? "PROBLEMS: " + problems.join(" | ") : "PROBLEMS: none");
process.exit(problems.length ? 1 : 0);
