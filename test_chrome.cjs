const { spawn } = require("child_process");
const path = require("path");
const fs = require("fs");

const chromePath = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const userDir = (process.env.TEMP || "C:\\tmp") + "\\agripulse-screenshot-profile";
const debugPort = 9222;

const args = [
  "--headless=new",
  "--no-first-run",
  "--no-default-browser-check",
  "--disable-gpu",
  "--remote-debugging-port=" + debugPort,
  "--user-data-dir=" + userDir,
  "about:blank",
];

console.log("chromePath:", chromePath);
console.log("userDir:", userDir);
console.log("args:", JSON.stringify(args));

if (!fs.existsSync(chromePath)) {
  console.log("chrome.exe NOT FOUND at", chromePath);
  console.log("searching for chrome.exe...");
  // common locations
  const candidates = [
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Users\\hp\\AppData\\Local\\Google\\Chrome\\Application\\chrome.exe",
  ];
  for (const c of candidates) {
    if (fs.existsSync(c)) console.log("FOUND:", c);
  }
  process.exit(1);
}

const p = spawn(chromePath, args, { windowsHide: false, stdio: "pipe" });
let stderrData = "";
let stdoutData = "";
p.stderr.on("data", (d) => { stderrData += d.toString(); });
p.stdout.on("data", (d) => { stdoutData += d.toString(); });

function wait() {
  return new Promise((resolve, reject) => {
    p.on("error", (e) => {
      stderrData = "spawn_error:" + e.message + "\n" + stderrData;
      reject(new Error("spawn error: " + e.message + " | stderr: " + stderrData));
    });
    p.on("close", (code) => {
      if (code !== 0 && code !== null) {
        reject(new Error("chrome exit code " + code + " | stderr: " + stderrData));
      } else {
        resolve();
      }
    });
    setTimeout(() => {
      if (!p.killed) {
        stderrData += "\n[LAUNCH_TIMEOUT] killing chrome\n";
        p.kill();
        reject(new Error("launch timeout after 18s (killed)"));
      }
    }, 18000);
  });
}

wait()
  .then(() => {
    console.log("chrome launched OK, closed. stderr:\n" + stderrData);
  })
  .catch((e) => {
    console.log("FAIL:", e.message);
  });

// keep alive briefly
setTimeout(() => { console.log("done"); }, 20000);
