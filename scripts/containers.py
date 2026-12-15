#!/usr/bin/env python3
"""Discover the container builds under containers/ and name them from their path.

The naming rule is the whole point of this file, and it is the only place the rule exists.
Both `.github/workflows/build.yml` and a human on the box call this script, so the
name a service gets cannot differ between the two paths.

  service   = a directory under containers/ that holds a Dockerfile or Containerfile,
              named by its path under containers/ (e.g. "minecraft/smp")
  package   = the service path, joined with dashes                e.g. minecraft-smp
  image     = ghcr.io/<account>/<package>:<tag>
  tags      = the build's short commit SHA, always; "latest" additionally when the build is
              from the default branch
  owner     = $IMAGE_OWNER, else parsed from the origin URL
  repo      = $REPO_SLUG,   else parsed from the origin URL — used only to recognise the old
              prefixed form, which `lint` reports; it is not part of any name anymore

No repository prefix. The account already namespaces a package, and a prefix taken from the
repository's name is a second copy of a fact that changes — this repository was renamed once, and
`mir-registry` still sits in the registry as evidence of the previous naming. So the service path is
the whole name. The consequence is stated rather than hidden: package names are account-wide, so two
repositories of the account must not hold services at the same path. `lint` cannot see the other
repositories, so that half of the rule stays a convention; what it does check is that every manifest
names a package this rule produces — including names in the old prefixed shape, because renaming a
package and forgetting a Deployment is exactly the mistake this change makes easy.

The path is the only source of truth: a per-directory metadata file would be a second copy of
the same fact, and it is the copy that goes stale. Discovery uses `git ls-files`, so an
untracked scratch directory under containers/ is not a service.

Subcommands:
  list                      show every service, its package, and the tags a build would push
  select [--base R --head R]  services whose files changed in a revision range (JSON). An empty
                            --base answers with every service, which is what a run that builds
                            everything passes.
  build [--push] [--push-always] [--sha S --ref REF] SERVICE [SERVICE...]
                            docker build, then publish: a commit tag only if the registry does not
                            have it, and the default-branch tag when this build is new.
                            `--push-always` pushes regardless.
  published [--sha S --ref REF] SERVICE [SERVICE...]
                            what the registry holds for the refs this build would push. A report;
                            it decides nothing and its exit code means nothing.
  lint                      flag any `image:` line in the manifests that does not name a
                            package this convention would produce

Publishing is decided by asking the registry, not by looking at what changed, and the two kinds of
ref get asked different questions.

A **commit tag** is an identity: the registry either has it or has it not. `--push` publishes the ones
it does not have and leaves the ones it has; a registry that fails to answer is treated as "does not
have", because silently dropping a package is the worse mistake. The tag is the short SHA of the
commit that built it, so every commit on the default branch gets a package and re-running a commit
does not push again. A merge commit has its own SHA, so it publishes even when it changed no file --
that is the case a path filter got wrong.

A **default-branch tag** (`latest`) is a pointer, not an identity: there is no "already has this"
answer for it, so it moves when this run's build is new and stays where it is when it is not. Ask it
the identity question and it pins itself to the first image ever pushed -- measured on 2026-12-15,
where `latest` sat at its first digest through two later publishes while new commit tags accumulated
beside it.

Note that two builds of unchanged files are not the same image: the base tag and the `apt-get`
layers both move over time, so an unchanged service still yields a new digest (measured: one
Dockerfile, two commits, `sha256:00637c3a…` and `sha256:d72073bb…`). A digest comparison therefore
cannot replace the per-ref question; it can only avoid exact re-pushes. Tracker item: "compare the
built image digest, not the input hash" stays open, and this measurement is why.

A push can still be forced: `--push-always` skips the question entirely.
"""
import argparse, base64, json, os, re, subprocess, sys, urllib.error, urllib.request

BUILD_BASES = ('Dockerfile', 'Containerfile')
CONTAINERS = 'containers'
LATEST = 'latest'                      # the moving ref, as opposed to a commit tag


def git(*args, check=True):
    r = subprocess.run(['git'] + list(args), capture_output=True, text=True)
    if r.returncode and check:
        sys.exit('git %s: %s' % (' '.join(args), r.stderr.strip()))
    return r.stdout


def slug(text):
    text = re.sub(r'[^a-z0-9]+', '-', text.lower())
    return re.sub(r'-{2,}', '-', text).strip('-')


