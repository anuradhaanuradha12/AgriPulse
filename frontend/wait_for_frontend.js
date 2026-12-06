import http from "node:http";

function tryConnect() {
  return new Promise((resolve) => {
    const req = http.get("http://localhost:5173", { timeout: 2000 }, (res) => {
      res.resume();
      resolve(true);
    });
    req.on("error", () => resolve(false));
    req.on("timeout", () => {
      req.destroy();
      resolve(false);
    });
  });
}

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

let i = 0;
while (i < 90) {
  if (await tryConnect()) {
    console.log("http://localhost:5173");
    process.exit(0);
  }
  i++;
  await wait(1000);
}
console.error("FRONTEND_NOT_READY");
process.exit(1);
