import pytest

pytest.importorskip("playwright.sync_api")

import re
from playwright.sync_api import Page, expect


def test_customer_can_enter_demo_and_open_claims_workspace(page: Page):
    page.goto("http://127.0.0.1:5173", wait_until="networkidle")
    page.get_by_role("button", name=re.compile("Enter customer demo")).click()

    expect(page.get_by_role("heading", name="Good to see you, Alex")).to_be_visible(timeout=15000)
    expect(page.get_by_role("button", name=re.compile("My claims"))).to_be_visible()

    page.get_by_role("button", name=re.compile("My claims")).click()
    expect(page.get_by_text("CLM-DEMO-1001")).to_be_visible(timeout=10000)
    expect(page.get_by_text("CLM-DEMO-1002")).to_be_visible()
