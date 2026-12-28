"""Does every link between the pages lead somewhere? Files, pictures, and headings."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGES = [*sorted(ROOT.glob("*.md")), *sorted(p for folder in ("knock", "monitor", "net", "results", "tools") for p in (ROOT / folder).glob("*.md"))]


def headings(page):
    """The names that GitHub gives to the headings: small letters, no signs, and a dash for every space."""
    words = re.sub(r"(?ms)^```.*?^```", "", page.read_text())
    return {re.sub(r"[^\w\- ]", "", re.sub(r"\]\([^)]*\)", "", h).lower()).replace(" ", "-") for h in re.findall(r"(?m)^#+ (.+?) *$", words)}


@pytest.mark.parametrize("page", PAGES, ids=lambda p: str(p.relative_to(ROOT)))
def test_every_link_leads_somewhere(page):
    lost = []
    for link in re.findall(r"\]\(([^)\s]+)\)", page.read_text()):
        if re.match(r"[a-z]+:", link):
            continue                                                            # another website
        file, _, name = link.partition("#")
        there = (page.parent / file).resolve() if file else page
        if not there.exists() or (name and name not in headings(there)):
            lost.append(link)
    assert not lost


@pytest.mark.parametrize("page", PAGES, ids=lambda p: str(p.relative_to(ROOT)))
def test_nothing_hides_behind_a_comment(page):
    """GitHub shows a line that starts with a comment as it is. A heading or a table on it would come out as plain text."""
    assert not re.findall(r"(?m)^<!-- begin \w+ -->.+$", page.read_text())
