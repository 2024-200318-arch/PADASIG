"""Run against a seeded, disposable server on 127.0.0.1:8765."""

import json
import os
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8765"
ROOT = Path("TESTING")
AXE = Path(os.environ.get("QA_AXE_FILE", "/tmp/padasig-qa-axe.js"))
RESULTS = []
AUDITS = []
FIGURES = []


def case(name, expected, fn):
    try:
        detail = fn()
    except Exception as exc:
        RESULTS.append(dict(name=name, expected=expected, status="Fail",
                            actual=str(exc).split("Call log:")[0].strip()[:350]))
    else:
        RESULTS.append(dict(name=name, expected=expected, status="Pass",
                            actual=detail or "Observed the expected result."))


def visit(page, path):
    start = time.perf_counter()
    response = page.goto(BASE + path, wait_until="load")
    assert response.status == 200, f"HTTP {response.status}"
    navigation = page.evaluate("performance.getEntriesByType('navigation')[0].toJSON()")
    return (f"HTTP 200, elapsed {(time.perf_counter()-start)*1000:.1f} ms, "
            f"response start {navigation['responseStart']:.1f} ms")


def shot(page, name, actor):
    file = f"fig-5-{len(FIGURES)+1:02}-{name}.png"
    page.screenshot(path=ROOT / "screenshots" / file, animations="disabled")
    FIGURES.append(dict(file=file, name=name, actor=actor, width=page.viewport_size["width"]))


def audit(page, name):
    if not AXE.is_file():
        return
    page.add_script_tag(path=AXE)
    result = page.evaluate("async () => await axe.run()")
    AUDITS.append(dict(page=name, version=result["testEngine"]["version"],
                       violations=[dict(id=v["id"], impact=v["impact"], nodes=len(v["nodes"]))
                                   for v in result["violations"]],
                       incomplete=len(result["incomplete"])))


