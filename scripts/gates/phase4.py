"""Phase 4 acceptance gate: web app and TypeScript engine (KICKOFF Phase 4; SPEC §7.4 #7, §10).

Usage:
    make gate-4

Prints one PASS/FAIL/SKIP line per check and a final "GATE 4: PASS" or "GATE 4: FAIL".
Exits 0 only on PASS. Runs locally; needs node + pnpm, and installs nothing globally.
Lighthouse and the smoke test use the Chromium that Playwright installs for `web/`
(`cd web && pnpm exec playwright install chromium`).

Contracts fixed by this gate
----------------------------
Golden cases (SPEC §7.4 #7; regenerated whenever the DP or conjugate update changes):
  `uv run undercut export golden [--out DIR]` writes DIR/tests/golden/ (default: the repo):
  * dp_cases.json: {"cases": [50 x {id, problem, expected_time_s, open_loop_time_s,
      sc_option_value_s, green_plan, policy}]}
      problem = DPProblem fields: total_laps, compounds, a_max, lap_time_s (nested list,
      shape (C, a_max, N)), slowdown_s, pit_loss_s, hazard {sc_entry, vsc_entry, sc_exit,
      vsc_exit}, start_compound, start_age, min_dry_compounds.
      green_plan = [[lap, compound_index], ...].
      policy = one character per entry of DPSolution.policy flattened in C order
      (shape (N, C, a_max+1, 2^C, 3)): "-" for STAY, else the compound index digit.
      At least 10 cases with zero hazard and at least 30 with SC hazard > 0.
  * conjugate_cases.json: {"cases": [>= 10 x {id, prior_mean, prior_cov, sigma_s,
      batches: [{x, y}], posterior_mean, posterior_cov}]}: exact Gaussian updates with
      known noise sd, applied batch after batch (SPEC §6.1).
Site data (SPEC §10.4): `uv run undercut export site [--out DIR]` writes DIR/site-data/
  summary.json, deg.json, races/<season>-<round>.json (>= 1), params/<season>-<round>.json
  (>= 1). The committed `site-data/` must equal a fresh export byte for byte.
Web app (`web/`, SPEC §10.3-10.4): `pnpm build` produces a static export in `web/out/`
  with these routes, as `<route>/index.html` or `<route>.html`:
  / (home), /replay, /sandbox, /degradation, /track-record, /methods.
  Every page carries the footer "Unofficial. Not affiliated with Formula 1, the FIA or any team."
  `pnpm test` (vitest) must include passing tests whose names contain "dp parity"
  (>= 50, one per golden case) and "conjugate parity" (>= 10).
  The replay page has exactly one element with role="slider" whose aria-valuenow is the lap.

Numbers on the site: every number in the visible text of the exported HTML must appear in
reports/, scores/ or site-data/ (same matching rules as gate 2.23: years, integers <= 10,
§ references and list markers are ignored; a percentage may match its fraction).
"""

from __future__ import annotations

import functools
import http.server
import json
import math
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import numpy as np

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())
WEB = ROOT / "web"
OUT = WEB / "out"
GOLDEN = ROOT / "tests" / "golden"
SITE_DATA = ROOT / "site-data"
ROUTES = {
    "home": "",
    "replay": "replay",
    "sandbox": "sandbox",
    "degradation": "degradation",
    "track-record": "track-record",
    "methods": "methods",
}
DISCLAIMER = "Unofficial. Not affiliated with Formula 1, the FIA or any team."
LIGHTHOUSE_MIN = 95
N_DP_CASES = 50
N_CONJ_CASES = 10
EPS = 1e-9

# Team and series terms that must not appear in asset filenames (images, fonts, video).
BRAND_TERMS = (
    "f1", "formula1", "formula-1", "fia", "ferrari", "mercedes", "redbull", "red-bull",
    "mclaren", "alpine", "williams", "haas", "astonmartin", "aston-martin", "sauber",
    "kicksauber", "racingbulls", "racing-bulls", "visacashapp", "alphatauri", "alfaromeo",
    "cadillac", "audi", "pirelli",
)
ASSET_EXT = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif", ".ico", ".woff",
             ".woff2", ".ttf", ".otf", ".eot", ".mp4", ".webm"}
