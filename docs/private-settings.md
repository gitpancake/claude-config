# Private settings

The configuration root defaults to `~/.claude`. [Path overrides](paths.md) also
apply to its `.env`, `.env.local` and private `local/` directory. Keep these files
outside Git. Keep credentials in the existing stores. The installer uses a private
umask for new files. It leaves existing credentials and their modes alone.
If an overlay conflicts with an app edit, the installer reports the key only.

## Lookup order

| Consumer | Order and missing-value behaviour |
|---|---|
| Linear brief script | Nonempty process value, then last assignment in `.env`. No Pi fallback. API operations stop if a required setting is absent. Local lookup needs no key. |
| Buffer | Nonempty process value, then `.env`, then `~/.pi/.env`. Last assignment in the first matching file. The API key is required. An explicit organization wins over the configured ID, then discovery. |
| Granola and LangSmith | Same sources as Buffer, first matching assignment. Granola requires a key. LangSmith requires both key and workspace ID. Project aliases are optional and the endpoint override is process-only. |
| Axiom | Process token, process API token alias, file token, file alias. For each file name check `.env` before Pi, first assignment. Organization ID is required and uses the process first. API base is process-only. |
| Shell skills | Last matching file assignment overrides the same process variable, as in the old sourced files. Missing required names stop the child. Railway and Backblaze read only `.env.local`. Linear ad hoc calls, Name.com, Cohere, Fireworks, Wise and Pinecone read only `.env`. |
| PyPI | Project token before account token, with separate TestPyPI names. For each name, last assignment in the file beats the process. `CLAUDE_ENV_FILE` replaces `.env` when nonempty. A missing token stops publication. Only the variable name is reported. |

Settings are single-line scalar assignments. Optional `export`, surrounding single or double
quotes, and a trailing comment after a space are supported. An empty assignment
masks the same name in a lower-priority file. No substitutions, commands, escapes or
multiline values are evaluated. Malformed selected values stop the lookup. Use literal
values for configuration that previously relied on shell expansion.

## Shell usage

After installation, put each skill's helper definitions and API call in one child
shell. Use the service name from the skill. This example checks presence locally.

```bash
agent-with-settings linear bash -s <<'BASH'
test -n "$LINEAR_API_KEY"
BASH
```

Only the service's named settings are added from disk. The child inherits the
existing process environment. Start with a clean shell if you previously exported
a whole file. Avoid command tracing, environment dumps and printing request headers.
Use the existing PyPI publisher so its checks run before upload. It loads file
credentials after the build and supplies the selected password to Twine.

Unset path overrides to resume using the original files. No migration or rotation
is required. Provider CLI sessions and project-specific credentials remain separate.
