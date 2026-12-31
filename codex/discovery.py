"""Local capability metadata only. Never execute configured commands or print their details."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
import tomllib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    from agent_paths import CONFIG
except SystemExit:
    raise SystemExit("Check local agent roots.") from None

# Output names are limited to the public decision table. Count new names privately.
SYNCED = (
    "android-widget-builder", "built-in-browser", "chrome-browser", "computer-use",
    "deep-research", "docs", "docx", "google-workspace", "import-memory",
    "iphone-widget-builder", "morning", "pdf", "pptx", "skill-creator", "xlsx",
)


def load(path):
    if not path.exists():
        return {}
    text = path.read_text()
    return tomllib.loads(text) if path.suffix == ".toml" else json.loads(text)


def flag_counts(flags):
    return {"enabled": sum(v is True for v in flags.values()),
            "disabled": sum(v is False for v in flags.values())}


def plugins(settings, registry, usage):
    flags = settings.get("enabledPlugins", {})
    scopes = Counter()
    cached = {p.resolve() for p in (CONFIG / "plugins/cache").glob("*/*/*") if p.is_dir()}
    registered = set()
    for rows in registry.values():
        for row in rows:
            scope = row.get("scope")
            scopes[scope if scope in ("user", "project", "local") else "other"] += 1
            registered.add(Path(row["installPath"]).resolve())
    return {
        "registered_by_scope": dict(scopes),
        "cached_versions": len(cached),
        "unregistered_cached_versions": len(cached - registered),
        "registered_cached_mcp_manifests": sum((p / ".mcp.json").is_file() for p in cached & registered),
        "global_enabled": sum(value is True for value in flags.values()),
        "global_disabled": sum(value is False for value in flags.values()),
        "enabled_without_registry_entry": sum(v is True and k not in registry for k, v in flags.items()),
        "registered_with_usage_signal": sum(usage.get(k, {}).get("usageCount", 0) > 0 for k in registry),
    }


def skills(home, codex, usage):
    roots = [home / ".agents/skills", codex / "skills", codex / "skills/.system"]
    sources = {}
    for path in (CONFIG / "skills/synced").glob("*/*/SKILL.md"):
        sources.setdefault(path.parent.name, []).append(path)
    results = {}
    for name in SYNCED:
        copies = sources.get(name, [])
        matches = [root / name / "SKILL.md" for root in roots if (root / name / "SKILL.md").is_file()]
        results[name] = {
            "synced": len(copies),
            "codex": len(matches),
            "identical_guides": sum(any(p.read_bytes() == q.read_bytes() for q in matches) for p in copies),
            "usage_signal": usage.get(name, {}).get("usageCount", 0) > 0,
        }
    return {"by_name": results, "unclassified_names": len(sources.keys() - set(SYNCED))}


def inventory(project):
    home = Path.home()
    codex = Path(os.environ.get("CODEX_HOME") or home / ".codex")
    claude = load(home / ".claude.json")
    native = load(codex / "config.toml")
    projects = claude.get("projects", {})
    servers = claude.get("mcpServers", {})
    target = native.get("mcp_servers", {})
    registry = load(CONFIG / "plugins/installed_plugins.json").get("plugins", {})
    result = {
        "claude_plugins": plugins(load(CONFIG / "settings.json"), registry, claude.get("pluginUsage", {})),
        "codex_plugin_flags": flag_counts({k: v.get("enabled") for k, v in native.get("plugins", {}).items()}),
        "synced_skills": skills(home, codex, claude.get("skillUsage", {})),
        "mcp": {
            "claude_global": len(servers),
            "codex_global": len(target),
            "matching_global_launchers": sum(
                bool(c.get("command")) and c.get("command") == target.get(k, {}).get("command")
                and c.get("args", []) == target[k].get("args", []) for k, c in servers.items()
            ),
            "claude_project_entries": sum(len(p.get("mcpServers", {})) for p in projects.values()),
            "claude_project_disabled": sum(k in p.get("disabledMcpServers", []) for p in projects.values()
                                           for k in p.get("mcpServers", {})),
            "claude_lane": len(load(CONFIG / "mcp.lane.json").get("mcpServers", {})),
        },
    }
    if project:
        settings = load(project / ".claude/settings.json").get("enabledPlugins", {})
        local = load(project / ".claude/settings.local.json").get("enabledPlugins", {})
        result["project"] = {
            "plugin_flags": flag_counts(settings),
            "local_plugin_flags": flag_counts(local),
            "global_client_registrations": len(projects.get(str(project.resolve()), {}).get("mcpServers", {})),
            "mcp_manifest_entries": len(load(project / ".mcp.json").get("mcpServers", {})),
            "codex_mcp_entries": len(load(project / ".codex/config.toml").get("mcp_servers", {})),
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, help="also count registrations for one trusted directory")
    args = parser.parse_args()
    try:
        if args.project and not args.project.is_dir():
            raise ValueError
        print(json.dumps(inventory(args.project), indent=2, sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError):
        raise SystemExit("Inventory incomplete. Check local metadata and permissions.") from None
