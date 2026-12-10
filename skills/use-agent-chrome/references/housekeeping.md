# Agent Chrome housekeeping on Linux

Use the installed Skill for the systemd units so future Skill updates replace the code used by the timer. Requirements are Python 3.8+ and a working systemd user manager. Tab pruning additionally uses `ss` from iproute2.

```bash
housekeeping="$skill_root/scripts/agent-chrome-housekeeping.py"
python3 "$housekeeping" run --dry-run
python3 "$housekeeping" install
python3 "$housekeeping" status
journalctl --user -u agent-chrome-housekeeping.service -n 20
```

`install` writes, enables, and starts `agent-chrome-housekeeping.timer` and its oneshot service. The first run is scheduled after 15 seconds and subsequent runs every five minutes by default. To change cadence, repeat `install --interval-minutes N`. To trigger a run immediately, use `systemctl --user start agent-chrome-housekeeping.service`. To pause, use `systemctl --user disable --now agent-chrome-housekeeping.timer`. Use `python3 "$housekeeping" uninstall` to also stop the housekeeping service and remove its unit files. Policy and observations are retained locally. For an alternate registry set `AGENT_CHROME_CONFIG` consistently for profile attachment and installation, or use `--registry PATH` before the housekeeping subcommand.

## Daemons

Use the profile helper's `attach` so it can preload the guard in the dedicated Playwright CLI daemon. Continue to use native commands for the session. The guard recognizes the attached Unix-socket daemon layout verified with Playwright CLI 0.1.18. It checks the live CLI and Playwright socket connections and resets its monotonic idle clock when a client connects or disconnects. CDP traffic from the browser does not reset that clock. The sweep requests retirement only for endpoints still in the registry. The daemon checks client activity and age on its own event loop immediately before closing its listener and exiting. It removes only its verified CLI socket and session metadata and sends no Chrome shutdown command.

The default idle timeout is one hour. Set `AGENT_CHROME_KEEP_SESSION=1` on `attach` for sessions intentionally kept across long gaps, such as a recording or workflow waiting for a human. For normal completion, close the task's tab and run native `detach`. Sessions attached before the guard was installed, sessions created with direct native `attach`, and layouts the guard cannot identify need a checked, named `detach`. Process age or a stale session-file timestamp alone does not establish last use.

## Optional tab pruning and local policy

Edit `housekeeping.json` beside the registry to override defaults. Installation does not require a policy file. Example:

```json
{
  "daemonIdleSeconds": 3600,
  "tabIdleSeconds": 3600,
  "tabs": {
    "automation": {
      "maxTabs": 12,
      "businessTabIdleSeconds": 604800,
      "extraBlank": true,
      "disposableLocations": ["https://login.example.com/login"],
      "protectedPorts": []
    }
  }
}
```

Enable tab pruning profile by profile. The fast rule uses `tabIdleSeconds` (one hour by default) and applies only to extra blank pages and exact disposable locations. Match disposable locations by scheme, host and path, without the query or fragment. The fast rule prunes eligible targets only while the profile exceeds `maxTabs`.

Set `businessTabIdleSeconds` inside a profile's tab rule to enable aging of ordinary HTTP(S) pages in that profile. For example, `604800` means seven days. Omit the setting to disable ordinary-page aging. This rule can prune expired pages below `maxTabs`. The runner preserves one existing blank page and at least one page overall, including when Chrome still lists a closing target. Browser settings, extension pages and other non-HTTP(S) targets are outside the business rule. Only enable this policy where old work can safely be discarded.

The first apply run starts the observation clock. Age measures how long the same target ID and full URL hash have been observed, rather than time since a click or keystroke. A different URL (including its query or fragment), a recreated target, a rule category change, or a machine reboot starts a new observation. Dry runs preview from saved observations without updating them.

An active CDP connection blocks closure, but read-only observations keep the age for unchanged targets. A protected viewer connection also blocks closure and renews the observations for that profile because the runner cannot determine which page a person is using. Before each closure, the runner refreshes the target inventory and checks the ports again. Same-URL interaction between sweeps is invisible, and a new connection can arrive after the last check. On headed profiles, enable pruning only if all human access is mediated by a detectable transport such as a VNC viewer and list its port in `protectedPorts`.

Journal lines report run mode, daemon outcomes and per-profile tab counts. The local observation file has a boot ID, target IDs, rule categories, monotonic times and URL hashes. It contains no raw URLs or browser storage.
