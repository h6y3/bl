import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BANNED = ("delve", "tapestry", "leverage", "robust", "seamless", "pivotal", "intricate", "multifaceted",
          "cutting-edge", "groundbreaking", "revolutionary", "transformative", "foster", "harness", "navigate",
          "underscore", "testament", "realm", "utilize", "empower", "optimize", "comprehensive", "moreover",
          "furthermore", "consequently", "hence", "remarkable", "unprecedented", "invaluable", "noteworthy",
          "paramount", "myriad", "plethora", "spearhead", "orchestrate")
TEXT_SUFFIXES = {".md", ".py", ".toml", ".json", ".jsonl", ".yml", ".sh"}


def tracked_text() -> list[Path]:
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout.split()
    return [ROOT / f for f in out if (ROOT / f).suffix in TEXT_SUFFIXES or f in ("bin/bl",)]


class Hygiene(unittest.TestCase):
    def test_no_em_or_en_dashes(self) -> None:
        for p in tracked_text():
            if p.name == "test_hygiene.py":
                continue
            text = p.read_text()
            self.assertNotIn("—", text, p)
            self.assertNotIn("–", text, p)

    def test_no_banned_words(self) -> None:
        pat = re.compile(r"\b(" + "|".join(re.escape(w) for w in BANNED) + r")\b", re.I)
        for p in tracked_text():
            if p.name == "test_hygiene.py":
                continue
            m = pat.search(p.read_text())
            self.assertIsNone(m, f"{p}: {m.group(0) if m else ''}")

    def test_no_personal_paths_or_emails(self) -> None:
        for p in tracked_text():
            if p.name == "test_hygiene.py":
                continue
            text = p.read_text()
            self.assertNotIn("/Users/", text, p)
            self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", text), p)

    def test_no_ticket_ids_hostnames_or_tokens_from_real_projects(self) -> None:
        ticket = re.compile(r"\b(?!ACME-|BL-00|PREFIX-|ZED-|ZZ-|EX-)[A-Z]{2,6}-\d{2,4}\b")
        host = re.compile(r"\b[\w-]+\.(?:home\.arpa|local|internal|lan)\b")
        token = re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|xox[bp]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16})")
        for p in tracked_text():
            if p.name == "test_hygiene.py":
                continue
            text = p.read_text()
            for name, pat in (("ticket id", ticket), ("hostname", host), ("token", token)):
                m = pat.search(text)
                self.assertIsNone(m, f"{p}: {name} {m.group(0) if m else ''}")

    def test_provenance_comments_have_the_house_format(self) -> None:
        pat = re.compile(r"<!-- lesson \d{4}-\d{2}-\d{2}: [^>]+ -->")
        for p in (ROOT / "skills").rglob("*.md"):
            for line in p.read_text().splitlines():
                if "<!-- " in line and not line.lstrip().startswith(("4.", "- ")):
                    self.assertRegex(line.strip(), pat, p)

    def test_versions_agree(self) -> None:
        init = (ROOT / "src/bl/__init__.py").read_text()
        version = re.search(r'__version__ = "([^"]+)"', init).group(1)  # type: ignore[union-attr]
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())["version"]
        market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())["plugins"][0]["version"]
        top = re.search(r"^## (\d+\.\d+\.\d+)", (ROOT / "CHANGELOG.md").read_text(), re.M).group(1)  # type: ignore[union-attr]
        self.assertEqual({version, plugin, market, top}, {version})

    def test_skills_have_frontmatter(self) -> None:
        for p in (ROOT / "skills").glob("*/SKILL.md"):
            text = p.read_text()
            self.assertTrue(text.startswith("---\nname: "), p)
            self.assertIn("\ndescription: ", text.split("---")[1], p)

    def test_reference_links_resolve(self) -> None:
        for p in list((ROOT / "skills").rglob("*.md")) + [ROOT / "README.md"] + list((ROOT / "docs").glob("*.md")):
            for target in re.findall(r"\]\((?!https?:|#)([^)#]+)", p.read_text()):
                self.assertTrue((p.parent / target).exists(), f"{p}: broken link {target}")


if __name__ == "__main__":
    unittest.main()