def remote_account_repo():
    url = git('config', '--get', 'remote.origin.url', check=False).strip()
    m = re.search(r'github\.com[:/]([^/]+)/([^/.]+)', url)
    return (m.group(1), m.group(2)) if m else (None, None)


def naming():
    r_owner, r_repo = remote_account_repo()
    owner = os.environ.get('IMAGE_OWNER') or r_owner
    repo = os.environ.get('REPO_SLUG') or r_repo
    if not owner or not repo:
        sys.exit('cannot determine the ghcr account/repository: set IMAGE_OWNER and REPO_SLUG, '
                 'or point origin at a github.com remote')
    return owner, slug(repo)


def services():
    owner, repo = naming()
    files = [f for f in git('ls-files', '-z', CONTAINERS).split('\0') if f]
    found, taken = [], {}
    for f in files:
        parts = os.path.relpath(f, CONTAINERS).split(os.sep)
        if parts[-1] not in BUILD_BASES:
            continue
        name = '/'.join(parts[:-1])
        package = slug(name)
        if not package:
            sys.exit('%s is not a service: a container file directly under %s/ has no name; put it '
                     'in a named directory' % (f, CONTAINERS))
        if package in taken:
            sys.exit('naming collision: %s and %s both map to %s' % (taken[package], name, package))
        taken[package] = name
        found.append({'service': name or '.', 'dir': os.path.join(CONTAINERS, name) if name else CONTAINERS,
                      'dockerfile': f, 'package': package, 'owner': owner,
                      'context': os.path.dirname(f) or CONTAINERS})
    return sorted(found, key=lambda s: s['service'])


def branch_of(ref):
    if ref:
        return re.sub(r'^refs/(heads|tags)/', '', ref.strip()) or None
    b = git('rev-parse', '--abbrev-ref', 'HEAD', check=False).strip()
    return b if b and b != 'HEAD' else None


def default_branch(explicit):
    if explicit:
        return explicit
    head = git('symbolic-ref', 'refs/remotes/origin/HEAD', check=False).strip()
    if head:
        return re.sub(r'^refs/remotes/origin/', '', head)
    return None


def tags_for(sha, ref, explicit_default):
    """A build always gets its own commit SHA; `latest` moves only on the default branch."""
    tags = []
    short = (sha or git('rev-parse', '--short', 'HEAD', check=False)).strip()[:12]
    if short:
        tags.append(short)
    branch, want = branch_of(ref), default_branch(explicit_default)
    is_default = branch and (branch == want if want else branch in ('master', 'main'))
    if is_default:
        tags.append(LATEST)
    return tags


def changed(base, head):
    if not base or re.fullmatch(r'0+', base):
        return None                                    # new branch / manual run: everything
    ok = subprocess.run(['git', 'merge-base', '--is-ancestor', base, head or 'HEAD'],
                        capture_output=True, text=True).returncode == 0
    rng = ['%s..%s' % (base, head or 'HEAD')] if ok else [head or 'HEAD']
    names = git('diff', '--name-only', *rng).splitlines()
    return [n for n in names if n]


def owning_service(path, svcs):
    best = None
    for s in svcs:
        if path == s['dir'] or path.startswith(s['dir'] + os.sep):
            if best is None or len(s['dir']) > len(best['dir']):
                best = s
    return best