# Team colours used by the teams' own brand guides and broadcasts, 2022-2026 (lower case).
TEAM_HEX = (
    "dc0000", "e8002d", "ed1131", "00d2be", "27f4d2", "6cd3bf", "0600ef", "1e41ff", "3671c6",
    "1e5bc6", "ff8700", "ff8000", "f58020", "0090ff", "ff87bc", "2293d1", "0093cc", "006f62",
    "229971", "358c75", "00665e", "005aff", "37bedd", "64c4ff", "1868db", "b6babd", "ffffff00",
    "900000", "c92d4b", "52e252", "00e701", "2b4562", "6692ff", "4e7c9b", "fcd700",
)
TEXT_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".css", ".scss", ".html", ".json",
            ".md", ".mdx", ".svg", ".txt"}
SKIP_DIRS = {"node_modules", ".next", ".turbo", ".vercel", "coverage", "playwright-report",
             "test-results", ".git"}


class CheckFailed(Exception):
    pass


class CheckSkipped(Exception):
    pass


@dataclass
class Result:
    cid: str
    title: str
    status: str
    detail: str = ""


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise CheckFailed(msg)


def run(cmd: list[str], timeout_s: int = 600, cwd: Path = ROOT,
        env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    import os
    full_env = {**os.environ, **(env or {})}
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout_s,
                          check=False, env=full_env)


def tail(text: str, n: int = 6) -> str:
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    return " | ".join(lines[-n:])


_cache: dict[str, Any] = {}


def tmpdir() -> Path:
    if "tmp" not in _cache:
        _cache["tmp"] = Path(tempfile.mkdtemp(prefix="gate4-"))
    return _cache["tmp"]


def walk(base: Path) -> list[Path]:
    out = []
    if not base.exists():
        return out
    for p in base.rglob("*"):
        if any(part in SKIP_DIRS for part in p.relative_to(base).parts):
            continue
        if p.is_file():
            out.append(p)
    return out


# ------------------------------------------------------------------ golden cases (§7.4 #7)


def load_json(path: Path) -> Any:
    require(path.is_file(), f"{path.relative_to(ROOT)} missing")
    return json.loads(path.read_text())


def problem_from(d: dict[str, Any]) -> Any:
    from undercut.types import DPProblem, HazardSpec  # noqa: PLC0415
    h = d["hazard"]
    return DPProblem(
        total_laps=int(d["total_laps"]),
        compounds=tuple(d["compounds"]),
        a_max=int(d["a_max"]),
        lap_time_s=np.asarray(d["lap_time_s"], dtype=np.float64),
        slowdown_s=np.asarray(d["slowdown_s"], dtype=np.float64),
        pit_loss_s=np.asarray(d["pit_loss_s"], dtype=np.float64),
        hazard=HazardSpec(np.asarray(h["sc_entry"], dtype=np.float64),
                          np.asarray(h["vsc_entry"], dtype=np.float64),
                          float(h["sc_exit"]), float(h["vsc_exit"])),
        start_compound=int(d["start_compound"]),
        start_age=int(d["start_age"]),
        min_dry_compounds=int(d["min_dry_compounds"]),
    )


def policy_string(policy: Any) -> str:
    flat = np.asarray(policy).ravel(order="C")
    return "".join("-" if v < 0 else str(int(v)) for v in flat)


