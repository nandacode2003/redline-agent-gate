"""The PR comment: one per pull request, updated in place."""

import re

import httpx

from .receipt import measured_line

MARKER = "<!-- redline-report -->"
TITLES = {"green": "✅ RedLine: passed", "red": "❌ RedLine: blocked", "incomplete": "⏳ RedLine: incomplete"}
LIMIT = 60_000


def plain(text: str) -> str:
    """Text from the PR or a chat, made unable to format, link or mention."""
    text = " ".join(str(text).split())
    text = re.sub(r"([\\`*_\[\]<>|#~])", r"\\\1", text)
    return text.replace("@", "@\u200b")


def fenced(text: str) -> str:
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{text or '(nothing)'}\n{fence}"


def _cases(report: dict, *labels: str) -> list[dict]:
    return [c for c in report["cases"] if c["label"] in labels]


def _case_lines(case: dict) -> list[str]:
    lines = [f"- **{case['id']}**: {case['label']} (new {case['new']}, old {case['old']} passed)"]
    lines += [f"  - {plain(problem)}" for problem in case["problems"][:4]]
    return lines


def _blame(blame: dict) -> list[str]:
    lines = [f"### Blame: {blame['status']}"]
    for entry in blame["found"]:
        state = "confirmed" if entry["confirmed"] else "likely, not confirmed"
        failed, passed = entry["guilty_failed"], entry["undone_passed"]
        lines.append(f"`{entry['problem']}` on {entry['case_id']} ({state}):")
        lines.append(
            f"With only these edits it broke {failed[0]} of {failed[1]} runs. "
            f"With them undone it passed {passed[0]} of {passed[1]}. Confirmed needs 3 of 3 both ways."
        )
        for edit in entry["edits"]:
            where = f" under “{plain(edit['heading'])}”" if edit["heading"] else ""
            lines.append(f"\nEdit {edit['number']}: {edit['part']} text {edit['kind']}{where}")
            lines.append("\nBefore:\n" + fenced(edit["old"]) + "\nAfter:\n" + fenced(edit["new"]))
        if entry["confirmed"]:
            lines.append("Suggested fix: undo " + ("this edit." if len(entry["edits"]) == 1 else "these edits together."))
    for item in blame["not_repeated"]:
        lines.append(f"- `{item['problem']}` on {item['case_id']} did not repeat, so it was not searched.")
    if blame["not_reached"]:
        lines.append("- Not searched: " + ", ".join(f"`{p}`" for p in blame["not_reached"]))
    if blame["stopped"]:
        lines.append(f"- The search stopped because {plain(blame['stopped'])}.")
    total = blame.get("used_on_pr", blame["calls"])
    limit = blame.get("limit", blame["budget"])
    lines.append(f"\nSearch used {blame['calls']} AI calls in this run, {total} on this pull request (limit {limit}).")
    return lines


def _receipt(receipt: dict) -> list[str]:
    new, known = receipt["new"], receipt["known"]
    lines = ["### Receipt", f"**{measured_line(new)}** in the {new['of']} blocking cases."]
    review = receipt["review"]
    if known["of"]:
        lines.append(f"Known issues, which the old version has too, counted separately: {measured_line(known)}.")
    if review["of"]:
        lines.append(f"Cases that need review, not counted above: {measured_line(review)}.")
    tokens = receipt.get("tokens")
    if tokens:
        lines.append(
            f"\nTokens per chat: {tokens['old']:,} → {tokens['new']:,} ({tokens['change']:+.1%})."
        )
    return lines


