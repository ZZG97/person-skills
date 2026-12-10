#!/usr/bin/env python3
"""Reap idle Agent Chrome clients and optionally prune disposable and long-idle tabs."""
import argparse
import collections
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

UNIT = "agent-chrome-housekeeping"
OWNER = "# Managed by use-agent-chrome housekeeping\n"
CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
DEFAULT_REGISTRY = CONFIG_HOME / "agent-chrome/registry.json"
RUNTIME = Path(f"/run/user/{os.getuid()}")
CONTROL = RUNTIME / UNIT


def read_json(path, default):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


def atomic_write(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as output:
        try:
            output.write(content)
            output.close()
            os.replace(output.name, path)
        finally:
            Path(output.name).unlink(missing_ok=True)


def positive(value):
    if type(value) is not int or value < 1:
        raise ValueError("expected positive integer thresholds")
    return value


def port(value):
    if positive(value) > 65535:
        raise ValueError("invalid port")
    return value


def endpoints(registry):
    result = {}
    for name, profile in registry["browsers"].items():
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
            raise ValueError("invalid profile name")
        host = profile["backendHost"]
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("registry CDP host must be loopback")
        result[name] = f"http://{'[::1]' if host == '::1' else host}:{port(profile['backendPort'])}"
    if registry.get("version") != 1 or len(set(result.values())) != len(result):
        raise ValueError("expected a v1 registry with unique endpoints")
    return result


def reap_daemons(registry, urls, idle, apply):
    request = {"config": str(registry), "endpoints": list(urls),
               "idleSeconds": idle, "apply": apply}
    counts = collections.Counter()
    for entry in sorted(CONTROL.glob("daemon-*.sock")):
        match = re.fullmatch(r"daemon-(\d+)\.sock", entry.name)
        if not match or not entry.is_socket():
            continue
        try:
            with socket.socket(socket.AF_UNIX) as client:
                client.settimeout(2)
                client.connect(str(entry))
                client.sendall((json.dumps(request) + "\n").encode())
                with client.makefile("rb") as reply:
                    result = json.loads(reply.readline(4096))
            counts[result["status"]] += 1
            if result["status"] in ("reaped", "eligible", "inspection-error", "unknown-layout"):
                print(f"daemon {result['name']} pid={match[1]} {result['status']}")
        except (ConnectionRefusedError, FileNotFoundError):
            counts["unreachable"] += 1
            if apply and not Path(f"/proc/{match[1]}").exists():
                entry.unlink(missing_ok=True)
        except (OSError, ValueError, KeyError):
            counts["unreachable"] += 1
    print(f"daemons {json.dumps(counts, sort_keys=True)}")


def browser_request(endpoint, route):
    url = urlsplit(endpoint)
    connection = http.client.HTTPConnection(url.hostname, url.port, timeout=3)
    try:
        connection.request("GET", route, headers={"Connection": "close"})
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"CDP returned HTTP {response.status}")
        return response.read(8 * 1024 * 1024)
    finally:
        connection.close()


def list_pages(endpoint):
    return {target["id"]: target["url"] for target in
            json.loads(browser_request(endpoint, "/json/list"))
            if target["type"] == "page" and re.fullmatch(r"[a-fA-F0-9]+", target["id"])}


def has_clients(ports):
    terms = [f"{direction} = :{number}" for number in sorted(set(ports))
             for direction in ("sport", "dport")]
    result = subprocess.run(["ss", "-Htn", "state", "established", "(",
                             " or ".join(terms), ")"], check=True,
                            capture_output=True, timeout=3)
    return bool(result.stdout.strip())


def tab_candidates(pages, rule):
    locations = rule.get("disposableLocations", [])
    blanks = sorted(target for target, url in pages.items() if url == "about:blank")
    candidates = {target: "extra-blank" for target in blanks[1:]} if rule.get("extraBlank", True) else {}
    for target, url in pages.items():
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            continue
        if f"{parsed.scheme}://{parsed.netloc}{parsed.path}" in locations:
            candidates[target] = "disposable-location"
        elif "businessTabIdleSeconds" in rule:
            candidates[target] = "business-age"
    return candidates


def observe_tabs(pages, candidates, prior, now):
    observed = {}
    for target, reason in candidates.items():
        fingerprint = hashlib.sha256(pages[target].encode()).hexdigest()
        previous = prior.get(target, {})
        since = now
        if previous.get("hash") == fingerprint and previous.get("reason") == reason:
            since = min(previous["since"], now)
        observed[target] = {"since": since, "hash": fingerprint, "reason": reason}
    return observed


def prune_tabs(name, endpoint, rule, prior, idle, apply, now):
    cdp = [urlsplit(endpoint).port]
    human_ports = rule.get("protectedPorts", [])
    limit = rule.get("maxTabs", 12)
    business_idle = rule.get("businessTabIdleSeconds")
    human_present = bool(human_ports and has_clients(human_ports))
    busy = human_present or has_clients(cdp)
    pages = list_pages(endpoint)
    candidates = tab_candidates(pages, rule)
    observed = observe_tabs(pages, candidates, {} if human_present else prior, now)
    business_count = sum(reason == "business-age" for reason in candidates.values())
    removed = set()

    for target, reason in candidates.items():
        if busy:
            break
        business = reason == "business-age"
        threshold = business_idle if business else idle
        min_tabs = 1 if business else limit
        if now - observed[target]["since"] < threshold:
            continue
        current = list_pages(endpoint)
        # A target may still be listed after Chrome accepts its close request.
        # Exclude planned removals in both modes so the last page stays open.
        current = {key: url for key, url in current.items() if key not in removed}
        human_present = bool(human_ports and has_clients(human_ports))
        if human_present or has_clients(cdp):
            busy = True
            candidates_now = tab_candidates(current, rule)
            observed = observe_tabs(current, candidates_now, {} if human_present else observed, now)
            break
        current_candidates = tab_candidates(current, rule)
        if (len(current) <= min_tabs or current.get(target) != pages[target] or
                current_candidates.get(target) != reason):
            continue
        if apply:
            browser_request(endpoint, "/json/close/" + target)
        observed.pop(target, None)
        removed.add(target)
        print(f"tabs {name} target={target} reason={reason} {'closed' if apply else 'eligible'}")

    print(f"tabs {name} total={len(pages)} businessObserved={business_count} "
          f"{'closed' if apply else 'eligible'}={len(removed)}"
          + (" clients-present" if busy else ""))
    return observed