def c_golden_dp() -> str:
    data = load_json(GOLDEN / "dp_cases.json")
    cases = data.get("cases") if isinstance(data, dict) else None
    require(isinstance(cases, list) and len(cases) >= N_DP_CASES, f"need >= {N_DP_CASES} DP cases")
    try:
        from undercut.strategy.dp import solve  # noqa: PLC0415
    except Exception as e:  # noqa: BLE001
        raise CheckFailed(f"cannot import undercut.strategy.dp.solve: {e}") from e
    ids, zero, sc = set(), 0, 0
    for c in cases:
        ids.add(c["id"])
        p = problem_from(c["problem"])
        sol = solve(p)
        require(abs(sol.expected_time_s - c["expected_time_s"]) <= 1e-6,
                f"case {c['id']}: Python expected time {sol.expected_time_s} != golden {c['expected_time_s']}")
        require(abs(sol.open_loop_time_s - c["open_loop_time_s"]) <= 1e-6, f"case {c['id']}: open-loop time differs")
        require(abs(sol.sc_option_value_s - c["sc_option_value_s"]) <= 1e-6, f"case {c['id']}: option value differs")
        require([[s.lap, s.compound] for s in sol.green_plan] == c["green_plan"], f"case {c['id']}: green plan differs")
        require(policy_string(sol.policy) == c["policy"], f"case {c['id']}: policy differs from current Python")
        if float(np.max(p.hazard.sc_entry)) == 0 and float(np.max(p.hazard.vsc_entry)) == 0:
            zero += 1
        if float(np.max(p.hazard.sc_entry)) > 0:
            sc += 1
    require(len(ids) == len(cases), "duplicate case ids")
    require(zero >= 10 and sc >= 30, f"need >= 10 zero-hazard and >= 30 SC cases (have {zero}, {sc})")
    return f"{len(cases)} cases reproduce under current Python ({zero} no-hazard, {sc} with SC)"


def c_golden_conjugate() -> str:
    data = load_json(GOLDEN / "conjugate_cases.json")
    cases = data.get("cases") if isinstance(data, dict) else None
    require(isinstance(cases, list) and len(cases) >= N_CONJ_CASES, f"need >= {N_CONJ_CASES} conjugate cases")
    worst = 0.0
    for c in cases:
        m0 = np.asarray(c["prior_mean"], dtype=float)
        p = np.linalg.inv(np.asarray(c["prior_cov"], dtype=float))
        eta = p @ m0
        s2 = float(c["sigma_s"]) ** 2
        require(len(c["batches"]) >= 1, f"case {c['id']}: no batches")
        for b in c["batches"]:
            x = np.asarray(b["x"], dtype=float)
            y = np.asarray(b["y"], dtype=float)
            p = p + x.T @ x / s2
            eta = eta + x.T @ y / s2
        cov = np.linalg.inv(p)
        mean = cov @ eta
        dm = float(np.max(np.abs(mean - np.asarray(c["posterior_mean"], dtype=float))))
        dc = float(np.max(np.abs(cov - np.asarray(c["posterior_cov"], dtype=float))))
        scale = max(1.0, float(np.max(np.abs(mean))))
        require(dm <= 1e-8 * scale and dc <= 1e-8, f"case {c['id']}: posterior differs from the exact update ({dm:.2e}, {dc:.2e})")
        worst = max(worst, dm, dc)
    return f"{len(cases)} cases match the exact Gaussian update (max diff {worst:.1e})"


def c_exports_reproducible() -> str:
    out = tmpdir() / "export"
    for what in ("golden", "site"):
        p = run(["uv", "run", "undercut", "export", what, "--out", str(out)], 1800)
        require(p.returncode == 0, f"`undercut export {what}` exit {p.returncode}: {tail(p.stderr or p.stdout)}")
    pairs = [(GOLDEN / n, out / "tests" / "golden" / n) for n in ("dp_cases.json", "conjugate_cases.json")]
    fresh_site = out / "site-data"
    require(fresh_site.is_dir(), "export site wrote no site-data/")
    committed = {p.relative_to(SITE_DATA) for p in walk(SITE_DATA)}
    fresh = {p.relative_to(fresh_site) for p in walk(fresh_site)}
    require(committed == fresh, f"site-data/ files differ from a fresh export: {sorted(map(str, committed ^ fresh))[:5]}")
    pairs += [(SITE_DATA / r, fresh_site / r) for r in sorted(fresh)]
    stale = [str(a.relative_to(ROOT)) for a, b in pairs if not a.is_file() or a.read_bytes() != b.read_bytes()]
    require(not stale, f"committed files differ from a fresh export: {stale[:5]}")
    for name in ("summary.json", "deg.json"):
        require((SITE_DATA / name).is_file(), f"site-data/{name} missing")
    for sub in ("races", "params"):
        files = list((SITE_DATA / sub).glob("*-*.json"))
        require(len(files) > 0, f"site-data/{sub}/ has no <season>-<round>.json")
    return f"golden cases and {len(fresh)} site-data files equal a fresh export"


