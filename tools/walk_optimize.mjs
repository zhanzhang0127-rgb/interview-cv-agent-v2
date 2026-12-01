// 浏览器走查：第 3 步「优化」。启动本程序（替身 AI、空的数据文件夹，不联网），用无界面的 Edge：
// 填一份写得比较弱的求学简历 → 进入优化页看评分 → AI 优化一段科研经历（删掉一条 AI 补充再采用）→
// 换申请类型 → 从检查项跳回填写页 → 进入下载；再看求职简历的优化页。每一步检查并截图。
// 用法：node tools/walk_optimize.mjs <截图文件夹> <工作文件夹>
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
const APP_PORT = 5076, CDP_PORT = 9357;
const BASE = `http://127.0.0.1:${APP_PORT}`;
mkdirSync(OUT, { recursive: true });
rmSync(path.join(WORK, "data"), { recursive: true, force: true });
mkdirSync(path.join(WORK, "data"), { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const env = { ...process.env, PORT: String(APP_PORT), CV_DATA_DIR: path.join(WORK, "data"), V2_FAKE_AI: "1" };
delete env.DEEPSEEK_API_KEY;
const server = spawn(PY, [path.join(ROOT, "app.py")], { stdio: "ignore", cwd: ROOT, env });
const edge = spawn(EDGE, ["--headless=new", "--disable-gpu", "--disable-extensions", `--remote-debugging-port=${CDP_PORT}`,
  `--user-data-dir=${path.join(WORK, "edge-optimize")}`, "--window-size=1600,1000", "about:blank"], { stdio: "ignore" });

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
async function until(expression, what, ms = 20000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try { if (await js(expression)) return; } catch { /* navigating */ }
    await sleep(150);
  }
  throw new Error("timed out waiting for: " + what);
}
async function size(width, height) {
  await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 600 });
  await sleep(600);
}
async function shot(name, full = false) {
  await sleep(700);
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
const noSideScroll = () => js("document.documentElement.scrollWidth <= window.innerWidth + 1");
const post = (url, body) => js(`fetch(${S(url)}, { method: "POST", headers: { "Content-Type": "application/json" }, body: ${S(JSON.stringify(body))} }).then((r) => r.status)`);
const score = () => js(`Number(document.getElementById("score-num").textContent)`);
const preview = () => js(`(() => { const d = document.getElementById("preview-frame").contentDocument; const s = d && d.querySelector(".sheet"); return s ? s.innerText : ""; })()`);

// A first draft as a student might write it: vague lines, no methods or results, no GPA, no skills.
const WEAK = {
  basics: { name: "林小雨", intent: "数据科学硕士", phone: "139-0000-0000", email: "linxiaoyu@example.com", city: "苏州" },
  sections: {
    education: [{ school: "西交利物浦大学", major: "应用数学", degree: "本科", start: "2023.09", end: "2027.06", gpa: "", courses: "" }],
    research: [{ title: "校园用电数据分析", role: "研究助理", start: "2024.06", end: "2024.08", place: "", text: "跟着老师整理宿舍的用电数据\n帮忙画了一些图" }],
    intern: [{ title: "示例科技有限公司", role: "数据分析实习生", start: "2025.07", end: "2025.09", place: "苏州", text: "每周汇总门店的销售数据\n做成周报" }],
  },
};

try {
  await serverUp();
  await connect();
  await send("Runtime.enable");
  await send("Page.enable");
  await size(1888, 912);

  // 1. a study CV with a weak first draft, then the fill-in page's last step leads to 优化
  await send("Page.navigate", { url: BASE + "/preview/s01?purpose=study&school=xjtlu&lang=zh&photo=0" });
  await until(`!!document.querySelector(".use-btn")`, "preview");
  await js(`document.querySelector(".use-btn").click()`);
  await until(`/^\\/cv\\/[0-9a-f]{12}$/.test(location.pathname) && document.querySelectorAll(".step-item").length > 0`, "fill-in page");
  const cvPath = await js("location.pathname");
  if ((await post(cvPath + "/save", WEAK)) !== 200) note("saving the draft failed");
  await send("Page.reload");
  await until(`document.querySelectorAll(".step-item").length > 0`, "fill-in page after saving");
  const stepCount = await js(`document.querySelectorAll(".step-item").length`);
  await js(`[...document.querySelectorAll(".step-item")][${stepCount - 1}].click()`);
  await until(`document.getElementById("next-step").textContent === "下一步：优化"`, "the last step leads to 优化");
  log("1. the last step's button:", await js(`document.getElementById("next-step").textContent`));
  await js(`document.getElementById("next-step").click()`);
  await until(`location.pathname === ${S(cvPath + "/optimize")} && !!document.getElementById("score-num")`, "optimise page");

  // 2. the score and the checks
  const first = await score();
  const todo = await js(`[...document.querySelectorAll("#checks li.todo b")].map((b) => b.textContent)`);
  log("2. score", first, "| verdict:", await js(`document.getElementById("score-verdict").textContent`), "| to do:", todo.join(" / "));
  if (!(first < 65)) note("a weak draft did not get a low score");
  for (const want of ["写了 GPA 或成绩", "写出用到的方法或工具", "写了技能和语言"]) if (!todo.includes(want)) note("the checks miss: " + want);
  if ((await js(`document.querySelectorAll(".opt-item").length`)) !== 2) note("the optimise page does not list both entries");
  if (!(await noSideScroll())) note("the optimise page scrolls sideways at 1888 wide");
  await until(`(() => { const d = document.getElementById("preview-frame").contentDocument; return d && d.querySelector(".sheet"); })()`, "preview");
  await shot("01_优化页_评分和检查");

  // 3. AI 优化 on the research entry: the added line is marked; remove it, keep the rest
  await js(`document.querySelector(".opt-item .opt-go").click()`);
  await until(`(() => { const o = document.querySelector(".opt-item .opt-out"); return o && !o.hidden && o.querySelector(".opt-new li"); })()`, "the suggestion");
  const lines = await js(`[...document.querySelectorAll(".opt-item .opt-new li")].map((li) => (li.classList.contains("added") ? "[补充] " : "") + li.querySelector(".opt-text").textContent)`);
  log("3. suggestion:", lines.join(" | "));
  if (!lines.some((l) => l.startsWith("[补充]"))) note("the added line is not marked as AI 补充");
  if (!(await js(`document.querySelector(".opt-ask") && document.querySelector(".opt-ask").textContent.startsWith("可以补充")`))) note("no 可以补充 hint");
  await js(`document.querySelector(".opt-item").scrollIntoView({ block: "start" })`);
  await shot("02_AI优化建议_补充的行有标记");
  await js(`document.querySelector(".opt-item .opt-new li.added .opt-remove").click()`);
  await js(`[...document.querySelectorAll(".opt-item .polish-actions .btn")].find((b) => b.textContent === "采用").click()`);
  await until(`document.querySelector(".opt-item").classList.contains("applied")`, "the entry after 采用");
  await sleep(800);
  const afterUse = await preview();
  if (!afterUse.includes("【优化】跟着老师整理宿舍的用电数据")) note("the accepted lines are not in the preview");
  if (afterUse.includes("【AI 补充】")) note("the removed AI line still reached the CV");
  log("   preview updated:", afterUse.includes("【优化】"), "| removed line kept out:", !afterUse.includes("【AI 补充】"));
  await js(`document.querySelector(".opt-item").scrollIntoView({ block: "start" })`);
  await shot("03_采用以后_预览和评分更新");

  // 3b. 优化前 / 优化后: the switch appears after the first 采用 and shows the draft as it was
  if (await js(`document.getElementById("compare").hidden`)) note("the 优化前 / 优化后 switch did not appear after 采用");
  await js(`document.querySelector('#compare button[data-view="before"]').click()`);
  await until(`(() => { const d = document.getElementById("preview-frame").contentDocument; const s = d && d.querySelector(".sheet"); return s && s.innerText.includes("跟着老师整理宿舍的用电数据") && !s.innerText.includes("【优化】"); })()`, "the CV before optimising");
  await sleep(300);
  await shot("03b_优化前");
  await js(`document.querySelector('#compare button[data-view="after"]').click()`);
  await until(`(() => { const d = document.getElementById("preview-frame").contentDocument; const s = d && d.querySelector(".sheet"); return s && s.innerText.includes("【优化】"); })()`, "the CV after optimising");
  log("3b. 优化前 / 优化后 switch works");
  await js("window.scrollTo(0, 0)");

  // 4. a research degree weighs research more: the score changes
  const before = await score();
  await js(`document.querySelector('.opt-track button[data-track="research"]').click()`);
  await until(`Number(document.getElementById("score-num").textContent) !== ${before}`, "the score for a research degree", 8000).catch(() => note("the score did not change with the kind of programme"));
  log("4. taught", before, "-> research", await score());
  await shot("04_研究型_评分权重不同");

  // 5. a check's fix link opens the fill-in page at that step
  await js(`[...document.querySelectorAll(".check-fix")].find((a) => a.textContent === "填写 GPA").click()`);
  await until(`location.pathname === ${S(cvPath)} && document.getElementById("step-title").textContent === "教育经历"`, "fill-in page at the education step");
  log("5. the GPA check opened the fill-in page at:", await js(`document.getElementById("step-title").textContent`));

  // 6. on to the download step
  await send("Page.navigate", { url: BASE + cvPath + "/optimize" });
  await until(`!!document.getElementById("go-download")`, "optimise page again");
  if ((await js(`document.querySelector('.opt-track button.on').dataset.track`)) !== "research") note("the kind of programme was not kept");
  await js(`document.getElementById("go-download").click()`);
  await until(`location.pathname === ${S(cvPath + "/download")}`, "download page");
  if (!(await js(`document.querySelector(".steps").textContent.includes("优化")`))) note("the download page's steps miss 优化");
  log("6. on to the download page");

  // 7. narrow windows
  await send("Page.navigate", { url: BASE + cvPath + "/optimize" });
  await until(`!!document.getElementById("score-num")`, "optimise page");
  await size(870, 900);
  if (!(await noSideScroll())) note("the optimise page scrolls sideways at 870 wide");
  await shot("05_优化页_870宽");
  await size(390, 844);
  if (!(await noSideScroll())) note("the optimise page scrolls sideways at phone width");
  await shot("06_优化页_手机宽度");
  await size(1888, 912);

  // 8. a job CV: its rules are not ready yet
  await send("Page.navigate", { url: BASE + "/preview/j01?purpose=job&photo=0" });
  await until(`!!document.querySelector(".use-btn")`, "job preview");
  await js(`document.querySelector(".use-btn").click()`);
  await until(`/^\\/cv\\/[0-9a-f]{12}$/.test(location.pathname)`, "job fill-in page");
  await send("Page.navigate", { url: BASE + (await js("location.pathname")) + "/optimize" });
  await until(`!!document.querySelector(".opt-soon")`, "job optimise page");
  log("8. job CV:", await js(`document.querySelector(".opt-soon strong").textContent`));
} catch (error) {
  note(String(error.message || error));
} finally {
  try { ws?.close(); } catch { /* closed */ }
  edge.kill();
  server.kill();
}
console.log(problems.length ? "PROBLEMS: " + problems.join(" | ") : "PROBLEMS: none");
process.exit(problems.length ? 1 : 0);
