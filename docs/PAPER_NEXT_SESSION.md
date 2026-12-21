# Current PAPER operator procedure

## December 21, 2026 • prepare before the 10:05 a.m. New York diagnostic

The [reservation](PAPER_PROVIDER_R3_SCHEDULED_HOST_20261221.json) is already
on the server. Leave it alone. The [preparation helper](PAPER_R3_INSTALL_20261221.md)
uses the retained [offline result](PAPER_OFFLINE_RELEASE_HOST_20261221.json).
The following command stages a separate worktree and a private local backup.
It leaves the installed checkout, account format, timer and review hold alone.
There are no provider calls in preparation.

### 1. Run once now in the usual root SSH terminal

```bash
(set +x; set -euo pipefail; umask 077; ulimit -c 0; cd /opt/trade-bot-dashboard; h=b28dec21dc332b6802fa8a32fcbc263c14f600ba; d=/root/paper-r3-1221; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; mkdir -p -m 700 "$d"; test ! -L "$d"; if [ ! -e "$d/source" ]; then git worktree add -q --detach "$d/source" "$h"; fi; test "$(git -C "$d/source" rev-parse HEAD)" = "$h"; test -z "$(git -C "$d/source" status --porcelain)"; python3 -IB "$d/source/scripts/paper-r3-install.py" prepare)
```

Look for `R3_INSTALL_PREPARED` and `BYTES_AND_INTEGRITY_VERIFIED`.
Return only the JSON. Preserve the files under `/root/paper-r3-1221`.
If preparation fails, stop here and report the result. No effect on the
scheduled diagnostic is required. The phone can disconnect until step 2.

### 2. At 10:04 a.m. New York time, run the printed watch command

```bash
python3 -IB /root/paper-r3-1221/source/scripts/paper-r3-install.py watch
```

Keep this terminal open. The watcher checks the existing job for up to
35 minutes. The 10:05 start time is separate from the five minutes that
begin with the last verified market sample. The watcher displays the
result and offers installation only for a verified current
`PAPER_RELEASE_GATES_PASSED`. An old pass alone cannot authorize installation.

If you want to install now, type **INSTALL** at that prompt and press Enter.
This approves a single paused PAPER installation, a second verified backup,
migration of the original PAPER account and a dashboard update. If Swing
history is already enrolled, the installer also requests the additional
expiration catalog and may refresh the stored OAuth token. The prompt
flags this case. Any other response or timeout leaves the installation staged.

The installer rechecks freshness. A delay can still close the window.
No fresh prompt means stop and report the JSON. Do not repeat provider
authorization or run the legacy installer by hand.

### 3. Check the result

`PAUSED_INSTALL_REQUESTED` acknowledges a request. The terminal watches it
for up to five more minutes. If the connection drops after submitting
or the result is `INSTALL_RUNNING`, use this read-only check.

```bash
python3 -IB /root/paper-r3-1221/source/scripts/paper-r3-install.py status
```

Success reads `RELEASE_INSTALLED_PAUSED`, `BACKUP_VERIFIED` and
`ACCOUNT_MIGRATED`, with unchanged history and configuration. Share only
the result JSON. If anything is unconfirmed, interrupted or failed, preserve
the request and backups for review. Never resubmit, reset or restore over
a possibly migrated account.

If the watcher disconnects before you approve anything, reconnect and run
the same watch command while the diagnostic is still current. An existing
request routes to status. If preparation blocked, the original provider
result remains readable independently.

```bash
python3 -IB /var/lib/trade-bot-paper-soak/trade-bot-release-gate-86zxncqk/provider-20261221/source/scripts/paper-r3-provider.py status
```

Even a successful installation leaves daily PAPER paused, keeps the November
review hold and leaves LIVE disabled. No orders or model generations are
part of these steps.
