# mir-cluster

Cluster configuration for one machine: a desktop running single-node microk8s. It carries the
services on this LAN, with MetalLB handing out addresses from a fixed pool and cert-manager
issuing TLS through a DNS-01 solver. What is running, at which version, and what has drifted is
recorded in `notes/cluster-state.md`; this file describes the repository, not the workloads.

Nothing in this repository applies itself. There is no GitOps controller and no pipeline that
touches the cluster - everything under `definitions/` is applied by hand with `microk8s kubectl`.
The one automation is `.github/workflows/build.yml`: it builds every image under
`containers/` on a pull request, and publishes to ghcr on a push to `master` - and only for a
reference the registry does not already hold. It is a build, not a deploy. The
live cluster is the authority on what runs; where it and this tree disagree, the difference is
recorded in `notes/cluster-state.md` rather than left to pass for intent.

The LLM control plane these services feed is specified in a separate private repository
(`araustin01/estuary`). Decisions about *this* repository and its workloads belong here, not there:
one decision, one place, by file path.

## Layout

```
.github/          the one workflow: always build, publish on master, never deploy
definitions/
  namespaces/     Namespace objects - apply before anything that uses them
  claims/         PersistentVolumeClaims
  volumes/        PersistentVolumes (static, hostPath, retain)
  deployments/    Deployments - one file, or one directory, per workload
  services/       Services - same shape as deployments/
  pools/          MetalLB IPAddressPool and L2Advertisement
  cert-manager/   ClusterIssuer, Certificate, Ingress
  configs/        ConfigMaps and env files - **gitignored**
  secrets/        Secret manifests - **gitignored**, not described in this repository
containers/       build contexts for images built on this host; not cluster objects
deploy/           per-ticket bundles, applied by hand in filename order, each with a runbook
scripts/          the single place an image name is derived from its path under containers/
local/            operator notes kept out of the repository on purpose (gitignored)
notes/            internal notes - measured state, naming, workflow traps, registry behaviour
```

`git ls-files` is the authority on what is tracked. `definitions/configs/`, `definitions/secrets/`,
and `local/` are gitignored by design, so a `git grep` there returning nothing is the rule working,
not a file missing.

## Making a change

```bash
microk8s kubectl apply --dry-run=client -f definitions/<dir>/<file>.yml   # shape only, no API call
microk8s kubectl diff          -f definitions/<dir>/<file>.yml           # what would change
microk8s kubectl apply         -f definitions/<dir>/<file>.yml
microk8s kubectl -n <ns> get <kind> <name> -o yaml                       # verify - always
```

A bundle goes in filename order, and a namespace before the objects that use it. The rule that
shapes this whole repository: `apply` rewrites **every** object a file declares, not only what
changed. A manifest is therefore a complete statement of the object it names - nothing is inherited
and nothing is patched in place.

## Images

An image name is derived from its path: `containers/<a>/<b>/` builds and publishes as one package
under this account. `scripts/containers.py` is the only place that derivation exists - it prints the
name, the workflow builds what it reports, and `... lint` fails when a manifest and the rule
disagree. Everything else a manifest pulls is public upstream software, or an image built in another
repository.

## Notes, deliberately kept out of this file

`notes/cluster-state.md` - measured state and drift. `notes/workflow.md` - how a change is made and
what bites. `notes/images.md` - how the registry behaves here and which checks mislead.
`notes/naming.md` - why four similar names mean four different things.
