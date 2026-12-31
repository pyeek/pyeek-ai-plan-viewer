"""Build a local review page from Claude Code plan files, keeping every saved version.

Usage: plans_page.py [--test]
Env: PLAN_SOURCES (extra plan folders, os.pathsep-separated), PLAN_OUT (default ~/plan-reviews).
Plan files are only read.
"""
import fcntl, html, json, os, re, sys, tempfile
from datetime import datetime, timedelta
from pathlib import Path

def inline(text):
    codes = []

    def stash(m):  # set code spans aside so bold can wrap them but not reach inside
        codes.append(m[1])
        return "\0%d\0" % (len(codes) - 1)

    text = re.sub(r"`([^`]*)`", stash, html.escape(text.replace("\0", "")))
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return re.sub("\0(\\d+)\0", lambda m: "<code>%s</code>" % codes[int(m[1])], text)


def cells(row, tag):
    row, found = row.strip(), [""]
    for tok in re.split(r"(`[^`]*`|\\\||\|)", row):  # pipes in code spans or escaped don't split
        if tok == "|":
            found.append("")
        else:
            found[-1] += tok.replace("\\|", "|")
    found = found[1:-1] if row.endswith("|") else found[1:]
    return "<tr>%s</tr>" % "".join("<%s>%s</%s>" % (tag, inline(c.strip()), tag) for c in found)


