"""
Skills loader.

Each *.md file in skills/ becomes a Skill.
Optional YAML-lite front-matter (--- ... ---) supports: name, description, triggers.
Without front-matter, the filename stem is the name and triggers are derived from
filename + heading words.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Skill:
    name: str
    description: str
    triggers: list[str] = field(default_factory=list)
    content: str = ""
    enabled: bool = True


_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)


def _parse_skill(path: Path) -> Skill:
    text = path.read_text(encoding="utf-8", errors="replace")
    name = path.stem
    description = ""
    triggers: list[str] = []

    m = _FRONTMATTER_RE.match(text)
    body = text
    if m:
        fm = m.group(1)
        body = text[m.end():]
        for line in fm.splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            k = k.strip().lower()
            v = v.strip()
            if k == "name":
                name = v
            elif k == "description":
                description = v
            elif k == "triggers":
                triggers = [t.strip().lower() for t in re.split(r"[,\s]+", v) if t.strip()]

    if not triggers:
        triggers = [name.lower()]
        first_heading = next((ln for ln in body.splitlines() if ln.startswith("#")), "")
        if first_heading:
            triggers += [w.lower() for w in re.findall(r"\w+", first_heading) if len(w) > 3]

    if not description:
        description = f"Skill: {name}"

    return Skill(name=name, description=description, triggers=triggers, content=body.strip())


def load_skills(skills_dir: str | Path = "skills") -> list[Skill]:
    p = Path(skills_dir)
    if not p.exists():
        return []
    return sorted((_parse_skill(f) for f in p.glob("*.md")), key=lambda s: s.name)


def match_skills(skills: list[Skill], query: str, top_k: int = 2) -> list[Skill]:
    q_words = {w.lower() for w in re.findall(r"\w+", query) if len(w) > 2}
    scored: list[tuple[int, Skill]] = []
    for s in skills:
        if not s.enabled:
            continue
        overlap = sum(1 for t in s.triggers if t in q_words or any(t in qw for qw in q_words))
        if overlap:
            scored.append((overlap, s))
    scored.sort(key=lambda x: -x[0])
    return [s for _, s in scored[:top_k]]


def render_skill_section(active: list[Skill]) -> str:
    if not active:
        return ""
    parts = ["## Active skills\n"]
    for s in active:
        parts.append(f"### {s.name} — {s.description}\n\n{s.content}\n")
    return "\n".join(parts)
