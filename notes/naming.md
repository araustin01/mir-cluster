# Naming

Internal working note for this cluster. Not needed to read or apply the manifests; README.md is the only public-facing summary. The state below was measured against this box; re-derive it before trusting it.

## Name

The repository is **`github.com/araustin01/mir-cluster`**. The operator renamed it from `mir-registry` on
2026-12-14; measured the same day, `https://github.com/araustin01/mir-registry` answers
`301 -> /araustin01/mir-cluster`, `https://github.com/araustin01/mir-cluster` answers `200`, and the API
reports `full_name: araustin01/mir-cluster`, `private: false`, `default_branch: master`. This working
tree's remote was updated to match:

```bash
git remote set-url origin git@github.com:araustin01/mir-cluster.git   # then: git ls-remote --heads origin
```

**The container images keep the old name, and that is not drift.** They live in the ghcr *package*
`ghcr.io/araustin01/mir-registry`, which is a registry path rather than a repository: renaming a
repository does not rename a package, and the manifests and compose files name it. No package called
`mir-cluster` exists - GitHub's package listing for the account returns exactly four container
packages (`toxic-git-agent`, `alexraustin-com`, `mir-registry`, `smplive-bot`), measured before and
after the rename on 2026-12-14. (That listing, and what each entry does and does not tell you, is
in the local note.)

So: `mir-registry` inside an `image:` line is the package; `mir-cluster` in a URL is this repository.

### The working-tree path, and why it still says `kubernetes`

The rename moved the remote, not the directory. Four names now look alike and mean four different things,
each correct where it is used: **`mir-cluster`** is the repository, **`mir-registry`** is the ghcr package,
**`MIR-0`** is what `estuary`'s docs call this machine, and **`/shared/kubernetes`** is a directory whose
name describes the software rather than the project. Renaming the directory is deferred deliberately: it is
cheap but not free, and no measurement says it is needed yet. The cost, counted rather than imagined -
`grep -rn "/shared/kubernetes" --exclude-dir=.git` returns **2** hits in the working tree, both in
`local/CREDENTIALS.md`, which is not part of the repository (measured 2026-12-15; the tracked tree has **0**
outside this note) and **2** in `estuary` (`docs/LABELS.md`, `docs/decisions/ADR-0008-*`, measured 2026-12-14); under
`definitions/` and `containers/` it returns **0**, so no manifest, script, or systemd unit depends on the
path. If it ever costs a real mistake, the move is `mv /shared/kubernetes /shared/cluster` plus those three
text edits. Do that before another machine's checkout joins the same history, so the change appears once.

## A note on the previous README

Until commit `4c6ee04` (2026-10-06, "outline vpn deployment; cleanup") this repository drove everything
through `scripts/deploy.sh`, `scripts/k8s-util.sh`, `scripts/setup.sh` and a `configs/deployments.yml`
catalogue. Those files were deleted then, and the README went on describing them - "Supported Platforms",
"Scripts", `./scripts/setup.sh` as the setup step, `./scripts/k8s-util.sh services` as the way to find
a NodePort - for more than two months. If a command in this repository names a `scripts/...` path or
`configs/deployments.yml`, it is describing something that no longer exists.