# ------------------------------------------------------------------ web build and tests


def pnpm(args: list[str], timeout_s: int = 1800) -> subprocess.CompletedProcess[str]:
    require(shutil.which("pnpm") is not None, "pnpm not installed")
    return run(["pnpm", *args], timeout_s, cwd=WEB)


def c_web_install() -> str:
    require((WEB / "package.json").is_file(), "web/package.json missing")
    require((WEB / "pnpm-lock.yaml").is_file(), "web/pnpm-lock.yaml missing (commit the lockfile)")
    p = pnpm(["install", "--frozen-lockfile"])
    require(p.returncode == 0, f"pnpm install --frozen-lockfile: {tail(p.stderr or p.stdout)}")
    ts = json.loads(re.sub(r"//.*", "", (WEB / "tsconfig.json").read_text())) if (WEB / "tsconfig.json").is_file() else {}
    require(ts.get("compilerOptions", {}).get("strict") is True, "web/tsconfig.json must set compilerOptions.strict: true")
    p = pnpm(["exec", "tsc", "--noEmit"])
    require(p.returncode == 0, f"tsc --noEmit: {tail(p.stdout or p.stderr)}")
    return "lockfile install, TypeScript strict, tsc clean"


def c_parity_tests() -> str:
    report = tmpdir() / "vitest.json"
    p = pnpm(["exec", "vitest", "run", "--reporter=json", f"--outputFile={report}"])
    require(report.is_file(), f"vitest wrote no JSON report: {tail(p.stderr or p.stdout)}")
    data = json.loads(report.read_text())
    tests = [t for f in data.get("testResults", []) for t in f.get("assertionResults", [])]
    failed = [t["fullName"] for t in tests if t.get("status") != "passed"]
    require(p.returncode == 0 and not failed, f"vitest failures: {failed[:3] or tail(p.stdout)}")
    dp = sum("dp parity" in t["fullName"].lower() for t in tests)
    conj = sum("conjugate parity" in t["fullName"].lower() for t in tests)
    require(dp >= N_DP_CASES, f"{dp} passing 'dp parity' tests, need >= {N_DP_CASES}")
    require(conj >= N_CONJ_CASES, f"{conj} passing 'conjugate parity' tests, need >= {N_CONJ_CASES}")
    return f"{len(tests)} vitest tests pass ({dp} dp parity, {conj} conjugate parity)"


def c_worker() -> str:
    eng = WEB / "lib" / "engine"
    require(eng.is_dir(), "web/lib/engine/ missing")
    names = {p.stem for p in eng.rglob("*.ts")}
    for need in ("dp", "sim", "conjugate"):
        require(any(need in n for n in names), f"web/lib/engine has no {need} module")
    src = "\n".join(p.read_text(errors="ignore") for p in walk(WEB) if p.suffix in {".ts", ".tsx"})
    require(re.search(r"new\s+Worker\s*\(", src) is not None, "no `new Worker(` in web/: the engine must run in a web worker")
    return "engine modules dp/sim/conjugate; used through a web worker"


def page_file(route: str) -> Path | None:
    for cand in ((OUT / route / "index.html") if route else (OUT / "index.html"), OUT / f"{route}.html"):
        if cand.is_file():
            return cand
    return None


