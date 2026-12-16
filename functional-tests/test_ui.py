"""Selenium functional tests for the Notes microservices application.

They exercise complete user workflows through the Frontend, which in turn
calls the Notes Service, the Stats Service and the PostgreSQL database.
"""

import json
import uuid

from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


def add_note(driver, app_url, text):
    driver.get(app_url)
    driver.find_element(By.ID, "note-input").send_keys(text)
    driver.find_element(By.ID, "add-btn").click()
    WebDriverWait(driver, 10).until(EC.text_to_be_present_in_element((By.ID, "notes-list"), text))


def note_texts(driver):
    """Texts of the listed notes. Retries if the page reloads while it is being read."""
    for _ in range(5):
        try:
            return [e.text for e in driver.find_elements(By.CSS_SELECTOR, "#notes-list .note-text")]
        except StaleElementReferenceException:
            continue
    return [e.text for e in driver.find_elements(By.CSS_SELECTOR, "#notes-list .note-text")]


def stat_value(driver, element_id):
    return int(float(driver.find_element(By.ID, element_id).text))


def test_home_page_loads(driver, app_url):
    """The home page opens with the title, the note form and the version footer."""
    driver.get(app_url)
    assert "Notes App" in driver.title
    assert driver.find_element(By.ID, "title").text == "Notes App"
    assert driver.find_element(By.ID, "note-input").is_displayed()
    assert driver.find_element(By.ID, "add-btn").is_displayed()
    assert driver.find_element(By.ID, "app-version").text != ""


def test_add_note_workflow(driver, app_url):
    """A user adds a note and it appears at the top of the list."""
    text = f"Selenium note {uuid.uuid4().hex[:8]}"
    add_note(driver, app_url, text)
    assert note_texts(driver)[0] == text


def test_note_is_persisted_in_database(driver, app_url):
    """A new note is still listed after reloading the page, so it was stored in PostgreSQL."""
    text = f"Persistent note {uuid.uuid4().hex[:8]}"
    add_note(driver, app_url, text)
    driver.get(app_url)
    assert text in note_texts(driver)


def test_delete_note_workflow(driver, app_url):
    """A user deletes a note and it disappears from the list."""
    text = f"Note to delete {uuid.uuid4().hex[:8]}"
    add_note(driver, app_url, text)
    row = next(e for e in driver.find_elements(By.CSS_SELECTOR, "#notes-list .note")
               if e.find_element(By.CLASS_NAME, "note-text").text == text)
    row.find_element(By.CLASS_NAME, "delete-btn").click()
    WebDriverWait(driver, 10).until(EC.staleness_of(row))   # wait for the page to reload
    WebDriverWait(driver, 10, ignored_exceptions=[StaleElementReferenceException]).until(
        lambda d: text not in note_texts(d))
    assert text not in note_texts(driver)


def test_statistics_reflect_new_notes(driver, app_url):
    """Adding a note updates the Statistics page, which comes from the Stats Service."""
    driver.get(f"{app_url}/stats")
    created_before = stat_value(driver, "notes-created")
    total_before = stat_value(driver, "total-notes")
    add_note(driver, app_url, f"Stats check {uuid.uuid4().hex[:8]}")
    driver.get(f"{app_url}/stats")
    assert stat_value(driver, "notes-created") == created_before + 1
    assert stat_value(driver, "total-notes") == total_before + 1


def test_navigation_between_pages(driver, app_url):
    """The navigation links move between the Notes and Statistics pages."""
    driver.get(app_url)
    driver.find_element(By.ID, "stats-link").click()
    WebDriverWait(driver, 10).until(EC.title_contains("Statistics"))
    assert driver.find_element(By.ID, "total-notes").is_displayed()
    driver.find_element(By.ID, "home-link").click()
    WebDriverWait(driver, 10).until(EC.title_contains("Notes App"))


def test_all_services_are_connected(driver, app_url):
    """The status endpoint confirms the Frontend can reach every microservice."""
    driver.get(f"{app_url}/api/status")
    body = json.loads(driver.find_element(By.TAG_NAME, "body").text)
    assert body["status"] == "ok"
    assert body["services"] == {"frontend": "ok", "notes-service": "ok", "stats-service": "ok"}
