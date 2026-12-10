"use strict";

// Preloaded only by profile attach. Observe the native daemon's command connections,
// including short commands between sweeps. Browser CDP traffic is independent.
const fs = require("node:fs");
const net = require("node:net");
const path = require("node:path");
const { performance } = require("node:perf_hooks");

const [program, name, cdp, ...rest] = process.argv.slice(1);
const registry = process.env.AGENT_CHROME_GUARD_REGISTRY;
if (process.platform === "linux" && registry && rest.length === 0 &&
    /\/playwright-core\/lib\/entry\/cliDaemon\.js$/.test(program || "") &&
    /^[a-zA-Z0-9_-]+$/.test(name || "") && cdp?.startsWith("--cdp=")) {
  observeDaemon();
}

function observeDaemon() {
  const directory = `/run/user/${process.getuid()}/agent-chrome-housekeeping`;
  const controlPath = path.join(directory, `daemon-${process.pid}.sock`);
  let active = 0;
  let lastActivity = performance.now();
  let control;
  let controlIdentity;
  const originalEmit = net.Server.prototype.emit;

  net.Server.prototype.emit = function (event, ...args) {
    const address = this.address();
    if (typeof address === "string" && /\/(cli\/[^/]+|browser\/browser-[^/]+)\.sock$/.test(address)) {
      if (event === "connection") {
        active++;
        lastActivity = performance.now();
        args[0].once("close", () => {
          active--;
          lastActivity = performance.now();
        });
      }
      if (event === "listening" && /\/cli\/[^/]+\.sock$/.test(address) && !control) {
        lastActivity = performance.now();
        startControl(this, address);
      }
    }
    return originalEmit.call(this, event, ...args);
  };

  function startControl(cliServer, cliPath) {
    try {
      fs.mkdirSync(directory, { mode: 0o700, recursive: true });
      const info = fs.lstatSync(directory);
      if (!info.isDirectory() || info.uid !== process.getuid() || (info.mode & 0o077)) return;
    } catch {
      return;
    }
    let cliIdentity;
    try {
      cliIdentity = fs.lstatSync(cliPath).ino;
    } catch {
      return;
    }
    control = net.createServer((socket) => {
      socket.setTimeout(1500, () => socket.destroy());
      socket.on("error", () => socket.destroy());
      let request = "";
      socket.on("data", (chunk) => {
        request += chunk;
        if (request.length > 8192) return socket.destroy();
        if (!request.endsWith("\n")) return;
        socket.removeAllListeners("data");
        try {
          const { config, endpoints, idleSeconds, apply } = JSON.parse(request);
          const reply = (status) => socket.end(JSON.stringify({ name, status }) + "\n");
          if (config !== registry || !Array.isArray(endpoints) || !endpoints.includes(cdp.slice(6)) ||
              !Number.isSafeInteger(idleSeconds) || idleSeconds < 1 || typeof apply !== "boolean") {
            return reply("out-of-scope");
          }
          if (active) return reply("active");
          if (performance.now() - lastActivity < idleSeconds * 1000) return reply("young");
          // Verify the exact native session and listener before retiring this process.
          const log = fs.readlinkSync("/proc/self/fd/2");
          if (path.basename(log) !== name + ".err") return reply("unknown-layout");
          const sessionPath = log.slice(0, -4) + ".session";
          const session = JSON.parse(fs.readFileSync(sessionPath, "utf8"));
          if (session.name !== name || session.attached !== true || session.socketPath !== cliPath ||
              session.cli?.persistent || cliServer.address() !== cliPath ||
              fs.lstatSync(cliPath).ino !== cliIdentity) return reply("unknown-layout");
          if (!apply) return reply("eligible");

          // This callback and the connection counters run on the same event loop.
          // Close the listener before returning to the loop and drop only this
          // daemon's transport. Process exit sends no Chrome shutdown command.
          cliServer.close();
          fs.rmSync(cliPath, { force: true });
          fs.rmSync(sessionPath, { force: true });
          socket.end(JSON.stringify({ name, status: "reaped" }) + "\n", () => process.exit(0));
          setTimeout(() => process.exit(0), 1000).unref();
        } catch {
          socket.end(JSON.stringify({ name, status: "inspection-error" }) + "\n");
        }
      });
    });
    control.on("error", () => {});
    control.listen(controlPath, () => {
      controlIdentity = fs.lstatSync(controlPath).ino;
      control.unref();
    });
    process.on("exit", () => {
      try {
        if (controlIdentity === fs.lstatSync(controlPath).ino) fs.unlinkSync(controlPath);
      } catch {}
    });
  }
}