def c_static_export() -> str:
    if OUT.exists():
        shutil.rmtree(OUT)
    p = pnpm(["build"], 2400)
    require(p.returncode == 0, f"pnpm build: {tail(p.stdout + p.stderr)}")
    missing = [name for name, r in ROUTES.items() if page_file(r) is None]
    require(not missing, f"static export lacks pages: {missing} (web/out/)")
    nodisc = [name for name, r in ROUTES.items() if DISCLAIMER not in visible_text(page_file(r))]  # type: ignore[arg-type]
    require(not nodisc, f"footer disclaimer missing on: {nodisc}")
    return f"{len(ROUTES)} pages exported to web/out/, each with the disclaimer"


# ------------------------------------------------------------------ served checks


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_: Any) -> None:
        pass


def server() -> str:
    if "url" not in _cache:
        require(OUT.is_dir(), "web/out/ missing; build failed")
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        handler = functools.partial(_Quiet, directory=str(OUT))
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        _cache["httpd"] = httpd
        _cache["url"] = f"http://127.0.0.1:{port}"
    return _cache["url"]


def url_of(route: str) -> str:
    f = page_file(route)
    require(f is not None, f"page {route or '/'} missing")
    rel = f.relative_to(OUT).as_posix()
    rel = rel[: -len("index.html")] if rel.endswith("index.html") else rel
    return f"{server()}/{rel}"


def chromium_path() -> str:
    if "chrome" not in _cache:
        js = "const {chromium}=require('playwright');console.log(chromium.executablePath())"
        p = run(["node", "-e", js], 120, cwd=WEB)
        path = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""
        require(p.returncode == 0 and Path(path).is_file(),
                "Playwright Chromium not found: add playwright to web/ and run `pnpm exec playwright install chromium`")
        _cache["chrome"] = path
    return _cache["chrome"]


def c_lighthouse() -> str:
    chrome = chromium_path()
    scores = {}
    for name, route in ROUTES.items():
        out = tmpdir() / f"lh-{name}.json"
        p = pnpm(["exec", "lighthouse", url_of(route), "--only-categories=accessibility",
                  "--output=json", f"--output-path={out}", "--quiet",
                  "--chrome-flags=--headless=new --no-sandbox"], 600)
        if p.returncode != 0 or not out.is_file():
            p = run(["pnpm", "exec", "lighthouse", url_of(route), "--only-categories=accessibility",
                     "--output=json", f"--output-path={out}", "--quiet",
                     "--chrome-flags=--headless=new --no-sandbox"], 600, cwd=WEB, env={"CHROME_PATH": chrome})
        require(out.is_file(), f"lighthouse failed on {name}: {tail(p.stderr or p.stdout)}")
        score = json.loads(out.read_text())["categories"]["accessibility"]["score"]
        require(score is not None, f"{name}: no accessibility score")
        scores[name] = round(float(score) * 100)
    low = {k: v for k, v in scores.items() if v < LIGHTHOUSE_MIN}
    require(not low, f"accessibility below {LIGHTHOUSE_MIN}: {low}")
    return ", ".join(f"{k} {v}" for k, v in scores.items())


SMOKE_JS = r"""
const { chromium } = require('playwright');
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 375, height: 812 } });
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  await page.goto(process.argv[2], { waitUntil: 'networkidle' });
  const slider = page.getByRole('slider');
  await slider.waitFor({ timeout: 20000 });
  if (await slider.count() !== 1) throw new Error('expected exactly one slider, found ' + await slider.count());
  await slider.focus();
  const v0 = Number(await slider.getAttribute('aria-valuenow'));
  await page.keyboard.press('ArrowRight');
  await page.waitForTimeout(300);
  const v1 = Number(await slider.getAttribute('aria-valuenow'));
  await page.keyboard.press('ArrowLeft');
  await page.waitForTimeout(300);
  const v2 = Number(await slider.getAttribute('aria-valuenow'));
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  await browser.close();
  console.log(JSON.stringify({ v0, v1, v2, overflow, errors }));
})().catch(e => { console.error(String(e)); process.exit(1); });
"""


