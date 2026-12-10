"""Has this source already been taken in as a CASE? Routing only (D-169).

`mfp analyzed` answers from mfp's own run folders. A post can also have been
analysed somewhere mfp never wrote: a case library (`<root>/<case>/case.json`,
the layout the `case-library` skill builds). The miss this exists for: a
screenshot listed the `sprite-stacking` repo, and the repo was analysed a
second time although it was already a case in another library under its
GitHub URL -- `analyzed` could not see it, because it only knew post URLs and
only its own runs.

**Same ruling as `mfp.index` (R2, `INV-P6`).** A hit says WHICH library,
WHICH case, WHERE its file is and WHICH field matched. It never carries the
case's title, notes or tags: the content is reached by following the pointer.

**Matching is on a normalised KEY, never on the raw string.** Every string
anywhere in a `case.json` is scanned for URLs (user ruling 2026-12-07:
「任何字串欄位裡的網址」), so a repo named only in `notes` is still found.
`url_key` decides what counts as the same address; see its docstring for the
exact set and for what it deliberately does NOT unify.

**A library that cannot be read is reported, not skipped.** 「沒有命中」 and
「問不到」 are different answers (the shape invariant in `CLAUDE.md`), so
`scan` returns one `LibraryReport` per configured root whether or not it
exists, with the count of case files it read and the ones it could not parse.

Pure apart from reading the given roots: no network, no config, no clock.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import parse_qsl, urlsplit

from mfp.inputs import _is_tracking, identify

#: A URL inside free text. Stops at whitespace, quotes, brackets and the CJK
#: punctuation case notes are written in, so 「見 https://x.y/z。」 yields
#: `https://x.y/z` rather than swallowing the full stop.
_URL_IN_TEXT = re.compile(
    r"""https?://[^\s"'<>()\[\]{}，。、；：！？）（「」『』【】《》]+""",
    re.IGNORECASE,
)

#: Trailing characters that end a sentence more often than a URL.
_TRAILING_JUNK = ".,;:!?*`"

#: Host prefixes that are navigation, not identity.
_HOST_PREFIXES = ("www.", "m.")

#: Hosts whose first path segments name a repository and whose deeper path
#: (`/tree/main/...`, `/blob/...`, `/issues/3`) is a page INSIDE that
#: repository. Value: how many leading segments are the repository.
_REPO_HOSTS = {"github.com": 2, "gitlab.com": 2, "huggingface.co": 2}

#: Hugging Face prefixes that add one segment to the repository id.
_HF_KINDS = frozenset({"datasets", "spaces"})

#: Hosts that ignore case in the repository part. GitHub resolves
#: `Demo-Owner-F/Demo-Repo-F` to the same repo; Hugging Face and GitLab are
#: NOT verified to, so their case is kept (a missed hit, never a false one).
_CASE_INSENSITIVE_REPO_HOSTS = frozenset({"github.com"})


