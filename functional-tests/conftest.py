"""Shared Selenium setup: headless Chromium driver and screenshots of failed tests."""

import os

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

REPORT_DIR = os.environ.get("REPORT_DIR", "/reports")
SCREENSHOT_DIR = os.path.join(REPORT_DIR, "screenshots")


@pytest.fixture
def app_url():
    return os.environ.get("APP_URL", "http://localhost:5000").rstrip("/")


@pytest.fixture
def driver():
    options = Options()
    options.binary_location = os.environ.get("CHROME_BIN", "/usr/bin/chromium")
    for arg in ("--headless=new", "--no-sandbox", "--disable-dev-shm-usage",
                "--disable-gpu", "--window-size=1280,900"):
        options.add_argument(arg)
    service = Service(os.environ.get("CHROMEDRIVER_PATH", "/usr/bin/chromedriver"))
    browser = webdriver.Chrome(service=service, options=options)
    browser.implicitly_wait(5)
    yield browser
    browser.quit()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Save a screenshot of the browser when a test fails, and attach it to the HTML report."""
    outcome = yield
    report = outcome.get_result()
    if report.when != "call" or not report.failed:
        return
    browser = item.funcargs.get("driver")
    if browser is None:
        return
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    path = os.path.join(SCREENSHOT_DIR, f"{item.name}.png")
    browser.save_screenshot(path)
    print(f"Screenshot of failed test saved to {path}")
    html_plugin = item.config.pluginmanager.getplugin("html")
    if html_plugin is not None:
        extras = getattr(report, "extras", [])
        extras.append(html_plugin.extras.png(browser.get_screenshot_as_base64()))
        report.extras = extras
