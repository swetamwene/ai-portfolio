import type { NextConfig } from "next";

const config: NextConfig = {
  // This app is self-contained; do not infer a workspace root from parent folders.
  turbopack: { root: import.meta.dirname },
  // Stop `next dev` from writing an AGENTS.md file into the project.
  agentRules: false,
  experimental: { agentUpgrade: false },
};

export default config;
