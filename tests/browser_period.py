"""Desktop/mobile Chromium checks for the regional period map."""
import os
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from test_qa import AuditPublication
from test_science import NIGHT

HOUR = timedelta(hours=1)


def episode_records(rows, surface):
    runs = []
    for index, row in enumerate(rows):
        if not (row[surface]["index"] is not None and row[surface]["index"] > 0):
            continue
        if not runs or index != runs[-1][1] + 1:
            runs.append([index, index])
        else:
            runs[-1][1] = index
    episodes = []
    for first, last in runs:
        previous = rows[first - 1][surface]["index"] if first else None
        next_index = last + 1
        next_value = rows[next_index][surface]["index"] if next_index < len(rows) else None
        onset = "first_sample" if first == 0 else "bracketed" if previous == 0 else "after_gap"
        ending = "horizon" if last == len(rows) - 1 else "gap" if next_value is None else "bracketed"
        window = {"onset_status": onset, "ending_status": ending,
                  "onset_by": rows[first]["state_time"], "last_positive": rows[last]["state_time"]}
        if onset == "bracketed":
            window["onset_after"] = rows[first]["interval_start"]
        if ending == "bracketed":
            window["ending_by"] = rows[next_index]["state_time"]
        episodes.append(window)
    return episodes


def positive_fixture():
    document = AuditPublication().document(lambda i, lead, s: i < 20, lambda i: i < 20)
    point = document["points"][0]
    for surface in ("bridge", "road"):
        rows = point["hours"]
        for index, row in enumerate(rows):
            risk = row[surface]
            risk.update(index=0, pavement_c=-4.0 + index / 10, snow_status="below_indicator",
                        mechanism="None", confidence="Limited")
        point["episodes"][surface] = []
    bridge = [row["bridge"] for row in point["hours"]]
    bridge[2].update(index=7, mechanism="Active icing", pavement_c=-7.0)
    bridge[3].update(index=1, mechanism="Residual moisture refreezing", pavement_c=-8.0)
    bridge[6].update(index=4, mechanism="Active icing", pavement_c=-10.0)
    bridge[7].update(index=2, mechanism="Active icing", pavement_c=-9.0)
    bridge[8].update(index=None, pavement_c=None, snow_status="unknown", confidence="Unavailable")
    bridge[9].update(snow_status="unassessed", snow_swe_mm=1.0)
    point["episodes"]["bridge"] = episode_records(point["hours"], "bridge")
    road = [row["road"] for row in point["hours"]]
    road[10].update(index=3, mechanism="Residual moisture refreezing", pavement_c=-2.0)
    point["episodes"]["road"] = episode_records(point["hours"], "road")
    return document


def rebase(document, start):
    result = deepcopy(document)
    result["generated_at"] = start.isoformat()
    for point in result["points"]:
        for index, row in enumerate(point["hours"]):
            when = start + index * HOUR
            row["interval_start"] = when.isoformat()
            row["state_time"] = (when + HOUR).isoformat()
        point["episodes"] = {surface: episode_records(point["hours"], surface)
                             for surface in ("bridge", "road")}
    return result


def setup_page(browser, url, fixture, width, height, now):
    page = browser.new_page(viewport={"width": width, "height": height},
                            has_touch=width < 500, is_mobile=width < 500)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.clock.install(time=now)
    page.route("https://tile.openstreetmap.org/**",
               lambda route: route.fulfill(path=Path(__file__).resolve().parents[1] / "site/vendor/images/layers.png"))
    page.route("**/forecast.json", lambda route: route.fulfill(json=fixture))
    page.goto(url)
    expect(page.locator("#map-mode")).to_be_enabled()
    expect(page.locator(".leaflet-marker-icon")).to_have_count(30)
    return page, errors


