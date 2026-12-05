"""One-screen shareable ASCII scorecard combining audit + Turn-1 X-ray findings."""

from __future__ import annotations

from typing import Any, Dict, List

from .utils import format_num


def render_bar(pct: float, width: int = 18) -> str:
    """Render a compact Unicode block bar for a percentage (clamped 0..100)."""
    clamped = max(0.0, min(100.0, float(pct)))
    filled = int(round((clamped / 100.0) * width))
    return ("█" * filled) + ("░" * (width - filled))


def _fmt_compact(n: int) -> str:
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.2f}B"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 10_000:
        return f"{n / 1_000:.1f}K"
    return f"{n:,}"


def _box_line(text: str, inner_width: int = 72) -> str:
    if len(text) > inner_width:
        text = text[: inner_width - 3] + "..."
    return f"│ {text.ljust(inner_width)} │"


def format_scorecard(audit_data: Dict[str, Any], xray_data: Dict[str, Any]) -> str:
    """Render a compact, screenshot-friendly ASCII scorecard for `context-hygiene scan`."""
    w = 72
    since = str(audit_data.get("since") or xray_data.get("since") or "")[:10]
    grand_tot = int(audit_data.get("grand_total") or 0)
    grand_cr = int(audit_data.get("grand_cache_read") or 0)
    grand_out = int(audit_data.get("grand_output") or 0)
    cr_pct = float(audit_data.get("grand_cache_read_pct") or 0.0)

    tools = audit_data.get("tools") or {}
    cc = tools.get("claude_code") or {}
    cx = tools.get("codex") or {}
    ag = tools.get("antigravity") or {}

    cs = xray_data.get("claude_skills") or {}
    ca = xray_data.get("claude_agents") or {}
    lt = xray_data.get("latest_turn1") or {}
    rec = xray_data.get("recommendations") or {}
    unused_mcp = xray_data.get("unused_mcp_connectors") or []
    codex_remote = xray_data.get("codex_remote_plugins") or []
    top_mem = xray_data.get("top_memory_md") or []

    lines: List[str] = [
        "╭" + "─" * (w + 2) + "╮",
        _box_line(f"CONTEXT HYGIENE SCAN (since {since}) — Zero Model Downgrade", w),
        "├" + "─" * (w + 2) + "┤",
        _box_line(f"Total: {_fmt_compact(grand_tot)} ({grand_tot:,}) | Cache Read: {cr_pct:.1f}% | Out: {_fmt_compact(grand_out)}", w),
    ]

    agent_parts = []
    if cc.get("available"):
        agent_parts.append(f"Claude {_fmt_compact(int(cc.get('total_tokens') or 0))}")
    if cx.get("available"):
        agent_parts.append(f"Codex {_fmt_compact(int(cx.get('total_tokens') or 0))}")
    if ag.get("available"):
        agent_parts.append(f"agy {_fmt_compact(int(ag.get('total_tokens') or 0))}")
    if agent_parts:
        lines.append(_box_line("Agents: " + " | ".join(agent_parts), w))

    lines.append("├" + "─" * (w + 2) + "┤")

    # Driver 1: O(N^2) long sessions
    long_cnt = int(cc.get("long_sessions_251plus") or 0)
    long_pct = float(cc.get("long_sessions_cache_read_pct") or 0.0)
    long_cr = int(cc.get("long_sessions_cache_read") or 0)
    lines.append(_box_line("WASTE DRIVER 1: O(N^2) Ultra-Long Sessions (251+ calls)", w))
    lines.append(_box_line(f"  {render_bar(long_pct)} {long_pct:5.1f}% of Claude cache ({long_cnt} sessions)", w))

    # Driver 2: Turn-1 static bloat vs Project MEMORY
    t1_med = int(cc.get("turn1_median") or 0)
    sk_cand = int(cs.get("archive_candidates") or 0)
    sk_tok = int(cs.get("archive_candidate_tokens") or 0)
    ag_cand = int(ca.get("archive_candidates") or 0)
    ag_tok = int(ca.get("archive_candidate_tokens") or 0)
    heavy_plugins = rec.get("disable_plugins") or []
    plug_tok = sum(
        int(p.get("frontmatter_tokens") or 0)
        for p in (xray_data.get("plugins") or [])
        if p.get("id") in heavy_plugins
    )
    bloat_tok = sk_tok + ag_tok + plug_tok
    bloat_pct = (bloat_tok / t1_med * 100.0) if t1_med > 0 else 0.0

    lines.append(_box_line("WASTE DRIVER 2: Turn-1 Static Bloat (0-call globals & heavy plugins)", w))
    if t1_med > 0:
        lines.append(_box_line(f"  {render_bar(bloat_pct)} {bloat_pct:5.1f}% of Turn-1 median ({t1_med:,} tok)", w))
    lines.append(_box_line(f"  0-call skills: {sk_cand} (~{sk_tok:,}t) | 0-call agents: {ag_cand} (~{ag_tok:,}t)", w))
    if heavy_plugins:
        lines.append(_box_line(f"  Heavy/0-call plugins ON: {len(heavy_plugins)} (~{plug_tok:,}t + tools)", w))
    if unused_mcp:
        um_tools = sum(int(m.get("tools") or 0) for m in unused_mcp)
        lines.append(_box_line(f"  0-call MCP connectors : {len(unused_mcp)} ({um_tools} tools) -> disable in app UI", w))
    if codex_remote:
        cr_tot = sum(int(r.get("skills") or 0) for r in codex_remote)
        lines.append(_box_line(f"  Codex remote skill packs: {len(codex_remote)} packs ({cr_tot} skills)", w))
    if top_mem:
        m0 = top_mem[0]
        lines.append(_box_line(f"  Project MEMORY (kept) : max ~{int(m0.get('tokens') or 0):,}t ({str(m0.get('project') or '')[:24]})", w))

    # Conservative potential savings estimate
    cc_calls = int(cc.get("calls") or 0)
    est_saved = (bloat_tok * cc_calls) + int(long_cr * 0.5)
    est_pct = (est_saved / grand_tot * 100.0) if grand_tot > 0 else 0.0
    lines.append("├" + "─" * (w + 2) + "┤")
    lines.append(_box_line(f"EST. CONSERVATIVE SAVINGS: ~{_fmt_compact(est_saved)} ({est_saved:,}) ({est_pct:.1f}%)", w))
    lines.append(_box_line("  Zero model downgrade | Zero lossy auto-compact | 100% rollback", w))
    lines.append("╰" + "─" * (w + 2) + "╯")

    # Copy-paste next steps outside the box so users can copy long paths cleanly
    dry_cmd = rec.get("suggested_dry_run_cmd") or "context-hygiene apply --dry-run"
    app_cmd = rec.get("suggested_apply_cmd") or "context-hygiene apply"
    lines.append("")
    lines.append("Next Step (copy-paste):")
    lines.append(f"  Preview : {dry_cmd}")
    lines.append(f"  Apply   : {app_cmd}")
    lines.append("  Rollback: context-hygiene rollback latest")
    if unused_mcp:
        names = ", ".join(f"{m['prefix']}({m['tools']})" for m in unused_mcp[:6])
        lines.append(f"  Manual  : Disable 0-call MCPs in Claude -> Settings -> Connectors: {names}")
    return "\n".join(lines)