# --- what the registry already holds ---------------------------------------------------------
# `GET /v2/<name>/manifests/<reference>` answers for a tag or a digest, and its 404 body names the
# reason. Measured against this account on 2026-12-15, with the credential the cluster already
# carries and never prints:
#   200 + Docker-Content-Digest ......... the tag exists
#   404 MANIFEST_UNKNOWN ................ no such tag - also what a package holding no tags answers
#   404 for tags/list, NAME_UNKNOWN elsewhere .. the package itself is gone
# Both 404 reasons mean "nothing is published under this ref", which is the publish condition, so
# they are treated alike. A package with no versions still accepts a new push, which is the case
# `minecraft-smp` is in today.
#
# Anything that is not one of those answers is not an answer: it is reported as unknown and the push
# happens anyway. A publish we did not need costs a duplicate tag; a publish skipped on a bad answer
# leaves the default branch with no package, and that is the one nobody notices. The same refs with
# no credential answered 401 and 403 - read as unknown, never as absent - which is why asking with
# no credential cannot clear the publish.
#
# The credential is read from the environment: $GITHUB_TOKEN in Actions, GHCR_TOKEN by hand. Three
# forms are tried in order and the one that answered is printed, because they are not
# interchangeable. Measured with the current pull PAT, `Basic oauth:<PAT>` is the form that mints
# the pull token; an anonymous request is refused on this account's packages; an earlier probe of a
# different PAT saw `Basic oauth:` get 401, so the ladder keeps trying rather than trusting the
# first form. The Actions token is not a PAT, and "does it mint at all" is the question a publish
# failure hinged on, so it is answered from a run rather than assumed: on 2026-12-15 a real Actions
# run minted with `basic-oauth`, and the registry accepted a write with that token
# (`POST <repo>/blobs/uploads/` -> 202). The same form answered for both credentials.
#
# The first entry in MANIFEST_TYPES is load-bearing, and the four are not interchangeable. The image
# this repository pushes is an OCI **index** -- a one-element one, for a single platform -- and
# measured against a tag that was published at that moment: accepting `oci.image.index` answers 200;
# accepting only `docker.manifest.list.v2` answers 404; accepting only the two single-image types
# answers 404; sending no Accept header at all answers 404. So a hand-written curl can report a
# published image as missing while this script reports it present with its digest. When the two
# disagree, believe the script and check the headers, not the registry.
MANIFEST_TYPES = ','.join([
    'application/vnd.oci.image.index.v1+json',
    'application/vnd.oci.image.manifest.v1+json',
    'application/vnd.docker.distribution.manifest.v2+json',
    'application/vnd.docker.distribution.manifest.list.v2+json',
])
ABSENT_CODES = ('NAME_UNKNOWN', 'MANIFEST_UNKNOWN')


def ci(msg):
    """Fold a header mapping to a lower-case dict: urllib's own mapping is case-insensitive and a
    plain dict is not, and the only thing in it we want (Docker-Content-Digest) is easy to miss."""
    return {k.lower(): v for k, v in (msg or {}).items()}


def get_url(url, headers=None, timeout=20):
    """GET, and hand back (status, body, headers). Status None means a transport failure."""
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.getcode(), r.read(), ci(r.headers)
    except urllib.error.HTTPError as e:                  # a real response: 404 and friends
        return e.code, e.read() or b'', ci(e.headers)
    except Exception as exc:                             # DNS, TLS, timeout: not an answer
        return None, str(exc).encode(), {}


def mint_token(repo, scope, secret):
    """One scope set, asked of the token endpoint: (token or None, which form answered, the scope
    that was granted, or why nothing was).

    The response echoes the scope it actually granted. That echo is the only place this answer is
    written down anywhere: a credential that may pull is not necessarily a credential that may push,
    and a 404 from a manifest says nothing about the difference. The forms are tried in the order
    measured here, with the username form last because it is the form `docker login` uses, so a
    working run keeps using the form that already works for it.
    """
    url = 'https://ghcr.io/token?service=ghcr.io&scope=repository:%s:%s' % (repo, scope)
    forms = []
    if secret:
        basic = base64.b64encode(b'oauth:' + secret.encode()).decode()
        forms.append(('basic-oauth', 'Basic ' + basic))
        forms.append(('bearer-raw', 'Bearer ' + secret))
        user = os.environ.get('GHCR_USER') or os.environ.get('GITHUB_ACTOR')
        if user:
            pair = base64.b64encode(('%s:%s' % (user, secret)).encode()).decode()
            forms.append(('basic-user', 'Basic ' + pair))
    forms.append(('anonymous', None))
    tried = []
    for how, hdr in forms:
        code, body, _ = get_url(url, {'Authorization': hdr} if hdr else None)
        if code == 200:
            data = json.loads(body or b'{}')
            if data.get('token'):
                return data['token'], how, data.get('scope') or 'the endpoint echoed no scope'
            tried.append('%s returned no token' % how)
        else:
            tried.append('%s: %s' % (how, code if code else 'unreachable'))
    return None, 'none', '; '.join(tried)


def pull_token(repo, secret):
    """A pull-scoped token for one repository: (token or None, which form answered, detail)."""
    tok, how, granted = mint_token(repo, 'pull', secret)
    if tok:
        return tok, how, 'minted %s' % granted
    return None, 'none', granted


