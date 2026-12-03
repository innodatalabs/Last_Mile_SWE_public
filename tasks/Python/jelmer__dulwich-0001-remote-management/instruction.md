## Role

You are a senior Python engineer working in the `jelmer/dulwich` repository (a pure-Python implementation of Git), checked out at `/app` and pinned to its base commit. Implement the feature described below in the source. Your edited working tree at `/app` is what gets graded.

## Task

Complete `git remote` management in dulwich's porcelain layer and command line. Today `porcelain.remote_add` only writes `remote.<name>.url`, `porcelain.remote_remove` only deletes the `[remote "<name>"]` config section, and `dulwich remote` has only the `add` subcommand. Provide `git remote` for the repository in the current directory: listing the remotes (`remote`, `remote -v`), `add` (with `-t`, `-m`, `--tags`, `--no-tags` and `--mirror`), `rename`, `remove`, `set-url`, `get-url`, `set-head` (including `-a`), `set-branches` and `prune`. `set-head -a` and `prune` ask the remote for its refs; the remote is reached through its URL, which for this task is the path of a local repository. `show` and `update` are not part of the task. Each operation must leave the repository in the state the corresponding git command leaves it in. A real `git` (2.47) is installed in the container and is the reference.

## Requirements (observable behavior)

An operation is correct when the repository it leaves behind is the one git leaves behind: the same settings in the repository configuration (`remote.*`, `branch.*`, `url.*`), the same refs (loose and in `packed-refs`, including symbolic refs) and the same reflog entries (messages and object ids; timestamps and committer are not compared), for any repository git works on. Functions that return something return what git prints: `get-url` the URLs, `prune` the names of the refs it pruned (or would prune with `--dry-run`, which changes nothing), `set-head -a` the branch it chose, the listing its lines. URLs are the ones git uses, with `url.<base>.insteadOf` and `pushInsteadOf` applied as git applies them, including for the URL a remote is reached through.

Repository kinds: the repository may be bare, a linked worktree, reached through a `.git` file that names a separate git directory, a SHA-256 repository, or a reftable repository (its reflogs are not compared). A function may also be given a repository object that has no files, `dulwich.repo.MemoryRepo`; there the configuration is the object's own, and the configuration and refs are compared.

Where a remote is configured: in any file git reads. That is the repository's configuration file, the files it includes (`include.path`, `includeIf`), the per-worktree configuration (`extensions.worktreeConfig`), the user's configuration (`~/.gitconfig` or the XDG file), the system configuration (`GIT_CONFIG_SYSTEM`), and `GIT_CONFIG_COUNT` environment variables. Reading and changing such remotes, and which file a change is written to, is as git does it.

