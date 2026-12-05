"""Follow-up browser checks after the first-login scenario completes."""

import json

from playwright.sync_api import sync_playwright

from browser_checks import BASE, ROOT, FIGURES, RESULTS, case, login, shot, visit

EVIDENCE = ROOT / "evidence"


def main():
    FIGURES.extend(json.loads((EVIDENCE / "figures.json").read_text()))
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(BASE) else route.abort())
        page = context.new_page()
        page.set_default_timeout(5000)

        def login_error():
            login(page, "10001", "Fictional invalid")
            page.locator("#login-error").wait_for(state="visible")
            shot(page, "login-error", "Anonymous")

        def preferences():
            login(page, "10001", "FictionalQA2026!")
            visit(page, "/portal/")
            page.locator('[data-open="settings-dialog"]:visible').first.click()
            page.locator('[data-open="size-dialog"]:visible').click()
            page.locator("#text-size-range").press("Home")
            assert page.locator("#text-size-value").input_value() in {"90", "90.00"}
            shot(page, "smallest-text", "Fictional seeded senior")
            page.locator("#text-size-range").press("End")
            assert page.locator("#text-size-value").input_value() in {"130", "130.00"}
            page.locator("#size-dialog button[type=submit]").click()
            page.wait_for_url("**/portal/")
            page.locator('[data-open="settings-dialog"]:visible').first.click()
            page.locator('[data-open="theme-dialog"]:visible').click()
            page.locator("#theme-switch").check()
            assert page.evaluate("localStorage.getItem('padasig-theme')") == "dark"
            page.locator("#theme-dialog [data-back]").click()
            page.locator('[data-open="language-dialog"]:visible').click()
            page.locator('#language-dialog button[value="fil"]').click()
            page.wait_for_function("document.documentElement.lang === 'fil'")
            page.locator('[data-open="settings-dialog"]:visible').first.click()
            shot(page, "settings-largest-dark-filipino", "Fictional seeded senior")
            assert page.locator("#text-size-value").input_value() in {"130", "130.00"}

        def logout():
            visit(page, "/portal/")
            page.locator('[data-open="settings-dialog"]:visible').first.click()
            page.locator('[data-open="logout-dialog"]:visible').click()
            page.locator("#logout-dialog button[type=submit]").click()
            page.wait_for_url("**/login/")
            page.go_back()
            page.wait_for_url("**/login/")
            assert page.locator("#login-form").is_visible()

        def csv_validation():
            context.clear_cookies()
            login(page, "qa_browser_staff", "FictionalQA2026!", staff=True)
            page.wait_for_url("**/osca/announcements/")
            visit(page, "/osca/seniors/bulk/")
            page.locator("#bulk-csv").set_input_files({
                "name": "fictional-invalid.csv", "mimeType": "text/csv",
                "buffer": b"wrong_header\n90001\n",
            })
            page.locator("[data-bulk-submit]").click()
            page.locator(".bulk-validation-alert").wait_for(state="visible")
            shot(page, "csv-validation", "Fictional administrator")

        case("login-error", "An invalid password displays a login error", login_error)
        case("settings-variants", "Text limits, dark theme and Filipino language apply", preferences)
        case("logout-back", "Browser Back does not restore authenticated portal access", logout)
        case("csv-validation", "Missing registration headers produce validation feedback", csv_validation)
        browser.close()
    (EVIDENCE / "browser-followup.json").write_text(json.dumps(RESULTS, indent=2) + "\n")
    (EVIDENCE / "figures.json").write_text(json.dumps(FIGURES, indent=2) + "\n")


if __name__ == "__main__":
    main()
