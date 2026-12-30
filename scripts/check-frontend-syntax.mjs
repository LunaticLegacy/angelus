// Parses every browser module as an ES module.
//
// `node --check file.js` parses a .js file as CommonJS, where a top-level
// `return` is legal and a stray brace that closes a factory early is invisible.
// The browser loads these files as modules, where that is a SyntaxError that
// takes the whole page down, so the check runs each file under a .mjs name.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readdirSync, copyFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../frontend/", import.meta.url));
const scratch = mkdtempSync(join(tmpdir(), "angelus-syntax-"));
const failures = [];
let checked = 0;

function collect(directory) {
  const files = [];
  for (const entry of readdirSync(directory, { withFileTypes: true })) {
    const full = join(directory, entry.name);
    if (entry.isDirectory()) files.push(...collect(full));
    else if (entry.name.endsWith(".js")) files.push(full);
  }
  return files;
}

try {
  for (const [index, file] of collect(root).entries()) {
    const probe = join(scratch, `probe-${index}.mjs`);
    copyFileSync(file, probe);
    try {
      execFileSync(process.execPath, ["--check", probe], { stdio: "pipe" });
      checked += 1;
    } catch (error) {
      const stderr = String(error.stderr || error.message);
      const line = stderr.split("\n").find((text) => text.includes("SyntaxError")) || stderr.split("\n")[0];
      failures.push(`${relative(root, file)}: ${line.trim()}`);
    }
  }
} finally {
  rmSync(scratch, { recursive: true, force: true });
}

if (failures.length) {
  console.error("frontend syntax check failed:");
  for (const failure of failures) console.error(`  ${failure}`);
  process.exit(1);
}
console.log(`frontend syntax check passed (${checked} modules)`);
