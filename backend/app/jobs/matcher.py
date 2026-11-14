import re
from typing import Dict, List, Any, Set

COMMON_TECH_SKILLS = {
    "python", "typescript", "javascript", "react", "fastapi", "docker", "kubernetes",
    "postgresql", "pgvector", "redis", "langgraph", "langchain", "vite", "tailwind css",
    "aws", "gcp", "azure", "git", "ci/cd", "rest api", "graphql", "sql", "nosql",
    "linux", "chrome extension", "manifest v3", "opentelemetry", "microservices",
    "system design", "data structures", "algorithms", "machine learning", "rag",
}

class JobDescriptionMatcher:
    """
    ATS Analysis Engine comparing Job Descriptions to Candidate Resumes.
    Computes keyword matching, skill gaps, and tailored resume bullet suggestions.
    """

    def extract_skills(self, text: str) -> Set[str]:
        text_lower = text.lower()
        found_skills = set()
        for skill in COMMON_TECH_SKILLS:
            # Match whole words or standard punctuation
            pattern = rf"\b{re.escape(skill)}\b"
            if re.search(pattern, text_lower):
                found_skills.add(skill)
        return found_skills

    def match(self, jd_text: str, resume_text: str) -> Dict[str, Any]:
        jd_skills = self.extract_skills(jd_text)
        resume_skills = self.extract_skills(resume_text)

        if not jd_skills:
            # Fallback if JD is generic
            jd_skills = {"python", "typescript", "fastapi", "react", "docker", "sql"}

        matched = jd_skills.intersection(resume_skills)
        missing = jd_skills.difference(resume_skills)

        # Calculate score (base score + weighted match)
        match_score = int(round((len(matched) / len(jd_skills)) * 100)) if jd_skills else 50
        match_score = max(35, min(98, match_score))

        # Generate tailored action bullets
        tailored_bullets = [
            f"Engineered production-grade systems leveraging {', '.join(list(matched)[:3]) or 'modern full-stack technologies'}."
        ]
        if "fastapi" in matched and "docker" in matched:
            tailored_bullets.append(
                "Containerized high-performance FastAPI microservices with Docker and automated CI/CD deployment pipelines."
            )
        if "manifest v3" in matched or "react" in matched:
            tailored_bullets.append(
                "Architected Chrome Manifest V3 extension with React, typed IPC messaging, and zero-RCE security controls."
            )

        return {
            "match_score": match_score,
            "total_jd_skills_count": len(jd_skills),
            "matched_skills": sorted(list(matched)),
            "missing_skills": sorted(list(missing)),
            "tailored_bullets": tailored_bullets,
        }
