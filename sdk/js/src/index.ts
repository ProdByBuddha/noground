/**
 * noground: fast, low-cost computer use for any model, in any sandbox.
 *
 * The model writes short action lines instead of tool calls, and each line runs the moment it is complete, inside the
 * sandbox, next to the screen. See https://github.com/tcmartin/noground
 */

import { Computer, type ComputerOptions, type Result } from "./computer.js";
import type { Model } from "./models.js";
import type { Sandbox } from "./sandboxes.js";

export { ASSET, SHA256, VERSION, agentPath } from "./agent.js";
export { Computer, Result, type ComputerOptions, type Event, type OnConfirm, type OnEvent } from "./computer.js";
export {
  Anthropic,
  Model,
  ModelError,
  OpenAI,
  addUsage,
  emptyUsage,
  type AnthropicOptions,
  type Message,
  type OpenAIOptions,
  type Piece,
  type Usage,
} from "./models.js";
export { Docker, E2B, Local, Sandbox, shellQuote, type DockerOptions, type Process } from "./sandboxes.js";

/** Runs one task and returns how it ended. For several tasks in a row, use Computer. `timeout` is in seconds. */
export async function run(
  task: string,
  sandbox: Sandbox,
  model: Model,
  opts: ComputerOptions & { timeout?: number } = {},
): Promise<Result> {
  const { timeout, ...options } = opts;
  const pc = new Computer(sandbox, model, options);
  try {
    await pc.start();
    return await pc.run(task, { timeout });
  } finally {
    await pc.close();
  }
}
