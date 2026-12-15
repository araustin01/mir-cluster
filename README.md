# mir-cluster

Cluster configuration for one machine: a desktop at `10.0.0.147` running single-node microk8s
(v1.31.14 on Ubuntu 22.04.5). It carries the services on this LAN — a Minecraft server, a personal
website, a Bluesky PDS, an Outline/WireGuard endpoint, a Discord bot, and a CouchDB sync endpoint —
with MetalLB handing out addresses from a fixed pool and cert-manager issuing TLS through a Cloudflare
DNS-01 solver.

Everything under `definitions/` is applied by hand with `microk8s kubectl`. There is no GitOps controller
here and no pipeline that touches the cluster: nothing in this repository applies itself. The one piece of
automation is `.github/workflows/build.yml`: it builds what a pull request changes under `containers/`,
and only a push to `master` publishes the result to ghcr. It is a build, not a deploy. The live cluster is the authority on
what runs; this tree is the intent, and where the two disagree the difference is written down in
`notes/cluster-state.md` rather than fixed silently.

The LLM control plane these services feed is specified in a separate private repository
(`araustin01/estuary`). Decisions about *this* repository and its workloads belong here, not there:
one decision, one place, by file path.

## Layout

```
definitions/
  namespaces/     Namespace objects - apply these before anything that uses them
  claims/         PersistentVolumeClaims
  volumes/        PersistentVolumes (static, hostPath, retain)
  deployments/    Deployments (minecraft/, and one file per other workload)
  services/       Services (minecraft/, one file per other service)
  pools/          MetalLB IPAddressPool and L2Advertisement
  cert-manager/   ClusterIssuer, Certificate, Ingress
  configs/        ConfigMaps and env files - **gitignored**
  secrets/        Secret manifests - **gitignored**, see docs/SECRETS.md
containers/       docker builds that run on this host; not cluster objects
deploy/           per-ticket manifest bundles, applied by hand in filename order, each with its runbook
docs/             operational documentation (SECRETS.md)
notes/            internal working notes - measured state, naming, workflow traps
```

`git ls-files` is the authority on what is tracked. `definitions/configs/` and `definitions/secrets/`
are gitignored by design, so a `git grep` there returning nothing is the rule working, not a file
missing.

## Making a change

```bash
microk8s kubectl apply --dry-run=client -f definitions/<dir>/<file>.yml   # shape only, no API call
microk8s kubectl diff          -f definitions/<dir>/<file>.yml           # what would change
microk8s kubectl apply         -f definitions/<dir>/<file>.yml
microk8s kubectl -n <ns> get <kind> <name> -o yaml                       # verify - always
```

The rule that shapes the whole repository: `apply` rewrites **every** object a file declares, not only
what changed. That is why no credential lives in a tracked manifest.

## Credentials

Secrets are created on the cluster; their manifests sit in the gitignored `definitions/secrets/`. No
tracked manifest declares `kind: Secret` - check it: `git ls-files '*.yml' '*.yaml' | xargs grep -l
"kind: *Secret"` prints nothing. `docs/SECRETS.md` is the authority on what each credential is for,
where it is used, and how it was rotated.

## Images

One image is built here, from `containers/minecraft/smp/`, and published to ghcr under a name derived from
the path: `ghcr.io/araustin01/minecraft-smp`. `scripts/containers.py` is the only place that name
is derived - it prints it, the workflow builds it, and `... lint` fails if a manifest and the rule disagree.
Everything else these manifests pull is public, version-pinned software, or an image built in another
repository. See `notes/images.md`.

## Further reading

- `docs/SECRETS.md` - the credential inventory and the rotation procedure.
- `notes/` - internal notes, written against this box: what is actually running and what has drifted
  (`cluster-state.md`), how a change is made and what bites (`workflow.md`), how the registry and its
  packages behave (`images.md`), and why four similar names mean four different things (`naming.md`).
