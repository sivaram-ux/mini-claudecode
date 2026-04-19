from core.skills import load_skills, match_skills


def test_load_default_skills():
    skills = load_skills("skills")
    names = {s.name for s in skills}
    assert {"python", "javascript", "testing", "debugging", "git"} <= names


def test_match_by_keyword():
    skills = load_skills("skills")
    hits = match_skills(skills, "how do I write a pytest fixture for this python module", top_k=2)
    names = {s.name for s in hits}
    # either python or testing (or both) should surface
    assert names & {"python", "testing"}


def test_match_debugging():
    skills = load_skills("skills")
    hits = match_skills(skills, "I'm getting a traceback / exception when I run this", top_k=1)
    assert hits and hits[0].name == "debugging"
