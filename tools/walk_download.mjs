// 浏览器走查：首页 → 新建简历 → 选模板 → 填写 → 下载（PDF、Word）。
// 启动本程序（替身 AI、空的数据文件夹，不联网），用无界面的 Edge 像学生一样点一遍，每一步检查并截图；
// 下载的 PDF 和 Word 也存进截图文件夹。
// 用法：node tools/walk_download.mjs <截图文件夹> <工作文件夹>
import { spawn } from "node:child_process";
import { writeFileSync, mkdirSync, rmSync, existsSync, readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");
const OUT = path.resolve(process.argv[2]);
const WORK = path.resolve(process.argv[3]);
const PY = process.env.PY || "D:/PSP303-Lab/cv/work/ai-agent-cv-platform-main/.venv/Scripts/python.exe";
const EDGE = process.env.EDGE || "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const APP_PORT = 5074, CDP_PORT = 9355;
const BASE = `http://127.0.0.1:${APP_PORT}`;
const DOWNLOADS = path.join(OUT, "下载的文件");
mkdirSync(OUT, { recursive: true });
rmSync(DOWNLOADS, { recursive: true, force: true });
mkdirSync(DOWNLOADS, { recursive: true });
rmSync(path.join(WORK, "data"), { recursive: true, force: true });
mkdirSync(path.join(WORK, "data"), { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const env = { ...process.env, PORT: String(APP_PORT), CV_DATA_DIR: path.join(WORK, "data"), V2_FAKE_AI: "1" };
delete env.DEEPSEEK_API_KEY;
const server = spawn(PY, [path.join(ROOT, "app.py")], { stdio: "ignore", cwd: ROOT, env });
const edge = spawn(EDGE, ["--headless=new", "--disable-gpu", "--disable-extensions", `--remote-debugging-port=${CDP_PORT}`,
  `--user-data-dir=${path.join(WORK, "edge-download")}`, "--window-size=1600,1000", "about:blank"], { stdio: "ignore" });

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
async function waitForFile(name, ms = 30000) {
  const file = path.join(DOWNLOADS, name);
  const end = Date.now() + ms;
  while (Date.now() < end) {
    if (existsSync(file) && !readdirSync(DOWNLOADS).some((f) => f.endsWith(".crdownload"))) return readFileSync(file);
    await sleep(200);
  }
  throw new Error("the download did not arrive: " + name);
}
const S = JSON.stringify;
const noSideScroll = () => js("document.documentElement.scrollWidth <= window.innerWidth + 1");
const post = (url, body) => js(`fetch(${S(url)}, { method: "POST", headers: { "Content-Type": "application/json" }, body: ${S(JSON.stringify(body))} }).then((r) => r.status)`);

const CV = {
  basics: { name: "林小雨", intent: "数据科学硕士", phone: "139-0000-0000", email: "linxiaoyu@example.com", city: "苏州" },
  sections: {
    education: [{ school: "西交利物浦大学", major: "应用数学", degree: "本科", start: "2023.09", end: "2027.06", gpa: "3.7/4.0", courses: "数理统计、数据库原理、机器学习导论" }],
    research: [
      { title: "校园用电数据分析", role: "研究助理", start: "2024.06", end: "2024.08", place: "", text: "整理了两个学期的宿舍用电数据\n用 Python 画出用电高峰的时段和楼栋分布" },
      { title: "课程项目：外卖评论情感分类", role: "组员", start: "2025.03", end: "2025.05", place: "", text: "标注 600 条评论，比较了两种分类方法" },
    ],
    publications: "海报：《校园用电的时段分布》，校内本科生科研展示会，2024 年 10 月",
    intern: [{ title: "示例科技有限公司", role: "数据分析实习生", start: "2025.07", end: "2025.09", place: "苏州", text: "用 SQL 按周汇总门店销售数据\n整理成固定格式的周报交给运营组" }],
    awards: "2024 年 校级学业优秀奖学金",
    skills: "语言：雅思 7.0\n编程：Python、R、SQL",
    activities: "学生会宣传部 干事（2023 – 2024）",
  },
};

try {
  await serverUp();
  await connect();
  await send("Runtime.enable");
  await send("Page.enable");
  await send("Page.setDownloadBehavior", { behavior: "allow", downloadPath: DOWNLOADS });

  // 1. the home page
  await size(1888, 912);
  await send("Page.navigate", { url: BASE + "/" });
  await until(`document.querySelectorAll(".way").length === 3`, "home page");
  await until(`[...document.querySelectorAll(".paper iframe")].every((f) => f.contentDocument && f.contentDocument.querySelector(".sheet"))`, "the three template pictures");
  const ways = await js(`[...document.querySelectorAll(".way strong")].map((s) => s.textContent)`);
  log("1. home:", ways.join(" / "));
  if (ways[0] !== "新建简历") note("新建简历 is not the first way in");
  if ((await js(`document.querySelectorAll(".way.ready").length`)) !== 3) note("not all three ways in work (新建、导入、对话)");
  if (await js(`!!document.querySelector(".way-soon, .hero-sub")`)) note("a 即将上线 mark or the small print is still on the home page");
  if (!(await noSideScroll())) note("the home page scrolls sideways at 1888 wide");
  if (!(await js(`document.documentElement.scrollHeight <= window.innerHeight + 1`))) note("the home page does not fit one screen at 1888×912");
  await shot("01_首页");
  await size(870, 900);
  if (!(await noSideScroll())) note("the home page scrolls sideways at 870 wide");
  await shot("02_首页_870宽");
  await size(390, 844);
  if (!(await noSideScroll())) note("the home page scrolls sideways at phone width");
  await shot("03_首页_手机宽度");
  await size(1888, 912);

  // 2. 新建简历 → choose the formal XJTLU template → fill-in page
  await js(`document.querySelector(".way.ready").click()`);
  await until(`location.pathname === "/templates" && document.querySelectorAll(".card").length === 10`, "template page");
  await send("Page.navigate", { url: BASE + "/templates?purpose=study&school=xjtlu&lang=zh&photo=0" });
  await until(`document.querySelectorAll(".card").length === 10`, "study templates");
  await js(`[...document.querySelectorAll(".card")][3].click()`);
  await until(`!!document.querySelector(".use-btn")`, "preview of 学校正式版");
  await js(`document.querySelector(".use-btn").click()`);
  await until(`/^\\/cv\\/[0-9a-f]{12}$/.test(location.pathname) && document.querySelectorAll(".step-item").length > 0`, "fill-in page");
  const cvPath = await js("location.pathname");
  log("2. CV", cvPath);
  if ((await post(cvPath + "/save", CV)) !== 200) note("saving the CV failed");
  await send("Page.reload");
  await until(`document.querySelectorAll(".step-item").length > 0`, "fill-in page after saving");

  // 3. the last step leads on (优化, then 下载); a change typed just before leaving is kept
  const stepCount = await js(`document.querySelectorAll(".step-item").length`);
  await js(`[...document.querySelectorAll(".step-item")][${stepCount - 1}].click()`);
  await until(`document.getElementById("step-title").textContent === "课外活动"`, "the last step");
  const nextText = await js(`document.getElementById("next-step").textContent`);
  log("3. the last step's button:", nextText);
  if (nextText !== "下一步：优化" || (await js(`document.getElementById("next-step").disabled`))) note("the last step does not lead on to 优化");
  await js(`(() => { const box = document.querySelector("#step-body textarea"); box.value += "\\n校园马拉松志愿者（2024）"; box.dispatchEvent(new Event("input", { bubbles: true })); })()`);
  await js(`document.getElementById("next-step").click()`);
  await until(`location.pathname === ${S(cvPath + "/optimize")} && !!document.getElementById("go-download")`, "optimise page");
  await js(`document.getElementById("go-download").click()`);
  await until(`location.pathname === ${S(cvPath + "/download")}`, "download page");
  await until(`(() => { const d = document.getElementById("dl-frame").contentDocument; return d && d.querySelector(".sheet"); })()`, "the CV on the download page");
  const sheetText = await js(`document.getElementById("dl-frame").contentDocument.querySelector(".sheet").innerText`);
  if (!sheetText.includes("校园马拉松志愿者")) note("the change typed just before 下一步：下载 was lost");
  if (!sheetText.includes("林小雨") || !sheetText.includes("示例科技有限公司")) note("the download page does not show the CV");

  // 4. the download page
  const panel = await js(`({ file: document.querySelector(".dl-file span").textContent, pages: document.getElementById("check-pages").textContent,
    formats: [...document.querySelectorAll(".dl-format .fname")].map((n) => n.textContent), steps: document.querySelector(".steps").textContent.replace(/\\s+/g, "") })`);
  log("4. download page:", JSON.stringify(panel));
  if (panel.file !== "林小雨_简历") note("the file name is not 林小雨_简历");
  if (!panel.pages.includes("一页 A4")) note("the page check does not say 一页 A4");
  if (panel.formats.join("/") !== "PDF/Word") note("the formats are not PDF and Word");
  if (!(await noSideScroll())) note("the download page scrolls sideways at 1888 wide");
  await shot("04_下载页");

  // 5. download the PDF and the Word file by clicking, as a student would
  await js(`document.querySelectorAll(".dl-format")[0].click()`);
  await until(`document.getElementById("dl-msg").textContent.startsWith("已下载")`, "PDF download message", 60000);
  const pdf = await waitForFile("林小雨_简历.pdf");
  log("5. PDF:", pdf.length, "bytes, starts with", pdf.subarray(0, 5).toString());
  if (!pdf.subarray(0, 5).toString().startsWith("%PDF")) note("the PDF is not a PDF");
  await js(`document.querySelectorAll(".dl-format")[1].click()`);
  await until(`document.getElementById("dl-msg").textContent === "已下载：林小雨_简历.docx"`, "Word download message", 30000);
  const docx = await waitForFile("林小雨_简历.docx");
  log("   Word:", docx.length, "bytes, starts with", docx.subarray(0, 2).toString());
  if (docx.subarray(0, 2).toString() !== "PK") note("the Word file is not a .docx (zip)");
  await shot("05_下载完成");

  // 6. the step bar and the print button
  if (!(await js(`!!document.getElementById("print-btn")`))) note("there is no 打印 button");
  if ((await js(`document.querySelector(".steps a").getAttribute("href")`)).indexOf("/templates?") !== 0) note("选模板 in the step bar does not lead to the templates");

  // 7. too long for one page: the page says so and marks where page 2 starts
  const long = JSON.parse(JSON.stringify(CV));
  long.sections.research = Array.from({ length: 8 }, (_, i) => ({ title: "科研项目 " + (i + 1), role: "研究助理", start: "2024.0" + (i % 9 + 1), end: "2024.12", place: "", text: "整理数据并画图\n写了一份小结\n在组会上汇报" }));
  if ((await post(cvPath + "/save", long)) !== 200) note("saving the long CV failed");
  await send("Page.reload");
  await until(`document.getElementById("check-pages").classList.contains("warn")`, "the page check after the CV got longer");
  const warn = await js(`document.getElementById("check-pages").textContent`);
  log("7. long CV:", warn.replace(/\s+/g, " "), "| page marks:", await js(`document.querySelectorAll(".page-cut").length`));
  if (!warn.includes("超出一页")) note("a CV longer than one page is not flagged");
  await shot("06_超出一页的提示", true);

  // 8. other window sizes
  if ((await post(cvPath + "/save", CV)) !== 200) note("saving the CV back failed");
  await size(870, 900);
  await send("Page.reload");
  await until(`document.getElementById("check-pages").classList.contains("ok")`, "download page at 870");
  if (!(await noSideScroll())) note("the download page scrolls sideways at 870 wide");
  await shot("07_下载页_870宽");
  await size(390, 844);
  await sleep(400);
  if (!(await noSideScroll())) note("the download page scrolls sideways at phone width");
  await shot("08_下载页_手机宽度");
  await size(1888, 912);

  // 9. the fill-in page's step bar also leads to 下载
  await send("Page.navigate", { url: BASE + cvPath });
  await until(`!!document.getElementById("go-download")`, "fill-in page step bar");
  await js(`document.getElementById("go-download").click()`);
  await until(`location.pathname === ${S(cvPath + "/download")}`, "download page from the step bar");
  log("9. the step bar leads to the download page");
} catch (error) {
  note(String(error.message || error));
} finally {
  try { ws?.close(); } catch { /* closed */ }
  edge.kill();
  server.kill();
}
console.log(problems.length ? "PROBLEMS: " + problems.join(" | ") : "PROBLEMS: none");
process.exit(problems.length ? 1 : 0);
