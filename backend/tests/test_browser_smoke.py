"""Headless Microsoft Edge end-to-end smoke test verifying Dark Mode, 350+ UK map, and 4-nation postcode search."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import httpx
import pytest
from playwright.sync_api import Route, sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
FRONTEND_DIR = REPO_ROOT / "frontend"
LIVE_DB_PATH = REPO_ROOT / "data" / "uk_atlas.db"
EDGE_PATH = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


def _kill_process_tree(proc: subprocess.Popen[Any] | None) -> None:
    if proc is None:
        return
    try:
        if proc.poll() is None:
            subprocess.run(
                ["taskkill.exe", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                text=True,
                timeout=15,
            )
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    try:
        proc.wait(timeout=5)
    except Exception:
        pass


def _is_port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def _pick_isolated_port(preferred: int) -> int:
    if not _is_port_open("127.0.0.1", preferred):
        return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_http_200(url: str, proc: subprocess.Popen[Any], timeout_s: float = 30.0) -> None:
    deadline = time.perf_counter() + timeout_s
    last_err: Exception | None = None
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            out = ""
            if proc.stdout:
                out = proc.stdout.read()
            raise RuntimeError(
                f"Process exited early (rc={proc.returncode}) while waiting for {url}:\n{out}"
            )
        try:
            with urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception as exc:
            last_err = exc
            time.sleep(0.25)
    raise TimeoutError(f"Timed out waiting for HTTP 200 at {url}: {last_err}")


@pytest.fixture(scope="module")
def live_servers():
    """Start isolated FastAPI (0.0.0.0:8100) and Next.js production server (0.0.0.0:3100) without disturbing 3000/8000."""
    assert LIVE_DB_PATH.exists(), f"Seeded SQLite database missing at {LIVE_DB_PATH}"
    assert (FRONTEND_DIR / ".next" / "BUILD_ID").exists(), (
        "frontend/.next/BUILD_ID missing — run npm.cmd run build first"
    )
    assert EDGE_PATH.exists(), f"Microsoft Edge binary not found at {EDGE_PATH}"

    backend_port = _pick_isolated_port(8100)
    frontend_port = _pick_isolated_port(3100)

    cors_origins = ",".join(
        [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://[::1]:3000",
            f"http://localhost:{frontend_port}",
            f"http://127.0.0.1:{frontend_port}",
            f"http://[::1]:{frontend_port}",
        ]
    )

    env = os.environ.copy()
    env.pop("DATABASE_URL", None)
    env["SQLITE_DB_PATH"] = str(LIVE_DB_PATH)
    env["DB_AUTO_FALLBACK"] = "true"
    env["CORS_ORIGINS"] = cors_origins
    env["NEXT_PUBLIC_API_URL"] = f"http://localhost:{backend_port}"
    env["PYTHONPATH"] = str(REPO_ROOT)

    backend_proc: subprocess.Popen[str] | None = None
    frontend_proc: subprocess.Popen[str] | None = None

    try:
        backend_proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "0.0.0.0",
                "--port",
                str(backend_port),
            ],
            cwd=str(BACKEND_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        _wait_for_http_200(
            f"http://127.0.0.1:{backend_port}/api/v1/health",
            backend_proc,
            timeout_s=30.0,
        )

        frontend_proc = subprocess.Popen(
            ["npm.cmd", "run", "start", "--", "-H", "0.0.0.0", "-p", str(frontend_port)],
            cwd=str(FRONTEND_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        _wait_for_http_200(
            f"http://127.0.0.1:{frontend_port}",
            frontend_proc,
            timeout_s=30.0,
        )

        yield {
            "backend_port": backend_port,
            "frontend_port": frontend_port,
            "backend_url": f"http://localhost:{backend_port}",
            "frontend_url": f"http://localhost:{frontend_port}",
        }
    finally:
        _kill_process_tree(frontend_proc)
        _kill_process_tree(backend_proc)
        time.sleep(0.5)
        assert not _is_port_open("127.0.0.1", frontend_port), (
            f"Orphan process still listening on port {frontend_port}"
        )
        assert not _is_port_open("127.0.0.1", backend_port), (
            f"Orphan process still listening on port {backend_port}"
        )


def _attach_test_backend_proxy(page: Any, backend_port: int) -> None:
    if backend_port != 8000:
        def _forward_to_test_backend(route: Route) -> None:
            target_url = route.request.url.replace(
                "http://localhost:8000", f"http://localhost:{backend_port}"
            )
            resp = route.fetch(url=target_url)
            route.fulfill(response=resp)

        page.route("http://localhost:8000/**", _forward_to_test_backend)


def _attach_error_listeners(page: Any) -> dict[str, list[str]]:
    logs: dict[str, list[str]] = {
        "console_errors": [],
        "page_errors": [],
        "failed_requests": [],
        "http_errors": [],
        "choropleth_urls": [],
    }
    page.on(
        "console",
        lambda msg: logs["console_errors"].append(
            f"[{msg.type}] {msg.text} (loc={msg.location})"
        )
        if msg.type == "error"
        else None,
    )
    page.on("pageerror", lambda err: logs["page_errors"].append(str(err)))
    page.on(
        "requestfailed",
        lambda req: logs["failed_requests"].append(f"{req.method} {req.url} -> {req.failure}"),
    )
    page.on(
        "response",
        lambda resp: (
            logs["http_errors"].append(f"{resp.status} {resp.url}")
            if resp.status >= 400
            else None,
            logs["choropleth_urls"].append(resp.url)
            if "/api/v1/map/choropleth" in resp.url and resp.status == 200
            else None,
        ),
    )
    return logs


def _assert_zero_errors(logs: dict[str, list[str]], label: str) -> None:
    assert not logs["failed_requests"], f"Failed requests on {label}: {logs['failed_requests']}"
    assert not logs["http_errors"], (
        f"HTTP >=400 responses on {label}: {logs['http_errors']} | console={logs['console_errors']}"
    )
    assert not logs["console_errors"], f"Console errors on {label}: {logs['console_errors']}"
    assert not logs["page_errors"], f"Uncaught page errors on {label}: {logs['page_errors']}"


def _get_theme_state(page: Any) -> dict[str, Any]:
    return page.evaluate(
        """() => ({
            hasDarkClass: document.documentElement.classList.contains('dark'),
            bodyBg: getComputedStyle(document.body).backgroundColor,
            storedTheme: window.localStorage.getItem('atlas-theme'),
        })"""
    )


def test_edge_headless_dark_mode_nationwide_map_and_four_nations_search(
    live_servers: dict[str, Any],
) -> None:
    """Verify default Dark Mode, theme toggle persistence, 350+ UK choropleth map, and 4-nation postcode search."""
    backend_port = int(live_servers["backend_port"])
    frontend_url = str(live_servers["frontend_url"])

    overview_resp = httpx.get(f"http://127.0.0.1:{backend_port}/api/v1/overview", timeout=5.0)
    assert overview_resp.status_code == 200
    overview = overview_resp.json()
    ytd_arrivals_formatted = f"{overview['small_boats']['ytd_arrivals']:,}"
    backlog_formatted = f"{overview['asylum_pipeline']['total_backlog']:,}"

    choropleth_resp = httpx.get(
        f"http://127.0.0.1:{backend_port}/api/v1/map/choropleth",
        params={"metric": "asylum_per_1000"},
        timeout=5.0,
    )
    assert choropleth_resp.status_code == 200
    choropleth_count = len(choropleth_resp.json()["features"])
    assert choropleth_count > 340

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=str(EDGE_PATH),
            headless=True,
        )
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            page = context.new_page()
            _attach_test_backend_proxy(page, backend_port)
            logs = _attach_error_listeners(page)

            # 1. Load homepage `/` and verify default Dark Mode + < 3.0s timing + 0 errors
            t0 = time.perf_counter()
            resp = page.goto(f"{frontend_url}/", wait_until="load", timeout=15000)
            home_load_s = time.perf_counter() - t0
            page.wait_for_load_state("networkidle", timeout=15000)
            home_idle_s = time.perf_counter() - t0

            assert resp is not None and resp.status == 200
            assert home_idle_s < 3.0, (
                f"Homepage load exceeded 3.0s budget: load={home_load_s:.3f}s idle={home_idle_s:.3f}s"
            )

            dark_state = _get_theme_state(page)
            assert dark_state["hasDarkClass"] is True, f"Expected default dark class on <html>, got {dark_state}"
            assert dark_state["bodyBg"] == "rgb(11, 17, 32)", (
                f"Expected dark body bg rgb(11, 17, 32), got {dark_state['bodyBg']}"
            )

            body_text = page.locator("body").inner_text().strip()
            body_lower = body_text.lower()
            for expected in (
                "UK Migration, Asylum Support & Local Housing Atlas",
                ytd_arrivals_formatted,
                backlog_formatted,
                "Not Published in Official Records",
            ):
                assert expected.lower() in body_lower, f"Missing expected text {expected!r} on /"

            # 2. Verify Navbar #global-council-search clearance at 1280px
            header_box = page.locator("header").first.bounding_box()
            input_box = page.locator("#global-council-search").bounding_box()
            assert header_box is not None and input_box is not None
            input_right = input_box["x"] + input_box["width"]
            header_right = header_box["x"] + header_box["width"]
            assert input_right <= header_right - 4 and input_right <= 1276, (
                f"#global-council-search clipped: input_right={input_right:.1f}, header_right={header_right:.1f}"
            )

            # 3. Verify homepage MapLibre map renders >340 council choropleth cleanly in Dark Mode
            assert len(logs["choropleth_urls"]) >= 1, (
                "Homepage did not fetch /api/v1/map/choropleth!"
            )
            map_container = page.locator(
                '[aria-label^="Interactive UK Local Authority Choropleth Map"]'
            ).first
            map_container.wait_for(state="visible", timeout=5000)
            map_box = map_container.bounding_box()
            assert map_box is not None and map_box["width"] >= 300 and map_box["height"] >= 350

            canvas = map_container.locator("canvas").first
            if canvas.count() > 0 and canvas.is_visible():
                # Wait briefly for MapLibre frame after choropleth GeoJSON loads
                page.wait_for_timeout(300)
                labels = map_container.locator(".atlas-map-label")
                label_count = labels.count()
                assert 5 <= label_count <= 20, (
                    f"Expected top-10 uncluttered regional callout pills (5..20), found {label_count}"
                )
                in_bounds = 0
                for idx in range(label_count):
                    lbox = labels.nth(idx).bounding_box()
                    if lbox is not None:
                        cx = lbox["x"] + lbox["width"] / 2.0
                        cy = lbox["y"] + lbox["height"] / 2.0
                        if (
                            map_box["x"] <= cx <= map_box["x"] + map_box["width"]
                            and map_box["y"] <= cy <= map_box["y"] + map_box["height"]
                        ):
                            in_bounds += 1
                assert in_bounds >= 5, f"Only {in_bounds}/{label_count} callout labels inside map bounds"

                canvas_stats = page.evaluate(
                    """() => {
                        const c = document.querySelector('[aria-label^="Interactive UK Local Authority Choropleth Map"] canvas');
                        if (!c) return { colors: 0, avgLuma: 255 };
                        const tmp = document.createElement('canvas');
                        tmp.width = 120;
                        tmp.height = 80;
                        const ctx = tmp.getContext('2d');
                        if (!ctx) return { colors: 0, avgLuma: 255 };
                        ctx.drawImage(c, 0, 0, tmp.width, tmp.height);
                        const data = ctx.getImageData(0, 0, tmp.width, tmp.height).data;
                        const colors = new Set();
                        let lumaSum = 0;
                        let count = 0;
                        for (let i = 0; i < data.length; i += 16) {
                            if (data[i + 3] > 0) {
                                colors.add(`${data[i] >> 4},${data[i+1] >> 4},${data[i+2] >> 4}`);
                                lumaSum += 0.299 * data[i] + 0.587 * data[i+1] + 0.114 * data[i+2];
                                count++;
                            }
                        }
                        return { colors: colors.size, avgLuma: count ? Math.round(lumaSum / count) : 255 };
                    }"""
                )
                assert canvas_stats["colors"] >= 3, f"MapLibre canvas appears blank: {canvas_stats}"
                assert canvas_stats["avgLuma"] < 120, (
                    f"Expected dark basemap in Dark Mode, got bright avgLuma={canvas_stats['avgLuma']}"
                )
                map_summary_str = (
                    f"maplibre(features={choropleth_count},callouts={in_bounds}/{label_count},"
                    f"colors={canvas_stats['colors']},darkLuma={canvas_stats['avgLuma']})"
                )
            else:
                svg_map = map_container.locator(
                    'svg[aria-label="United Kingdom Local Authority Choropleth Map"]'
                )
                assert svg_map.count() > 0 and svg_map.is_visible()
                paths_count = svg_map.locator("path").count()
                assert paths_count >= 2
                map_summary_str = f"svg-fallback(paths={paths_count})"

            _assert_zero_errors(logs, "/")

            # 4. Click [data-testid="theme-toggle"] -> Light Mode -> navigate to /councils -> persists -> toggle back to Dark
            toggle_btn = page.locator('[data-testid="theme-toggle"]').first
            toggle_btn.wait_for(state="visible", timeout=5000)
            toggle_btn.click()

            page.wait_for_function(
                "() => !document.documentElement.classList.contains('dark') && getComputedStyle(document.body).backgroundColor === 'rgb(248, 250, 252)'",
                timeout=3000,
            )
            light_state = _get_theme_state(page)
            assert light_state["hasDarkClass"] is False
            assert light_state["bodyBg"] == "rgb(248, 250, 252)", (
                f"Expected light body bg rgb(248, 250, 252), got {light_state['bodyBg']}"
            )
            assert light_state["storedTheme"] == "light"

            # Navigate to /councils and verify Light Mode persists across navigation
            t1 = time.perf_counter()
            r_councils = page.goto(f"{frontend_url}/councils", wait_until="load", timeout=15000)
            councils_load_s = time.perf_counter() - t1
            page.wait_for_load_state("networkidle", timeout=15000)
            councils_idle_s = time.perf_counter() - t1
            assert r_councils is not None and r_councils.status == 200

            persisted_light = _get_theme_state(page)
            assert persisted_light["hasDarkClass"] is False, (
                f"Light Mode did not persist across navigation to /councils: {persisted_light}"
            )
            assert persisted_light["bodyBg"] == "rgb(248, 250, 252)"
            assert persisted_light["storedTheme"] == "light"

            # Toggle back to Dark Mode on /councils
            page.locator('[data-testid="theme-toggle"]').first.click()
            page.wait_for_function(
                "() => document.documentElement.classList.contains('dark') && getComputedStyle(document.body).backgroundColor === 'rgb(11, 17, 32)'",
                timeout=3000,
            )
            restored_dark = _get_theme_state(page)
            assert restored_dark["hasDarkClass"] is True
            assert restored_dark["bodyBg"] == "rgb(11, 17, 32)"
            assert restored_dark["storedTheme"] == "dark"

            # 5. Verify 4-nation postcode resolution on /councils
            filter_input = page.locator("#council-directory-filter")
            filter_input.wait_for(state="visible", timeout=5000)

            four_nation_cases = [
                ("CT16 1AA", "Dover", "E07000108"),
                ("EH1 1YZ", "Edinburgh", "S12000036"),
                ("CF10 1EP", "Cardiff", "W06000015"),
                ("BT1 5GS", "Belfast", "N09000003"),
            ]
            resolved_badges: list[str] = []
            for postcode, expected_name, expected_lad in four_nation_cases:
                filter_input.fill(postcode)
                page.wait_for_function(
                    """([lad]) => {
                        const table = document.querySelector('table');
                        return table && table.textContent && table.textContent.includes(lad);
                    }""",
                    arg=[expected_lad],
                    timeout=5000,
                )
                table_text = page.locator("table").first.inner_text()
                assert expected_name in table_text and expected_lad in table_text, (
                    f"Postcode {postcode} did not display {expected_name} ({expected_lad}) in /councils table"
                )
                resolved_badges.append(f"{postcode}->{expected_name}({expected_lad})")

            _assert_zero_errors(logs, "/councils")

            # 6. Verify /council/E09000033 and /methodology load cleanly in Dark Mode
            t2 = time.perf_counter()
            r_dossier = page.goto(f"{frontend_url}/council/E09000033", wait_until="load", timeout=15000)
            page.wait_for_load_state("networkidle", timeout=15000)
            dossier_idle_s = time.perf_counter() - t2
            assert r_dossier is not None and r_dossier.status == 200
            dossier_text = page.locator("body").inner_text()
            assert "Westminster" in dossier_text and "E09000033" in dossier_text
            assert _get_theme_state(page)["hasDarkClass"] is True

            t3 = time.perf_counter()
            r_meth = page.goto(f"{frontend_url}/methodology", wait_until="load", timeout=15000)
            page.wait_for_load_state("networkidle", timeout=15000)
            meth_idle_s = time.perf_counter() - t3
            assert r_meth is not None and r_meth.status == 200
            meth_text = page.locator("body").inner_text().lower()
            assert "home office" in meth_text and "not published in official records" in meth_text
            assert _get_theme_state(page)["hasDarkClass"] is True

            _assert_zero_errors(logs, "/council/E09000033 + /methodology")

            print(
                f"\n[EDGE E2E 1280x800 DARK+NATIONWIDE (frontend:{live_servers['frontend_port']} backend:{backend_port})] "
                f"/: load={home_load_s:.3f}s idle={home_idle_s:.3f}s theme=dark({dark_state['bodyBg']})->light({light_state['bodyBg']})->dark "
                f"{map_summary_str} navbar_right={input_right:.1f}px/{header_right:.1f}px | "
                f"/councils: load={councils_load_s:.3f}s idle={councils_idle_s:.3f}s [{', '.join(resolved_badges)}] | "
                f"/council/E09000033: idle={dossier_idle_s:.3f}s | /methodology: idle={meth_idle_s:.3f}s"
            )
            context.close()
        finally:
            browser.close()
