import { describe, expect, it } from "vitest";

import { readEvents } from "../lib/sse";

function stream(...parts: Uint8Array[]) {
  return new ReadableStream<Uint8Array>({
    start(controller) {
      parts.forEach((part) => controller.enqueue(part));
      controller.close();
    },
  });
}

describe("readEvents", () => {
  it("reassembles events split anywhere, including inside a character", async () => {
    const bytes = new TextEncoder().encode(
      'event: token\ndata: {"text":"café"}\n\nevent: token\ndata: {"text":"!"}\n\n',
    );
    const cut = bytes.indexOf(0xc3) + 1; // between the two bytes of é
    const events = [];
    for await (const e of readEvents(stream(bytes.slice(0, cut), bytes.slice(cut)))) events.push(e);
    expect(events).toEqual([
      { event: "token", data: { text: "café" } },
      { event: "token", data: { text: "!" } },
    ]);
  });

  it("ignores an unfinished event at the end", async () => {
    const events = [];
    const partial = new TextEncoder().encode("event: done\ndata: {");
    for await (const e of readEvents(stream(partial))) events.push(e);
    expect(events).toEqual([]);
  });
});
