// 浏览器走查：第二个入口「导入简历」。启动本程序（替身 AI、空的数据文件夹，不联网），用无界面的 Edge：
// 首页 → 导入简历 → 选求学模板 → 粘贴一段笔记 → 导入结果里把没认出来的内容放进栏目 → 重新导入一份 PDF 简历 →
// 核对 → 优化（自己改、AI 优化、改一行再采用、优化前后对照）→ 下载。每一步检查并截图。
// 用法：node tools/walk_import.mjs <截图文件夹> <工作文件夹>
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
const APP_PORT = 5078, CDP_PORT = 9359;
const BASE = `http://127.0.0.1:${APP_PORT}`;
mkdirSync(OUT, { recursive: true });
rmSync(path.join(WORK, "data"), { recursive: true, force: true });
mkdirSync(path.join(WORK, "data"), { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const env = { ...process.env, PORT: String(APP_PORT), CV_DATA_DIR: path.join(WORK, "data"), V2_FAKE_AI: "1" };
delete env.DEEPSEEK_API_KEY;
const server = spawn(PY, [path.join(ROOT, "app.py")], { stdio: "ignore", cwd: ROOT, env });
const edge = spawn(EDGE, ["--headless=new", "--disable-gpu", "--disable-extensions", `--remote-debugging-port=${CDP_PORT}`,
  `--user-data-dir=${path.join(WORK, "edge-import")}`, "--window-size=1600,1000", "about:blank"], { stdio: "ignore" });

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
const preview = () => js(`(() => { const d = document.getElementById("preview-frame").contentDocument; const s = d && d.querySelector(".sheet"); return s ? s.innerText : ""; })()`);
const PDF = path.join(ROOT, "tests", "fixtures", "demo_zh_s04.pdf");
const NOTES = "我叫王小明，手机 13900001111\n大二暑假在一家咨询公司实习了两个月，主要是整理行业报告，用 Excel 画图。\n\n" +
  "大三跟着李老师做了一个关于城市绿地的研究，我负责收集问卷，用 SPSS 做了分析。\n\n还参加过学校的辩论队。";

async function setFile(selector, file) {
  const { result } = await send("DOM.getDocument", { depth: -1 });
  const found = await send("DOM.querySelector", { nodeId: result.root.nodeId, selector });
  await send("DOM.setFileInputFiles", { nodeId: found.result.nodeId, files: [file] });
}

try {
  await serverUp();
  await connect();
  await send("Runtime.enable");
  await send("Page.enable");
  await size(1600, 1000);

  // 1. the home page: product names, two ways in work
  await send("Page.navigate", { url: BASE + "/" });
  await until(`document.querySelectorAll(".way").length === 3`, "home page");
  const ways = await js(`[...document.querySelectorAll(".way strong")].map((s) => s.textContent)`);
  log("1. ways in:", ways.join(" / "), "| title:", await js(`document.getElementById("hero-title").innerText.replace(/\\n/g, "")`));
  if (ways.join() !== "新建简历,导入简历,对话创建") note("the ways in are not 新建简历 / 导入简历 / 对话创建");
  if ((await js(`document.querySelectorAll(".way.ready").length`)) !== 2) note("not exactly two ways in work");
  if (!(await noSideScroll())) note("the home page scrolls sideways");
  await shot("01_首页");

  // 2. 导入简历 → gallery (step 2 is 导入) → a study template → the import page
  await js(`document.querySelectorAll(".way.ready")[1].click()`);
  await until(`location.pathname === "/templates" && location.search.includes("flow=import")`, "gallery for importing");
  const step2 = await js(`document.querySelectorAll(".steps li")[1].textContent`);
  if (!step2.includes("导入")) note("the gallery's step 2 is not 导入: " + step2);
  await js(`[...document.querySelectorAll(".tabs .tab")].find((a) => a.textContent.trim() === "求学").click()`);
  await until(`location.search.includes("purpose=study") && location.search.includes("flow=import")`, "study tab keeps the way in");
  await js(`[...document.querySelectorAll(".card")].find((a) => a.href.includes("/preview/s04")).click()`);
  await until(`!!document.querySelector(".use-btn")`, "preview");
  await js(`document.querySelector(".use-btn").click()`);
  await until(`/^\\/cv\\/[0-9a-f]{12}\\/import$/.test(location.pathname) && !!document.getElementById("drop")`, "import page");
  const cvPath = (await js("location.pathname")).replace(/\/import$/, "");
  log("2. import page:", cvPath, "| steps:", await js(`[...document.querySelectorAll(".steps li")].map((li) => li.textContent.trim()).join(" → ")`));
  await sleep(600);
  await shot("02_导入页");

  // 3. pasted notes: what is not recognised waits on the 导入结果 step; place one block
  await js(`document.getElementById("paste").value = ${S(NOTES)}; document.getElementById("paste-go").click()`);
  await until(`location.pathname === ${S(cvPath)} && !!document.querySelector(".imp-head")`, "the 导入结果 step after pasting");
  const blocks = await js(`document.querySelectorAll(".imp-block").length`);
  const guesses = await js(`[...document.querySelectorAll(".imp-block select")].map((s) => s.value)`);
  log("3. not recognised:", blocks, "blocks, suggested:", guesses.join(" / "));
  if (blocks !== 3) note("expected 3 blocks from the notes, got " + blocks);
  if (guesses.join() !== "intern,research,activities") note("unexpected suggestions: " + guesses.join());
  if (!(await js(`document.querySelector(".stepper .step-item span").textContent === "导入结果"`))) note("导入结果 is not the first step");
  await shot("03_导入结果_未识别的内容");
  await js(`document.querySelectorAll(".imp-block")[1].querySelector(".btn.primary").click()`);
  await until(`document.querySelectorAll(".imp-block").length === 2`, "the block placed");
  await sleep(500);
  if (!(await preview()).includes("城市绿地")) note("the placed block is not in the preview");
  log("   placed the research block; preview shows it:", (await preview()).includes("城市绿地"));

  // 4. 重新导入 a PDF CV: everything lands in its section
  await js(`document.querySelector(".imp-head a").click()`);
  await until(`location.pathname === ${S(cvPath + "/import")} && !!document.querySelector(".imp-note")`, "import page again");
  await setFile("#file", PDF);
  await js(`(() => { const f = document.getElementById("file"); if (f.files.length) f.dispatchEvent(new Event("change")); })()`).catch(() => {});
  await until(`location.pathname === ${S(cvPath)} && !!document.querySelector(".imp-head")`, "the 导入结果 step after the PDF", 30000);
  await sleep(800);
  const found = await js(`[...document.querySelectorAll(".imp-jump")].map((b) => b.querySelector("span").textContent + " " + b.querySelector("small").textContent)`);
  log("4. PDF imported:", await js(`document.querySelector(".imp-file").textContent`), "|", found.join(" / "));
  if (await js(`document.querySelectorAll(".imp-block").length`)) note("the PDF left blocks not recognised");
  const sheet = await preview();
  for (const want of ["林小雨", "西交利物浦大学", "示例零售科技有限公司", "数学协会"]) if (!sheet.includes(want)) note("the preview misses " + want);
  await shot("04_导入PDF以后");

  // 5. check a step, then on to 优化
  await js(`[...document.querySelectorAll(".step-item")].find((b) => b.textContent.includes("实习经历")).click()`);
  await until(`document.getElementById("step-title").textContent === "实习经历"`, "the internship step");
  const internText = await js(`document.querySelector(".entry-card textarea").value`);
  log("5. internship lines:", internText.split("\n").length);
  if (internText.split("\n").length !== 3) note("the internship should have 3 lines (one was cut by the page edge)");
  await shot("05_核对实习经历");
  const count = await js(`document.querySelectorAll(".step-item").length`);
  await js(`[...document.querySelectorAll(".step-item")][${count - 1}].click()`);
  await until(`document.getElementById("next-step").textContent === "下一步：优化"`, "the last step");
  await js(`document.getElementById("next-step").click()`);
  await until(`location.pathname === ${S(cvPath + "/optimize")} && !!document.getElementById("score-num")`, "optimise page");
  log("   optimise steps:", await js(`[...document.querySelectorAll(".steps li")].map((li) => li.textContent.trim()).join(" → ")`),
    "| score", await js(`document.getElementById("score-num").textContent`));

  // 6. 自己改 an entry
  const cards = await js(`document.querySelectorAll(".opt-item").length`);
  if (cards < 3) note("expected the imported research and internship entries on the optimise page");
  await js(`document.querySelector(".opt-item .opt-edit").click()`);
  await until(`!!document.querySelector(".opt-own textarea")`, "the edit box");
  await js(`(() => { const a = document.querySelector(".opt-own textarea"); a.value = "自己改写的第一条：整理宿舍用电数据\\n" + a.value.split("\\n").slice(1).join("\\n"); })()`);
  await shot("06_自己改");
  await js(`[...document.querySelectorAll(".opt-own .btn")].find((b) => b.textContent === "保存").click()`);
  await until(`document.querySelector(".opt-item").classList.contains("applied")`, "the saved entry");
  await sleep(800);
  if (!(await preview()).includes("自己改写的第一条")) note("the own edit is not in the preview");
  if (await js(`document.getElementById("compare").hidden`)) note("优化前 / 优化后 did not appear after 自己改");
  log("6. own edit saved; preview shows it:", (await preview()).includes("自己改写的第一条"));

  // 7. AI 优化 the internship, change one suggested line, 采用
  await js(`[...document.querySelectorAll(".opt-item")].find((c) => c.dataset.section === "intern").querySelector(".opt-go").click()`);
  await until(`(() => { const c = [...document.querySelectorAll(".opt-item")].find((c) => c.dataset.section === "intern"); const o = c.querySelector(".opt-out"); return !o.hidden && o.querySelector(".opt-text"); })()`, "the suggestion");
  await js(`(() => { const c = [...document.querySelectorAll(".opt-item")].find((c) => c.dataset.section === "intern"); const t = c.querySelector(".opt-text"); t.focus(); t.textContent = "在建议上直接改过的一行"; })()`);
  await shot("07_AI建议_直接改一行");
  await js(`[...document.querySelectorAll(".opt-item")].find((c) => c.dataset.section === "intern").querySelector(".polish-actions .btn.primary").click()`);
  await until(`[...document.querySelectorAll(".opt-item")].find((c) => c.dataset.section === "intern").classList.contains("applied")`, "the internship after 采用");
  await sleep(800);
  if (!(await preview()).includes("在建议上直接改过的一行")) note("the changed suggestion is not in the preview");
  log("7. edited suggestion adopted:", (await preview()).includes("在建议上直接改过的一行"));
  await js(`document.querySelector('#compare button[data-view="before"]').click()`);
  await until(`(() => { const d = document.getElementById("preview-frame").contentDocument; const s = d && d.querySelector(".sheet"); return s && s.innerText.includes("负责每周汇总华东区") && !s.innerText.includes("自己改写的第一条"); })()`, "the CV before optimising");
  await sleep(400);
  await shot("08_优化前");
  await js(`document.querySelector('#compare button[data-view="after"]').click()`);
  await until(`(() => { const d = document.getElementById("preview-frame").contentDocument; const s = d && d.querySelector(".sheet"); return s && s.innerText.includes("自己改写的第一条"); })()`, "the CV after optimising");

  // 8. 下载
  await js(`document.getElementById("go-download").click()`);
  await until(`location.pathname === ${S(cvPath + "/download")}`, "download page");
  log("8. download steps:", await js(`[...document.querySelectorAll(".steps li")].map((li) => li.textContent.trim()).join(" → ")`));
  if (!(await js(`[...document.querySelectorAll(".steps li")][1].textContent.includes("导入")`))) note("the download page's step 2 is not 导入");

  // 9. narrow windows: the import page and the 导入结果 step
  for (const [width, height, name] of [[870, 900, "09_导入页_870宽"], [390, 844, "10_导入结果_手机宽度"]]) {
    await size(width, height);
    await send("Page.navigate", { url: BASE + (name.includes("导入页") ? cvPath + "/import" : cvPath) });
    if (name.includes("导入页")) {
      await until(`!!document.getElementById("drop")`, name);
    } else {
      await until(`document.querySelectorAll(".step-item").length > 0`, name);
      await js(`document.querySelector(".step-item").click()`); // the editor reopens where the student left off
      await until(`!!document.querySelector(".imp-head")`, name);
    }
    if (!(await noSideScroll())) note(name + " scrolls sideways");
    await shot(name);
  }
} catch (error) {
  note(String(error.message || error));
} finally {
  try { ws?.close(); } catch { /* closed */ }
  edge.kill();
  server.kill();
}
console.log(problems.length ? "PROBLEMS: " + problems.join(" | ") : "PROBLEMS: none");
process.exit(problems.length ? 1 : 0);
