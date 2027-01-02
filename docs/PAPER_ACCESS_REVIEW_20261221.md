# December 21 • offline result and credential review

## Evidence and decision before implementation

The [operator result](PAPER_OFFLINE_RELEASE_HOST_20261221.json) reports
OFFLINE_RELEASE_CHECKS_PASSED with offline_verified true. Its qualification
digest matches the [stopped accounting result](PAPER_COST_AUDIT_HOST_20261220.json).
The release and duration directory match the [R3 worker](PAPER_DURATION_R3_HOST_20261219.json).
The production image check and the migration rehearsal with independent
copy verification both passed. The original account remained read-only.
These are checks of the operator's returned evidence. Only the server can
revalidate the underlying files and containers.

Keep the original image, runtime and helper 7b86a34ac768474b925749cba64a863a582959e1.
The [existing release gate](../scripts/paper-release-gate.py) can recheck
and reuse these exact saved results. A newer checkout used for administrative
diagnostics does not inherit the helper qualification. No new workload,
image build, account migration or provider observation is needed to review
access.

The [December 18 observation](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
shows a patched cloud-init package, a locked root password and password
methods disabled in the general SSH configuration. It leaves two questions.
Do connection-specific rules change those settings for the operator? Was the
provisioning password ever reused or was there any concerning access?
Only the operator or their access records can address the second question.
The observations do not establish a compromise or rule one out.

[Ubuntu USN-9759-1](https://ubuntu.com/security/notices/USN-9759-1)
identifies the fixed Ubuntu 24.04 package and local exposure condition.
The [upstream notice](https://github.com/canonical/cloud-init/security/advisories/GHSA-wc3f-vmp9-4rp3)
describes the provisioning password risk. Do not read the field again or
ask for any credential. A private value still present after an update
does not establish whether it was used. Avoid any automatic reset,
access change or reboot.

## Smallest useful check

Recheck the installed Ubuntu 24.04 package and root password status.
[OpenSSH server configuration test mode](https://manpages.ubuntu.com/manpages/noble/man8/sshd.8.html)
supports applying Match rules to supplied connection parameters with
-T and -C. Use the operator's current numeric SSH endpoints only.
[UseDNS](https://manpages.ubuntu.com/manpages/noble/man5/sshd_config.5.html)
must be off for this limited address-based interpretation. A missing
context or a hostname-dependent result remains unresolved. This checks
the default on-disk configuration for one connection, not every route
or the options with which an existing daemon started.
[Password status](https://manpages.ubuntu.com/manpages/noble/man1/passwd.1.html)
reports whether the password is locked. Other methods can still grant access.

Reuse the connected host's existing file ownership and mode checks on the
staged market-read, model and configuration paths. No file contents, tokens,
key fingerprints, addresses, system logs, configuration dumps or child errors
belong in the returned observation. Limit each local process to five seconds.
The temporary worktree is removed after the check. Retain the sanitized output
for review. Stop before provider access on every outcome. Missing, conflicting
or incomplete evidence requires review of the specific item. A matching
snapshot does not authenticate the providers or establish incident history.

## Local review and limitations

The implementing agent checked the [review script](../scripts/paper-access-review.py)
against the original host path validator. The script has no provider mode.
It calls only the package query, version comparison, password status and
OpenSSH configuration test utilities. It uses the native private-path
validator on three directories and seven files. The child environment is
restricted, arguments are passed directly, and raw output is excluded.
The SSH test may validate the daemon's own host keys. It never attempts
a login. A missing or nonprivate path leaves the affected group unresolved.
No credential contents from the application or provisioning data are needed.

The first local OpenSSH 10.0p2 experiment rejected the combination of
-G and -C. The revised test uses the extended -T mode documented for
Ubuntu 24.04. Two disposable cases passed with an ephemeral host key,
one address-specific password exception and one matching configuration.
No listener started. Three dpkg comparisons correctly distinguished
24.04.2, 24.04.3 and 24.04.10 suffixes of the Noble 26.2-0ubuntu1 package.
These use simulated versions, not the target's installed package.

On Python 3.12.16 all 11 [unit tests](../tests/test_paper_access_review.py)
passed with warnings treated as errors, including missing SSH context,
invalid parameters, IPv6, each staged path, incomplete or contradictory
settings, unsupported OS, non-root execution, redaction and child failures.
The tests exercise fixtures. No new target observation is claimed.

## Next decision

Review the sanitized output with the operator's knowledge of password
use and unexpected access. If the provisioning password may still be in
use, address that separately with the account owner. Suspected untrusted
access requires incident review before using any staged credentials.
Never request a password, key, token, raw login history or metadata dump.

After review, the next distinct check is the existing bounded authentic
input diagnostic on the qualified helper and image. It requires a current
target session and at least one completed five-minute bar. The market
reader can refresh its saved authorization. It checks the catalog and
three SPY/QQQ DEGEN samples. Replaying the original observations and
retrieving model metadata are separate checks. No generated model output,
orders, daily resume or installation are part of that diagnostic. It has
not run on this handoff. No authorization follows from this document.
