// 把 static/schools/ 里的 SVG 校徽画成透明底的 PNG，放到 static/schools/png/（Word 版简历用，Word 不认 SVG）。
// 用法：node tools/logo_png.mjs <工作文件夹>。不联网，需要 Node 22 以上（不用装包）。
import { spawn } from "node:child_process";
import { readdirSync, writeFileSync, mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SCHOOLS = path.resolve(HERE, "..", "static", "schools");
const OUT = path.join(SCHOOLS, "png");
const WORK = path.resolve(process.argv[2] || path.join(HERE, "..", ".logo-work"));
const EDGE = process.env.EDGE || "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const CDP_PORT = 9354;
mkdirSync(OUT, { recursive: true });
mkdirSync(WORK, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const edge = spawn(EDGE, ["--headless=new", "--disable-gpu", "--disable-extensions", "--allow-file-access-from-files",
  `--remote-debugging-port=${CDP_PORT}`, `--user-data-dir=${path.join(WORK, "edge-logo")}`, "about:blank"], { stdio: "ignore" });

let ws, nextId = 1;
const waiting = new Map();
function send(method, params = {}) {
  const id = nextId++;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((res) => waiting.set(id, res));
}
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
        };
        return;
      }
    } catch { /* Edge is starting */ }
    await sleep(250);
  }
  throw new Error("could not connect to Edge");
}

let failed = false;
try {
  await connect();
  await send("Page.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 2400, height: 800, deviceScaleFactor: 1, mobile: false });
  await send("Emulation.setDefaultBackgroundColorOverride", { color: { r: 0, g: 0, b: 0, a: 0 } });
  for (const name of readdirSync(SCHOOLS).filter((f) => f.endsWith(".svg"))) {
    const height = name.includes("lockup") ? 360 : 480;
    const page = path.join(WORK, "logo.html");
    writeFileSync(page, `<!doctype html><html><body style="margin:0;background:transparent">` +
      `<img id="logo" src="${pathToFileURL(path.join(SCHOOLS, name)).href}" style="display:block;height:${height}px;width:auto"></body></html>`);
    await send("Page.navigate", { url: pathToFileURL(page).href + "?" + Date.now() });
    await sleep(900);
    const box = await send("Runtime.evaluate", {
      expression: `(() => { const i = document.getElementById("logo"); const r = i.getBoundingClientRect(); return [i.complete && i.naturalWidth > 0, Math.ceil(r.width), Math.ceil(r.height)]; })()`,
      returnByValue: true,
    });
    const [loaded, width, h] = box.result.result.value;
    if (!loaded || width < 10) { console.log("!! could not load", name); failed = true; continue; }
    const shot = await send("Page.captureScreenshot", { format: "png", clip: { x: 0, y: 0, width, height: h, scale: 1 } });
    const target = path.join(OUT, name.replace(/\.svg$/, ".png"));
    writeFileSync(target, Buffer.from(shot.result.data, "base64"));
    console.log("saved", path.basename(target), width + "x" + h);
  }
} catch (error) {
  console.log("!! " + (error.message || error));
  failed = true;
} finally {
  try { ws?.close(); } catch { /* closed */ }
  edge.kill();
}
process.exit(failed ? 1 : 0);
