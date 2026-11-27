# Pre-Tier-1 baseline (durable copy)

Copy of the pre-Tier-1 code tree used for the flag-off identity checks (originally at the session scratchpad `verify_base`, which a restart can wipe).
- `tree/`: src, settings.js, profiles, package.json. To use it, symlink `node_modules` to `../../../mindcraft-ce/node_modules`.
- `docs_base.json`: command docs, skill docs and sample parses rendered from this tree (flag off).
- `dump_docs.mjs`: `node dump_docs.mjs <repoRoot> <out.json>` renders the same for any tree.
- `pre_build_src.tgz`: the original archive this tree was extracted from.
