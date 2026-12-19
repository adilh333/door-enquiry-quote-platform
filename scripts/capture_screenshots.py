#!/usr/bin/env python3
"""Capture demonstration screenshots from the running local app."""

from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
PASSWORD = "DemoPass123!"


def login(page, email: str) -> None:
    page.goto(f"{BASE}/login")
    page.fill('input[name="email"]', email)
    page.fill('input[name="password"]', PASSWORD)
    page.click('button[type="submit"]')
    page.wait_for_load_state("networkidle")


def shot(page, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT / name), full_page=True)


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 900})

        page.goto(BASE)
        shot(page, "home.png")
        page.goto(f"{BASE}/login")
        shot(page, "login.png")

        login(page, "client@example.com")
        shot(page, "client_portal.png")
        page.click("text=Start 24/7 enquiry assistant")
        page.wait_for_load_state("networkidle")
        for answer in [
            "fire door",
            "FD30",
            "926 x 2040",
            "4",
            "Birmingham office refurbishment",
            "in 6 weeks",
            "yes",
        ]:
            page.fill('textarea[name="message"]', answer)
            page.click("text=Send")
            page.wait_for_load_state("networkidle")
        page.locator(".chat").evaluate("el => el.scrollTop = el.scrollHeight")
        shot(page, "assistant_summary.png")
        page.fill('textarea[name="message"]', "How much will this cost?")
        page.click("text=Send")
        page.wait_for_load_state("networkidle")
        page.locator(".chat").evaluate("el => el.scrollTop = el.scrollHeight")
        shot(page, "assistant_price_guardrail.png")
        page.fill('textarea[name="message"]', "confirm")
        page.click("text=Send")
        page.wait_for_load_state("networkidle")
        page.locator(".chat").evaluate("el => el.scrollTop = el.scrollHeight")
        shot(page, "assistant_submitted.png")

        page.goto(f"{BASE}/staff")
        # client should be forbidden; capture after switching user
        context = browser.new_context(viewport={"width": 1400, "height": 900})
        staff = context.new_page()
        login(staff, "sales@example.com")
        shot(staff, "staff_portal.png")
        staff.goto(f"{BASE}/staff/enquiries?status=escalated")
        shot(staff, "enquiry_queue.png")
        staff.goto(f"{BASE}/staff/enquiries")
        staff.click("table a")
        staff.wait_for_load_state("networkidle")
        shot(staff, "enquiry_review.png")
        staff.goto(f"{BASE}/staff/quotes")
        shot(staff, "quotes.png")
        staff.goto(f"{BASE}/staff/enquiries")
        staff.click("table a")
        staff.wait_for_load_state("networkidle")
        if staff.locator("text=Mark ready to quote").count():
            staff.click("text=Mark ready to quote")
            staff.wait_for_load_state("networkidle")
        if staff.locator("text=Create draft quote from rules").count():
            staff.click("text=Create draft quote from rules")
            staff.wait_for_load_state("networkidle")
            shot(staff, "quote_draft.png")
            if staff.locator("text=Submit for approval").count():
                staff.click("text=Submit for approval")
                staff.wait_for_load_state("networkidle")
                quote_url = staff.url
                manager_flow = browser.new_context(viewport={"width": 1400, "height": 900})
                manager_page = manager_flow.new_page()
                login(manager_page, "manager@example.com")
                manager_page.goto(quote_url)
                if manager_page.locator("text=Approve quote").count():
                    manager_page.click("text=Approve quote")
                    manager_page.wait_for_load_state("networkidle")
                staff.goto(quote_url)
                if staff.locator("text=Mark as sent").count():
                    staff.click("text=Mark as sent")
                    staff.wait_for_load_state("networkidle")
                shot(staff, "quote_sent_audit.png")
                manager_flow.close()
        staff.goto(f"{BASE}/staff/dashboard")
        shot(staff, "dashboard.png")

        manager_ctx = browser.new_context(viewport={"width": 1400, "height": 900})
        manager = manager_ctx.new_page()
        login(manager, "manager@example.com")
        manager.goto(f"{BASE}/staff/forecasts")
        shot(manager, "forecasts.png")
        manager.goto(f"{BASE}/staff/customers")
        shot(manager, "customers_consent.png")

        admin_ctx = browser.new_context(viewport={"width": 1400, "height": 900})
        admin = admin_ctx.new_page()
        login(admin, "admin@example.com")
        admin.goto(f"{BASE}/staff/data")
        shot(admin, "data_repository.png")
        admin.goto(f"{BASE}/staff/audit")
        shot(admin, "audit_trail.png")

        browser.close()
        print(f"Wrote screenshots to {OUT}")


if __name__ == "__main__":
    main()