def sweep(registry, policy, dry_run):
    urls = endpoints(read_json(registry, {}))
    daemon_idle = positive(policy.get("daemonIdleSeconds", 3600))
    tab_idle = positive(policy.get("tabIdleSeconds", 3600))
    tab_rules = policy.get("tabs", {})
    for name, rule in tab_rules.items():
        if name not in urls:
            raise ValueError(f"tab cleanup configured for unknown profile {name}")
        positive(rule.get("maxTabs", 12))
        if "businessTabIdleSeconds" in rule:
            positive(rule["businessTabIdleSeconds"])
        for protected in rule.get("protectedPorts", []):
            port(protected)
    state_root = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / UNIT
    key = hashlib.sha256(str(registry).encode()).hexdigest()[:16]
    state_file = state_root / (key + ".json")
    state_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (state_root / (key + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(f"housekeeping mode={'dry-run' if dry_run else 'apply'} profiles={len(urls)}")
        reap_daemons(registry, urls.values(), daemon_idle, not dry_run)
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        state = read_json(state_file, {})
        history = state.get("profiles", {}) if state.get("bootId") == boot_id else {}
        observed = {}
        for name, rule in tab_rules.items():
            endpoint = urls[name]
            try:
                observed[name] = prune_tabs(name, endpoint, rule, history.get(name, {}),
                                            tab_idle, not dry_run, time.monotonic())
            except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                print(f"tabs {name} skipped ({type(error).__name__})")
        if not dry_run and tab_rules:
            atomic_write(state_file, json.dumps({"bootId": boot_id, "profiles": observed}))


def systemctl(*args):
    env = os.environ.copy()
    env.setdefault("XDG_RUNTIME_DIR", str(RUNTIME))
    env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={RUNTIME}/bus")
    subprocess.run(["systemctl", "--user", *args], env=env, check=True, timeout=20)


def quote_unit(value):
    return json.dumps(str(value).replace("%", "%%").replace("$", "$$"), ensure_ascii=False)


def manage(command, registry, minutes):
    service = UNIT + ".service"
    timer = UNIT + ".timer"
    unit_dir = CONFIG_HOME / "systemd/user"
    if command == "status":
        systemctl("show", timer, service, "--property=Id,LoadState,UnitFileState,ActiveState,"
                  "SubState,LastTriggerUSec,NextElapseUSecMonotonic,ExecMainExitTimestamp,Result")
        return
    for filename in (timer, service):
        unit = unit_dir / filename
        if unit.is_symlink() or (unit.exists() and not unit.read_text().startswith(OWNER)):
            raise ValueError(f"refusing to replace unmanaged unit {unit}")
    if command == "uninstall":
        if (unit_dir / timer).exists():
            systemctl("disable", "--now", timer)
        if (unit_dir / service).exists():
            systemctl("stop", service)
        for filename in (timer, service):
            (unit_dir / filename).unlink(missing_ok=True)
        systemctl("daemon-reload")
        return
    interval = positive(minutes)
    systemctl("show", "--property=Version")
    argv = [sys.executable, Path(__file__).resolve(), "--registry", registry, "run"]
    atomic_write(unit_dir / service, OWNER + "[Unit]\nDescription=Agent Chrome housekeeping\n"
                 "[Service]\nType=oneshot\nUMask=0077\nTimeoutStartSec=120\n"
                 "ExecStart=" + " ".join(map(quote_unit, argv)) + "\n")
    atomic_write(unit_dir / timer, OWNER + "[Unit]\nDescription=Periodic Agent Chrome housekeeping\n"
                 f"[Timer]\nOnActiveSec=15s\nOnUnitActiveSec={interval}min\n"
                 "AccuracySec=5s\n[Install]\nWantedBy=timers.target\n")
    systemctl("daemon-reload")
    systemctl("enable", "--now", timer)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path,
                        default=Path(os.environ.get("AGENT_CHROME_CONFIG", DEFAULT_REGISTRY)))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run").add_argument("--dry-run", action="store_true")
    commands.add_parser("install").add_argument("--interval-minutes", type=int, default=5)
    commands.add_parser("status")
    commands.add_parser("uninstall")
    args = parser.parse_args()
    registry = Path(os.path.abspath(args.registry))
    if not sys.platform.startswith("linux"):
        parser.error("housekeeping requires Linux")
    if args.command == "run":
        policy = read_json(registry.with_name("housekeeping.json"), {})
        sweep(registry, policy, args.dry_run)
    else:
        if args.command == "install":
            endpoints(read_json(registry, {}))
        manage(args.command, registry, getattr(args, "interval_minutes", 5))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(f"housekeeping: {error}")
