// 浏览器走查：第三个入口「对话创建」。启动本程序（替身 AI、空的数据文件夹，不联网），用无界面的 Edge：
// 首页 → 对话创建 → 求职 → 在对话里选模板（看全部）→ 基本信息 → 教育 → 实习（追问时间）→ 没有项目（两次提示后跳过）→
// 校园经历（改一下）→ 获奖、技能、自我评价 → 完成；改这段；刷新后对话还在；窄屏和手机；再开一段留学对话（名单外的学校）。
// 用法：node tools/walk_chat.mjs <截图文件夹> <工作文件夹>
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
const APP_PORT = 5079, CDP_PORT = 9360;
const BASE = `http://127.0.0.1:${APP_PORT}`;
mkdirSync(OUT, { recursive: true });
rmSync(path.join(WORK, "data"), { recursive: true, force: true });
mkdirSync(path.join(WORK, "data"), { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const env = { ...process.env, PORT: String(APP_PORT), CV_DATA_DIR: path.join(WORK, "data"), V2_FAKE_AI: "1" };
delete env.DEEPSEEK_API_KEY;
const server = spawn(PY, [path.join(ROOT, "app.py")], { stdio: "ignore", cwd: ROOT, env });
const edge = spawn(EDGE, ["--headless=new", "--disable-gpu", "--disable-extensions", `--remote-debugging-port=${CDP_PORT}`,
  `--user-data-dir=${path.join(WORK, "edge-chat")}`, "--window-size=1600,1000", "about:blank"], { stdio: "ignore" });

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
async function shot(name) {
  await sleep(900);
  const r = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(path.join(OUT, name + ".png"), Buffer.from(r.result.data, "base64"));
  log("   saved", name);
}
const S = JSON.stringify;
const noSideScroll = () => js("document.documentElement.scrollWidth <= window.innerWidth + 1");
const lastBot = `(() => { const rows = [...document.querySelectorAll("#chat-log .msg.bot:not(.typing)")]; return rows.length ? rows[rows.length - 1].innerText : ""; })()`;
const preview = () => js(`(() => { const d = document.getElementById("preview-frame").contentDocument; const s = d && d.querySelector(".sheet"); return s ? s.innerText : ""; })()`);
const idle = `!document.querySelector("#chat-log .typing") && !document.getElementById("chat-send").disabled`;

async function say(text, expect) {
  await until(idle, "ready to type");
  await js(`(() => { const box = document.getElementById("chat-text"); box.value = ${S(text)}; document.getElementById("chat-form").requestSubmit(); })()`);
  await until(`${idle} && ${lastBot}.includes(${S(expect)})`, "an answer with " + expect);
}
async function tap(label, expect) {
  await until(idle, "ready to tap");
  const found = await js(`(() => { const rows = [...document.querySelectorAll("#chat-log .msg")]; const last = rows[rows.length - 1];
    const chip = last && [...last.querySelectorAll(".chips:not(.used) .chip")].find((b) => b.textContent.trim() === ${S(label)});
    if (chip) { chip.click(); return true; } return false; })()`);
  if (!found) throw new Error("no button " + label);
  await until(`${idle} && ${lastBot}.includes(${S(expect)})`, "an answer with " + expect);
}

try {
  await serverUp();
  await connect();
  await send("Runtime.enable");
  await send("Page.enable");
  await size(1600, 1000);

  // 1. the home page: three ways in work, no small print under the headline
  await send("Page.navigate", { url: BASE + "/" });
  await until(`document.querySelectorAll(".way.ready").length === 3`, "three ways in");
  if (await js(`!!document.querySelector(".hero-sub")`)) note("the small print under the headline is still there");
  await shot("01_首页");
  await js(`[...document.querySelectorAll(".way.ready")].find((a) => a.textContent.includes("对话创建")).click()`);
  await until(`location.pathname === "/chat" && !!document.querySelector("#chat-log .chip")`, "the conversation page");
  log("1. conversation opens:", await js(lastBot));
  if ((await js(`document.querySelector(".chat-head .back")?.getAttribute("href")`)) !== "/") note("the conversation page has no way back to the home page");
  await shot("02_对话开始");

  // 2. 求职 → the CV is saved now; templates are chosen inside the conversation
  await tap("求职", "选一个模板");
  const cvPath = await js("location.pathname");
  if (!/^\/cv\/[0-9a-f]{12}\/chat$/.test(cvPath)) note("the address did not change to the saved conversation: " + cvPath);
  await until(`document.querySelectorAll(".tpl-pick .tpl-card").length >= 4`, "template cards");
  await until(`!!${"document.getElementById('preview-frame').contentDocument?.querySelector('.sheet')"}`, "the preview");
  log("2. template cards:", await js(`document.querySelectorAll(".msg .tpl-pick .tpl-card").length`), "| preview:", await js(`document.getElementById("tpl-name").textContent`));
  await shot("03_在对话里选模板");
  await js(`document.querySelector(".tpl-more").click()`);
  await until(`!document.getElementById("tpl-overlay").hidden && document.querySelectorAll("#tpl-all .tpl-card").length === 10`, "all templates");
  await shot("04_看全部模板");
  await js(`document.querySelectorAll("#tpl-all .tpl-card")[2].click()`);
  await until(`${idle} && ${lastBot}.includes("姓名")`, "the name question");
  const chosen = await js(`document.getElementById("tpl-name").textContent`);
  log("   chose:", chosen);

  // 3. basics
  await say("王小明", "性别");
  await tap("男", "年龄");
  await say("22", "手机号");
  await say("13800001234", "邮箱");
  await say("xiaoming@example.com", "城市");
  await tap("跳过", "证件照");
  await tap("不放照片", "岗位");
  await say("数据分析实习生", "学历");
  await sleep(500);
  let sheet = await preview();
  for (const want of ["王小明", "男", "22岁", "13800001234", "数据分析实习生"]) if (!sheet.includes(want)) note("the preview misses " + want);
  log("3. basics in the preview:", ["王小明", "男", "22岁"].every((w) => sheet.includes(w)));

  // 4. education
  await say("示例大学 信息管理 本科 2022.09-2026.06", "对吗");
  await shot("05_教育经历卡片");
  await tap("对，写进简历", "成绩");
  await say("GPA 3.6/4.0，专业前 20%", "主修课程");
  await tap("跳过", "别的学历");
  await tap("没有了", "实习经历");

  // 5. an internship: one follow-up for the dates, then the card
  await say("在示例科技做数据分析实习生，负责每周汇总门店销售数据，用 Excel 做透视表，做周报给运营经理", "什么时候");
  await say("2025年7月到9月", "对吗");
  const card = await js(`document.querySelector("#chat-log .msg:last-child .cv-card")?.innerText || ""`);
  if (!card.includes("2025.07 – 2025.09")) note("the internship card has no dates: " + card);
  await shot("06_实习经历_整理好的卡片");
  await tap("对，写进简历", "还有别的实习");

  // 6. no project: two prompts to help remember, then skip
  await tap("没有了", "项目");
  await tap("没有", "大作业");
  await shot("07_没有经历时的提示");
  await tap("确实没有", "比赛");
  await tap("确实没有", "社团");

  // 7. campus: 改一下
  await say("学生会学术部 干事\n组织了 5 场讲座", "什么时候");
  await say("2023.09-2024.06", "对吗");
  await tap("改一下", "哪里要改");
  await say("职位是部长", "对吗");
  await tap("对，写进简历", "还有别的校园经历");
  await tap("没有了", "奖学金");

  // 8. awards, skills, summary → finished
  await say("2024 年校级一等奖学金\n2023 年数学建模竞赛省二等奖", "对吗");
  await tap("对，写进简历", "技能");
  await say("Python、SQL、Excel；英语六级", "对吗");
  await tap("对，写进简历", "自我评价");
  await tap("帮我写", "对吗");
  await tap("对，写进简历", "简历写好了");
  await sleep(800);
  sheet = await preview();
  for (const want of ["示例科技", "部长", "奖学金", "Python", "2025.07"]) if (!sheet.includes(want)) note("the finished preview misses " + want);
  const links = await js(`[...document.querySelectorAll("#chat-log .msg:last-child .chat-links a")].map((a) => a.textContent + "=" + a.getAttribute("href"))`);
  log("8. finished; links:", links.join(" | "));
  if (links.length !== 3) note("the last message has no download links");
  const docx = await js(`fetch(document.getElementById("dl-docx").href).then((r) => r.status + " " + r.headers.get("content-type"))`);
  if (!docx.startsWith("200")) note("the Word download failed: " + docx);
  await shot("08_完成_下载");

  // 9. 改这段: change the internship dates later
  await js(`[...document.querySelectorAll(".cv-card.state-saved")].find((c) => c.innerText.includes("示例科技") || c.innerText.includes("实习经历")).querySelector(".link-btn").click()`);
  await until(`${idle} && ${lastBot}.includes("要怎么改")`, "revise prompt");
  await say("时间是 2025.06-2025.08", "对吗");
  await tap("对，写进简历", "改好了");
  await sleep(700);
  if (!(await preview()).includes("2025.06")) note("the changed dates are not in the preview");
  await shot("09_改这段");

  // 10. another template from the picker further up: only the preview changes; the conversation does not jump
  const before = await js(`(() => { const log = document.getElementById("chat-log");
    log.querySelector(".msg .tpl-pick").scrollIntoView({ block: "start" });
    return { top: log.scrollTop, count: log.querySelectorAll(".msg").length, name: document.getElementById("tpl-name").textContent }; })()`);
  await js(`document.querySelector("#chat-log .msg .tpl-pick .tpl-card:not(.on)").click()`);
  await until(`${idle} && document.getElementById("tpl-name").textContent !== ${S(before.name)}`, "the new template in the preview");
  await sleep(800);
  const after = await js(`(() => { const log = document.getElementById("chat-log");
    return { top: log.scrollTop, count: log.querySelectorAll(".msg").length, on: log.querySelector(".tpl-pick .tpl-card.on")?.getAttribute("data-template") }; })()`);
  log("10. template changed from an earlier message:", before.name, "→", await js(`document.getElementById("tpl-name").textContent`),
    "| scroll", before.top, "→", after.top, "| messages", before.count, "→", after.count);
  if (Math.abs(after.top - before.top) > 4) note("the conversation jumped when a template was picked further up");
  if (after.count !== before.count) note("picking a template further up added messages to the conversation");
  if (!after.on || after.on === (await js(`[...document.querySelectorAll("#chat-log .tpl-card")].find((c) => c.textContent.includes(${S(before.name)}))?.getAttribute("data-template")`))) note("the picker still marks the old template");
  await shot("10_前面的模板换了_对话不动");

  // 10b. tools: requests typed at any time (V2-14)
  await say("删掉实习", "已删掉");
  await sleep(600);
  if ((await preview()).includes("示例科技")) note("the deleted internship is still in the preview");
  await tap("撤销", "已经恢复了");
  await sleep(600);
  if (!(await preview()).includes("示例科技")) note("撤销 did not bring the internship back");
  await say("换个蓝色的模板", "已换成");
  if (!(await js(`document.getElementById("tpl-name").textContent`)).includes("蓝")) note("the blue template was not chosen");
  await say("电话改成 13900002222", "已改好");
  await sleep(600);
  if (!(await preview()).includes("13900002222")) note("the new phone is not in the preview");
  await say("下载 PDF", "可以下载了");
  log("10b. tools: delete + undo, blue template, phone, download all answered");
  await shot("10b_用工具提要求");

  // 11. the conversation is still there after a reload
  const count = await js(`document.querySelectorAll("#chat-log .msg").length`);
  await send("Page.navigate", { url: BASE + cvPath });
  await until(`document.querySelectorAll("#chat-log .msg").length === ${count}`, "the same conversation after reloading");
  log("11. after reload:", count, "messages");

  // 12. narrow windows
  for (const [width, height, name] of [[870, 900, "11_870宽"], [390, 844, "12_手机宽度_对话"]]) {
    await size(width, height);
    await send("Page.navigate", { url: BASE + cvPath });
    await until(`document.querySelectorAll("#chat-log .msg").length > 0`, name);
    if (!(await noSideScroll())) note(name + " scrolls sideways");
    await shot(name);
  }
  await js(`document.getElementById("preview-toggle").click()`);
  await until(`document.body.classList.contains("show-preview")`, "the preview on a phone");
  await sleep(900);
  await shot("13_手机宽度_预览");
  await size(1600, 1000);

  // 13. a study CV for a school that is not in the list
  await send("Page.navigate", { url: BASE + "/chat" });
  await until(`!!document.querySelector("#chat-log .chip")`, "a new conversation");
  await tap("留学申请", "哪所大学");
  await say("苏州大学", "英文还是中文");
  await tap("英文", "选一个模板");
  await tap("就用这个", "姓名");
  await sleep(800);
  sheet = await preview();
  const logo = await js(`!!document.getElementById("preview-frame").contentDocument.querySelector("img[src*='schools/']")`);
  if (logo) note("a listed school's logo shows for 苏州大学");
  if (!sheet.includes("苏州大学")) note("the study preview does not name 苏州大学");
  log("13. study CV for 苏州大学: logo shown =", logo);
  await shot("14_留学_名单外的学校");
} catch (error) {
  note(String(error.message || error));
} finally {
  try { ws?.close(); } catch { /* closed */ }
  edge.kill();
  server.kill();
}
console.log(problems.length ? "PROBLEMS: " + problems.join(" | ") : "PROBLEMS: none");
process.exit(problems.length ? 1 : 0);
