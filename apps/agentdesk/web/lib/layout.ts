import graph from "./graph.json";

/**
 * Where the board draws each step and track. Which steps and tracks exist comes from graph.json,
 * and an API test compares that file with the real LangGraph graph.
 */
type Point = [x: number, y: number];
type Track = { points: Point[]; label?: string; labelAt?: Point };
export type Layout = {
  width: number;
  height: number;
  steps: Record<string, Point>; // centre of each step
  tracks: Record<string, Track>;
};

export const STEPS: Record<string, { name: string; by: string }> = {
  triage: { name: "Triage", by: "Model sorts it" },
  retrieve: { name: "Retrieve", by: "Model, read only" },
  act: { name: "Act", by: "Model proposes" },
  review: { name: "Review", by: "Code checks" },
  approval: { name: "Approval", by: "A person decides" },
  refund: { name: "Refund", by: "Code pays out" },
};

export const trackIds = graph.edges.map(({ from, to }) => `${from}-${to}`);
export const stepIds = graph.nodes.map(({ id }) => id);

export const WIDE: Layout = {
  width: 1100,
  height: 340,
  steps: {
    start: [30, 135],
    triage: [175, 135],
    retrieve: [375, 135],
    act: [600, 135],
    review: [850, 135],
    end: [1065, 135],
    refund: [600, 290],
    approval: [850, 290],
  },
  tracks: {
    "start-triage": { points: [[30, 135], [175, 135]] },
    "triage-retrieve": { points: [[175, 135], [375, 135]] },
    "retrieve-retrieve": {
      points: [[335, 135], [335, 80], [350, 65], [400, 65], [415, 80], [415, 135]],
      label: "needs more facts",
      labelAt: [375, 48],
    },
    "retrieve-act": { points: [[375, 135], [600, 135]] },
    "act-review": { points: [[600, 135], [850, 135]] },
    "review-act": {
      points: [[830, 135], [830, 85], [810, 65], [650, 65], [630, 85], [630, 135]],
      label: "breaks a rule",
      labelAt: [730, 82],
    },
    "act-end": {
      points: [[575, 135], [575, 45], [595, 25], [1045, 25], [1065, 45], [1065, 135]],
      label: "step limit reached",
      labelAt: [985, 42],
    },
    "review-end": { points: [[850, 135], [1065, 135]], label: "reply", labelAt: [985, 118] },
    "review-approval": {
      points: [[850, 135], [850, 290]],
      label: "refund request",
      labelAt: [912, 212],
    },
    "approval-refund": { points: [[850, 290], [600, 290]], label: "approved", labelAt: [725, 308] },
    "approval-act": { points: [[810, 290], [655, 135]], label: "rejected", labelAt: [762, 200] },
    "refund-act": { points: [[600, 290], [600, 135]] },
  },
};

export const TALL: Layout = {
  width: 374,
  height: 560,
  steps: {
    start: [120, 20],
    triage: [120, 90],
    retrieve: [120, 195],
    act: [120, 310],
    review: [120, 440],
    end: [120, 540],
    refund: [292, 310],
    approval: [292, 440],
  },
  tracks: {
    "start-triage": { points: [[120, 20], [120, 90]] },
    "triage-retrieve": { points: [[120, 90], [120, 195]] },
    "retrieve-retrieve": {
      points: [[120, 180], [195, 180], [207, 192], [207, 200], [195, 212], [120, 212]],
      label: "needs more facts",
      labelAt: [262, 196],
    },
    "retrieve-act": { points: [[120, 195], [120, 310]] },
    "act-review": { points: [[120, 310], [120, 440]] },
    "review-act": {
      points: [[120, 430], [42, 430], [30, 418], [30, 332], [42, 320], [120, 320]],
      label: "breaks a rule",
      labelAt: [76, 375],
    },
    "act-end": {
      points: [[120, 302], [24, 302], [10, 316], [10, 526], [24, 540], [120, 540]],
      label: "step limit",
      labelAt: [52, 512],
    },
    "review-end": { points: [[120, 440], [120, 540]], label: "reply", labelAt: [142, 498] },
    "review-approval": { points: [[120, 440], [292, 440]] },
    "approval-refund": { points: [[292, 440], [292, 310]], label: "approved", labelAt: [325, 375] },
    "approval-act": { points: [[262, 420], [150, 328]], label: "rejected", labelAt: [230, 356] },
    "refund-act": { points: [[292, 310], [120, 310]] },
  },
};

export const toPath = (points: Point[]) => `M${points.map((point) => point.join(" ")).join("L")}`;

/** The middle of the longest straight piece, and its direction, for the arrow on a track. */
export function arrowOf(points: Point[]): { x: number; y: number; angle: number } {
  let best = { length: 0, x: 0, y: 0, angle: 0 };
  for (let i = 1; i < points.length; i++) {
    const [x1, y1] = points[i - 1];
    const [x2, y2] = points[i];
    const length = Math.hypot(x2 - x1, y2 - y1);
    if (length > best.length) {
      const angle = (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI;
      best = { length, x: (x1 + x2) / 2, y: (y1 + y2) / 2, angle };
    }
  }
  return best;
}
