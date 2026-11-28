# Desktop install and put-back draft

Prerequisites: the exact candidate is merged or otherwise accepted for promotion; the one independent final QA has accepted it; the hosted desktop gate and release rehearsal are green; the FD has granted the installation window. Resolve all private paths and service values from the private deployment configuration. Confirm the candidate SHA and that the config and profile are finalized, private and readable.

1. Capture the pre-install readback from the accepted candidate with `node scripts/desktop-probe.cjs before "$PRIVATE_CONFIG"`, using a newly created private receipt file. Verify its `ok` and `live` verdicts and retain its digests.
2. Run `python3 scripts/desktop-release.py install "$PRIVATE_CONFIG" "$CANDIDATE_CHECKOUT" "$CANDIDATE_SHA"`. The release command performs collision and ownership checks before service mutation, builds an immutable release, records its preimages privately and verifies its job, listener and publication.
3. Run the installed release's `scripts/desktop-probe.cjs after "$PRIVATE_CONFIG" "$BEFORE_RECEIPT" "$CANDIDATE_SHA"`. Require every verdict to pass. Record the digest-only result and the candidate/release identity; do not copy private configuration values into the receipt.
4. On a failed install or readback, stop promotion and run `python3 scripts/desktop-release.py rollback "$PRIVATE_CONFIG"` if transaction state remains. The script verifies ownership before restoring the previous release or removing a first release's own job, plist and publication. If ownership cannot be proven, stop and route the conflict to the FD; do not clear another service or mapping.

Preimages are the private transaction state, prior plist bytes and prior owned publication mapping; for a first release the recorded preimages are absence. The before receipt binds the existing web and daemon identities and liveness. A successful source build alone is not a deployed readback. This draft is not an installation authorization.

The private deployment config must remain unchanged until put-back; ownership verification depends on it. For an upgrade put-back, the current profile must pass the previous release’s host validation before any change. If it is missing or invalid, the command refuses without changing the service or publication; the profile owner repairs it. First-release removal does not require the profile. This prerequisite is pending integration and rehearsal.

The service serves the new web at `/next/` and redirects `/` there. Its copied shell bridge and host use the configured desktop origin; the existing web host retains its own origin and legacy routes until retirement.

Builds install locked dependencies without lifecycle scripts, then rebuild the locked native terminal dependency before the web build.

Rollback records each ownership, mutation and verification step in a private transaction journal, including command exit status and stderr. The journal and the private before receipt remain outside the release tree. Use the reviewed, clean caller checkout as the working directory, even if invoking the rollback script from an installed release; the continuity checker is loaded only from that caller checkout after cleanup.

A first-release rollback verifies that its job, listener, publication, plist and release root are absent. Upgrade rollback verifies the owned previous release and publication. The final result is `pass` only when the applicable desktop readback and the existing web/daemon continuity check against the private before receipt both pass. `fail` identifies the unsuccessful step. `continuity_unproven` has a distinct nonzero exit when cleanup completed but the private profile, receipt or trusted caller checker is unavailable. Missing profile never prevents first-release cleanup. A service-removal status of 113 is accepted only after a separate absent-service readback.
