# Images: what this repository builds, and the ghcr packages

Internal working note for this cluster. Not needed to read or apply the manifests; README.md is the only public-facing summary. The state below was measured against this box; re-derive it before trusting it.

## The naming rule, and the one place it lives

`scripts/containers.py` is the only thing in this repository that turns a directory into an image
name. It also prints the names, picks which services a commit range changed, builds them, and fails
when a manifest and the rule disagree — so the build workflow, a build run by hand on this box, and a
reader of the manifests all consult the same code.

```
ghcr.io/<account>/<repo-slug>-<path under containers/, joined by '-'>
```

- **account** — parsed from the checkout's `origin` remote; `IMAGE_OWNER` overrides it (the workflow
  sets it from `github.repository_owner`).
- **prefix** — the repository's own name, from the same remote. So an image built in `araustin01/estuary`
  becomes `ghcr.io/araustin01/estuary-gateway`, which is the namespace the design doc in that repository
  already names, and an image built here becomes `mir-cluster-…`. Nothing hand-maintains the prefix, so
  adding a service costs no edit anywhere. (GitHub's docs describe the alternative — a nested
  `mir-cluster/minecraft/smp` name — as something it flattens to dashes for personal accounts, so a flat
  name is what a personal account actually gets.)
- **service** — the directory path under `containers/`, joined with dashes, skipping a `dockerfiles/`
  wrapper directory; the container file is `<name>.Dockerfile` if present, else `Dockerfile`; the build
  context is the service directory, so one service's files never enter another's context.
- **tags** — every build gets its commit SHA (12 chars, the same length `git rev-parse --short` uses);
  `latest` moves only on the default branch. A Deployment names `:latest`; the SHA tag is what you pin to
  roll back.

Measured output, 2026-12-14 (`python3 scripts/containers.py list`, then with the arguments Actions passes):

```
minecraft/smp   -> ghcr.io/araustin01/mir-cluster-minecraft-smp:4b1763c :latest
                 context=containers/minecraft/smp dockerfile=containers/minecraft/smp/Dockerfile
```

`select --base <before> --head <after>` is what the workflow uses to decide what to build; run over the
range that actually touched the Dockerfile it returned `["minecraft/smp"]`. `lint` reads every `image:`
line in `definitions/` and `deploy/` and exits non-zero if a manifest names a `mir-cluster-*` package that
no service produces, or if a service's own `docker-compose.yml` names something other than the derived
name. Images under the same account that are built in other repositories are reported as "built elsewhere"
and are not drift — this file cannot know their names.

## The build workflow

`.github/workflows/containers.yml`: push to `master` → `select` diffs the pushed range and emits a matrix
→ each service builds and pushes with the default `GITHUB_TOKEN` (`permissions: packages: write`).
`fetch-depth: 0` is required because the `before…after` range has to be reachable to be diffed, and
`if: needs.select.outputs.services != '[]'` guards the empty matrix, which Actions would otherwise run as
a job with no service. A `workflow_dispatch` run rebuilds everything under `containers/`.

There is deliberately no `paths:` filter: the `select`+`lint` job runs on every push, so the naming rule is
checked even by a commit that builds nothing. It carries no naming logic of its own — only trigger,
credentials, matrix.

**Not yet run.** The first build happens when the commit that adds this file is pushed; `ghcr.io/araustin01/
mir-cluster-minecraft-smp` does not exist until then. The Dockerfile ends with
`LABEL org.opencontainers.image.source="https://github.com/araustin01/mir-cluster"`, which is how a push
links a package to its repository, so the new package should appear on the repository page by itself.

## Why a Dockerfile stays (and the "just use compose" idea was rejected)

A compose `image:` with no `dockerfile` key is still a build instruction — `docker compose build` invokes
a builder, it does not declare an image that exists. Two concrete reasons it is not the right host here:

- `RUN --mount=type=cache` (BuildKit cache mounts, which the Minecraft build uses for its download cache)
  is not available to compose-only builds, and compose's buildx defaults attach attestations/SBOM and no
  inline build-info — i.e. the same files would produce a **different image** depending on which path built
  it. That is the exact failure mode the single naming rule exists to remove, so adding a second build path
  is worse than the extra line of Dockerfile.
