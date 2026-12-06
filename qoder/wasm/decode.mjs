// decode.mjs — 薄封装：加载内置 WASM，解密 CLI 落盘的 .auth/user 凭据。
// 被 auth_decode.py 以子进程方式调用：
//   --raw   输出含真实令牌的扁平 JSON（仅 Python↔Node 进程内传递，不进 CLI stdout / 日志）
//   默认    脱敏摘要：只给字段名与令牌长度，不给本体
import { readFileSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";
import { homedir } from "os";
import { lt, it } from "./glue.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const authDir = process.env.QODER_AUTH_DIR || join(homedir(), ".qoder-cn", ".auth");

function loadFlat() {
  const wasm = readFileSync(join(here, "qoder_auth.wasm"));
  lt(wasm);
  const userB64 = readFileSync(join(authDir, "user"), "utf8").trim();
  const machineId = readFileSync(join(authDir, "machine_id"), "utf8").trim();
  const plain = it(userB64, machineId.slice(0, 16));
  const d = JSON.parse(plain.toString("utf8"));
  const expireMs = d.expire_time ? parseInt(d.expire_time, 10) * 1000 : d.expiresAt ?? null;
  const refreshMs = d.refresh_token_expire_time
    ? parseInt(d.refresh_token_expire_time, 10) * 1000
    : d.refreshTokenExpiresAt ?? null;
  return {
    accessToken: d.access_token || d.accessToken || "",
    refreshToken: d.refresh_token || d.refreshToken || "",
    expiresAt: expireMs,
    refreshTokenExpiresAt: refreshMs,
    uid: d.uid || "",
    loginMethod: d.login_method || "",
  };
}

function main() {
  const out = loadFlat();
  const raw = process.argv.includes("--raw");
  if (raw) {
    console.log(JSON.stringify(out));
    return;
  }
  console.log(JSON.stringify({
    ok: true,
    accessTokenLen: (out.accessToken || "").length,
    refreshTokenLen: (out.refreshToken || "").length,
    expiresAt: out.expiresAt,
    refreshTokenExpiresAt: out.refreshTokenExpiresAt,
    uid: out.uid,
    loginMethod: out.loginMethod,
  }));
}

try {
  main();
} catch (e) {
  console.error("decode failed:", e && e.message);
  process.exit(1);
}
