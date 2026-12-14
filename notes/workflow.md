# How a change reaches the cluster and GitHub

Internal working note for this cluster. Not needed to read or apply the manifests; README.md is the only public-facing summary. The state below was measured against this box; re-derive it before trusting it.

## Reaching GitHub from this machine

A plain `git push`/`git fetch` over ssh cannot work for a normal user on this host, and the cause is the
host, not GitHub: `~/.ssh/known_hosts` is root-owned mode 700, so ssh stops with
`hostkeys_find_by_key_hostfile: ... Permission denied` then `Host key verification failed`, and the
root-owned `~/.ssh/config` pins `IdentityFile ~/.ssh/id_rsa`, which is also root-owned mode 700. The form
that reaches the remote is explicit about both:

```bash
GIT_SSH_COMMAND="ssh -i ~/.ssh/estuary_deploy_ed25519 -o IdentitiesOnly=yes \
  -o UserKnownHostsFile=$HOME/.ssh/known_hosts.github" git push origin HEAD
```

That key's **write** permission is a property of how the deploy key was created on GitHub - a deploy key
is read-only unless "Allow write access" was ticked - so it is checked by trying, and the outcome of each
attempt is recorded in the operations note for that day rather than assumed here. Anonymous read works
without any of this: `git ls-remote --heads https://github.com/araustin01/mir-cluster.git master`.


## How a change is made

```bash
microk8s kubectl apply --dry-run=client -f definitions/<dir>/<file>.yml   # shape only, no API call
microk8s kubectl diff          -f definitions/<dir>/<file>.yml           # what would change
microk8s kubectl apply         -f definitions/<dir>/<file>.yml
microk8s kubectl -n <ns> get <kind> <name> -o yaml                       # verify - always
```

Three rules this cluster taught me the hard way:

- `apply` rewrites **every** object a file declares, not only what changed. That is why no Secret lives
  in a tracked manifest: see `docs/SECRETS.md`.
- A `--dry-run=server` over a directory reports `namespaces "<ns>" not found` for every object in a
  namespace that does not exist yet, because a dry run does not persist the namespace. Use
  `--dry-run=client` first; the server dry run is only meaningful after the namespace exists. Measured
  2026-12-13, and it invalidated a validation step that used to be written in the ES-034 runbook.
- A `create`-ed `ClusterRole` needs delete + recreate to change its rules; `apply` reports `unchanged`.

## The host push credential, and what a normal user cannot reach

Pushing uses a separate credential from the cluster pull Secret: the operator runs `docker login` on this
host. Nothing about it lives in this repository, and a normal user cannot inspect it -
`~/.docker/config.json` is not readable and `/var/run/docker.sock` is not reachable without the docker
group - so "is the host logged in?" is answered by attempting the push, not by reading a file. The
cluster side of the same question is in `docs/SECRETS.md`, section "What is on this cluster".

