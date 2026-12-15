---
name: pypi
description: 'Publish Python packages to PyPI or TestPyPI with project-scoped API tokens — build, check, upload, verify the release is live. Trigger: "pypi"/publish to pypi/upload the wheel/twine/release the package/pip install shows the old version/PYPI_TOKEN/pypi- token/testpypi.'
---

# PyPI

Publishing goes through one script, `~/.claude/scripts/pypi-publish.sh`. It
builds with `pipx run build`, checks and uploads with `pipx run twine`, and
needs nothing installed but `pipx`.

**An upload cannot be undone.** A version number can be used once, for ever.
Deleting a release does not free the number, and a file cannot be replaced.
Run `check`, show the human the project, version and index, and get a yes in
that turn before `upload`.

## Credentials

Tokens live in `~/.claude/.env`. The script reads that file itself.

| Variable | Scope |
| --- | --- |
| `PYPI_TOKEN_<PROJECT>` | One project. Preferred. |
| `PYPI_TOKEN` | The whole account. Used only when no project token is set. |
| `TESTPYPI_TOKEN_<PROJECT>`, `TESTPYPI_TOKEN` | The same two, for TestPyPI. |

`<PROJECT>` is the project name in upper case with every other character
turned into `_`: `my-package` reads `PYPI_TOKEN_MY_PACKAGE`. Ask the script
instead of working it out:

```bash
~/.claude/scripts/pypi-publish.sh token-var my-package      # the name to save a new token under
~/.claude/scripts/pypi-publish.sh which-token my-package    # the name it would use right now
```

Rules for tokens:

- Save a new token under its project name, never as `PYPI_TOKEN`, unless the
  human says it is account-wide. A project token used for another project
  fails with `403`.
- The username is always `__token__`. The script sets it.
- A project-scoped token cannot create a project. The first upload of a new
  name needs an account-wide token; make a scoped one straight after and
  delete the wide one.
- PyPI and TestPyPI are separate sites with separate accounts and tokens.
- Never echo a token, never pass it as an argument, never write it into a
  repo. The script hands it to twine through `TWINE_PASSWORD`.

Which projects have tokens, and who owns them, is in `~/.claude/local/pypi.md`
when that file exists.

## Publish

```bash
~/.claude/scripts/pypi-publish.sh check  --repo <dir>    # build, twine check, print the plan. Uploads nothing.
~/.claude/scripts/pypi-publish.sh upload --repo <dir>    # the same, then upload and wait until it is live
```

`check` prints the project, version, index, the token variable it chose and
the files. It fails if that version is already on the index.

`upload` also refuses unless the working tree is clean and `HEAD` is tagged
`v<version>`, so what goes to PyPI is what was released. Check out the tag
first:

```bash
git -C <dir> fetch --tags && git -C <dir> switch --detach v1.2.3
```

`--allow-untagged` skips the tag rule. `--test-index` targets TestPyPI for
either command.

After a successful upload the script polls
`https://pypi.org/pypi/<project>/<version>/json` and prints `published:` once
it answers. Then read the project page once: PyPI renders the README there.

## Gotchas

- **The README is the project page, and PyPI cannot resolve relative paths.**
  A relative image shows broken and a relative link goes nowhere. Use
  `https://raw.githubusercontent.com/<owner>/<repo>/main/<path>` for images and
  `https://github.com/<owner>/<repo>/blob/main/<path>` for files. Fixing it
  after the fact costs a new version.
- **`403 Forbidden`** is nearly always the wrong token for this project, or a
  project-scoped token on a name that does not exist yet.
- **`400 File already exists`** means the version is taken. Bump it. Do not
  reach for `--skip-existing` to make the error go away.
- **The version comes from the build**, not from a git tag. If the tag and the
  package metadata disagree, the script stops; fix the source and re-tag.
- **`pip install` can lag** a minute or two behind the JSON API because of
  CDN caching. `pip install --no-cache-dir <project>==<version>` settles it.
