"""Verify the homepage design, navigation, and responsive layout in Chromium."""
import argparse
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


WIDTHS = (1440, 1024, 768, 430, 375, 320)
SERVICE_LINKS = {
    "bms-data-integration.html", "entra-id-integration.html", "etl-data-pipelines.html",
    "databricks-consulting.html", "power-bi-consulting.html", "services.html",
    "what-can-we-help-you-with.html",
}


def check(url, executable, screenshots):
    url = url.rstrip("/") + "/"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=executable, ignore_default_args=["--hide-scrollbars"],
        )
        for width in WIDTHS:
            mobile = width <= 430
            page = browser.new_page(
                viewport={"width": width, "height": 812 if mobile else 900},
                has_touch=mobile, is_mobile=mobile,
            )
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            assert page.goto(url).ok
            page.evaluate("document.fonts.ready")
            expect(page.get_by_role("heading", level=1)).to_have_text("Custom AI apps built on your data.")
            expect(page.locator(".site-nav [aria-current=page]")).to_have_text("Home")
            assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
            assert page.locator("main a").evaluate_all("links => links.every(a => a.getBoundingClientRect().height >= 44)")
            assert page.locator("main img").evaluate_all("""async images => {
                await Promise.all(images.map(async image => {
                    image.loading = "eager";
                    await image.decode();
                }));
                return images.every(image => image.naturalWidth && image.width &&
                    image.hasAttribute("width") && image.hasAttribute("height"));
            }"""), width
            artwork = page.locator('main img[src^="images/homepage/"]')
            assert len(set(artwork.evaluate_all('images => images.map(image => image.getAttribute("src"))'))) == 15

            panel = page.get_by_role("table", name="Overnight electricity use")
            expect(panel.locator("tbody th")).to_have_text(["West", "North", "East"])
            expect(panel.locator("tbody tr").first).to_contain_text("+32%")
            assert panel.locator(".homepage-meter-bar").first.is_visible() == (width > 800)
            assert page.locator(".homepage-sunset").evaluate("""image =>
                Math.abs(image.clientWidth / image.clientHeight - 820 / 438) < .03
            """)
            assert page.locator(".homepage-hero h1 > span").evaluate("""element => {
                const range = document.createRange();
                range.selectNodeContents(element);
                return range.getClientRects().length === 1;
            }"""), width

            if screenshots:
                Path(screenshots).mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(Path(screenshots) / f"homepage-{width}.png"), full_page=True)

            toggle = page.get_by_role("button", name="Show apps menu")
            toggle.click()
            menu = page.locator("#tools-menu")
            expect(menu).to_be_visible()
            assert menu.bounding_box()["x"] >= 0
            expect(menu.get_by_role("link")).to_have_text(["Merge PDF", "CSV Viewer", "Windows Notepad (Free)"])
            page.keyboard.press("Escape")
            expect(menu).to_be_hidden()

            page.locator('main a[href="#featured-apps"]').click()
            expect(page).to_have_url(url + "#featured-apps")
            page.goto(url + "?review=direct#featured-apps")
            page.wait_for_function("""() => {
                const {top} = document.querySelector('#featured-apps-title').getBoundingClientRect();
                return top >= 0 && top < 175;
            }""")
            assert not errors, errors
            print(f"{width}px: layout, images, meter table, touch targets, Apps menu and direct anchor passed")
            page.close()

        page = browser.new_page()
        page.goto(url)
        service_links = set(page.locator("#examples a").evaluate_all("links => links.map(a => a.getAttribute('href'))"))
        assert service_links == SERVICE_LINKS
        destinations = set(page.locator("main a, .site-nav a").evaluate_all("links => links.map(a => a.href)"))
        for destination in destinations:
            assert urlsplit(destination).netloc == urlsplit(url).netloc
            response = page.request.get(destination)
            assert response.ok, destination

        for name, path in (("Open CSV Viewer", "csv-viewer.html"), ("Open Merge PDF", "merge-pdf.html"),
                           ("Request an app", "contact.html"), ("View all apps", "tools.html")):
            page.goto(url + "#featured-apps")
            page.get_by_role("link", name=name, exact=True).click()
            expect(page).to_have_url(url + path)

        page.goto(url)
        page.get_by_role("button", name="Show apps menu").focus()
        page.keyboard.press("ArrowDown")
        expect(page.locator("#tools-menu a").first).to_be_focused()
        page.get_by_role("link", name="Windows Notepad (Free)").click()
        expect(page.locator("#nexusflow-notepad a", has_text="Download for Windows")).to_be_visible()
        page.locator("#notepad-screenshot-link").click()
        expect(page.get_by_role("dialog")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator("#notepad-screenshot-link")).to_be_focused()

        fallback = browser.new_page(java_script_enabled=False, viewport={"width": 375, "height": 812})
        fallback.goto(url + "#featured-apps")
        expect(fallback.get_by_role("link", name="Open CSV Viewer")).to_be_visible()
        print("Homepage routes, app launch links, keyboard navigation and content without JavaScript passed")
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8013")
    parser.add_argument("--browser-executable")
    parser.add_argument("--screenshots")
    args = parser.parse_args()
    check(args.url, args.browser_executable, args.screenshots)
