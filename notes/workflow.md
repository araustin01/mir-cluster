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

- `apply` rewrites **every** object a file declares, not only what changed. That is why no `kind:
  Secret` object is declared in a tracked manifest.
- A `--dry-run=server` over a directory reports `namespaces "<ns>" not found` for every object in a
  namespace that does not exist yet, because a dry run does not persist the namespace. Use
  `--dry-run=client` first; the server dry run is only meaningful after the namespace exists. Measured
  2026-12-13, and it invalidated a validation step that used to be written in the ES-034 runbook.
- A `create`-ed `ClusterRole` needs delete + recreate to change its rules; `apply` reports `unchanged`.

## Commit identity

An author email is an account pointer, not a label: `araustin@users.noreply.github.com` belongs to
**Russell Austin's** GitHub account (`araustin`), not this one, so commits carrying it put a stranger in
the repository's contributor list. Measured 2026-12-15: three commits at 03:55 were authored and
committed as `araustin01 <araustin@users.noreply.github.com>`, and GitHub's contributor graph named
that account. The address differs from the correct noreply form by dropping the `01`.

Census of `master` before the fix: 45 `Alex <araustincs@gmail.com>`, 5
`Alex <72994707+araustin01@users.noreply.github.com>`, 3 `araustin01 <araustin@…noreply…>`, 1
`araustin01 <araustin01@users.noreply.github.com>` (a GitHub web-editor commit). After: no commit
carries the `araustin` address. Both client configs were checked and are correct (`git config
--show-origin` on the Mac and on this box), so the bad identity came from a config this user cannot
read - root's, from a root-run git, the same thing that left root-owned `.git/objects/` directories.
**That half is inferred; the identity strings and the config files are measured.**

Prevention, strongest first, all installed in this checkout:

- `.git/config` pins the identity and sets `user.useConfigOnly true`, so git refuses rather than
  guessing. Repository config wins over any user's `~/.gitconfig`, including root's.
- `.git/hooks/pre-commit` refuses any committer email outside
  `araustincs@gmail.com` / the `araustin01` noreply forms / GitHub's bots, and prints the fix.
  Tested: blocks the bad address and a stranger's, allows the configured one, and refused a real
  `--allow-empty` commit. Hooks are not copied by clone, so the versioned copy is
  `scripts/git-hooks/pre-commit`; install it with
  `install -m 755 scripts/git-hooks/pre-commit .git/hooks/pre-commit` (a fresh clone needs this once).
- Escape hatch when a commit is deliberate: `git commit --no-verify`.

Repairing a bad identity needs a rewrite, and a rewrite moves every SHA after the first bad commit:

```bash
git merge-base --is-ancestor <first-bad> master        # gate: is it on this branch at all
FILTER_BRANCH_SQUELCH_WARNING=1 git filter-branch -f --env-filter '
if [ "$GIT_AUTHOR_EMAIL" = "araustin@users.noreply.github.com" ]; then
  export GIT_AUTHOR_NAME="Alex"; export GIT_AUTHOR_EMAIL="araustincs@gmail.com"
fi' <first-bad>^..master
git diff refs/original/refs/heads/master master        # must print nothing: trees unchanged
git log master --format='%an <%ae>' | sort | uniq -c  # the census, again
git push --force-with-lease origin master              # rewrites the branch on GitHub
```

`filter-branch` leaves the old tip at `refs/original/refs/heads/master`; drop it with
`git update-ref -d` once verified. Two consequences worth knowing: any CI run triggered by the
force-push builds from a SHA that never existed before, and container tags already published under the
**old** SHAs (`e7685098f637`, `b13293aaf6e3`) now name commits that no longer exist - they are
versions of a moving identity, which is exactly why `latest` is the pointer and `<sha>` tags are
disposable (#27).

