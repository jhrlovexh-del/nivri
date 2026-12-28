"""Observe a single accepted command and its own stored end in a browser test."""

from playwright.sync_api import expect


def is_command(request, name):
    return (
        request.method == "POST"
        and request.url.endswith("/api/personal")
        and request.post_data_json.get("op") == name
    )


def accepted(page, button, op="mission_start"):
    with page.expect_response(lambda r: is_command(r.request, op)) as event:
        button.click()
    response = event.value
    assert response.ok
    number = response.json()["result"]["run"]
    assert type(number) is int and number > 0
    return number


def ended(page, number, status, timeout=20000):
    """A stopped poll, old control or interrupted request is insufficient."""
    assert type(number) is int and number > 0 and status in {"delivered", "blocked", "superseded"}
    task = page.locator(f'section.mission[data-run-id="{number}"][data-run-closed="true"]')
    expect(task).to_have_attribute("data-run-status", status, timeout=timeout)
    return task
