# Current PAPER operator procedure

December 17, 2026, New York. **Bounded checks passed. The follow command stopped before launch.**

Preserve [candidate txlcy3pb](PAPER_PUBLICATION_PASSED_HOST_20261217.json),
its image, worktrees, receipts, all original financial evidence and earlier
failures. The [operator result](PAPER_CONFIGDRIVE_HOST_20261217.json)
was `CONFIGDRIVE_REVIEW_REQUIRED`. This invocation exited before Git,
reservation or scheduling. Neither reporting nor duration started from
this command. Do not repeat the launch or start a new candidate.

## One read-only diagnosis

Run once as root. Send only the printed label. Do not send raw metadata,
passwords, keys, screenshots of instance data or command diagnostics.
Do not run an unfiltered metadata query in a shared terminal.

```bash
(ulimit -c 0; python3 -ISB -c 'import os,stat,json; f=os.open("/run/cloud-init/instance-data-sensitive.json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK); s=os.fstat(f); assert stat.S_ISREG(s.st_mode) and s.st_uid==0 and not s.st_mode&63 and 0<s.st_size<=16777216; m=json.load(os.fdopen(f))["ds"]["meta_data"]; assert type(m) is dict and m; k="admin_pass"; x=m.get(k); print("ABSENT" if k not in m else "NULL" if x is None else "EMPTY" if x=="" else "PRESENT" if type(x) is str else "UNEXPECTED_TYPE")' 2>/dev/null || echo METADATA_UNAVAILABLE)
```

[Why this check is needed](PAPER_OFFLINE_FOLLOW_20261217.md#configdrive-prelaunch-stop).
The label describes the current root-only cache. It cannot establish
historical exposure, login success, compromise or the current administrator
password.

| Label | Meaning and next decision |
| --- | --- |
| `ABSENT`, `NULL`, `EMPTY` | The field is absent, null or an empty string respectively. Record the exact result and review the earlier guard before preparing the same-image handoff. |
| `PRESENT` | A nonempty string exists. Privately assess whether the provisioning credential is still usable or reused. Preserve access while planning any authorized remediation. |
| `UNEXPECTED_TYPE`, `METADATA_UNAVAILABLE` | The check could not classify the data reliably. Keep the launch on hold. Never loosen file permissions to make the check work. |

This check has no launch path. Keep the Ubuntu notice, upgrade settings,
paused scheduler, review hold, enrollment, original $1,000 PAPER account,
$1 daily and $5 total AI budgets, trading limits and LIVE controls intact.
No reboot, package or credential changes, cleanup, deployment, provider
access, broker writes or daily PAPER resumption.

## Qualification checkpoint

The next workload is the 335-second reporting diagnostic on the retained
runtime `0126433` and image. The [offline controller](PAPER_OFFLINE_FOLLOW_20261217.md#avoiding-an-upgrade-during-qualification)
at `7d618dd8ab12708731fa9aa8f99a189211e3f344` rechecks the existing
candidate, storage and upgrade window. Only a verified reporting pass may
advance to uninterrupted 21,480-second duration. Subsequent release
checks stay separate.
