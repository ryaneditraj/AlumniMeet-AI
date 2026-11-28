"use client";

/* Interactive knowledge graph explorer (React Flow).
 * Every node and edge comes from real graph_edges rows — no decoration. */
import { useCallback, useEffect, useMemo, useState } from "react";
import "./xyflow.css";
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Panel,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, Input, Spinner } from "@/components/ui";
import { get } from "@/lib/api";

interface ApiNode {
  id: string;
  type: string;
  label: string;
  sublabel: string;
}
interface ApiEdge {
  id: string;
  source: string;
  target: string;
  rel_type: string;
  verification: string;
  consent: string;
  metadata: Record<string, unknown>;
}
interface GraphData {
  nodes: ApiNode[];
  edges: ApiEdge[];
  rel_types: { rel_type: string; count: number }[];
  stats: { nodes: number; edges: number };
}

const TYPE_COLORS: Record<string, string> = {
  STUDENT: "#7c6cff",
  ALUMNI: "#4fd1c5",
  USER: "#7c6cff",
  SKILL: "#fbbf24",
  PROJECT: "#34d399",
  OPPORTUNITY: "#f87171",
  COMPANY: "#a78bfa",
  INDUSTRY: "#60a5fa",
  DEPARTMENT: "#94a3b8",
  GOAL: "#f472b6",
  NEED: "#fb923c",
};

function EntityNode({ data }: NodeProps) {
  const d = data as unknown as { label: string; sublabel: string; type: string };
  const color = TYPE_COLORS[d.type] ?? "#8b97ad";
  return (
    <div
      className="rounded-xl border bg-[var(--surface)] px-3.5 py-2.5 shadow-lg min-w-[120px] max-w-[220px]"
      style={{ borderColor: color }}
    >
      <Handle type="target" position={Position.Top} className="!bg-transparent !border-0" />
      <div className="flex items-center gap-2">
        <span
          className="h-2.5 w-2.5 shrink-0 rounded-full"
          style={{ background: color }}
        />
        <p className="truncate text-xs font-semibold" title={d.label}>
          {d.label}
        </p>
      </div>
      <p className="mt-0.5 truncate text-[10px] text-[var(--muted)]" title={d.sublabel}>
        {d.sublabel || d.type.toLowerCase()}
      </p>
      <Handle type="source" position={Position.Bottom} className="!bg-transparent !border-0" />
    </div>
  );
}

const nodeTypes = { entity: EntityNode };

