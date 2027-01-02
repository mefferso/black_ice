"""Desktop/mobile Chromium checks for the regional period map."""
import os
import re
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from blackice.cadence import STALE_AFTER_HOURS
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
            browser = playwright.chromium.launch(executable_path=os.environ.get("BLACKICE_CHROMIUM"))
            for width, height in ((1440, 900), (390, 844)):
                page, errors = setup_page(browser, url, fixture, width, height, NIGHT + timedelta(minutes=20))
                expect(page.locator("#summary-heading")).to_have_text("Regional outlook")
                expect(page.locator("#map-mode")).to_have_value("period")
                expect(page.locator("#forecast-heading")).to_have_text("Map")
                expect(page.locator("#valid")).to_be_hidden()
                expect(page.locator("#notice")).to_have_text(re.compile(r"^Updated .+CST$"))
                expect(page.locator("#regional-data-details")).not_to_have_attribute("open", "")
                expect(page.locator("#thermal-evidence")).to_be_hidden()
                expect(page.locator("#coverage-notice")).to_contain_text("Partial coverage")
                page.locator("#regional-data-details summary").click()
                expect(page.locator("#thermal-evidence")).to_be_visible()
                page.locator("#regional-data-details summary").click()
                expect(page.locator("#regional-timeline tbody tr").filter(has_text=fixture["points"][1]["name"]).locator("th small")).to_have_count(0)
                expect(page.locator("#hour-detail")).not_to_contain_text("hourly ice-index samples are known")
                page.locator("#point").select_option("1")
                expect(page.locator("#hour-detail h3")).to_have_text("No modeled icing signal")
                expect(page.locator("#hour-detail")).not_to_contain_text("24/24")
                expect(page.locator("#episodes")).to_be_hidden()
                page.locator("#point").select_option("0")
                expect(page.locator("#period-length")).to_have_value("24")
                # Reference layers must be cartographic only: no extra weather
                # markers or changes in the regional point count.
                expect(page.locator(".route-reference-label")).to_have_count(6)
                if width >= 500:
                    page.locator(".leaflet-control-layers").hover()
                else:
                    page.locator(".leaflet-control-layers-toggle").tap()
                bridges = page.locator(".leaflet-control-layers-overlays label").filter(has_text="Bridge names (reference only)").locator("input")
                expect(bridges).not_to_be_checked()
                bridges.check()
                expect(page.locator(".crossing-reference-label")).to_have_count(10)
                expect(page.locator(".leaflet-marker-icon")).to_have_count(30)
                bridges.uncheck()
                expect(page.locator(".crossing-reference-label")).to_have_count(0)
                expect(page.locator("#regional-timeline")).to_be_visible()
                expect(page.locator("#regional-timeline tbody tr")).to_have_count(30)
                expect(page.locator("#regional-timeline tbody tr").first).to_contain_text(fixture["points"][0]["name"])
                expect(page.locator("#regional-timeline .timeline-cell.is-gap").first).to_be_visible()
                page.locator("#map-layer").select_option("temperature")
                expect(page.locator("#legend")).to_contain_text("Thermal estimates only")
                expect(page.locator(".thermal-marker").first).to_have_attribute("data-icing", "positive-incomplete")
                expect(page.locator(".thermal-marker").first).to_contain_text("14")
                page.locator("#map-layer").select_option("icing")
                page.locator("#timeline-filter").select_option("signals")
                expect(page.locator("#regional-timeline tbody tr")).to_have_count(1)
                page.locator("#regional-timeline .timeline-cell[data-hour='2']").click()
                expect(page.locator("#map-mode")).to_have_value("hourly")
                expect(page.locator("#hour").first).to_have_value("2")
                expect(page.locator("#chart-readout")).to_contain_text("6:00 AM CST")
                page.locator("#chart-hour").fill("3")
                expect(page.locator("#hour")).to_have_value("3")
                page.locator("#chart-length").select_option("24")
                expect(page.locator("#chart-readout")).to_contain_text("7:00 AM CST")
                page.locator("#timeline-filter").select_option("all")
                center_before = page.locator("#map .leaflet-tile-pane").get_attribute("style")
                page.locator("#map-mode").select_option("period")
                expect(page.locator("#hour-controls")).to_be_hidden()
                expect(page.locator("#period-range")).to_contain_text("Forecast period:")
                expect(page.locator("#period-range")).to_contain_text("3:00 AM CST")
                expect(page.locator("#summary-heading")).to_have_text("Regional outlook")
                expect(page.locator("#episodes")).to_contain_text("Episode 1")
                expect(page.locator("#episodes")).to_contain_text("Episode 2")
                expect(page.locator("#episodes")).to_contain_text("Ending censored by an unknown-data gap")
                expect(page.locator("#hour-detail")).to_contain_text("Minimum estimated surface temperature")
                expect(page.locator("#hour-detail")).to_contain_text("snow and compacted-snow hazards remain unassessed")
                center_after = page.locator("#map .leaflet-tile-pane").get_attribute("style")
                assert center_before == center_after, "period mode moved the map"
                page.locator("#period-length").select_option("48")
                expect(page.locator("#period-range")).to_contain_text("Forecast period:")
                expect(page.locator("#period-range")).not_to_contain_text("contiguous hourly intervals")
                page.locator("#period-length").select_option("72")
                expect(page.locator("#period-range")).to_contain_text("Forecast period:")
                expect(page.locator("#period-range")).not_to_contain_text("contiguous hourly intervals")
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
            expect(page.locator("#period-range")).not_to_contain_text("contiguous hourly intervals")
            assert "7:00 AM CST" in page.locator("#period-range").inner_text()
            expect(page.locator("#hour-detail")).to_contain_text("Positive modeled icing signal present")
            page.locator("#period-length").select_option("72")
            expect(page.locator("#period-range")).to_contain_text("period incomplete, not shortened")
            expect(page.locator("#hour-detail")).to_contain_text("68 of 72 hourly rows are available")
            page.close()

            # Integration: seven-hour freshness metadata must coexist with
            # a period anchored to the current *hourly* valid interval, including
            # positive carry-in and a visibly incomplete 72h period.
            modern = positive_fixture()
            modern["stale_after_hours"] = STALE_AFTER_HOURS
            for width, height in ((1440, 900), (390, 844)):
                page, errors = setup_page(
                    browser, url, modern, width, height,
                    NIGHT + timedelta(hours=STALE_AFTER_HOURS - 1, minutes=59, seconds=10)
                )
                expect(page.locator("#notice")).not_to_contain_text("Stale")
                page.locator("#map-mode").select_option("period")
                expect(page.locator("#period-range")).to_contain_text("9:00 AM CST")
                page.locator("#period-length").select_option("72")
                expect(page.locator("#hour-detail")).to_contain_text("66 of 72 hourly rows are available")
                page.clock.fast_forward(60_000)
                expect(page.locator("#notice")).to_contain_text("Stale")
                expect(page.locator("#period-range")).to_contain_text("10:00 AM CST")
                expect(page.locator("#hour-detail")).to_contain_text("65 of 72 hourly rows are available")
                expect(page.locator("#hour-detail")).to_contain_text("carry-in")
                expect(page.locator("#episodes")).to_contain_text("1 positive in-period hourly samples")
                page.locator("input[name=surface][value=road]").check()
                page.locator("#period-length").select_option("24")
                expect(page.locator("#period-range")).not_to_contain_text("contiguous hourly intervals")
                expect(page.locator("#episodes")).to_contain_text("Episode 1")
                assert not errors, errors
                page.close()
                print(f"Six-hour cadence/period freshness integration passed at {width}×{height}", flush=True)

            # #57: exactly the preceding endpoint is positive; no fabricated
            # positive hourly sample, including stale and truncated horizons.
            for first in (0, None, 2):
                boundary = positive_fixture()
                point = boundary["points"][0]
                for surface in ("bridge", "road"):
                    for row in point["hours"]:
                        row[surface].update(index=0, mechanism="None", snow_status="below_indicator")
                    point["hours"][0][surface].update(index=4, mechanism="Active icing")
                    point["hours"][1][surface].update(index=first, mechanism="Active icing" if first else "None")
                    point["episodes"][surface] = episode_records(point["hours"], surface)
                page, errors = setup_page(browser, url, boundary, 390, 844, NIGHT + timedelta(hours=1, minutes=20))
                page.locator("#map-mode").select_option("period")
                for surface in ("bridge", "road"):
                    page.locator(f"input[name=surface][value={surface}]").check()
                    for length in ("24", "48", "72"):
                        page.locator("#period-length").select_option(length)
                        expect(page.locator("#hour-detail")).to_contain_text("carry-in")
                        expect(page.locator("#episodes")).to_contain_text("Signal already present at period start")
                        expect(page.locator("#episodes")).to_contain_text(f"{int(first == 2)} positive in-period hourly samples")
                        expect(page.locator("#episodes")).to_contain_text(
                            "Ending censored by an unknown-data gap" if first is None else "Modeled return to zero within")
                        expect(page.locator(".leaflet-marker-icon").first).to_have_attribute("title", re.compile("Signal already present at period start"))
                        expect(page.locator("#elevated button").first).to_contain_text("Signal at period start")
                assert not errors, errors
                page.close()

            # #58: deliberately malformed legacy display fixture, not a valid
            # modern production publication. Neither view may call it positive.
            frost = positive_fixture()
            point = frost["points"][0]
            for row in point["hours"]:
                row["bridge"].update(index=0, mechanism="None", snow_status="below_indicator")
            point["hours"][0]["bridge"].update(index=7, mechanism="Frost or vapor deposition")
            point["hours"][1]["bridge"].update(index=0, mechanism="Frost or vapor deposition")
            point["episodes"]["bridge"] = episode_records(point["hours"], "bridge")
            page, errors = setup_page(browser, url, frost, 1440, 900, NIGHT + timedelta(minutes=20))
            page.locator("#map-mode").select_option("hourly")
            expect(page.locator("#hour-detail h3")).to_have_text("Unknown / incomplete inputs")
            expect(page.locator("#episodes")).not_to_contain_text("Positive samples")
            page.locator("#map-mode").select_option("period")
            expect(page.locator("#hour-detail h3")).to_contain_text("Unknown conditions")
            expect(page.locator("#episodes")).not_to_contain_text("Episode 1")
            expect(page.locator(".leaflet-marker-icon").first).to_have_attribute("title", re.compile("Unknown or incomplete period"))
            assert not errors, errors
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
