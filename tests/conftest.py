from __future__ import annotations

import urllib.request

import pytest

from agent.browser import BrowserSession
from agent.safety import SafetyPolicy
from testsites.server import serve


@pytest.fixture(scope="session")
def site_url():
    with serve() as url:
        yield url


@pytest.fixture(autouse=True)
def _reset_sites(site_url):
    req = urllib.request.Request(f"{site_url}/__reset", method="POST")
    urllib.request.urlopen(req).read()


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "viewport": {"width": 1280, "height": 900}, "locale": "da-DK"}


@pytest.fixture
def safety():
    return SafetyPolicy(allowed_domains=["127.0.0.1"])


@pytest.fixture
def session(page, safety):
    """En BrowserSession oven på pytest-playwrights page-fixture."""
    return BrowserSession(page, safety)