- a `Dockerfile` is what any other builder — Actions, a fork, a reader — understands without extra tooling.

## What this repository builds, and what it only pulls

Measured 2026-12-14 by reading every `image:` string in tracked manifests
(`python3 scripts/containers.py lint` prints the counts; `git grep -n "image: *[^ ]" -- definitions deploy
containers` is the raw form):

| Source | Images | Note |
| --- | --- | --- |
| **Built here** — one service, `containers/minecraft/smp` | `ghcr.io/araustin01/mir-cluster-minecraft-smp:latest` | `openjdk:22-jdk-slim-bookworm` plus tmux/reptyr; runs a Minecraft server from `/shared/minecraft/<name>`; named by the three Minecraft Deployments **and** by that directory's `docker-compose.yml` (the two must agree — `lint` enforces it) |
| **Built outside this repo, same account** | `ghcr.io/araustin01/smplive-bot:latest` (named by `definitions/deployments/smplive-deployment.yml`), `ghcr.io/araustin01/alexraustin-com:app-latest` (named by `definitions/deployments/alexraustin-deployment.yml`) | the bot is a **running** workload whose source lives on this box at `/usr/src/applications/bots/smplive/` (root-owned, its own repo, its own build files); the website Deployment is not applied, and its package *is* linked to its repository |
| **Public upstream, nothing to build** | `couchdb:3.4.3`, `postgres:17-alpine`, `busybox:1.36`, `kubernetesui/dashboard:v2.7.0`, `ghcr.io/bluesky-social/pds:0.4.5027`, `quay.io/outline/shadowbox@sha256:545c…` | pinned by tag or digest |

`ollama/ollama:latest` and `python:3.11-slim` were the images of the two ollama Deployments
(`definitions/deployments/ollama/{ollama,ollama-client}-deployment.yml`). Nothing in this repository names
them after the 2026-12-14 prune; `git show <commit>^:definitions/deployments/ollama/ollama-deployment.yml`
is where they still read.

## The packages under the account, as the registry reports them

Read with the cluster's pull credential — `GET /user/packages?package_type=container` answers `200` with it
(`read:packages` is what minting a pull token needs), and that response is what names each package's owning
repository. Measured again 2026-12-14; every one of them is **private**, which is why the cluster pulls with
a per-namespace `dockerconfigjson` rather than anonymously.

| Package | Tags | Last push | Owning repository, per GitHub |
| --- | --- | --- | --- |
| `mir-registry` | `mc-smp` **only** | 2025-12-27 | not linked — **legacy**, see the migration below |
| `smplive-bot` | `latest` | 2025-01-06 (image built 2025-01-05) | not linked |
| `alexraustin-com` | `app-latest` | 2024-06-14 | `araustin01/alexraustin-com` |
| `toxic-git-agent` | `latest` | 2024-03-23 | not linked — **no manifest in this repo names it** |

The name it would have had is `ghcr.io/araustin01/mir-registry:dev-snapshot`, set by that directory's
`docker-compose.yml`. `dev-snapshot` was never a package or a tag at the registry: it existed only as a build directory
(`containers/workspace/snapshot`), and that directory was removed on 2026-12-14 (commit `4b1763c`). There is
nothing to delete for it. Its input was a home tree copied by `copy-paths.sh` into a gitignored `temp/`, and
the copy on disk was from 2025-06-24 — so a build in 2026 would have baked 18-month-old private keys into
image layers. That is the whole reason it is gone rather than renamed.

## Migration: `mir-registry:mc-smp` → `mir-cluster-minecraft-smp`

The old scheme was **one package with the image kind in the tag slot** (`:mc-smp`, `:dev-snapshot`). Two
unrelated pieces of software shared a package, so package-level settings — visibility, retention, deletion,
"which repository is this from" — were wrong for each of them individually, and the name predated this
repository's rename. The rename is in the commit that adds the workflow: the three Minecraft Deployments and
the compose file now name `ghcr.io/araustin01/mir-cluster-minecraft-smp:latest`. The old reference,
`ghcr.io/araustin01/mir-registry:mc-smp`, no longer appears in any manifest on this branch
(`git grep "image: ghcr.io/araustin01/mir-registry" -- definitions deploy containers` → no output). It survives
in git history, in the registry, and in the sentences on this page.