def main():
    root = Path(__file__).resolve().parents[1] / "site"
    fixture = positive_fixture()
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=root))
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get("BLACKICE_CHROMIUM", "/usr/bin/chromium"))
            for width, height in ((1440, 900), (390, 844)):
                page, errors = setup_page(browser, url, fixture, width, height, NIGHT + timedelta(minutes=20))
                expect(page.locator("#summary-heading")).to_have_text("Modeled mechanisms this hour")
                center_before = page.locator("#map .leaflet-tile-pane").get_attribute("style")
                page.locator("#map-mode").select_option("period")
                expect(page.locator("#hour-controls")).to_be_hidden()
                expect(page.locator("#period-range")).to_contain_text("Forecast period:")
                expect(page.locator("#period-range")).to_contain_text("3:00 AM CST")
                expect(page.locator("#summary-heading")).to_have_text("Regional period coverage")
                expect(page.locator("#episodes")).to_contain_text("Episode 1")
                expect(page.locator("#episodes")).to_contain_text("Episode 2")
                expect(page.locator("#episodes")).to_contain_text("Ending censored by an unknown-data gap")
                expect(page.locator("#hour-detail")).to_contain_text("Minimum estimated surface temperature")
                expect(page.locator("#hour-detail")).to_contain_text("snow and compacted-snow hazards remain unassessed")
                center_after = page.locator("#map .leaflet-tile-pane").get_attribute("style")
                assert center_before == center_after, "period mode moved the map"
                page.locator("#period-length").select_option("48")
                expect(page.locator("#period-range")).to_contain_text("48 contiguous hourly intervals")
                page.locator("#period-length").select_option("72")
                expect(page.locator("#period-range")).to_contain_text("72 contiguous hourly intervals")
                page.locator("input[name=surface][value=road]").check()
                expect(page.locator("#episodes")).to_contain_text("Episode 1")
                expect(page.locator("#episodes")).not_to_contain_text("Episode 2")
                page.locator("input[name=surface][value=bridge]").check()
                page.locator("#map-mode").select_option("hourly")
                expect(page.locator("#hour-controls")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                assert not errors, errors
                page.close()
                print(f"Period map desktop/mobile checks passed at {width}×{height}", flush=True)

            stale = positive_fixture()
            stale["points"][0]["hours"][2]["bridge"].update(index=0, mechanism="None")
            stale["points"][0]["hours"][5]["bridge"].update(index=5, mechanism="Active icing")
            stale["points"][0]["episodes"]["bridge"] = episode_records(stale["points"][0]["hours"], "bridge")
            page, errors = setup_page(browser, url, stale, 1280, 800, NIGHT + timedelta(hours=4, minutes=1))
            expect(page.locator("#notice")).to_contain_text("Stale")
            page.locator("#map-mode").select_option("period")
            expect(page.locator("#period-range")).to_contain_text("24 contiguous hourly intervals")
            assert "7:00 AM CST" in page.locator("#period-range").inner_text()
            expect(page.locator("#hour-detail")).to_contain_text("Positive modeled icing signal present")
            page.locator("#period-length").select_option("72")
            expect(page.locator("#period-range")).to_contain_text("period incomplete, not shortened")
            expect(page.locator("#hour-detail")).to_contain_text("68 of 72 hourly rows are available")
            page.close()

            expired = positive_fixture()
            page, errors = setup_page(browser, url, expired, 1280, 800, NIGHT + timedelta(hours=72))
            expect(page.locator("#notice")).to_contain_text("Expired")
            page.locator("#map-mode").select_option("period")
            expect(page.locator("#period-range")).to_contain_text("Expired · historical period only")
            expect(page.locator("#summary")).to_contain_text("no future regional guidance")
            expect(page.locator(".period-marker").first).to_have_text("H")
            page.locator("#map-mode").select_option("hourly")
            expect(page.locator("#valid")).to_contain_text("Historical forecast")
            assert not errors, errors
            page.close()

            for start, start_label, end_label in (
                (datetime(2025, 3, 9, 6, tzinfo=timezone.utc), "12:00 AM CST", "1:00 AM CDT"),
                (datetime(2025, 11, 2, 5, tzinfo=timezone.utc), "12:00 AM CDT", "11:00 PM CST"),
            ):
                dst_fixture = rebase(fixture, start)
                page, errors = setup_page(browser, url, dst_fixture, 1280, 800, start)
                page.locator("#map-mode").select_option("period")
                expect(page.locator("#period-range")).to_contain_text(start_label)
                expect(page.locator("#period-range")).to_contain_text(end_label)
                assert not errors, errors
                page.close()
            print("Stale, expired and spring/fall DST period checks passed", flush=True)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