def login(page, identifier, password, staff=False):
    visit(page, "/osca/login/" if staff else "/login/")
    page.locator('[name="username"]' if staff else '[name="senior_id"]').fill(identifier)
    page.locator('[name="password"]').fill(password)
    page.locator('[data-login-submit]' if staff else '#login-form button[type=submit]').click()


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(BASE) else route.abort())
        page = context.new_page()
        page.set_default_timeout(3000)

        def empty_login():
            measured = visit(page, "/login/")
            assert page.locator("[name=senior_id]").input_value() == ""
            shot(page, "login-empty", "Anonymous")
            audit(page, "senior-login")
            return measured

        def bad_login():
            login(page, "10001", "Fictional invalid")
            assert page.locator("#login-error").is_visible()
            shot(page, "login-error", "Anonymous")

        def first_login():
            login(page, "10001", "ChangeMe123!")
            page.wait_for_url("**/setup/password/")
            shot(page, "first-password", "Fictional seeded senior")
            for name in ("new_password1", "new_password2"):
                page.locator(f"[name={name}]").fill("FictionalQA2026!")
            page.locator("button.senior-auth-primary").click()
            page.wait_for_url("**/setup/profile/")
            shot(page, "onboarding", "Fictional seeded senior")
            page.locator("[data-avatar-skip]").click()
            page.locator(".complete-setup").click()
            page.wait_for_url("**/setup/privacy/")
            shot(page, "privacy", "Fictional seeded senior")
            page.locator("[name=consent_agreed]").check()
            page.locator("[data-privacy-submit]").click()
            page.wait_for_url("**/portal/")

        case("empty-login", "The login form loads empty", empty_login)
        case("login-error", "An invalid password displays a login error", bad_login)
        case("first-login", "Password change, onboarding and privacy acknowledgment reach the dashboard", first_login)

        def screen(path, name, actor, marker, run_axe=True):
            measured = visit(page, path)
            assert page.locator(marker).first.is_visible(), f"Missing visible marker {marker}; URL={page.url}"
            shot(page, name, actor)
            if run_axe:
                audit(page, name)
            return measured

        for path, name, marker in (
            ("/portal/", "dashboard", "#feed-heading"),
            ("/portal/announcements/", "announcements", "#announcement-search"),
            ("/portal/documents/", "documents", "main h1"),
            ("/portal/profile/", "profile", "main h1"),
        ):
            case(name, f"{path} renders the requested page", lambda p=path,n=name,m=marker:
                 screen(p, n, "Fictional seeded senior", m))

        def dashboard_mode():
            visit(page, "/portal/")
            assert page.locator("[data-feed-item]:visible").count() == 1
            page.locator("[data-feed-mode=all]").click()
            assert page.locator("[data-feed-item]:visible").count() > 1

        def open_post():
            visit(page, "/portal/announcements/")
            page.locator("[data-post-open]").first.click()
            assert page.locator("dialog[open]").count() >= 1 and "post=" in page.url
            shot(page, "announcement-modal", "Fictional seeded senior")
            url = page.url
            page.reload()
            assert page.locator("dialog[open]").count() >= 1 and page.url == url

        def search():
            visit(page, "/portal/announcements/")
            page.locator("#announcement-search").fill("No fictional match 000")
            assert page.locator("[data-search-empty]").is_visible()

        def settings_dialog():
            visit(page, "/portal/")
            page.locator('[data-open="settings-dialog"]:visible').first.click()
            assert page.locator("#settings-dialog[open]").is_visible()
            shot(page, "settings", "Fictional seeded senior")
            page.keyboard.press("Escape")
            assert not page.locator("#settings-dialog").is_visible()

        def layout(width):
            page.set_viewport_size({"width": width, "height": 900})
            visit(page, "/portal/")
            sizes = page.evaluate("({width: innerWidth, body: document.documentElement.scrollWidth})")
            shot(page, f"dashboard-{width}", "Fictional seeded senior")
            assert sizes["body"] <= sizes["width"], str(sizes)
            return f"Document width {sizes['body']} px at viewport {width} px."

        def mobile_nav():
            page.set_viewport_size({"width": 375, "height": 900})
            visit(page, "/portal/")
            count = page.locator(".portal-mobile-nav a:visible").count()
            assert count == 5, f"Observed {count} visible mobile navigation links. Expected 5."

        def inclusion():
            visit(page, "/portal/")
            value = page.locator(".inclusion-tag").first.inner_text()
            assert value == "Included", f"Observed {value}"
            shot(page, "included", "Fictional seeded senior")

        case("latest-and-all", "Latest shows one card and Show all shows multiple", dashboard_mode)
        case("announcement-modal", "Opening a card and reloading its direct URL both show the modal", open_post)
        case("announcement-search", "Unmatched search shows the empty state", search)
        case("settings-dialog", "Settings opens and Escape closes it", settings_dialog)
        for width in (375, 768, 1280):
            case(f"layout-{width}", "No document-level horizontal overflow", lambda w=width: layout(w))
        case("five-mobile-tabs", "Five mobile navigation links are visible at 375 px", mobile_nav)
        page.set_viewport_size({"width": 1280, "height": 900})
        case("included", "The seeded beneficiary sees Included", inclusion)

        def excluded():
            context.clear_cookies()
            login(page, "90102", "FictionalQA2026!")
            visit(page, "/portal/")
            value = page.locator(".inclusion-tag").first.inner_text()
            assert value == "Not included", f"Observed {value}"
            shot(page, "not-included", "Fictional nonbeneficiary")

        def denied():
            response = page.goto(BASE + "/osca/")
            assert response.status == 403, f"HTTP {response.status}"
            shot(page, "access-denied", "Fictional nonbeneficiary")

        def staff_login():
            context.clear_cookies()
            login(page, "qa_browser_staff", "FictionalQA2026!", staff=True)
            page.wait_for_url("**/osca/announcements/")
            shot(page, "osca-dashboard", "Fictional administrator")
            audit(page, "osca-dashboard")

        def wizard():
            screen("/osca/announcements/new/", "wizard-1", "Fictional administrator", "#wizard-title")
            page.locator("[name=title]").fill("Fictional QA advisory")
            page.locator("[name=body]").fill("Fictional QA content for a general advisory.")
            for step in range(2, 7):
                page.locator("#wizard-next").click()
                visible = page.locator(f'.wizard-step[data-step="{step}"]')
                visible.wait_for(state="visible")
                shot(page, "sms-simulation" if step == 5 else f"wizard-{step}", "Fictional administrator")
            assert page.locator("[data-step='6']").is_visible()

        case("not-included", "A different senior sees Not included", excluded)
        case("access-denied", "A senior entering OSCA receives HTTP 403", denied)
        case("staff-login", "An Administrator reaches the OSCA workspace", staff_login)
        case("wizard-steps", "Each wizard section is reachable in order in simulation mode", wizard)
        case("account-management", "Senior account list loads", lambda: screen(
            "/osca/seniors/", "account-management", "Fictional administrator", "main h1"))
        browser.close()

    evidence = ROOT / "evidence"
    for file, data in (("browser-results", RESULTS), ("axe", AUDITS), ("figures", FIGURES)):
        (evidence / f"{file}.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
