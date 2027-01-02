"""Offline Chromium smoke test using the application and a schema-2 forecast."""
import os
from copy import deepcopy
from datetime import datetime, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from test_qa import AuditPublication
from blackice.cadence import STALE_AFTER_HOURS


def check_clock_and_refresh(page, fixture):
    generation = datetime.fromisoformat(fixture["generated_at"])
    threshold = fixture["stale_after_hours"]
    page.clock.install(time=generation + timedelta(hours=threshold - 1, minutes=59, seconds=10))
    page.reload()
    page.locator("#map-mode").select_option("hourly")
    expect(page.locator("#lead")).to_have_text(f"+{threshold} h")
    expect(page.locator("#notice")).not_to_contain_text("Stale")
    page.clock.fast_forward(60_000)
    expect(page.locator("#lead")).to_have_text(f"+{threshold + 1} h")
    expect(page.locator("#notice")).to_contain_text("Stale")
    # An unchanged publication must continue advancing in automatic mode.
    with page.expect_response(lambda response: response.url.endswith("/forecast.json")):
        page.clock.fast_forward(3_600_000)
    expect(page.locator("#lead")).to_have_text(f"+{threshold + 2} h")
    page.locator("#previous").click()
    expect(page.locator("#lead")).to_have_text(f"+{threshold + 1} h")
    page.clock.fast_forward(3_600_000)
    expect(page.locator("#lead")).to_have_text(f"+{threshold + 1} h")
    page.locator("#point").select_option("1")
    original = fixture["points"][1]["name"]

    changed = deepcopy(fixture)
    changed["generated_at"] = (generation + timedelta(minutes=1)).isoformat()
    changed["points"][1]["name"] = "Recovered location"
    malformed = deepcopy(changed)
    del malformed["points"][1]["episodes"]
    page.unroute("**/forecast.json")
    page.route("**/forecast.json", lambda route: route.fulfill(json=malformed))
    with page.expect_response(lambda response: response.url.endswith("/forecast.json")):
        page.clock.fast_forward(300_000)
    expect(page.locator("#notice")).to_contain_text("Update failed")
    expect(page.locator("#series-caption")).to_contain_text(original)
    expect(page.locator("#episodes")).to_contain_text("No positive modeled ice window")
    expect(page.locator("#lead")).to_have_text(f"+{threshold + 1} h")
    page.unroute("**/forecast.json")
    page.route("**/forecast.json", lambda route: route.fulfill(json=changed))
    with page.expect_response(lambda response: response.url.endswith("/forecast.json")):
        page.clock.fast_forward(300_000)
    expect(page.locator("#series-caption")).to_contain_text("Recovered location")
    expect(page.locator("#notice")).not_to_contain_text("Update failed")
    expect(page.locator("#lead")).to_have_text(f"+{threshold + 1} h")
    page.clock.fast_forward(72 * 3_600_000)
    expect(page.locator("#notice")).to_contain_text("Historical guidance only")
    expect(page.locator("#valid")).to_contain_text("Historical forecast")
    expect(page.locator("#lead")).to_have_text(f"+{threshold + 1} h")



def main():
    root = Path(__file__).resolve().parents[1] / "site"
    fixture = AuditPublication().document(lambda i, *_: i < 20, lambda i: i < 20)
    fixture["stale_after_hours"] = STALE_AFTER_HOURS
    for row in fixture["points"][0]["antecedent"]:
        row["qpe_product"] = "METAR one-hour amount"
    fixture["points"][0]["hours"][0]["qpf_mm"] = 6.35
    fixture["points"][0]["hours"][0]["bridge"]["ice_mm"] = 0.00254
    fixture["points"][0]["hours"][0]["bridge"]["liquid_mm"] = 0.7874
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=root))
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get("BLACKICE_CHROMIUM"))
            for width, height in ((1440, 900), (390, 844)):
                page = browser.new_page(viewport=dict(width=width, height=height),
                                        has_touch=width < 500, is_mobile=width < 500)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.route("https://tile.openstreetmap.org/**",
                           lambda route: route.fulfill(path=root / "vendor/images/layers.png"))
                page.route("**/forecast.json", lambda route: route.fulfill(json=fixture))
                page.add_init_script("""(() => {
                    window.waterTicks = [];
                    const original = CanvasRenderingContext2D.prototype.fillText;
                    CanvasRenderingContext2D.prototype.fillText = function (text, x, y, ...args) {
                        if (this.canvas.getAttribute('aria-label')?.startsWith('Surface water') && x === 50)
                            window.waterTicks.push(String(text));
                        return original.call(this, text, x, y, ...args);
                    };
                })();""")
                page.goto(url)
                expect(page.locator("#notice")).to_contain_text("Expired")
                expect(page.locator("#coverage-notice")).to_contain_text("Partial coverage")
                page.locator("#map-mode").select_option("hourly")
                expect(page.locator(".leaflet-marker-icon")).to_have_count(30)
                assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                page.wait_for_function("""() => {
                    const map = document.getElementById('map');
                    const a = map.getBoundingClientRect();
                    const markers = [...map.querySelectorAll('.leaflet-marker-icon')];
                    return markers.length === 30 && markers.every(marker => {
                        const b = marker.getBoundingClientRect();
                        return b.left >= a.left && b.right <= a.right && b.top >= a.top && b.bottom <= a.bottom;
                    });
                }""")
                expect(page.locator("#hour-detail")).to_contain_text("precipitation (METAR)")
                expect(page.locator("#hour-detail")).to_contain_text("0.3 in")
                expect(page.locator("#hour-detail")).not_to_contain_text("0.25 in")
                expect(page.locator("#chart-readout")).to_contain_text("0.3 in")
                expect(page.locator("#hour-detail dt").filter(has_text="Liquid film").locator("..").locator("dd")).to_have_text("<0.1 in")
                expect(page.locator("#hour-detail dt").filter(has_text="Total modeled frozen water").locator("..").locator("dd")).to_have_text("<0.1 in")
                expect(page.locator("#hour-detail dt").filter(has_text="Snow water equivalent").locator("..").locator("dd")).to_have_text("0.0 in")
                assert set(page.evaluate("window.waterTicks")) == {"0.0", "0.1", "QPF"}
                expect(page.locator("#values tr").first.locator("td").nth(5)).to_have_text("<0.1")
                expect(page.locator("#values tr").first.locator("td").nth(6)).to_have_text("<0.1")
                expect(page.locator("#values tr").first.locator("td").nth(7)).to_have_text("0.0")
                expect(page.locator("figcaption").last).to_have_text("Surface water (in)")
                page.locator("#next").click()
                expect(page.locator("#lead")).to_have_text("+2 h")
                page.locator("#play").click()
                expect(page.locator("#lead")).to_have_text("+3 h")
                page.locator("#play").click()
                page.locator("#fit").click()
                page.get_by_text("Roads", exact=True).click()
                expect(page.locator("#series-caption")).to_contain_text("Road")
                page.locator("#point").select_option("1")
                expect(page.locator("#series-caption")).to_contain_text(fixture["points"][1]["name"])
                check_clock_and_refresh(page, fixture)
                assert not errors, errors
                page.unroute("**/forecast.json")
                page.route("**/forecast.json", lambda route: route.fulfill(status=503))
                page.reload()
                expect(page.locator("#notice")).to_have_text("Forecast unavailable")
                expect(page.locator("#play")).to_be_disabled()
                page.close()
                print(f"Chromium smoke passed at {width}×{height}", flush=True)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
