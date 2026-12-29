# SPDX-License-Identifier: CC-BY-SA-4.0
"""Fails on a broken link in the built site (docs/site/dist).

  python docs/site/scripts/check_links.py

Checked: every link and file reference inside the site, with its anchor, and every link to a file of this repository
on GitHub (the file must exist in this checkout). Other addresses are not fetched.
"""
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

REPO = Path(__file__).resolve().parents[3]
DIST = REPO / "docs/site/dist"
BASE = "/Upbox/"
HOST = "xlazam01.github.io"
GITHUB = "https://github.com/xlazam01/Upbox/"


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.links, self.ids = [], set()
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if value is None:
                continue
            if name == "id" or (tag == "a" and name == "name"):
                self.ids.add(value)
            elif name in ("href", "src") and not (tag == "link" and ("rel", "canonical") in attrs):
                self.links.append(value)


def target_file(dist, path):
    relative = unquote(path[len(BASE):])
    found = dist / relative
    if found.is_dir() or relative in ("", "."):
        found = found / "index.html"
    return found


def repo_problem(repo, url):
    parts = urlsplit(url).path.split("/")[3:]  # after /owner/name
    if len(parts) < 2 or parts[0] not in ("blob", "tree") or parts[1] != "main":
        return None
    path = repo.joinpath(*map(unquote, parts[2:]))
    good = path.is_file() if parts[0] == "blob" else path.is_dir()
    return None if good else "no such file in the repository"


def problems(dist, repo=REPO):
    pages = {p: Page(p.read_text(encoding="utf-8")) for p in dist.rglob("*.html")}
    out = [] if pages else [f"no pages in {dist}: build the site first"]
    for path, page in sorted(pages.items()):
        url = f"https://{HOST}{BASE}" + path.relative_to(dist).as_posix().removesuffix("index.html")
        for link in page.links:
            if link.startswith(GITHUB):
                why = repo_problem(repo, link)
            else:
                full = urlsplit(urljoin(url, link))
                if full.scheme not in ("http", "https") or full.netloc != HOST:
                    continue
                if not full.path.startswith(BASE):
                    why = f"outside {BASE}"
                else:
                    file = target_file(dist, full.path)
                    if not file.is_file():
                        why = "no such page or file"
                    elif full.fragment and file in pages and unquote(full.fragment) not in pages[file].ids \
                            and full.fragment != "_top":
                        why = "no such heading"
                    else:
                        why = None
            if why:
                out.append(f"{path.relative_to(dist).as_posix()}: {link}: {why}")
    return out


def main():
    found = problems(DIST)
    for line in found:
        print(line)
    print(f"{len(found)} broken links")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
