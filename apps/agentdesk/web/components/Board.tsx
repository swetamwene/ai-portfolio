"use client";

import {
  type Edge,
  type EdgeProps,
  Handle,
  type Node,
  type NodeProps,
  Position,
  ReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/base.css";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";

import type { Board as BoardState } from "../lib/board";
import { arrowOf, type Layout, STEPS, stepIds, TALL, toPath, trackIds, WIDE } from "../lib/layout";

type Lamp = "off" | "working" | "done" | "stopped";
type StepNode = Node<{ lamp: Lamp; signal: "dark" | "stop" | "go" | null }, "step">;
type StopNode = Node<{ lit: boolean }, "terminus">;
type TrackEdge = Edge<
  { layout: Layout; lit: boolean; moving: boolean; run: number },
  "track"
>;

const STEP_SIZE = { width: 124, height: 58 };
const STOP_SIZE = { width: 20, height: 20 };

const lampStyle: Record<Lamp, string> = {
  off: "bg-ink-soft",
  working: "bg-lamp lamp-working",
  done: "bg-lamp",
  stopped: "bg-[#e23b26]",
};

function Step({ id, data }: NodeProps<StepNode>) {
  const { name, by } = STEPS[id];
  return (
    <div
      className="relative flex h-full flex-col justify-center rounded-md bg-ink pl-3 pr-2 text-sheet"
    >
      <Handles />
      <span className="flex items-center gap-2 font-plate text-xl font-semibold leading-tight">
        <span className={`size-2.5 shrink-0 rounded-full ${lampStyle[data.lamp]}`} />
        {name}
      </span>
      <span className="text-[13px] leading-tight text-panel">{by}</span>
      {data.signal && (
        <span className="absolute -right-4 -top-5 flex flex-col gap-1.5 rounded-full border-2 border-panel bg-ink p-1.5">
          <span
            className={`size-3.5 rounded-full ${data.signal === "stop" ? "signal-stop" : "bg-[#4a2420]"}`}
          />
          <span
            className={`size-3.5 rounded-full ${data.signal === "go" ? "signal-go" : "bg-[#1f4030]"}`}
          />
        </span>
      )}
    </div>
  );
}

function Terminus({ data }: NodeProps<StopNode>) {
  return (
    <div
      className={`size-full rounded-full border-4 border-track ${data.lit ? "bg-lamp" : "bg-panel"}`}
    >
      <Handles />
    </div>
  );
}

/** React Flow needs a connection point per side. Ours are invisible: tracks draw themselves. */
function Handles() {
  return (
    <>
      <Handle type="target" position={Position.Left} className="opacity-0" isConnectable={false} />
      <Handle type="source" position={Position.Right} className="opacity-0" isConnectable={false} />
    </>
  );
}

function Track({ id, data }: EdgeProps<TrackEdge>) {
  const still = useReducedMotion();
  if (!data) return null;
  const { layout, lit, moving, run } = data;
  const { points, label, labelAt } = layout.tracks[id];
  const path = toPath(points);
  const arrow = arrowOf(points);
  const line = { d: path, fill: "none", strokeLinejoin: "round", strokeLinecap: "round" } as const;
  return (
    <g>
      <path {...line} stroke="var(--color-track)" strokeWidth={9} />
      {lit && (
        <motion.path
          key={run}
          {...line}
          stroke="var(--color-lamp)"
          strokeWidth={3.5}
          initial={moving && !still ? { pathLength: 0 } : false}
          animate={{ pathLength: 1 }}
          transition={{ duration: 0.45, ease: "easeInOut" }}
        />
      )}
      <path
        d="M-3.5 -4.5 L3.5 0 L-3.5 4.5"
        transform={`translate(${arrow.x} ${arrow.y}) rotate(${arrow.angle})`}
        fill={lit ? "var(--color-track)" : "var(--color-panel)"}
      />
      {moving && !still && (
        <motion.circle
          key={`train-${run}`}
          r={8}
          fill="var(--color-lamp)"
          stroke="var(--color-track)"
          strokeWidth={3}
          style={{ offsetPath: `path("${path}")` }}
          initial={{ offsetDistance: "0%", opacity: 1 }}
          animate={{ offsetDistance: "100%", opacity: [1, 1, 0] }}
          transition={{ duration: 0.5, ease: "easeInOut" }}
        />
      )}
      {label && labelAt && (
        <text
          x={labelAt[0]}
          y={labelAt[1]}
          textAnchor="middle"
          dominantBaseline="middle"
          className="fill-ink text-[13px] font-medium"
        >
          {label}
        </text>
      )}
    </g>
  );
}

const nodeTypes = { step: Step, terminus: Terminus };
const edgeTypes = { track: Track };

function lampOf(id: string, board: BoardState): Lamp {
  if (board.at === id && board.end === "stopped") return "stopped";
  if (board.at === id && board.working) return "working";
  return board.visited.has(id) ? "done" : "off";
}

function signalOf(id: string, board: BoardState) {
  if (id !== "approval") return null;
  if (board.waiting) return "stop" as const;
  if (board.decision === null) return "dark" as const;
  return board.decision === "approved" ? ("go" as const) : ("stop" as const);
}

/** Where a step goes and how big it is. React Flow hides steps until it knows their size, so
 * it is given here instead of being measured again after every event. */
function place([x, y]: [number, number], { width, height }: { width: number; height: number }) {
  return {
    width,
    height,
    position: { x: x - width / 2, y: y - height / 2 },
    handles: [
      { type: "target" as const, position: Position.Left, x: 0, y: height / 2 },
      { type: "source" as const, position: Position.Right, x: width, y: height / 2 },
    ],
  };
}

function buildNodes(layout: Layout, board: BoardState): (StepNode | StopNode)[] {
  return stepIds.map((id) => {
    const at = layout.steps[id];
    const fixed = { id, draggable: false, selectable: false, focusable: false };
    if (!(id in STEPS)) {
      const lit = id === "start" ? board.taken.length > 0 : board.visited.has(id);
      return { ...fixed, ...place(at, STOP_SIZE), type: "terminus", data: { lit } };
    }
    return {
      ...fixed,
      ...place(at, STEP_SIZE),
      type: "step",
      data: { lamp: lampOf(id, board), signal: signalOf(id, board) },
    };
  });
}

function buildEdges(layout: Layout, board: BoardState): TrackEdge[] {
  return trackIds.map((id) => {
    const [source, target] = id.split("-");
    const uses = board.taken.filter((track) => track === id).length;
    return {
      id,
      source,
      target,
      type: "track",
      focusable: false,
      selectable: false,
      data: {
        layout,
        lit: uses > 0,
        moving: board.moving === id,
        run: uses, // a second trip along the same track plays the movement again
      },
    };
  });
}

/** What the board shows, for people who cannot see it. */
export function describeBoard(board: BoardState): string {
  if (board.waiting) return "Stopped at approval. Waiting for a person to decide.";
  if (board.end === "stopped") return `Stopped at ${STEPS[board.at]?.name ?? "the start"}.`;
  if (board.end === "finished") return "Finished.";
  return board.at === "start" ? "Ready." : `Working: ${STEPS[board.at]?.name}.`;
}

const narrow = "(max-width: 900px)";

function useLayout(): Layout {
  const isNarrow = useSyncExternalStore(
    (changed) => {
      const query = window.matchMedia(narrow);
      query.addEventListener("change", changed);
      return () => query.removeEventListener("change", changed);
    },
    () => window.matchMedia(narrow).matches,
    () => false,
  );
  return isNarrow ? TALL : WIDE;
}

function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    if (ref.current) observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

export function Board({ board }: { board: BoardState }) {
  const layout = useLayout();
  const nodes = useMemo(() => buildNodes(layout, board), [layout, board]);
  const edges = useMemo(() => buildEdges(layout, board), [layout, board]);
  const { width, height } = layout;
  const [panel, panelWidth] = useWidth();
  return (
    <section
      aria-label="The agent's steps"
      className="rounded-xl border-2 border-panel-deep bg-panel p-2 sm:p-4"
    >
      <p className="sr-only" aria-live="polite">
        {describeBoard(board)}
      </p>
      <div
        ref={panel}
        aria-hidden
        className="mx-auto w-full"
        style={{ aspectRatio: `${width} / ${height}`, maxWidth: layout === TALL ? 440 : undefined }}
      >
        {panelWidth > 0 && (
          <ReactFlow
            key={width}
            forceColorMode="light" // or it follows the visitor's system and paints a black panel
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            edgeTypes={edgeTypes}
            // The drawing fills the panel's width. React Flow's own fitView only looks at the
            // steps, so it would cut off the tracks that run around them.
            viewport={{ x: 0, y: 0, zoom: panelWidth / width }}
            minZoom={0.2}
            // A picture, not an editor: scrolling and dragging belong to the page.
            panOnDrag={false}
            zoomOnScroll={false}
            zoomOnPinch={false}
            zoomOnDoubleClick={false}
            preventScrolling={false}
            nodesConnectable={false}
            nodesFocusable={false}
            edgesFocusable={false}
          />
        )}
      </div>
    </section>
  );
}
