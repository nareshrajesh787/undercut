# Decisions

Short entries for non-obvious choices: what, why, alternatives.

## 2026-12-01: CI-green is enforced by branch protection, not by gate 1

**What:** Removed check 1.08 ("CI green on HEAD") from `scripts/gates/phase1.py`. Requiring green CI before merging is enforced by branch protection on `main`. Check IDs stay stable, so 1.08 is unused.

**Why:** The gate runs inside CI, so a gate check that asks whether CI is green is circular. The gate must also not call the network, and check 1.08 queried the GitHub API through `gh`.

**Alternatives:** Keep the check and skip it inside CI. Rejected because the gate would still call the network and would behave differently locally than in CI.

**Approved by:** owner.
