#!/usr/bin/env node
// Behaves like `noground serve` when it cannot see a screen: it says why and exits.
process.stdout.write(JSON.stringify({ ev: "exit", error: "no picture of the screen" }) + "\n");
process.exit(3);
