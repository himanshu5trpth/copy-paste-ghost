"""Domain engine for Copy-Paste Ghost (ghost)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from evidence_store import EvidenceStore, SourceRecord, TenantIsolationError
from neurosymbolic import (
    GateDecision,
    GateInput,
    KGNode,
    KnowledgeHyperGraph,
    QualifiedRelation,
    WorkflowDAG,
    check_required_event,
    draft_gate,
    sanitize_untrusted_text,
)
from ontology_io import export_jsonld, validate_graph_shapes

SKILL_NAME = 'Copy-Paste Ghost'
SKILL_SLUG = 'copy-paste-ghost'
ALIAS = 'ghost'
VERSION = "0.1.0"
QUIP = "Catching 'patient had appendectomy yesterday' in a note copied forward for four straight winters."


def run_workflow(
    data: Dict[str, Any],
    subcommand: str = 'trace',
    dry_run: bool = False,
    config: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    tenant_id = str(data.get("tenant_id") or (config or {}).get("tenant_id") or "")
    subject_id = str(data.get("subject_id") or "")
    policy_version = data.get("policy_version")
    feed_current = bool(data.get("feed_current", False))
    scope_complete = bool(data.get("scope_complete", False))

    if not tenant_id:
        raise TenantIsolationError("Missing tenant_id; cross-tenant guard blocked execution.")

    store = EvidenceStore(tenant_id=tenant_id)
    graph = KnowledgeHyperGraph(tenant_id=tenant_id)
    dag = WorkflowDAG()

    notes = data.get("notes", [])
    earliest = {}
    findings = []
    stale_count = 0
    rel_markers = ("yesterday", "today", "this morning", "post-op day", "pod #")
    for n in notes:
        nid = n["id"]
        ndate = n["date"]
        rec = SourceRecord(tenant_id=tenant_id, subject_id=subject_id, record_id=nid, record_type="ClinicalNote", version="1", effective_at=f"{ndate}T09:00:00Z", recorded_at=f"{ndate}T09:00:00Z", payload={"segments": [sanitize_untrusted_text(s) for s in n.get("segments", [])]})
        store.add_record(rec)
        graph.add_node(KGNode(nid, "NoteVersion", f"{nid} ({ndate})", {"date": ndate}))
        for idx, seg in enumerate(n.get("segments", [])):
            clean = sanitize_untrusted_text(seg)
            norm = " ".join(clean.lower().split())
            has_rel = any(m in norm for m in rel_markers)
            if norm not in earliest:
                earliest[norm] = (nid, ndate)
            else:
                orig_id, orig_date = earliest[norm]
                if has_rel and orig_date != ndate:
                    stale_count += 1
                    findings.append({"kind": "stale_time_anchor", "status": "conflicting", "item": f"{nid}:seg-{idx}", "detail": f"Copied relative-time statement ('{clean}') first seen in {orig_id} ({orig_date}).", "owner": "note-author"})
                    graph.add_hyperedge(QualifiedRelation(f"ghost-{nid}-{idx}", "StalenessCandidate", {"origin": orig_id, "current": nid, "excerpt": clean[:80]}, (orig_id, nid), "note-lineage", str(policy_version or "v1"), "conflicting"))
                else:
                    findings.append({"kind": "stable_carryforward", "status": "observed", "item": f"{nid}:seg-{idx}", "detail": f"Repeated stable text from {orig_id} ({orig_date}); no time-anchor drift.", "owner": "none"})

    if not scope_complete:
        findings.append({"kind": "incomplete_history", "status": "unknown", "item": subject_id, "detail": "Prior note history incomplete; earliest observed note is not proven original.", "owner": "cdi-reviewer"})

    decision = draft_gate(GateInput(
        tenant_matches=True,
        subject_verified=bool(subject_id),
        authorized=True,
        source_current=feed_current,
        evidence_complete=scope_complete,
        conflict_present=stale_count > 0,
        policy_version_known=bool(policy_version),
    ))

    repo_root = Path(__file__).resolve().parents[3]
    ctx_path = repo_root / "ontology" / "context.jsonld"
    if not ctx_path.exists():
        ctx_path = Path(__file__).resolve().parents[1] / "assets" / "context.jsonld"
    jsonld = export_jsonld(graph, ctx_path)
    shape_errors = validate_graph_shapes(jsonld)
    if shape_errors:
        decision = GateDecision.REVIEW

    return {
        "skill": SKILL_NAME,
        "slug": SKILL_SLUG,
        "alias": ALIAS,
        "version": VERSION,
        "subcommand": subcommand,
        "dry_run": dry_run,
        "tenant_id": tenant_id,
        "subject_id": subject_id,
        "decision": decision.value,
        "feed_current": feed_current,
        "scope_complete": scope_complete,
        "findings": findings,
        "shape_errors": shape_errors,
        "record_count": len(store.all_records()),
        "node_count": len(graph.nodes),
        "hyperedge_count": len(graph.hyperedges),
        "jsonld": jsonld,
    }