Locks: when another process holds a lock that git would take (the repository's configuration file, `packed-refs`, or a ref that is about to change), git refuses. dulwich then raises `porcelain.Error`, and the repository is left as git leaves it, including whatever git had already changed before it stopped.

When git refuses an operation, dulwich raises an exception and leaves the repository as git leaves it after refusing. An unknown remote raises `KeyError`, from every function including the existing `remote_remove`. A name that is already a configured remote raises `porcelain.RemoteExists` from `remote_add` and `remote_rename`. Every other refusal (an invalid remote name, a URL pattern that matches nothing or too much, conflicting `add` options, a remote HEAD that cannot be determined, a remote that cannot be reached, a locked file, and so on) raises `porcelain.Error`. `old_url`, and `url` when `delete=True`, are regular expressions applied with `re.search`. Every function takes the repository as a path, an open `Repo` or a `MemoryRepo`, and remote names, URLs and branch names as `str` or `bytes`.

On the command line each subcommand does what the porcelain function of the same name does for the repository in the current directory. Where git prints something, the command prints the same lines to standard output (for `prune` the `Pruning`, `URL:` and ` * [pruned]` or ` * [would prune]` lines):

- `add [--tags | --no-tags] [--mirror[=fetch|push]] [-t BRANCH]... [-m MASTER] NAME URL`
- `rename OLD NEW`
- `remove NAME` (alias `rm`)
- `set-url [--push] [--add | --delete] NAME URL [OLDURL]`
- `get-url [--push] [--all] NAME`
- `set-head NAME BRANCH`, `set-head -d NAME`, and `set-head -a NAME` (`--auto`)
- `set-branches [--add] NAME BRANCH...`
- `prune [-n | --dry-run] NAME`
- `dulwich remote` and `dulwich remote -v` (`--verbose`)

Not specified, and not compared: exit codes and message texts, warnings about dangling symbolic refs, the order of settings of different names inside the configuration, `rename` with equal old and new names, `set-head -d` for a remote that has no `HEAD`, the reflog of a deleted `HEAD`, `get-url --push` and `remote -v` for a remote with several URLs and no `pushurl` where only some URLs match a `pushInsteadOf` rule, `set-url` patterns when `insteadOf` rules rewrite the URLs they are matched against, remotes whose configuration section header is not written in lower case, remotes whose names nest inside each other (`team` next to `team/up`), `add -f`, remotes without any URL, a remote whose HEAD points at an unborn branch, `prune` for a remote with a fetch mirror refspec or negative refspecs, `set-head` for a remote that is configured only outside the repository's own configuration, a lock on the ref that a `rename` would create, and the reflogs of reftable and in-memory repositories.

## Interface

```python
# dulwich.porcelain. repo = path, Repo or MemoryRepo; names/urls/branches accept str or bytes
remote_add(repo, name, url, track: Sequence[str|bytes] | None = None, master: str|bytes | None = None,
           tags: bool | None = None, mirror: str | None = None) -> None
remote_rename(repo, old: str|bytes, new: str|bytes) -> None
remote_remove(repo, name: str|bytes) -> None
remote_set_url(repo, name, url, old_url: str|bytes | None = None, push: bool = False, add: bool = False, delete: bool = False) -> None
remote_get_url(repo, name, push: bool = False, all: bool = False) -> list[bytes]
remote_set_head(repo, name, branch: str|bytes | None = None, delete: bool = False, auto: bool = False) -> bytes | None
remote_set_branches(repo, name, branches: Sequence[str|bytes], add: bool = False) -> None
remote_prune(repo, name, dry_run: bool = False) -> list[bytes]
remote_list(repo, verbose: bool = False) -> list[bytes]
```

- `remote_add`: `track` and `master` are `-t` and `-m`; `tags=True` is `--tags`, `tags=False` is `--no-tags`; `mirror` is `"fetch"`, `"push"` or `"both"` (`--mirror` given without a value).
- `remote_get_url` returns the first URL, or all of them with `all=True`.
- `remote_set_head`: `branch=`, `delete=True` and `auto=True` are `set-head NAME BRANCH`, `-d` and `-a`. It returns the branch HEAD now points at (the `BRANCH` of git's `NAME/HEAD set to BRANCH`), and `None` after `delete=True`.
- `remote_prune` returns the names git prints on its ` * [pruned] NAME` lines (the ref name without `refs/remotes/`, any other ref in full), in the order git prints them.
- `remote_list` returns the lines `git remote` (`git remote -v` with `verbose=True`) prints, without line endings.
- Errors: `KeyError` for an unknown remote (every function), `porcelain.RemoteExists` (`remote_add`, `remote_rename`), `porcelain.Error` for every other refusal. The command line is `dulwich remote` as listed under Requirements.

## Constraints

- New source files must carry dulwich's standard SPDX licence preamble, and `os.environ` may only be used in `dulwich/porcelain/` and `dulwich/cli.py` (the repository's source-compliance checks enforce both).
- Do not modify existing tests. The solution must work offline.

## What is graded
Your implementation in `/app` is graded by a held-out test suite that exercises the behavior above.
Existing tests must keep passing (no regressions). Do not read the network. Do not modify the tests.
