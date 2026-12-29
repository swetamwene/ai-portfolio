import { Desk } from "../components/Desk";

export default function Page() {
  return (
    <main className="mx-auto overflow-x-clip max-w-[1240px] px-4 pb-16 pt-6 sm:px-6">
      <header className="mb-6">
        <h1 className="font-plate text-4xl font-semibold leading-none sm:text-5xl">AgentDesk</h1>
        <p className="mt-3 max-w-[62ch] text-lg leading-snug">
          A support agent for an online shop. It looks up orders and policies by itself, but it
          cannot pay a refund until a person says yes.
        </p>
        <p className="mt-2 max-w-[62ch] text-ink-soft">
          This is a demo: the shop, its customers and the refunds are made up. You play the person
          who approves.
        </p>
      </header>
      <Desk />
      <footer className="mt-12 border-t border-panel-deep pt-4 text-ink-soft">
        <a
          className="underline underline-offset-4 hover:text-ink"
          href="https://github.com/swetamwene/ai-portfolio/tree/main/apps/agentdesk"
        >
          Code and design notes on GitHub
        </a>
      </footer>
    </main>
  );
}
