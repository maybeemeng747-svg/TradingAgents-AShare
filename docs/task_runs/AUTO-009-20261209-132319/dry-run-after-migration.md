# 新解析器迁移后对真实池的 dry-run 报告（2026-12-09 19:38）

# AUTO-007 Dependency-Aware Dry-Run Report
- tasks parsed: 346
- done ids: 314

## Claimable tasks (in pick order)
- `UPSTREAM-1208-003` [P2] deps: —
- `UPSTREAM-1208-004` [P2] deps: —
- `UPSTREAM-1208-005` [P3] deps: UPSTREAM-1208-002

## Active tasks blocked by dependencies
- `PLAYBOOK-003` [P1] status=blocked_auto reason=deps_not_satisfied:PLAYBOOK-002 missing=PLAYBOOK-002 auto_release=True
- `PLAYBOOK-004` [P1] status=blocked_auto reason=deps_not_satisfied:PLAYBOOK-002,PLAYBOOK-003 missing=PLAYBOOK-002,PLAYBOOK-003 auto_release=True
- `PLAYBOOK-005` [P2] status=blocked_auto reason=deps_not_satisfied:PLAYBOOK-004 missing=PLAYBOOK-004 auto_release=True
- `PLAYBOOK-006` [P2] status=blocked_auto reason=deps_not_satisfied:PLAYBOOK-004,PLAYBOOK-005 missing=PLAYBOOK-004,PLAYBOOK-005 auto_release=True

## Auto-release candidates (would flip to ready after a dep finishes)
- (none)

## Blocking problems (claim / release would stop)
- (none)

## Metadata-invalid cards
- (none)

## Cards without human_gate (read-only display; not claimable, not usable as a done dependency)
- `E-001`
- `E-002`
- `E-003`
- `E-004`