def url_key(url: str) -> str | None:
    """The identity a URL is compared by, or None if it is not a web URL.

    Unified, because they are the same address written differently:

    - scheme: `http` and `https`;
    - host: letter case, a leading `www.` or `m.`, and a port;
    - a trailing `/`, and an anchor `#fragment` -- but NOT a hash route
      (`#/portal/signup`, `#!/x`): on a single-page site that IS the page,
      and dropping it merged two web-design cases that are different pages
      of one site (`thebrowser.com/` and `thebrowser.com/#/portal/signup`);
    - anything after the first whitespace (a case wrote
      `https://www.threads.com/ (see ...)` in `source_url`);
    - tracking query parameters -- the SAME list `inputs` strips from a
      pasted post (`igsh`, `si`, `utm_*`, ...); other parameters are kept,
      order-independently;
    - a post on a platform mfp knows (Instagram, Threads, YouTube, X,
      Bilibili) keys as `post:<platform>:<id>` through `inputs.identify`, so
      `/reel/X` and `/p/X`, `youtu.be/X` and `watch?v=X`, `twitter.com` and
      `x.com` are one post;
    - a repository on GitHub, GitLab or Hugging Face keys as the repository:
      `.git`, `/tree/...`, `/blob/...`, `/issues/...` are pages inside it.
      GitHub's owner/name is case-folded (GitHub is case-insensitive there).

    NOT unified, on purpose:

    - a Threads `/share/<code>` link and the `/@user/post/<id>` it redirects
      to: telling them apart needs a network request, and this module makes
      none;
    - a short link (`b23.tv`, `bit.ly`): same reason;
    - path case outside GitHub repositories: most servers are case-sensitive.
    """
    words = url.split()
    if not words:
        return None
    url = words[0].rstrip(_TRAILING_JUNK)
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        port = parts.port  # raises ValueError on a malformed port
    except ValueError:
        return None
    del port
    if parts.scheme.lower() not in ("http", "https") or "." not in host:
        return None

    query_pairs = parse_qsl(parts.query, keep_blank_values=True)
    identified = identify(host, parts.path, dict(query_pairs))
    if identified is not None and identified[0] != "generic":
        return f"post:{identified[0]}:{identified[1]}"

    bare = host
    for prefix in _HOST_PREFIXES:
        if bare.startswith(prefix):
            bare = bare[len(prefix):]
            break

    segments = [s for s in parts.path.split("/") if s]
    width = _REPO_HOSTS.get(bare)
    if width is not None and segments:
        if bare == "huggingface.co" and segments[0] in _HF_KINDS:
            width += 1
        repo = segments[:width]
        if repo:
            repo[-1] = repo[-1].removesuffix(".git")
        if bare in _CASE_INSENSITIVE_REPO_HOSTS:
            repo = [s.lower() for s in repo]
        return f"{bare}/{'/'.join(repo)}"

    path = "/".join(segments)
    kept = sorted((k, v) for k, v in query_pairs if not _is_tracking(k))
    query = "&".join(f"{k}={v}" for k, v in kept)
    key = f"{bare}/{path}" if path else bare
    if query:
        key = f"{key}?{query}"
    route = parts.fragment.rstrip("/")
    if route.startswith(("/", "!")):
        key = f"{key}#{route}"
    return key


def urls_in(text: str) -> list[str]:
    """Every URL written in `text`, in order."""
    return [m.group(0).rstrip(_TRAILING_JUNK) for m in _URL_IN_TEXT.finditer(text)]


@dataclass(frozen=True)
class CaseHit:
    """One case that names one of the URLs asked about. Routing only."""

    library: str
    case_id: str
    path: str
    field: str
    matched: str
    query: str

    def as_row(self) -> dict[str, str]:
        return {
            "library": self.library,
            "caseId": self.case_id,
            "path": self.path,
            "field": self.field,
            "matched": self.matched,
            "query": self.query,
        }


@dataclass
class LibraryReport:
    """What happened when one configured root was read."""

    root: str
    exists: bool
    case_files: int = 0
    unreadable: list[str] = field(default_factory=list)

    def as_row(self) -> dict[str, Any]:
        return {
            "root": self.root,
            "exists": self.exists,
            "caseFiles": self.case_files,
            "unreadable": list(self.unreadable),
        }


def _strings(node: Any, where: str) -> Iterator[tuple[str, str]]:
    """Every string in a parsed JSON value, with its field path."""
    if isinstance(node, str):
        yield where, node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from _strings(value, f"{where}.{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _strings(value, f"{where}[{i}]")


def scan(
    roots: list[str], queries: list[str]
) -> tuple[list[CaseHit], list[LibraryReport]]:
    """Look every query URL up in every `<root>/*/case.json`.

    Queries that are not web URLs are ignored here; the caller decides what
    to say about them. One level only: a case folder holds one `case.json`,
    and a deeper walk would enter worktrees and archives.
    """
    wanted: dict[str, str] = {}
    for query in queries:
        key = url_key(query)
        if key is not None:
            wanted.setdefault(key, query)

    hits: list[CaseHit] = []
    reports: list[LibraryReport] = []
    for root in roots:
        base = Path(root)
        report = LibraryReport(root=str(base), exists=base.is_dir())
        reports.append(report)
        if not report.exists:
            continue
        for case_file in sorted(base.glob("*/case.json")):
            try:
                data = json.loads(case_file.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                report.unreadable.append(str(case_file))
                continue
            report.case_files += 1
            raw_id = data.get("id") if isinstance(data, dict) else None
            case_id = raw_id if isinstance(raw_id, str) and raw_id else case_file.parent.name
            seen: set[tuple[str, str]] = set()
            for where, text in _strings(data, ""):
                for found in urls_in(text):
                    key = url_key(found)
                    if key is None or key not in wanted or (key, where) in seen:
                        continue
                    seen.add((key, where))
                    hits.append(CaseHit(
                        library=str(base),
                        case_id=case_id,
                        path=str(case_file),
                        field=where or ".",
                        matched=found,
                        query=wanted[key],
                    ))
    return hits, reports
