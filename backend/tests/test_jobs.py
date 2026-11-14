from backend.app.jobs.matcher import JobDescriptionMatcher

def test_job_matcher():
    matcher = JobDescriptionMatcher()
    
    jd = """
    We are looking for a Senior AI Software Engineer.
    Required Skills:
    - Strong Python and TypeScript experience
    - Proficiency with FastAPI, Docker, and PostgreSQL
    - Hands-on experience building Agentic Workflows or LangGraph
    - Experience with Chrome Extensions and Manifest V3 is a huge plus
    """
    
    resume = """
    Full Stack AI Engineer with 3+ years experience.
    Skills: Python, TypeScript, React, FastAPI, Docker, PostgreSQL, Chrome Extension, Git.
    Projects: Built Nexus AI, a Chrome Manifest V3 copilot using FastAPI and Docker.
    """
    
    result = matcher.match(jd, resume)
    
    assert result["match_score"] >= 70
    assert "python" in result["matched_skills"]
    assert "fastapi" in result["matched_skills"]
    assert "docker" in result["matched_skills"]
    assert len(result["tailored_bullets"]) >= 1
