# Contribution and PR workflow

## Rules

1. Each person works on their assigned feature branch, never directly on `main`.
2. Open a PR into `main`; Paras reviews and merges it. Authors do not merge their
   own PRs. Paras's foundation PR should receive a teammate review.
3. Each PR must contain **at least two meaningful commits**. Recommended split:
   feature implementation, then tests/documentation or a substantive correction.
   Do not add empty commits, split trivial lines or manufacture work history.
4. Stay within assigned files. Ask Paras to coordinate shared-contract, UI,
   dependency, fixture or pipeline changes in the PR before implementing them.
5. Add focused tests using mocked APIs; default CI must work without keys/network.
6. Preserve the offline demo. Do not commit keys, downloaded PDFs or `.venv`.
7. Report exactly what was tested and what is incomplete. Real-source validation
   is separate from synthetic demo tests.

## Start work

Repository: https://github.com/parasmani-dev/Agent

```powershell
git clone https://github.com/parasmani-dev/Agent.git
cd Agent
git switch main
git pull --ff-only origin main
git switch -c feat/paper-discovery
```

Use your assigned branch from the README. Set up the environment using the README.
Keep the first PR small and reviewable.

```powershell
git add research_agent/discovery.py
git commit -m "feat(discovery): add arXiv search with normalized paper records"
git add tests/test_discovery.py
git commit -m "test(discovery): cover duplicates, empty results and API errors"
python -m pytest -q
git push -u origin feat/paper-discovery
```

The filenames and commit examples above belong to Tarun; other members use their
own files and describe the changes they actually made. Include documentation in
the appropriate commit. Open the PR on GitHub and request Paras as reviewer.

## Updating a branch

```powershell
git fetch origin
git merge origin/main
python -m pytest -q
git push
```

Resolve conflicts only in files you understand. Coordinate shared-file conflicts
with Paras. Avoid force pushes. Address review feedback with additional commits.
Paras should use **Create a merge commit** if preserving the individual commits
is a course requirement; squash merging collapses their history on `main`.

## Paras's review checklist

- Assigned acceptance criteria are demonstrated, not merely listed.
- At least two substantive commits, clear PR description, no secrets.
- Focused tests plus existing tests pass; offline demo still runs.
- Evidence points to the correct source and unknown values remain unknown.
- No silent demo fallback when live operations fail.
- Limitations and live/manual test results are recorded.
- Shared contracts and dependency changes are intentional.

## GitHub settings (Paras configures after upload)

- Protect `main` with a ruleset: require PRs, one approving review, resolved
  conversations, and the `unit-tests` and `pr-commits` checks from the `Tests`
  workflow after their first run. Select their actual names shown by GitHub.
- Block force pushes and deletions. Restrict bypass permissions as appropriate.
- `.github/CODEOWNERS` requests review from `@parasmani-dev`. Enable required
  code-owner review in the main-branch ruleset to enforce the lead's approval.
  CODEOWNERS alone does not block merging.
- The `pr-commits` workflow checks for at least two non-merge commits on a PR.
  Paras must still verify that those commits contain meaningful work; a count
  cannot establish authenticity. Enforcement on merges requires adding this
  check to the repository's main-branch ruleset.