def c_smoke() -> str:
    chromium_path()
    script = WEB / ".gate4-smoke.cjs"
    script.write_text(SMOKE_JS)
    try:
        p = run(["node", str(script), url_of("replay")], 180, cwd=WEB)
    finally:
        script.unlink(missing_ok=True)
    require(p.returncode == 0, f"smoke test failed: {tail(p.stderr or p.stdout)}")
    r = json.loads(p.stdout.strip().splitlines()[-1])
    require(all(isinstance(r[k], (int, float)) and math.isfinite(r[k]) for k in ("v0", "v1", "v2")),
            "slider has no numeric aria-valuenow")
    require(r["v1"] == r["v0"] + 1 and r["v2"] == r["v0"], f"arrow keys did not step one lap: {r['v0']} -> {r['v1']} -> {r['v2']}")
    require(r["overflow"] <= 0, f"page scrolls horizontally at 375 px ({r['overflow']} px)")
    require(not r["errors"], f"page errors: {r['errors'][:2]}")
    return f"375 px: slider {r['v0']} -> {r['v1']} -> {r['v2']} with arrow keys, no overflow"


# ------------------------------------------------------------------ numbers and branding


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in ("script", "style", "noscript", "template"):
            self._skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript", "template") and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def visible_text(path: Path) -> str:
    t = _Text()
    t.feed(path.read_text(errors="ignore"))
    return re.sub(r"\s+", " ", " ".join(t.parts))


NUM = re.compile(r"(?<![\w.§#/-])-?\d[\d,]*(?:\.\d+)?%?(?![\w])")


