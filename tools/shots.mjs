// 截图和检查：启动本程序（换一个空闲端口），用无界面的 Edge 按计划截图，最后关掉两者。
// 用法：node tools/shots.mjs <输出文件夹> <工作文件夹> "名字=目标|宽x高[|full]" ...
//   目标是 /templates?... 这样的页面地址；
//   或 review:<模板,模板,...>~<参数>：把几套模板缩小排在一张图里（用 tools/review.html）；
//   或 measure:<模板,...>~<参数>：量每套模板的高度，超过一页 A4（1123 像素）就报出来。
// 页面里的内容都是虚构的示例学生，不联网。需要 Node 22 以上（不用装包）。
import { spawn } from "node:child_process";
import { writeFileSync, mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");
const OUT = path.resolve(process.argv[2]);
const WORK = path.resolve(process.argv[3]);
const PLAN = process.argv.slice(4);
const PY = process.env.PY || "D:/PSP303-Lab/cv/work/ai-agent-cv-platform-main/.venv/Scripts/python.exe";
const EDGE = process.env.EDGE || "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const APP_PORT = 5072, CDP_PORT = 9352;
const BASE = `http://127.0.0.1:${APP_PORT}`;
const REVIEW = pathToFileURL(path.join(HERE, "review.html")).href;
const A4_HEIGHT = 1123;
mkdirSync(OUT, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const server = spawn(PY, [path.join(ROOT, "app.py")], { stdio: "ignore", cwd: ROOT, env: { ...process.env, PORT: String(APP_PORT) } });
const edge = spawn(EDGE, ["--headless=new", "--disable-gpu", "--disable-extensions", "--allow-file-access-from-files",
  `--remote-debugging-port=${CDP_PORT}`, `--user-data-dir=${path.join(WORK, "edge-profile")}`, "--window-size=1600,1000", "about:blank"],
  { stdio: "ignore" });

let ws, nextId = 1;
const waiting = new Map();
const problems = [];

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
          if (m.method === "Runtime.exceptionThrown") problems.push("script error: " + JSON.stringify(m.params.exceptionDetails.text));
          if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") problems.push("console.error on a page");
        };
        return;
      }
    } catch { /* Edge is still starting */ }
    await sleep(250);
  }
  throw new Error("could not connect to Edge");
}
async function serverUp() {
  for (let i = 0; i < 80; i++) {
    try {
      const response = await fetch(BASE + "/templates");
      await response.text(); // read it all: Node 24's fetch crashes when a closed connection's body is left unread
      if (response.ok) return;
    } catch { /* the app is still starting */ }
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
  return r.result?.result?.value;
}

try {
  await serverUp();
  await connect();
  await send("Runtime.enable");
  await send("Page.enable");
  for (const item of PLAN) {
    const cut = item.indexOf("=");
    const name = item.slice(0, cut);
    const [target, size, full] = item.slice(cut + 1).split("|");
    const [width, height] = size.split("x").map(Number);
    await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 600 });

    if (target.startsWith("measure:")) {
      const [ids, extra] = target.slice(8).split("~");
      const heights = [];
      for (const id of ids.split(",")) {
        await send("Page.navigate", { url: BASE + "/preview/" + id + "?thumb=1&" + (extra || "") });
        await sleep(700);
        const h = await js("document.querySelector('.sheet').scrollHeight");
        heights.push(id + ":" + h);
        if (h > A4_HEIGHT + 1) problems.push(`${name} ${id} is ${h}px, more than one A4 page (${A4_HEIGHT}px)`);
      }
      console.log(name, heights.join(" "));
      continue;
    }

    let url = BASE + target;
    if (target.startsWith("review:")) {
      const [ids, extra] = target.slice(7).split("~");
      url = REVIEW + "?base=" + encodeURIComponent(BASE) + "&ids=" + ids + "&extra=" + encodeURIComponent(extra || "");
    }
    await send("Page.navigate", { url });
    await sleep(3000);
    if (await js("document.documentElement.scrollWidth > window.innerWidth + 1")) problems.push(name + ": the page scrolls sideways");
    const params = { format: "png" };
    if (full === "full") {
      const metrics = await send("Page.getLayoutMetrics");
      const content = metrics.result.cssContentSize || metrics.result.contentSize;
      params.captureBeyondViewport = true;
      params.clip = { x: 0, y: 0, width: content.width, height: Math.min(content.height, 6000), scale: 1 };
    }
    const shot = await send("Page.captureScreenshot", params);
    writeFileSync(path.join(OUT, name + ".png"), Buffer.from(shot.result.data, "base64"));
    console.log("saved", name);
  }
} catch (error) {
  problems.push(String(error.message || error));
} finally {
  try { ws?.close(); } catch { /* already closed */ }
  edge.kill();
  server.kill();
}
console.log(problems.length ? "PROBLEMS: " + problems.join(" | ") : "PROBLEMS: none");
process.exit(problems.length ? 1 : 0);
