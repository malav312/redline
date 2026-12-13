import { execFile } from "node:child_process";
import { mkdir, mkdtemp, readdir, readFile, rename, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join, parse, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs, promisify } from "node:util";
import { Sandbox } from "@vercel/sandbox";

const root = fileURLToPath(new URL("../", import.meta.url));
const applyArgs = ["-m", "redline.apply_fix", "in.dxf", "droid.json", "out.dxf"];
type Input = { path: string; content: Buffer };

async function inputs(sheet: string, droid: string): Promise<Input[]> {
  const paths = ["redline/rules.yaml"];
  for (const file of await readdir(join(root, "redline"))) {
    if (file.endsWith(".py")) paths.push(join("redline", file));
  }
  for (const dir of ["reference", "fixtures", "data"]) {
    for (const file of await readdir(join(root, dir), { recursive: true, withFileTypes: true })) {
      if (file.isFile()) paths.push(relative(root, join(file.parentPath, file.name)));
    }
  }
  const files = await Promise.all(paths.map(async path => ({
    path, content: await readFile(join(root, path)),
  })));
  files.push({ path: "in.dxf", content: await readFile(sheet) });
  files.push({ path: "droid.json", content: await readFile(droid) });
  return files;
}

async function result(stdout: string, readSheet: () => Promise<Buffer | null>) {
  const verdict = JSON.parse(stdout);
  if (typeof verdict?.accepted !== "boolean") throw new Error("Invalid apply_fix verdict");
  if ("needs_engineer" in verdict) return { verdict, sheet: null };
  const sheet = await readSheet();
  if (!sheet) throw new Error("apply_fix did not produce out.dxf");
  return { verdict, sheet };
}

async function runLocal(files: Input[]) {
  const cwd = await mkdtemp(join(tmpdir(), "redline-"));
  try {
    for (const file of files) {
      const path = join(cwd, file.path);
      await mkdir(dirname(path), { recursive: true });
      await writeFile(path, file.content);
    }
    const python = join(root, ".venv/bin/python");
    const { stdout } = await promisify(execFile)(python, applyArgs, { cwd });
    return await result(stdout, () => readFile(join(cwd, "out.dxf")));
  } finally {
    await rm(cwd, { recursive: true, force: true });
  }
}

async function runVercelSandbox(files: Input[]) {
  const sandbox = await Sandbox.create({ image: "vercel/sandbox/python:3.14", persistent: false });
  try {
    await sandbox.writeFiles(files);
    async function run(cmd: string, args: string[]) {
      const command = await sandbox.runCommand(cmd, args);
      if (command.exitCode !== 0) throw new Error(await command.stderr() || cmd + " failed");
      return command.stdout();
    }
    await run("python3", ["-m", "venv", ".venv"]);
    await run(".venv/bin/python", ["-m", "pip", "install", "ezdxf", "shapely", "pyyaml"]);
    const stdout = await run(".venv/bin/python", applyArgs);
    return await result(stdout, () => sandbox.readFileToBuffer({ path: "out.dxf" }));
  } finally {
    await sandbox.stop();
  }
}

async function main() {
  const { values } = parseArgs({ options: {
    task: { type: "string" }, sheet: { type: "string" }, droid: { type: "string" },
    local: { type: "boolean" }, "dry-run": { type: "boolean" },
  } });
  const { task, sheet, droid } = values;
  if (!task || !sheet || !droid) throw new Error("Expected --task <id> --sheet <dxf> --droid <json>");
  const sheetName = parse(sheet).name;
  if ([task, sheetName].some(s => !s || s === "." || s === ".." || s.includes("/"))) {
    throw new Error("Invalid sheet name or task ID");
  }
  const output = join("runs", sheetName, task);
  const files = await inputs(sheet, droid);
  if (values["dry-run"]) {
    console.log(JSON.stringify({ task, mode: values.local ? "local" : "sandbox", output,
      inputs: files.map(f => f.path), command: ["python", ...applyArgs] }));
    return;
  }
  const edit = values.local ? await runLocal(files) : await runVercelSandbox(files);
  const json = JSON.stringify(edit.verdict, null, 2);
  await mkdir(output, { recursive: true });
  const staging = join(output, ".publishing");
  await mkdir(staging);
  try {
    if (edit.sheet) await writeFile(join(staging, "fixed.dxf"), edit.sheet);
    await writeFile(join(staging, "verdict.json"), json + "\n");
    await rm(join(output, "verdict.json"), { force: true });
    if (edit.sheet) await rename(join(staging, "fixed.dxf"), join(output, "fixed.dxf"));
    else await rm(join(output, "fixed.dxf"), { force: true });
    await rename(join(staging, "verdict.json"), join(output, "verdict.json"));
  } finally {
    await rm(staging, { recursive: true, force: true });
  }
  console.log(json);
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