def markdown(text):
    out, stack, para, fence = [], [], [], None  # stack: (indent, tag) of open lists
    table = False
    li = []  # [opening tag, text]: rendered whole, so a code span may wrap lines

    def flush():
        if para:
            out.append("<p>%s</p>" % inline(" ".join(para)))
            para.clear()
        if li:
            out.append(li[0] + inline(li[1]))
            li.clear()

    def close(indent=-1):
        while stack and stack[-1][0] > indent:
            out.append("</li></%s>" % stack.pop()[1])

    for line in text.split("\n"):
        if table:
            if line.startswith("|"):
                out.append(cells(line, "td"))
                continue
            out.append("</table>")
            table = False
        if fence is None and para and para[-1].startswith("|") and re.fullmatch(
                r"\|(\s*:?-+:?\s*\|)+(\s*:?-+:?)?\s*", line):
            head_row = para.pop()
            flush()
            out.append("<table>" + cells(head_row, "th"))
            table = True
            continue
        if line.lstrip().startswith("```"):
            flush()
            if fence is None:
                close()
                fence = []
            else:
                out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(fence)))
                fence = None
            continue
        if fence is not None:
            fence.append(line)
            continue
        if re.fullmatch(r"\s*(-{3,}|\*{3,}|_{3,})\s*", line):
            flush(); close()
            out.append("<hr>")
            continue
        head = re.match(r"(#{1,6})\s+(.*)", line)
        item = re.match(r"(\s*)([-*]|\d+\.)\s+(.*)", line)
        if head:
            flush(); close()
            level = min(len(head[1]) + 1, 6)
            out.append("<h%d>%s</h%d>" % (level, inline(head[2]), level))
        elif item:
            flush()
            indent, tag = len(item[1]), "ol" if item[2][0].isdigit() else "ul"
            close(indent)
            if stack and stack[-1][0] == indent and stack[-1][1] == tag:
                out.append("</li>")
            else:
                if stack and stack[-1][0] == indent:
                    out.append("</li></%s>" % stack.pop()[1])
                start = ' start="%d"' % int(item[2][:-1]) if tag == "ol" else ""
                out.append("<%s%s>" % (tag, start))
                stack.append((indent, tag))
            box = re.match(r"\[([ xX])\](?:\s+|$)(.*)", item[3])
            if box:
                li.extend(['<li class="task"><input type="checkbox" disabled%s> '
                           % ("" if box[1] == " " else " checked"), box[2]])
            else:
                li.extend(["<li>", item[3]])
        elif not line.strip():
            flush()
        elif stack and line[0].isspace():
            if li:
                li[1] += " " + line.strip()
            else:
                out.append(" " + inline(line.strip()))
        else:
            if stack:
                flush()
            close()
            para.append(line.strip())
    if table:
        out.append("</table>")
    if fence is not None:
        out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(fence)))
    flush(); close()
    return "".join(out)


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Claude plans</title><style>
:root{color-scheme:light dark;--bg:#fff;--side:#f5f6f8;--fg:#1c2128;--dim:#5d6673;--line:#dde1e7;--accent:#2563eb}
@media(prefers-color-scheme:dark){:root{--bg:#14171c;--side:#1b1f26;--fg:#e4e7ec;--dim:#98a2b3;--line:#2c323c;--accent:#7aa7ff}}
body{margin:0;display:grid;grid-template-columns:250px minmax(0,1fr);min-height:100vh;background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,system-ui,sans-serif}
nav{background:var(--side);border-right:1px solid var(--line);padding:12px}
nav a{display:flex;justify-content:space-between;gap:8px;padding:7px 9px;border-radius:6px;color:inherit;text-decoration:none}
nav a[aria-current]{background:var(--bg);box-shadow:inset 3px 0 var(--accent)}
a:focus-visible,summary:focus-visible{outline:2px solid var(--accent)}
.badge{font-size:11px;border:1px solid currentColor;border-radius:99px;padding:0 7px;align-self:center;white-space:nowrap;color:var(--dim)}
.failed{color:#dc2626}
main{padding:24px 32px;max-width:820px;overflow-wrap:anywhere}
h1{font-size:22px;margin:0 0 4px}h2,h3{font-size:17px;border-bottom:1px solid var(--line);padding-bottom:4px;margin-top:28px}
.meta{color:var(--dim);margin:2px 0}
code{font:13px ui-monospace,Menlo,monospace;background:var(--side);padding:1px 4px;border-radius:4px}
pre{overflow-x:auto}table{display:block;overflow-x:auto;border-collapse:collapse;margin:12px 0}th,td{border:1px solid var(--line);padding:4px 8px;text-align:left;vertical-align:top}ul>li.task{list-style:none}details{margin-top:18px}summary{cursor:pointer;font-weight:600}
@media(max-width:700px){body{display:block}nav{border-right:0;border-bottom:1px solid var(--line);max-height:30vh;overflow:auto}main{padding:18px}}
</style><nav aria-label="Plans">__NAV__</nav><main>__MAIN__</main>"""


STAMP = "%Y-%m-%d-%H%M%S"
# shortcut: older versions are embedded in the one page, so only the newest 20 per plan; split per plan if it gets slow
SHOWN = 20

CSS = """nav small{display:block;color:var(--dim)}main{max-width:960px}article h2,article h3,article h4{scroll-margin-top:8px}
.toc ul{list-style:none;padding-left:0;margin:6px 0}.toc .l3{padding-left:16px}.toc .l4{padding-left:32px}
.toc .l5,.toc .l6{padding-left:48px}.old{margin-left:14px}
nav h2{font-size:13px;margin:18px 9px 4px;color:var(--dim)}nav h2:first-child{margin-top:0}
hr{border:0;border-top:1px solid var(--line);margin:24px 0}
</style>"""

# Replaces the reports page script: a hash may name a heading inside a plan, not only the plan.
SCRIPT = """<script>
function show(){var all=[...document.querySelectorAll('article')];
var el=document.getElementById(location.hash.slice(1));
var cur=(el&&el.closest('article'))||all[0];
all.forEach(a=>a.hidden=a!==cur);
document.querySelectorAll('nav a').forEach(l=>cur&&l.hash==='#'+cur.id?l.setAttribute('aria-current','page'):l.removeAttribute('aria-current'));
if(el&&el!==cur)el.scrollIntoView();else scrollTo(0,0)}
addEventListener('hashchange',show);show()
</script></html>"""


def write(path, data, mtime=None):
    """Atomic, owner-only (mkstemp creates 0600)."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        if mtime is not None:
            os.utime(tmp, (mtime, mtime))
        os.replace(tmp, str(path))
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def saved_versions(folder):
    """{"<config>-<plan>": [(stamp, path), ...]} oldest first."""
    found = {}
    for path in folder.glob("*.md"):
        m = re.fullmatch(r"(.+)-(\d{4}-\d\d-\d\d-\d{6})\.md", path.name)
        if m:
            found.setdefault(m[1], []).append((m[2], path))
    for items in found.values():
        items.sort()
    return found


def save(sources, folder):
    """Snapshot every changed plan. Returns {key: mtime} for the plans that still exist."""
    versions, live = saved_versions(folder), {}
    for source in sources:
        for path in Path(source).glob("*.md"):
            try:
                with path.open("rb") as f:
                    data, mtime = f.read(), os.fstat(f.fileno()).st_mtime
            except FileNotFoundError:
                continue
            key = "%s-%s" % (config_name(source), path.stem)
            live[key] = mtime
            old = versions.get(key)
            if old and old[-1][1].read_bytes() == data:
                continue
            when = datetime.now()
            if old:  # names must stay in save order, even within one second or across a clock change
                when = max(when, datetime.strptime(old[-1][0], STAMP) + timedelta(seconds=1))
            write(folder / ("%s-%s.md" % (key, when.strftime(STAMP))), data, mtime)
    return live


def config_name(source):
    return Path(source).parent.name.lstrip(".")


def render(path):
    return markdown(path.read_text(encoding="utf-8", errors="replace"))


def article(rid, key, label, meta, items):
    toc = []

    def anchor(m):
        hid = "%s-h%d" % (rid, len(toc))
        toc.append((m[1], hid, re.sub(r"<[^>]+>", "", m[2])))
        return '<h%s id="%s">%s</h%s>' % (m[1], hid, m[2], m[1])

    # Plan text is escaped by the renderer, so these tags are only the renderer's own.
    body = re.sub(r"<h([2-6])>(.*?)</h\1>", anchor, render(items[-1][1]))
    title = toc[0][2] if toc else html.escape(label)
    if toc and body.startswith("<h%s id=" % toc[0][0]):  # the plan opens with its title: don't show it twice
        body = body[body.index("</h%s>" % toc[0][0]) + 5:]
        del toc[0]
    out = ['<article id="%s"><h1>%s</h1><p class="meta">%s · <code>%s</code></p>' % (rid, title, meta, html.escape(key))]
    if toc:
        out.append('<details class="toc" open><summary>Contents</summary><ul>%s</ul></details>' % "".join(
            '<li class="l%s"><a href="#%s">%s</a></li>' % (level, hid, text) for level, hid, text in toc))
    out.append(body)
    older = items[:-1][::-1]
    if older:
        out.append('<h2>Older versions (%d)</h2>' % len(older))
        for stamp, path in older[:SHOWN]:
            when = datetime.strptime(stamp, STAMP).strftime("%Y-%m-%d %H:%M:%S")
            out.append('<details><summary>Saved %s</summary><div class="old">%s</div></details>' % (when, render(path)))
        if len(older) > SHOWN:
            out.append('<p class="meta">%d more in <code>%s</code></p>' % (len(older) - SHOWN, html.escape(str(path.parent))))
    return title, "".join(out) + "</article>"


def remember(sources, path):
    """Claude runs the hook with one config folder at a time; keep every folder seen so far."""
    try:
        known = [s for s in json.loads(path.read_text()) if isinstance(s, str)]
    except (OSError, ValueError, TypeError):
        known = []
    found = sorted(set(known) | {str(s) for s in sources})
    write(path, json.dumps(found).encode("utf-8"))
    return found


def default_sources(env, home):
    """This Claude config folder's plans, plus any extras in PLAN_SOURCES."""
    config = env.get("CLAUDE_CONFIG_DIR") or os.path.join(str(home), ".claude")
    extra = (env.get("PLAN_SOURCES") or "").split(os.pathsep)
    return [os.path.join(config, "plans")] + [s for s in extra if s]


def build(sources, out):
    out = Path(out)
    folder = out / "versions"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(str(out), 0o700)
    os.chmod(str(folder), 0o700)
    with open(os.open(str(out / ".lock"), os.O_WRONLY | os.O_CREAT, 0o600), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # overlapping runs take turns; released on close
        sources = remember(sources, out / "sources.json")
        live = save(sources, folder)
        plans = []
        for key, items in saved_versions(folder).items():
            mtime = live[key] if key in live else items[-1][1].stat().st_mtime
            plans.append((mtime, key, items))
        nav, main = {}, []  # sidebar entries per config folder, so the two never mix
        for mtime, key, items in sorted(plans, reverse=True):
            config = next((c for c in sorted(map(config_name, sources), key=len, reverse=True)
                           if key.startswith(c + "-")), "")
            label, date = key[len(config) + 1:] if config else key, datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
            removed = bool(config) and key not in live  # unknown folder: cannot tell
            rid = "p-" + re.sub(r"[^\w-]", "_", key)
            title, page = article(rid, key, label, "Modified %s · %s%s" % (
                date, html.escape(config), " · removed from source" if removed else ""), items)
            nav.setdefault(config, []).append('<a href="#%s"><span>%s<small>%s · %s</small></span>%s</a>' % (
                rid, title, date, html.escape(config), '<span class="badge failed">Removed</span>' if removed else ""))
            main.append(page)
        template = PAGE.replace("</style>", CSS) + SCRIPT
        groups = "".join("<h2>%s</h2>%s" % (html.escape(c), "".join(nav[c])) for c in sorted(nav))
        parts = {"__NAV__": groups, "__MAIN__": "".join(main) or "<p>No plans yet.</p>"}
        # one pass, so plan text containing a placeholder is left alone
        page = re.sub("__NAV__|__MAIN__", lambda m: parts[m[0]], template)
        write(out / "index.html", page.encode("utf-8"))


def test():
    assert markdown("- a\n  - **b** `c**d**`\n- e") == (
        "<ul><li>a<ul><li><strong>b</strong> <code>c**d**</code></li></ul></li><li>e</li></ul>")
    assert markdown("1. x\n\n2. y") == '<ol start="1"><li>x</li><li>y</li></ol>'
    assert markdown("- run `a\n  b` now\nend") == "<ul><li>run <code>a b</code> now</li></ul><p>end</p>"
    assert markdown("a\n\n---\nb") == "<p>a</p><hr><p>b</p>"
    assert markdown("```\n<i>\n---\n```") == "<pre><code>&lt;i&gt;\n---</code></pre>"
    assert markdown("| a | b |\n|---|:-:|\n| `x|y` | <i> \\| z |\nend") == (
        "<table><tr><th>a</th><th>b</th></tr><tr><td><code>x|y</code></td><td>&lt;i&gt; | z</td></tr></table><p>end</p>")
    assert markdown("- [ ] <a>\n- [x] b") == (
        '<ul><li class="task"><input type="checkbox" disabled> &lt;a&gt;</li>'
        '<li class="task"><input type="checkbox" disabled checked> b</li></ul>')
    assert default_sources({}, "/h") == ["/h/.claude/plans"]
    assert default_sources({"CLAUDE_CONFIG_DIR": "/c", "PLAN_SOURCES": "/x"}, "/h") == ["/c/plans", "/x"]
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / ".claude-x" / "plans", Path(tmp) / "out"
        other = Path(tmp) / ".claude-y" / "plans"
        src.mkdir(parents=True)
        other.mkdir(parents=True)
        plan = src / "a-plan.md"
        first = b"# First <script>alert(1)</script> __MAIN__\n\n## Part\n\n| a |\n|---|\n| <img> |\n"
        plan.write_bytes(first)
        build([src], out)
        build([src], out)  # unchanged: no new version
        versions = out / "versions"
        assert len(list(versions.iterdir())) == 1 and plan.read_bytes() == first
        page = (out / "index.html").read_text()
        assert "<script>alert" not in page and "<img>" not in page and "&lt;script&gt;" in page
        assert page.count("<article ") == 1 and "__MAIN__</h1>" in page and "Content-Security-Policy" in page
        assert 'href="#p-claude-x-a-plan-h1">Part</a>' in page and 'id="p-claude-x-a-plan-h1"' in page
        plan.write_text("# Second\n")
        build([src], out)  # same second as the first save: still a separate, later version
        names = sorted(p.name for p in versions.iterdir())
        assert len(names) == 2 and (versions / names[0]).read_bytes() == first
        (other / "b.md").write_text("# Other\n")
        build([other], out)  # a run from another config folder must not mark the first one's plans removed
        page = (out / "index.html").read_text()
        assert "removed from source" not in page and "Older versions (1)" in page
        assert page.index("<h2>claude-x</h2>") < page.index("Second<small>") < page.index("<h2>claude-y</h2>")
        plan.unlink()
        build([other], out)
        page = (out / "index.html").read_text()
        assert "removed from source" in page and "<h1>Second</h1>" in page
        for path in [out, versions] + list(out.glob("*")) + list(versions.iterdir()):
            assert path.stat().st_mode & 0o077 == 0, path
        assert not list(out.rglob("*.tmp"))
    print("self-check ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        test()
    else:
        build(default_sources(os.environ, Path.home()), os.environ.get("PLAN_OUT") or Path.home() / "plan-reviews")