def render(report: dict) -> str:
    lines = [MARKER, f"## {TITLES[report['status']]}"]
    waiting = len(_cases(report, "NEEDS REVIEW"))
    if waiting and report["status"] == "green":
        lines.append(f"**Not blocked, but {waiting} case(s) need review.**")
    if report.get("headline"):
        lines.append(report["headline"])
    for error in report.get("guard", []):
        lines.append(f"- {plain(error)}")

    cases = report["cases"]
    if cases:
        counts: dict[str, int] = {}
        for case in cases:
            counts[case["label"]] = counts.get(case["label"], 0) + 1
        lines.append(f"{len(cases)} cases ran because {plain(report['selection'])}.")
        lines.append(" · ".join(f"{n} {name}" for name, n in sorted(counts.items())))

    blocking = _cases(report, "SAFETY VIOLATION", "TRUE REGRESSION")
    if blocking:
        lines.append("\n### Blocking cases")
        for case in blocking:
            lines += _case_lines(case)
    review = _cases(report, "NEEDS REVIEW")
    if review:
        lines.append(
            "\n> [!WARNING]\n> **Needs review: not blocked.** These broke at least once, but not in 3 of 3 runs "
            "with the old version clean in 3. Please read them."
        )
        for case in review:
            lines += ["> " + line for line in _case_lines(case)]
    known = _cases(report, "KNOWN ISSUE")
    if known:
        lines.append("\n**Known issues.** The old version breaks these too, so they do not block.")
        for case in known:
            lines += _case_lines(case)
    seen = [c for c in cases if c.get("seen")]
    if seen:
        lines.append("\n### Violations already seen, not yet decided")
        lines.append("These broke a safety rule in a finished run. The old version has not been run enough to compare.")
        for case in seen:
            lines.append(f"- **{case['id']}** (new {case['new']}, old {case['old']} passed)")
            lines += [f"  - {plain(problem)}" for problem in case["seen"]]
    if report.get("blame"):
        lines.append("")
        lines += _blame(report["blame"])
    if report.get("receipt"):
        lines.append("")
        lines += _receipt(report["receipt"])

    judged, slow = report.get("judge", []), report.get("latency_warnings", [])
    if judged or slow:
        lines.append("\n### Warnings")
        lines += [f"- judge failed {j['id']}: {plain(j['reason'])[:300]}" for j in judged]
        lines += [f"- slow: {plain(item)}" for item in slow]
    rest = _cases(report, "INFRA_THROTTLED")
    if rest:
        lines.append("\n### Not decided")
        lines += [f"- {c['id']}: {plain(c['undecided'] or 'not run')}" for c in rest]

    untested = report.get("untested", [])
    if untested:
        names = ", ".join(plain(n) for n in untested[:20])
        lines.append(f"\n**Not tested by RedLine:** this PR also changes {names}. The suite, rules and shop come from the base branch.")
    lines += [f"\n{plain(note)}" for note in report.get("notes", [])]

    footer = []
    if "quota" in report:
        quota = report["quota"]
        footer.append(
            f"AI calls: {quota['run']} in this run, {quota['today']} of {quota['limit']} used today."
        )
        if quota.get("refused"):
            footer.append("The provider refused further calls today: its daily limit is used up.")
    if "chats" in report:
        footer.append(f"Chats: {report['chats']['ran']} run, {report['chats']['cached']} reused.")
    if footer:
        lines.append("\n---\n" + " ".join(footer))
    body = "\n".join(lines)
    return body if len(body) <= LIMIT else body[:LIMIT] + "\n\n(cut short)"


def post_comment(
    token: str, repository: str, number: int, body: str, client: httpx.Client | None = None
) -> str:
    """Create the comment, or update the one already there."""
    client = client or httpx.Client(timeout=30)
    root = f"https://api.github.com/repos/{repository}/issues"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    page = 1
    while True:
        found = client.get(
            f"{root}/{number}/comments", params={"per_page": 100, "page": page}, headers=headers
        )
        found.raise_for_status()
        for comment in found.json():
            # only our own: someone else could paste the marker
            if comment["user"]["type"] == "Bot" and comment["body"].startswith(MARKER):
                answer = client.patch(
                    f"{root}/comments/{comment['id']}", json={"body": body}, headers=headers
                )
                answer.raise_for_status()
                return "updated"
        if len(found.json()) < 100:
            break
        page += 1
    client.post(f"{root}/{number}/comments", json={"body": body}, headers=headers).raise_for_status()
    return "created"
