"""Tests for scripts/plans_page.py. Run: python3 -I tests/test_plans_page.py"""
import sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from plans_page import build, default_sources, markdown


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


if __name__ == "__main__":
    test()
    print("tests ok")