export default function GraphPage() {
  const [data, setData] = useState<GraphData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [activeRel, setActiveRel] = useState<string[]>([]);
  const [selected, setSelected] = useState<ApiNode | null>(null);
  const [detail, setDetail] = useState<{ nodes: ApiNode[]; edges: ApiEdge[] } | null>(null);
  const [searchResults, setSearchResults] = useState<
    { id: string; label: string; type: string; sublabel: string }[]
  >([]);

  const load = useCallback((rels: string[] = []) => {
    const params = new URLSearchParams();
    rels.forEach((r) => params.append("rel_types", r));
    params.set("limit", "400");
    get<GraphData>(`/api/graph?${params}`)
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!q.trim()) return;
    const t = setTimeout(() => {
      get<{ results: typeof searchResults }>(`/api/graph/search?q=${encodeURIComponent(q)}`)
        .then((d) => setSearchResults(d.results))
        .catch(() => setSearchResults([]));
    }, 250);
    return () => clearTimeout(t);
  }, [q]);

  async function selectNode(node: ApiNode) {
    setSelected(node);
    try {
      const d = await get<{ nodes: ApiNode[]; edges: ApiEdge[] }>(
        `/api/graph/entity/${node.type}/${node.id}`
      );
      setDetail(d);
    } catch {
      setDetail(null);
    }
  }

  const flowNodes: Node[] = useMemo(() => {
    const source = selected && detail ? detail.nodes : data?.nodes ?? [];
    return source.map((n) => ({
      id: n.id,
      type: "entity",
      position: layoutPosition(n.id),
      data: { label: n.label, sublabel: n.sublabel, type: n.type },
    }));
  }, [data, detail, selected]);

  const flowEdges: Edge[] = useMemo(() => {
    const source = selected && detail ? detail.edges : data?.edges ?? [];
    return source.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      label: e.rel_type.replace(/_/g, " "),
      labelBgStyle: { fill: "#0c1222" },
      labelStyle: { fill: "#8b97ad", fontSize: 10 },
      style: { stroke: "#2a3a5c", strokeWidth: 1.5 },
      markerEnd: { type: MarkerType.ArrowClosed, color: "#2a3a5c" },
      animated: e.verification === "verified",
    }));
  }, [data, detail, selected]);

  /* Deterministic radial layout (no physics drift, stable across renders) */
  function layoutPosition(id: string): { x: number; y: number } {
    let hash = 0;
    for (let i = 0; i < id.length; i++) hash = (hash * 31 + id.charCodeAt(i)) | 0;
    const angle = ((hash % 3600) / 3600) * Math.PI * 2;
    const ring = 160 + (Math.abs(hash) % 3) * 130;
    return {
      x: 500 + Math.cos(angle) * ring - 80,
      y: 350 + Math.sin(angle) * ring - 30,
    };
  }

  const relFilter = (rel: string) => {
    const next = activeRel.includes(rel)
      ? activeRel.filter((r) => r !== rel)
      : [...activeRel, rel];
    setActiveRel(next);
    setLoading(true);
    setError(null);
    load(next);
  };

  return (
    <AppShell>
      <div className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold">Institutional knowledge graph</h1>
            <p className="mt-1 text-sm text-[var(--muted)]">
              {data
                ? `${data.stats.nodes} entities · ${data.stats.edges} relationships — all from the database`
                : "Loading real relationships…"}
            </p>
          </div>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant={selected ? "secondary" : "ghost"}
              onClick={() => {
                setSelected(null);
                setDetail(null);
              }}
              disabled={!selected}
            >
              ← Full graph
            </Button>
          </div>
        </div>

        {/* Search + filters */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative min-w-[260px]">
            <Input
              placeholder="Search people, skills, opportunities…"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                if (!e.target.value.trim()) setSearchResults([]);
              }}
            />
            {searchResults.length > 0 && (
              <div className="absolute z-20 mt-1 w-full overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)] shadow-xl">
                {searchResults.slice(0, 8).map((r) => (
                  <button
                    key={`${r.type}-${r.id}`}
                    className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-[var(--surface-2)]"
                    onClick={() => {
                      selectNode(r);
                      setQ("");
                      setSearchResults([]);
                    }}
                  >
                    <span
                      className="h-2 w-2 rounded-full"
                      style={{ background: TYPE_COLORS[r.type] ?? "#8b97ad" }}
                    />
                    <span className="flex-1 truncate">{r.label}</span>
                    <span className="text-[10px] text-[var(--muted)]">{r.type}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
          <div className="flex flex-wrap gap-1.5">
            {(data?.rel_types ?? []).slice(0, 10).map((r) => (
              <button
                key={r.rel_type}
                onClick={() => relFilter(r.rel_type)}
                className={`rounded-full border px-2.5 py-1 text-[11px] transition-colors ${
                  activeRel.includes(r.rel_type)
                    ? "border-[var(--accent)] bg-[var(--accent)]/15 text-[var(--accent)]"
                    : "border-[var(--border)] text-[var(--muted)] hover:border-[var(--accent)]/60"
                }`}
              >
                {r.rel_type.replace(/_/g, " ")} · {r.count}
              </button>
            ))}
          </div>
        </div>

        {error && (
          <div className="rounded-lg border border-[var(--danger)]/40 bg-[var(--danger)]/10 px-4 py-3 text-sm text-[var(--danger)]">
            {error}
          </div>
        )}

        <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
          <div className="h-[600px] overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--surface)]">
            {loading ? (
              <div className="grid h-full place-items-center">
                <Spinner className="text-[var(--accent)]" />
              </div>
            ) : (
              <ReactFlow
                nodes={flowNodes}
                edges={flowEdges}
                nodeTypes={nodeTypes}
                onNodeClick={(_, node) => {
                  const found = (selected && detail ? detail.nodes : data?.nodes ?? []).find(
                    (n) => n.id === node.id
                  );
                  if (found) selectNode(found);
                }}
                fitView
                minZoom={0.2}
                maxZoom={2}
                proOptions={{ hideAttribution: true }}
              >
                <Background gap={22} color="#1e2a45" />
                <Controls />
                <MiniMap
                  bgColor="#0c1222"
                  nodeColor={(n) =>
                    TYPE_COLORS[(n.data as { type?: string }).type ?? ""] ?? "#2a3a5c"
                  }
                />
                <Panel position="top-left">
                  <div className="flex flex-wrap gap-2 rounded-lg bg-[var(--background)]/80 px-3 py-2 backdrop-blur">
                    {Object.entries(TYPE_COLORS).slice(0, 7).map(([t, c]) => (
                      <span key={t} className="flex items-center gap-1.5 text-[10px] text-[var(--muted)]">
                        <span className="h-2 w-2 rounded-full" style={{ background: c }} />
                        {t.toLowerCase()}
                      </span>
                    ))}
                  </div>
                </Panel>
              </ReactFlow>
            )}
          </div>

          {/* Detail panel */}
          <div className="space-y-3">
            {selected ? (
              <Card>
                <div className="flex items-center gap-2">
                  <span
                    className="h-3 w-3 rounded-full"
                    style={{ background: TYPE_COLORS[selected.type] ?? "#8b97ad" }}
                  />
                  <h2 className="font-semibold">{selected.label}</h2>
                </div>
                <p className="mt-1 text-xs text-[var(--muted)]">
                  {selected.type} · {selected.sublabel}
                </p>
                <div className="mt-4">
                  <p className="text-[11px] uppercase tracking-wider text-[var(--muted)]">
                    Relationships ({detail?.edges.length ?? 0})
                  </p>
                  <ul className="mt-2 max-h-[380px] space-y-1.5 overflow-y-auto pr-1">
                    {(detail?.edges ?? []).map((e) => {
                      const otherId = e.source === selected.id ? e.target : e.source;
                      const other = detail?.nodes.find((n) => n.id === otherId);
                      return (
                        <li
                          key={e.id}
                          className="rounded-lg border border-[var(--border)] px-2.5 py-2 text-[11px]"
                        >
                          <span className="text-[var(--accent)]">
                            {e.rel_type.replace(/_/g, " ")}
                          </span>
                          <p className="mt-0.5 text-[var(--foreground)]">
                            {other?.label ?? otherId.slice(0, 8)}
                          </p>
                          <div className="mt-1 flex gap-1.5">
                            <Badge tone={e.verification === "verified" ? "success" : "neutral"}>
                              {e.verification}
                            </Badge>
                            {e.consent !== "not_required" && (
                              <Badge tone="info">consent: {e.consent}</Badge>
                            )}
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                </div>
                <Button
                  size="sm"
                  variant="secondary"
                  className="mt-3 w-full"
                  onClick={() => {
                    setSelected(null);
                    setDetail(null);
                  }}
                >
                  Back to full graph
                </Button>
              </Card>
            ) : (
              <Card>
                <h2 className="font-semibold">Explore</h2>
                <p className="mt-2 text-xs leading-relaxed text-[var(--muted)]">
                  Click any node to expand its relationships. Use the filter chips
                  above to focus on a relationship type. Zoom with scroll, pan by
                  dragging.
                </p>
                <div className="mt-4 space-y-2">
                  <p className="text-[11px] uppercase tracking-wider text-[var(--muted)]">
                    Relationship types
                  </p>
                  {(data?.rel_types ?? []).map((r) => (
                    <div key={r.rel_type} className="flex items-center justify-between text-xs">
                      <span className="text-[var(--muted)]">
                        {r.rel_type.replace(/_/g, " ")}
                      </span>
                      <Badge tone="neutral">{r.count}</Badge>
                    </div>
                  ))}
                </div>
              </Card>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
