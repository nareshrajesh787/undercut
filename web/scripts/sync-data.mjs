// Copies ../site-data into public/site-data so client components can fetch it (SPEC §10.4).
import { cpSync, existsSync, mkdirSync, rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const src = resolve(here, "../../site-data");
const dst = resolve(here, "../public/site-data");
if (!existsSync(src)) throw new Error(`missing ${src}`);
rmSync(dst, { recursive: true, force: true });
mkdirSync(dst, { recursive: true });
cpSync(src, dst, { recursive: true });
