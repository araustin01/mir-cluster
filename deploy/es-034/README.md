# ES-034 — the environment: what to apply, what to check, what to record

Plain manifests applied with `microk8s kubectl apply -f`, in filename order. No Helm, no Kustomize,
no add-on (D33). Everything is namespaced to `estuary`, and `microk8s kubectl delete namespace
estuary` reverses the whole thing — **which deletes the PVC's data too, because the StorageClass
reclaims on Delete** (measured; accepted under D33 because the dump path, not the volume, is what
protects the ledger).

## Before applying

1. Set the database password rather than committing one:
   `microk8s kubectl apply -f deploy/es-034/00-namespace.yaml` then
   `microk8s kubectl -n estuary create secret generic postgres-app --from-literal=POSTGRES_PASSWORD="$(openssl rand -hex 24)" --dry-run=server -o yaml | microk8s kubectl apply -f -`
   (the Secret in `10-postgres.yaml` is the shape; this is the value.)
2. Validate without changing anything: `microk8s kubectl apply --dry-run=server -f deploy/es-034/`.
3. Confirm the dump path — the manifest writes dumps to `/shared/sandbox/estuary-backups` on the host, created on demand
   by `type: DirectoryOrCreate`. It is on the share, outside the repository tree. Change that line if
   the location is wrong.


Verified 2026-12-15, read-only: `00-namespace.yaml` validates against the API server. The other
  three files can only be server-validated **after** the namespace exists - before it,
  `--dry-run=server` returns `namespaces "estuary" not found` for every object in them. That is not
  a defect in the manifests and it is not a reason to skip step 2; it is why step 1 comes first.

The dump path was checked rather than assumed: `/shared/sandbox/estuary-backups` does not exist
  yet, its parent `/shared/sandbox` is `drwxrwxrwx` owned by `araustin`, and `findmnt -T /shared`
  resolves to `/` on `ext4` - a local filesystem, not a network mount - so the kubelet can create
  it under `type: DirectoryOrCreate`.

## Apply

`microk8s kubectl apply -f deploy/es-034/` — namespace, Postgres, both Services, the probe, the
Secret scaffold.

## The five checks, in one pass

Run them from the probe pod (`microk8s kubectl -n estuary exec deploy/probe -- sh -c '…'`) unless
stated. Record each result on the ticket; the point of M0 is the measurement, not the assumption.

| # | Check | Command shape | Expected |
|---|---|---|---|
| 1 | pod → engine | `wget -qO- http://10.0.0.63:8000/v1/models` | answers; this is the fact every later pod-to-engine claim rests on. The engine answers from the cluster **host** today (measured 2026-12-08: HTTP 200, 1.3 ms); from a pod it is unmeasured until now |
| 2 | pod → host service on a bound port | `wget -qO- http://10.0.0.147:16443/` | answers: a pod can reach the node address, so the gate's loopback bind is a listener problem, not a networking one (`:22, :25, :80, :443, :3000, :445, :9090, :16443` are bound to `*` on that host, measured) |
| 3 | pod → the gate's port | `wget -qO- http://10.0.0.147:8333/` | **fails**, and that is recorded rather than fixed: binding Laya to the node address is deferred to M6 where the gate is built (D33) |
| 4 | write and read a row | inside the postgres pod: `psql -U postgres -d estuary -c 'create table es034_probe(id int)' -c 'insert into es034_probe values (1)' -c 'select count(*) from es034_probe'` | `1`. Drop the table afterwards; the database stays |
| 5 | dump and restore | `pg_dump -U postgres -d estuary -f /backup/es034.sql` then `psql -c 'create database es034_restore'` and restore into it, then count | the file lands on the share and the restore reproduces the row — the durability path D33 chose, demonstrated once |

Then read the allocated address: `microk8s kubectl -n estuary get svc corridor -o wide`. Whatever
MetalLB assigns goes on the ticket and in ARCHITECTURE §8; it is not pinned in the manifest.

## Teardown of the probe only

`microk8s kubectl -n estuary delete deploy probe` — the `corridor` Services keep their selector and
have no endpoints until M1 puts the corridor behind them. That is the intended end state of M0.

## What is deliberately not here

Resource limits at real load, secret rotation, restore drills, health endpoints, metrics: ES-008 (M4).
An ingress controller, `host-access`, a second StorageClass, a containerised gate: considered and
deferred (D33), each with the condition that would reopen it in PLAN §6.1.8.

## The image path: confirmed, and not this ticket's problem

How images get here today (the operator's description, 2026-12-09, plus what was measured in the
namespaces): they are **built on the server with docker and `docker push`ed to `ghcr.io/…`**. Every
namespace that pulls private images already carries the pull Secret its Deployments reference; what those
are called and what each can read is not documented in this repository.

This ticket creates no pull Secret, because everything it runs (`postgres:17-alpine`, `busybox:1.36`) is
public. When M1 needs one, copy the shape the other namespaces already use.

**Whether the gateway's own images are built on the host or in CI is open, and tracked as F17
(`PLAN` §6.1.9)** — the box pushes from the host, `ADR-0004` prefers CI-built images. Also measured for that
question: this account cannot use the host path as it stands (not in the `docker` group, and the host's docker
configuration is not readable by a normal user). It is answered before `ES-002` builds anything, not here.

## The Secret shapes, stated here rather than committed

No tracked manifest in this repository declares `kind: Secret` (`git ls-files '*.yml' '*.yaml' | xargs grep -l
"kind: *Secret"` prints nothing); ES-034 keeps to that: the bundle below creates no Secret manifest, and the
values are made by command. The shape those commands produce is recorded here so M1 has a name to read
from and no key ever has a home in git:

```yaml
# ES-034 (M0) — Secret scaffolding. Empty on purpose: it fixes the names and the mount points so the
# code in M1 reads from a place that already exists, and so no key ever has a home in git.
#
# Values are set with `kubectl patch` / `kubectl create secret --dry-run=client -o yaml | apply`, never
# by editing this file: the file is the shape, the cluster holds the values.
apiVersion: v1
kind: Secret
metadata:
  name: client-keys
  namespace: estuary
type: Opaque
data: {}
# Keys when they are filled (provider names are the profile names in ADR-0001 §2.4):
#   OPENAI_API_KEY, ANTHROPIC_API_KEY, GOOGLE_API_KEY  — free-tier only to start (D32).
#
# Image pulls: nothing in M0 pulls a private image (postgres:17-alpine and busybox are public), so no
# pull Secret is created here. The first private image (M1) will need one, following the pattern the
# namespaces that already run private images use.
```

Filled in by `microk8s kubectl -n estuary create secret generic client-keys --from-literal=...`
(`--dry-run=server -o yaml | kubectl apply -f -`), never by editing a file. Keys when they are filled:
`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY` - provider names are the profile names in
`estuary` ADR-0001 §2.4, free-tier only to start (D32). `postgres-app` is created the same way by §"Before
applying" above. Nothing in M0 pulls a private image: `postgres:17-alpine` and `busybox:1.36` are public.