def source_values() -> list[float]:
    vals: list[float] = []
    for base in (ROOT / "reports", ROOT / "scores", SITE_DATA):
        for p in walk(base):
            if p.suffix.lower() not in {".csv", ".json", ".md"}:
                continue
            for m in re.finditer(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", p.read_text(errors="ignore")):
                try:
                    vals.append(float(m.group(0)))
                except ValueError:
                    pass
    return vals


def traced(token: str, values: np.ndarray) -> bool:
    pct = token.endswith("%")
    s = token.rstrip("%").replace(",", "")
    x = float(s)
    decimals = len(s.split(".")[1]) if "." in s else 0
    tol = 0.5 * 10 ** (-decimals) + 1e-9
    cands = [x] + ([x / 100] if pct else [])
    for c in cands:
        t = tol if c == x else tol / 100
        if np.any(np.abs(values - c) <= t):
            return True
    return False


def c_numbers_traceable() -> str:
    values = np.asarray(source_values(), dtype=float)
    require(len(values) > 0, "no numbers in reports/, scores/ or site-data/")
    missing: list[str] = []
    n = 0
    for name, route in ROUTES.items():
        f = page_file(route)
        require(f is not None, f"page {name} missing")
        text = visible_text(f).replace(DISCLAIMER, "")
        text = re.sub(r"§\s*\d+(?:\.\d+)*(?:\s*#\d+)?", " ", text)
        for m in NUM.finditer(text):
            tok = m.group(0)
            core = tok.rstrip("%").replace(",", "")
            if "." not in core and not tok.endswith("%"):
                iv = int(core)
                if abs(iv) <= 10 or 1990 <= iv <= 2100:
                    continue
            n += 1
            if not traced(tok, values):
                missing.append(f"{name}:{tok}")
    require(not missing, f"{len(missing)} numbers not found in reports/, scores/ or site-data/: {missing[:8]}")
    return f"{n} numbers on {len(ROUTES)} pages all traced"


def c_branding() -> str:
    files = walk(WEB) + walk(SITE_DATA)
    bad_names = []
    for p in files:
        if p.suffix.lower() in ASSET_EXT:
            stem = re.sub(r"[^a-z0-9-]", "", p.stem.lower())
            for term in BRAND_TERMS:
                if re.search(rf"(^|[-_]){re.escape(term)}($|[-_])", stem) or (len(term) > 3 and term in stem):
                    bad_names.append(str(p.relative_to(ROOT)))
                    break
    require(not bad_names, f"asset filenames with F1/team terms: {bad_names[:5]}")
    hex_re = re.compile(r"#(" + "|".join(h for h in TEAM_HEX if len(h) == 6) + r")\b", re.I)
    official = re.compile(r"\bofficial\b", re.I)
    hits_hex, hits_off = [], []
    for p in files:
        if p.suffix.lower() not in TEXT_EXT:
            continue
        text = p.read_text(errors="ignore")
        if hex_re.search(text):
            hits_hex.append(str(p.relative_to(ROOT)))
        if official.search(text):
            hits_off.append(str(p.relative_to(ROOT)))
    require(not hits_hex, f"team hex colours in: {hits_hex[:5]}")
    require(not hits_off, f'the word "official" in: {hits_off[:5]}')
    return f"{len(files)} files: no branded asset names, team hex colours or 'official'"


def c_make(target: str) -> Callable[[], str]:
    def check() -> str:
        p = run(["make", target], 1800)
        require(p.returncode == 0, f"exit {p.returncode}: {tail(p.stdout + p.stderr)}")
        return "exit 0"
    return check


# ------------------------------------------------------------------ main


def main() -> int:
    checks: list[tuple[str, str, Callable[[], str]]] = [
        ("4.01", "golden DP cases reproduce under Python (§7.4 #7)", c_golden_dp),
        ("4.02", "golden conjugate-update cases are exact (§6.1)", c_golden_conjugate),
        ("4.03", "golden cases and site-data/ equal a fresh export", c_exports_reproducible),
        ("4.04", "web/ installs from lockfile; TypeScript strict", c_web_install),
        ("4.05", "Python↔TS parity suite passes (vitest)", c_parity_tests),
        ("4.06", "engine modules run in a web worker (§10.4)", c_worker),
        ("4.07", "6 pages build as a static export (§10.3)", c_static_export),
        ("4.08", f"Lighthouse accessibility >= {LIGHTHOUSE_MIN} on every page", c_lighthouse),
        ("4.09", "375 px smoke: replay slider moves with arrow keys", c_smoke),
        ("4.10", "every number on the site is in reports/, scores/ or site-data/", c_numbers_traceable),
        ("4.11", "no F1/team asset names, team hex colours or 'official'", c_branding),
        ("4.12", "`make lint` passes", c_make("lint")),
        ("4.13", "`make test` passes", c_make("test")),
    ]
    results: list[Result] = []
    try:
        for cid, title, fn in checks:
            try:
                results.append(Result(cid, title, "PASS", fn()))
            except CheckSkipped as e:
                results.append(Result(cid, title, "SKIP", str(e)))
            except CheckFailed as e:
                results.append(Result(cid, title, "FAIL", str(e)))
            except Exception as e:  # noqa: BLE001 - a crashing check is a failing check
                results.append(Result(cid, title, "FAIL", f"{type(e).__name__}: {e}"))
            r = results[-1]
            print(f"{r.status:<4} {r.cid} {r.title}" + (f" — {r.detail}" if r.detail else ""), flush=True)
    finally:
        if "httpd" in _cache:
            _cache["httpd"].shutdown()
        if "tmp" in _cache:
            shutil.rmtree(_cache["tmp"], ignore_errors=True)
    n_fail = sum(r.status == "FAIL" for r in results)
    n_skip = sum(r.status == "SKIP" for r in results)
    n_pass = sum(r.status == "PASS" for r in results)
    passed = n_fail == 0 and n_skip == 0
    print(f"GATE 4: {'PASS' if passed else 'FAIL'} ({n_pass}/{len(results)} checks passed)")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