Order matters, and it happens on its own: pushing that commit makes the workflow build the new package (the
same commit changes `containers/`), so the package exists before anyone applies a Minecraft manifest.
`imagePullPolicy: **Always**` on all three Minecraft Deployments (measured in the manifests — an earlier
revision of this note said `IfNotPresent`, which was wrong), so a re-applied pod pulls the new build.

`ghcr.io/araustin01/mir-registry` is left in place: it is private, it holds the only copy of the December
2025 build, and nothing in this repository names it any more — deleting it is the operator's call and needs
no cluster change. Whether the cluster's pull credential can pull the **new** package is not yet knowable: a
token mint for `repository:araustin01/mir-cluster-minecraft-smp:pull` answers `200`, but so does a mint for
`repository:araustin01/zzz-bogus-control:pull` and one for a `push` scope, so the mint has no discriminating
power at all (measured 2026-12-14). The credential is the same object it has always been, and the only real
test is a pull after the first push.

## How the registry behaves here, and the checks that lie

All of the account's container packages are **user-scoped**, and GitHub's own docs say a package scoped to a
personal account "is not linked to a repository by default" — so they are listed only at
`https://github.com/users/araustin01/packages`, never under `mir-cluster`, and a `gh api
user/packages?package_type=container` with a credential lacking `read:packages` answers `403`. They are still
reachable from the node, because pulling does not need the REST API: with the pull credential,
`GET https://ghcr.io/token?scope=repository:araustin01/<pkg>:pull` then
`GET /v2/araustin01/<pkg>/tags/list` answers.

Three traps that each produced a wrong claim on 2026-12-14, recorded so the next reader does not repeat them:

- **The registry API is not the pull path.** A raw `GET /v2/...` needs a Bearer token minted at the realm in
  `WWW-Authenticate`, and starts answering `401` for a credential that is pulling fine.
- **Blob GETs redirect.** `curl -I` without `-L` reports no size and `content-type: text/plain`; and the
  `Accept` header must include the config's media type or a manifest GET returns `unknown` for a real image.
- **The honest pull check is a pod.** A `restart=Never` pod with `imagePullPolicy: Always` that names the
  Secret from the namespace that will run the real workload, and read its status **before** deleting it.
- **A token mint is not an authorization test.** `GET /token?scope=repository:<x>:pull` returns `200` for a
  package that does not exist and for a `push` scope it cannot satisfy. Always run the control (a name you
  know is bogus) before reading anything into a successful mint.

## Cleaning up a package

The registry API takes a deletion only in this order — tags first, then the package:

```bash
# tag digests
curl -sL -H "Authorization: Bearer $(python3 -c 'import json,urllib.request,base64;print(json.load(urllib.request.urlopen("https://ghcr.io/token?scope=repository:araustin01/PKG:pull",headers={"Authorization":"Basic "+base64.b64encode(open("/dev/stdin").read().encode()).decode()}))["token"])')" \
     "https://ghcr.io/v2/araustin01/PKG/tags/list"
# then DELETE /v2/araustin01/PKG/tags/<tag>, then DELETE /v2/araustin01/PKG
```

For packages that already exist, GitHub's package page also has a "Connect repository" action, which links a
user-scoped package to a repository without a rebuild. For future pushes, the `org.opencontainers.image.source`
label in the Dockerfile does it. That label was added to the build files on 2026-12-14 in commit `dd4909b`
and takes effect on the first push of that build — the tag is not part of the change. Attribution is recorded
at push time, so **it only ever appears on a package that is actually pushed**: no package in the account
carries it (checked 2026-12-14, all four).

## Re-derive everything above

```bash
python3 scripts/containers.py list          # what the rule derives today, with the tags it would push
python3 scripts/containers.py lint          # every image: line, and whether it agrees with the rule
microk8s kubectl -n <ns> get deploy -o jsonpath='{range..items[*]}{.metadata.name}{" "}{.spec.template.spec.containers[*].image}{"\n"}{end}'
# registry, with the cluster's own pull credential: /tmp/reg_probe.py in this session's scratch, or the
# curl forms above
```