def post_url(url, headers=None, timeout=20):
    """POST with an empty body, and hand back (status, body, headers).

    `POST <repo>/blobs/uploads/` is the first write a push attempts. Asked on its own it says
    whether the registry refuses writes at all, and its error body names the reason. A session that
    is never completed creates no blob, no tag and no version.
    """
    req = urllib.request.Request(url, data=b'', method='POST', headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.getcode(), r.read(), ci(r.headers)
    except urllib.error.HTTPError as e:                  # a real response: 401/403 and friends
        return e.code, e.read() or b'', ci(e.headers)
    except Exception as exc:                             # DNS, TLS, timeout: not an answer
        return None, str(exc).encode(), {}


def ref_state(repo, tag, secret=None):
    """One tag, asked of the registry: (present | absent | unknown, what makes it that)."""
    tok, how, detail = pull_token(repo, secret)
    headers = {'Accept': MANIFEST_TYPES}
    if tok:
        headers['Authorization'] = 'Bearer ' + tok
    code, body, hdrs = get_url('https://ghcr.io/v2/%s/manifests/%s' % (repo, tag), headers)
    if code == 200:
        digest = hdrs.get('docker-content-digest') or '?'
        return 'present', 'digest %s (credential: %s)' % (digest, how)
    if code == 404:
        reason = ''
        try:
            errs = json.loads(body or b'{}').get('errors') or []
            reason = errs[0].get('code') or '' if errs else ''
        except Exception:
            pass
        if reason in ABSENT_CODES or not reason:
            return 'absent', '%s (credential: %s)' % (reason or 'a 404 with no reason given', how)
        return 'unknown', 'HTTP 404 %s' % reason
    if code == 401:
        return 'unknown', 'no pull credential worked (%s)' % detail
    if code is None:
        return 'unknown', 'registry unreachable: %s' % body.decode(errors='replace')[:120]
    return 'unknown', 'HTTP %s' % code


def pull_secret():
    """The credential to ask with, if the environment carries one."""
    return os.environ.get('GITHUB_TOKEN') or os.environ.get('GHCR_TOKEN')


def targets_for(s, tags):
    """(repo, tag, ref) for everything a build of this service would publish."""
    repo = '%s/%s' % (s['owner'], s['package'])
    return [(repo, t, 'ghcr.io/%s:%s' % (repo, t)) for t in tags]


def cmd_published(a):
    """Report what the registry holds for the refs this build would push. Decides nothing."""
    svcs = {s['service']: s for s in services()}
    tags = tags_for(a.sha, a.ref, a.default_branch) or ['<no-commit-derived>']
    secret = pull_secret()
    for name in a.services:
        if name not in svcs:
            sys.exit('not a service under %s/: %s (see `list`)' % (CONTAINERS, name))
        for repo, tag, ref in targets_for(svcs[name], tags):
            state, detail = ref_state(repo, tag, secret)
            print('%-58s %-8s %s' % (ref, state.upper(), detail))
    return 0


def cmd_probe(a):
    """Ask the registry what this credential is allowed to do, and let it answer in its own words.
    Decides nothing, writes nothing.

    Three questions, kept apart because a run that can read is not a run that can write, and the
    failure mode we are chasing answers only `denied`:

      * can this credential even see the repository, and what tags does it hold;
      * does the token endpoint grant `pull`, and separately `pull,push` — the granted scope comes
        back in the response, which is the only place that distinction exists;
      * does the registry accept the first write a push makes, and if not, in what words.
    """
    svcs = {s['service']: s for s in services()}
    secret = pull_secret()
    print('credential: %s'
          % ('from the environment, %d characters, not printed' % len(secret) if secret
             else 'none in the environment: the endpoint will only be asked anonymously'))
    for name in a.services:
        if name not in svcs:
            sys.exit('not a service under %s/: %s (see `list`)' % (CONTAINERS, name))
        repo = '%s/%s' % (svcs[name]['owner'], svcs[name]['package'])
        print('%s -> ghcr.io/%s' % (name, repo))
        for scope in ('pull', 'pull,push'):
            tok, how, granted = mint_token(repo, scope, secret)
            if not tok:
                print('  asked "%s": no token (%s: %s)' % (scope, how, granted))
                continue
            print('  asked "%s": %s answered, granted "%s" (token not printed)'
                  % (scope, how, granted))
            if scope == 'pull':
                code, body, _ = get_url('https://ghcr.io/v2/%s/tags/list' % repo,
                                        {'Authorization': 'Bearer ' + tok})
            else:
                code, body, _ = post_url('https://ghcr.io/v2/%s/blobs/uploads/' % repo,
                                         {'Authorization': 'Bearer ' + tok})
            what = 'tags: ' if scope == 'pull' else 'the first write of a push, blobs/uploads/: '
            print('    %sHTTP %s %s' % (what, code if code else 'unreachable',
                                        (body or b'')[:200].decode(errors='replace')
                                        .replace('\n', ' ')))
    return 0


def cmd_select(a):
    svcs = services()
    names = changed(a.base, a.head)
    if names is None:
        picked = svcs
    else:
        picked, seen = [], set()
        for n in names:
            s = owning_service(n, svcs)
            if s and s['service'] not in seen:
                seen.add(s['service']); picked.append(s)
    if a.json:
        print(json.dumps([s['service'] for s in picked]))
    else:
        for s in picked:
            print('%-24s %s' % (s['service'], s['package']))


def cmd_list(a):
    svcs = services()
    tags = tags_for(a.sha, a.ref, a.default_branch)
    for s in svcs:
        print('%-24s -> ghcr.io/%s/%s:%s' % (s['service'], s['owner'], s['package'],
                                             ' :'.join(tags) or '?'))
        print('%-24s    context=%s dockerfile=%s' % ('', s['context'], s['dockerfile']))
    if not svcs:
        print('no service directories found under %s/ (a service = a tracked Dockerfile)' % CONTAINERS)


def plan_pushes(targets, a, secret):
    """What to do with each ref this build produced, as (ref, 'push'|'skip', reason).

    Two questions, because there are two kinds of ref. A commit tag is an identity, so the registry
    either has it or does not; `unknown` is read as "does not have", since a registry that will not
    answer must not silently cost a package. A default-branch tag is a pointer: it has no "already
    has this" answer, so it moves when this run's build is new, and stays put when this run only
    rebuilt something the registry already has.
    """
    out, new_build = [], False
    for repo, tag, ref in targets:
        if tag == LATEST:
            continue
        if not a.push:
            out.append((ref, 'skip', 'not a publish for this event'))
            continue
        if a.push_always:
            out.append((ref, 'push', 'forced by --push-always, the registry is not asked'))
            new_build = True
            continue
        state, detail = ref_state(repo, tag, secret)
        if state == 'present':
            out.append((ref, 'skip', 'already published (%s)' % detail))
        else:
            out.append((ref, 'push', detail + ('' if state != 'unknown' else
                                              '; the registry did not answer, publishing anyway')))
            new_build = True
    for repo, tag, ref in targets:
        if tag != LATEST:
            continue
        if not a.push:
            out.append((ref, 'skip', 'not a publish for this event'))
        elif new_build:
            _, detail = ref_state(repo, tag, secret)
            out.append((ref, 'push', 'this build is new; the tag points to %s today' % detail))
        else:
            out.append((ref, 'skip', 'this build is already published; the moving tag stays where it is'))
    return out


def cmd_build(a):
    svcs = {s['service']: s for s in services()}
    tags = tags_for(a.sha, a.ref, a.default_branch)
    missing = [s for s in a.services if s not in svcs]
    if missing:
        sys.exit('not a service under %s/: %s (see `list`)' % (CONTAINERS, ', '.join(missing)))
    if not tags:
        sys.exit('no tags could be derived; pass --sha, or run inside a git checkout')
    if a.push_always:
        a.push = True                       # --push-always is a push that declines to ask
    secret = pull_secret()
    for name in a.services:
        s = svcs[name]
        targets = targets_for(s, tags)
        build = ['docker', 'build', '-f', s['dockerfile']]
        for _, _, ref in targets:
            build += ['-t', ref]
        build += [s['context']]
        print(' '.join(build))
        # asked before the build even in a dry run: it is a read, and a plan is only worth
        # reading if it also names the push the registry would veto
        plan = plan_pushes(targets, a, secret)
        if a.dry_run:
            for ref, verb, why in plan:
                print('%-4s %s: %s' % ('PUSH' if verb == 'push' else 'SKIP', ref, why))
            continue
        subprocess.run(build, check=True)
        for ref, verb, why in plan:
            if verb == 'skip':
                print('skip %s: %s' % (ref, why))
                continue
            print('docker push %s (%s)' % (ref, why))
            subprocess.run(['docker', 'push', ref], check=True)


def cmd_lint(a):
    """Flag name drift this repo can be wrong about.

    Two checks, both about facts that live inside this repository:
      A service directory whose docker-compose.yml names an image other than the one the rule
        derives - the compose file and the build are the same thing and must agree.
      A manifest that names a `<repo-slug>-*` ghcr package no service produces - that is a
        rename or a typo in a name this repo owns.
    ghcr images under the same account that come from other repositories (the bot, the site) are
    reported as "not built here" and are not drift: this file cannot know their names.
    """
    owner, repo = naming()
    svcs = services()
    ours = {s['package'] for s in svcs}
    consumed = set()
    hits, drift, foreign = 0, [], []

    for f in [x for x in git('ls-files', CONTAINERS).split('\n') if x]:
        if os.path.basename(f) not in ('docker-compose.yml', 'compose.yml', 'compose.yaml'):
            continue
        want = [s for s in svcs if os.path.dirname(f) == s['context']]
        for i, line in enumerate(open(f, encoding='utf-8', errors='replace'), 1):
            m = re.search(r'^\s*image:\s*(\S+)', line)
            if not m or not want:
                continue
            want_ref = 'ghcr.io/%s/%s' % (owner, want[0]['package'])
            if m.group(1).split(':')[0] != want_ref:
                drift.append('%s:%d composes %s; the rule derives %s' % (f, i, m.group(1), want_ref))

    for f in [x for x in git('ls-files', 'definitions', 'deploy').split('\n') if x]:
        for i, line in enumerate(open(f, encoding='utf-8', errors='replace'), 1):
            m = re.search(r'^\s*image:\s*(\S+)', line)
            if not m:
                continue
            hits += 1
            mm = re.match(r'ghcr\.io/([^/]+)/([^:@/]+)', m.group(1))
            if not mm:
                continue
            acc, pkg = mm.groups()
            if pkg in ours:
                consumed.add(pkg)
            elif (acc == owner and repo and pkg.startswith(repo + '-')
                  and pkg[len(repo) + 1:] in ours):
                drift.append('%s:%d names ghcr.io/%s/%s, the prefixed form this rule stopped '
                             'producing on 2026-12-15; the package is ghcr.io/%s/%s'
                             % (f, i, acc, pkg, owner, pkg[len(repo) + 1:]))
            elif acc == owner and repo and pkg.startswith(repo + '-'):
                foreign.append('%s:%d -> ghcr.io/%s/%s (a prefixed name; this repository no longer '
                               'puts its repository name in package names)' % (f, i, acc, pkg))
            elif acc == owner:
                foreign.append('%s:%d -> ghcr.io/%s/%s (built elsewhere)' % (f, i, acc, pkg))

    plural = lambda n: '' if n == 1 else 's'
    print('%d `image:` lines read across %d tracked manifests; %d service%s discovered'
          % (hits, len([x for x in git('ls-files', 'definitions', 'deploy').split('\n') if x]), len(svcs), plural(len(svcs))))
    for d in drift:
        print('  DRIFT %s' % d)
    for x in foreign:
        print('  note %s' % x)
    unused = sorted(ours - consumed)
    for p in unused:
        print('  note no manifest in this repo names ghcr.io/%s/%s yet' % (owner, p))
    if not drift:
        print('  no naming drift')
    return 1 if drift else 0


def main():
    # the build identity options are accepted after the subcommand, so a command line reads
    # left to right: `build --push --sha ... --ref ... minecraft/smp`
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--json', action='store_true', help='machine-readable output where supported')
    common.add_argument('--sha', help='commit this build is for (Actions: GITHUB_SHA)')
    common.add_argument('--ref', help='git ref of the build (Actions: GITHUB_REF)')
    common.add_argument('--default-branch', default=os.environ.get('DEFAULT_BRANCH'))

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)

    sub.add_parser('list', parents=[common])
    s = sub.add_parser('select', parents=[common]); s.add_argument('--base'); s.add_argument('--head')
    b = sub.add_parser('build', parents=[common])
    b.add_argument('services', nargs='+')
    b.add_argument('--push', action='store_true', help='publish refs the registry does not have')
    b.add_argument('--push-always', action='store_true',
                   help='push without asking the registry (implies --push)')
    b.add_argument('--dry-run', action='store_true')
    q = sub.add_parser('published', parents=[common])
    q.add_argument('services', nargs='+')
    r = sub.add_parser('probe', parents=[common])
    r.add_argument('services', nargs='+')
    sub.add_parser('lint', parents=[common])

    a = p.parse_args()
    rc = {'list': cmd_list, 'select': cmd_select, 'build': cmd_build, 'published': cmd_published,
          'probe': cmd_probe, 'lint': cmd_lint}[a.cmd](a)
    sys.exit(rc or 0)


if __name__ == '__main__':
    main()
