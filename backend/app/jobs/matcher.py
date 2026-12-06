import re
from typing import Dict, List, Any, Optional, Set, Tuple
from backend.app.rag.embeddings import get_embedding_provider, cosine_similarity
from backend.app.jobs.parser import TECH_SKILLS_TAXONOMY, ALL_TECH_SKILLS, ResumeParser

COMMON_TECH_SKILLS = ALL_TECH_SKILLS


class JobDescriptionExtractor:
    """
    Extracts structured requirements, skills, and metadata from raw Job Description text.
    """

    @classmethod
    def extract_job_details(cls, text: str, url: Optional[str] = None) -> Dict[str, Any]:
        text_lower = text.lower()

        # 1. Company Name & Job Title heuristic
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        title = ""
        company = ""

        # Check for embedded Schema.org JobPosting JSON-LD
        json_ld_match = re.search(
            r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
            text,
            re.DOTALL | re.IGNORECASE,
        )
        if json_ld_match:
            try:
                import json
                data = json.loads(json_ld_match.group(1).strip())
                item = data if data.get("@type") == "JobPosting" else next(
                    (g for g in data.get("@graph", []) if g.get("@type") == "JobPosting"), None
                )
                if item:
                    if item.get("title"):
                        title = item["title"]
                    org = item.get("hiringOrganization")
                    if isinstance(org, str) and org.strip():
                        company = org.strip()
                    elif isinstance(org, dict) and org.get("name"):
                        company = org["name"].strip()
            except Exception:
                pass

        if not company:
            for line in lines[:8]:
                if any(term in line.lower() for term in ["company:", "at ", "about "]) and len(line) < 60:
                    cleaned = re.sub(r"^(?:about|company:?|at)\s+", "", line, flags=re.IGNORECASE).strip()
                    if cleaned:
                        company = cleaned
                        break

        if not title:
            for line in lines[:6]:
                if any(term in line.lower() for term in ["engineer", "developer", "architect", "lead", "specialist", "scientist", "manager"]):
                    if len(line) < 80 and not line.lower().startswith("about") and not line.startswith("<"):
                        title = line
                        break

        # 2. Workplace Type (remote / hybrid / onsite) + conflict awareness
        has_onsite = bool(re.search(r"\bon[\s-]?site\b", text_lower))
        has_remote = bool(re.search(r"\bremote\b", text_lower))
        has_hybrid = bool(re.search(r"\bhybrid\b", text_lower))
        if has_onsite and has_remote:
            workplace_type = "On-site / Remote (Conflicting)"
        elif has_remote:
            workplace_type = "remote"
        elif has_hybrid:
            workplace_type = "hybrid"
        else:
            workplace_type = "onsite"

        # 3. Location extraction
        location_match = re.search(r"\b(?:Location|Based in|Workplace):\s*([^\n\r,]+(?:,\s*[^\n\r]+)?)", text, re.IGNORECASE)
        location = location_match.group(1).strip() if location_match else ("Remote" if workplace_type == "remote" else "Not Specified")

        # 4. Salary / Compensation extraction
        salary_match = re.search(r"(\$\s*\d{2,3}(?:,\d{3})*(?:\s*k|\s*K)?\s*[-–—to]+\s*\$\s*\d{2,3}(?:,\d{3})*(?:\s*k|\s*K)?(?:\s*(?:USD|per year|/yr|annually))?)", text, re.IGNORECASE)
        salary_range = salary_match.group(0).strip() if salary_match else None

        # 5. Experience requirements (preserve ranges and freshers-welcome phrasing)
        fresher_range_match = re.search(
            r"(?:\b\d+\s*[-–—to]+\s*\d+\s*years?(?:\s+of)?(?:\s+relevant)?\s+experience(?:\s*\([^)]*fresher[^)]*\))?|\b\d+\+?\s*years?\s*\([^)]*fresher[^)]*\)|\bfreshers?\s+welcome\b)",
            text,
            re.IGNORECASE,
        )
        range_match = re.search(r"(\d+)\s*[-–—to]+\s*(\d+)\s*years?(?:\s+of)?(?:\s+relevant)?\s+experience", text, re.IGNORECASE)
        years_req_match = re.search(r"(\d+)\+?\s*years?(?:\s+of)?(?:\s+relevant)?\s+experience", text, re.IGNORECASE)
        freshers_welcome = bool(re.search(r"\bfreshers?\s+(?:welcome|eligible|can\s+apply)\b", text_lower))
        if freshers_welcome:
            min_years_experience = 0.0
        elif range_match:
            min_years_experience = float(range_match.group(1))
        elif years_req_match:
            min_years_experience = float(years_req_match.group(1))
        else:
            min_years_experience = 2.0
        experience_requirements = (
            fresher_range_match.group(0).strip()
            if fresher_range_match
            else (years_req_match.group(0).strip() if years_req_match else None)
        )

        # 6. Education requirements
        req_degree = "Bachelor's"
        if re.search(r"\b(?:master'?s?|m\.s\.|m\.a\.|ph\.?d)\b", text_lower):
            req_degree = "Master's or Ph.D."
        elif re.search(r"\b(?:bachelor'?s?|b\.s\.|b\.a\.|b\.tech)\b", text_lower):
            req_degree = "Bachelor's"

        # 7. Partition Required vs Preferred Skills
        required_skills, preferred_skills = cls._partition_skills(text)

        return {
            "title": title,
            "company": company,
            "url": url,
            "location": location,
            "workplace_type": workplace_type,
            "salary_range": salary_range,
            "min_years_experience": min_years_experience,
            "experience_requirements": experience_requirements,
            "required_degree": req_degree,
            "required_skills": required_skills,
            "preferred_skills": preferred_skills,
            "raw_text": text,
        }

    @classmethod
    def _partition_skills(cls, text: str) -> Tuple[List[str], List[str]]:
        lines = text.split("\n")
        req_lines = []
        pref_lines = []
        current_section = "req"

        req_triggers = ["requirements", "what you need", "must have", "qualifications", "minimum qualifications", "what you'll bring"]
        pref_triggers = ["preferred qualifications", "nice to have", "bonus points", "bonus qualifications", "desired skills", "preferred:"]

        for line in lines:
            line_clean = line.strip().lower()
            if any(t in line_clean for t in pref_triggers):
                current_section = "pref"
                continue
            elif any(t in line_clean for t in req_triggers):
                current_section = "req"
                continue

            if current_section == "pref":
                pref_lines.append(line)
            else:
                req_lines.append(line)

        pref_text = "\n".join(pref_lines)
        req_text = "\n".join(req_lines)

        req_skills = ResumeParser.extract_skills(req_text)
        pref_skills = ResumeParser.extract_skills(pref_text)

        # Remove duplicate skills from preferred if they are strictly required
        pref_skills = [s for s in pref_skills if s not in req_skills]

        # If no skills separated, fall back to global extraction
        if not req_skills and not pref_skills:
            all_skills = ResumeParser.extract_skills(text)
            req_skills = all_skills[: len(all_skills) // 2 or 1]
            pref_skills = all_skills[len(all_skills) // 2 :]

        return req_skills, pref_skills


class HybridJobMatcher:
    """
    Explainable, hybrid ATS and Job Matching Engine.
    Combines:
      - 35% Required Skills Match
      - 15% Preferred Skills Match
      - 20% Semantic Vector Similarity (Gemini 768-dim Embeddings)
      - 15% Experience & Eligibility Checks
      - 15% Project Evidence & Context
    """

    def __init__(self):
        self.embedding_provider = get_embedding_provider()

    def match_resume_to_job(
        self,
        resume_data: Dict[str, Any],
        jd_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Evaluate candidate resume against a structured Job Description.
        """
        # 1. Skill Extraction (normalized to prevent alias double-counting)
        resume_skills = set(ResumeParser.normalize_skills(resume_data.get("skills", [])))
        req_skills = set(ResumeParser.normalize_skills(jd_data.get("required_skills", [])))
        pref_skills = set(ResumeParser.normalize_skills(jd_data.get("preferred_skills", [])))
        pref_skills -= req_skills

        if not req_skills:
            req_skills = {"python", "fastapi", "react", "typescript"}

        matched_required = req_skills.intersection(resume_skills)
        missing_required = req_skills.difference(resume_skills)

        matched_preferred = pref_skills.intersection(resume_skills)
        missing_preferred = pref_skills.difference(resume_skills)

        req_score = (len(matched_required) / len(req_skills) * 100.0) if req_skills else 100.0
        pref_score = (len(matched_preferred) / len(pref_skills) * 100.0) if pref_skills else 100.0

        # 2. Semantic Vector Similarity
        resume_summary = (
            f"Candidate: {resume_data.get('candidate_name', 'Applicant')}. "
            f"Skills: {', '.join(resume_data.get('skills', []))}. "
            f"Experience: {resume_data.get('estimated_years_experience', 2)} years. "
            f"Projects: {' '.join([p.get('title', '') + ' ' + p.get('description', '') for p in resume_data.get('projects', [])])}"
        )
        jd_summary = (
            f"Role: {jd_data.get('title', '')} at {jd_data.get('company', '')}. "
            f"Required Skills: {', '.join(jd_data.get('required_skills', []))}. "
            f"Preferred: {', '.join(jd_data.get('preferred_skills', []))}. "
            f"Experience: {jd_data.get('min_years_experience', 2)} years."
        )

        provider = get_embedding_provider()
        try:
            r_vec = provider.embed_query(resume_summary)
            j_vec = provider.embed_query(jd_summary)
            sim = cosine_similarity(r_vec, j_vec)
            # Rescale cosine sim [-1, 1] / typically [0.3, 0.95] to [0, 100]
            semantic_score = max(0.0, min(100.0, (sim + 0.2) * 100.0))
        except Exception:
            # Deterministic fallback
            overlap = len(resume_skills.intersection(req_skills.union(pref_skills)))
            union = len(resume_skills.union(req_skills.union(pref_skills))) or 1
            semantic_score = round((overlap / union) * 100.0, 1)

        # 3. Experience & Eligibility Verification
        cand_years = float(resume_data.get("estimated_years_experience", 2.0))
        req_years = float(jd_data.get("min_years_experience", 2.0))
        eligibility_warnings = []

        if cand_years >= req_years:
            eligibility_score = 100.0
        else:
            diff = req_years - cand_years
            eligibility_score = max(30.0, 100.0 - (diff * 20.0))
            if diff >= 2.0:
                eligibility_warnings.append(
                    f"Experience gap: JD requires {req_years:.0f}+ years, but candidate has approximately {cand_years:.1f} years."
                )

        # 4. Project Evidence Check
        projects = resume_data.get("projects", [])
        bullets = resume_data.get("bullet_points", [])
        evidence_text = (" ".join([p.get("description", "") for p in projects]) + " " + " ".join(bullets)).lower()

        evidence_count = 0
        all_matched = matched_required.union(matched_preferred)
        for skill in all_matched:
            pattern = rf"(?<!\w){re.escape(skill)}(?!\w)"
            if re.search(pattern, evidence_text):
                evidence_count += 1

        evidence_score = (evidence_count / len(all_matched) * 100.0) if all_matched else 75.0
        evidence_score = min(100.0, max(40.0, evidence_score))

        # 5. Composite Final Score
        # Formula: 35% Req + 15% Pref + 20% Semantic + 15% Eligibility + 15% Evidence
        final_score = (
            (req_score * 0.35)
            + (pref_score * 0.15)
            + (semantic_score * 0.20)
            + (eligibility_score * 0.15)
            + (evidence_score * 0.15)
        )
        final_score = round(max(10.0, min(99.0, final_score)), 1)

        # 6. Actionable tailored bullets
        tailored_bullets = self._generate_tailored_bullets(matched_required, matched_preferred, jd_data)

        return {
            "match_score": final_score,
            "breakdown": {
                "required_skills_score": round(req_score, 1),
                "preferred_skills_score": round(pref_score, 1),
                "semantic_similarity_score": round(semantic_score, 1),
                "eligibility_score": round(eligibility_score, 1),
                "project_evidence_score": round(evidence_score, 1),
            },
            "matched_required_skills": sorted(list(matched_required)),
            "missing_required_skills": sorted(list(missing_required)),
            "matched_preferred_skills": sorted(list(matched_preferred)),
            "missing_preferred_skills": sorted(list(missing_preferred)),
            "eligibility_warnings": eligibility_warnings,
            "tailored_bullets": tailored_bullets,
            "candidate_name": resume_data.get("candidate_name", "Applicant"),
            "role_title": jd_data.get("title", "Role"),
            "company": jd_data.get("company", "Company"),
        }

    def rank_multiple_resumes(
        self,
        resumes: List[Dict[str, Any]],
        jd_data: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """
        Rank user resumes against a job description, sorting from highest to lowest match score.
        """
        ranked = []
        for resume in resumes:
            match_res = self.match_resume_to_job(
                resume.get("parsed_data", resume),
                jd_data,
            )
            match_res["resume_id"] = resume.get("id")
            match_res["resume_name"] = resume.get("name", "Resume")
            match_res["resume_category"] = resume.get("category", "General")
            ranked.append(match_res)

        ranked.sort(key=lambda x: x["match_score"], reverse=True)

        # Annotate rank and explanation
        for i, item in enumerate(ranked):
            item["rank"] = i + 1
            if i == 0:
                item["rank_rationale"] = (
                    f"Top recommendation: Strongest alignment with {len(item['matched_required_skills'])} "
                    f"matched required skills and {item['breakdown']['semantic_similarity_score']:.0f}% semantic alignment."
                )
            else:
                top_diff = round(ranked[0]["match_score"] - item["match_score"], 1)
                item["rank_rationale"] = (
                    f"Rank #{i + 1} (-{top_diff}% from top): Lacks {len(item['missing_required_skills'])} "
                    f"key required skill(s) present in top candidate profile."
                )

        return ranked

    def _generate_tailored_bullets(
        self,
        matched_required: Set[str],
        matched_preferred: Set[str],
        jd: Dict[str, Any],
    ) -> List[str]:
        bullets = []
        top_skills = sorted(list(matched_required.union(matched_preferred)))[:4]
        skills_str = ", ".join(top_skills) if top_skills else "modern distributed cloud architectures"

        bullets.append(
            f"Applied {skills_str} across software engineering and technical project deliverables aligned with role requirements."
        )
        if "fastapi" in matched_required or "python" in matched_required:
            bullets.append(
                "Built asynchronous REST and streaming APIs in Python/FastAPI with typed Pydantic schemas and OpenAPI contracts."
            )
        if "react" in matched_required or "typescript" in matched_required:
            bullets.append(
                "Developed modular React and TypeScript interfaces with structured state management and clean component boundaries."
            )
        if "docker" in matched_required or "kubernetes" in matched_required:
            bullets.append(
                "Packaged application services with Docker for reproducible local development and automated container builds."
            )
        if "postgresql" in matched_required or "pgvector" in matched_required:
            bullets.append(
                "Designed relational and vector storage schemas using PostgreSQL and pgvector for structured retrieval."
            )

        return bullets[:4]


# Backwards compatibility alias for existing routes/tests
class JobDescriptionMatcher:
    """Compatibility wrapper preserving the legacy interface."""

    def __init__(self):
        self._hybrid = HybridJobMatcher()

    def extract_skills(self, text: str) -> Set[str]:
        return set(ResumeParser.extract_skills(text))

    def match(self, jd_text: str, resume_text: str) -> Dict[str, Any]:
        jd_data = JobDescriptionExtractor.extract_job_details(jd_text)
        resume_data = ResumeParser.extract_entities(resume_text, "resume.txt")
        res = self._hybrid.match_resume_to_job(resume_data, jd_data)
        return {
            "match_score": int(round(res["match_score"])),
            "total_jd_skills_count": len(jd_data["required_skills"]) + len(jd_data["preferred_skills"]),
            "matched_skills": res["matched_required_skills"] + res["matched_preferred_skills"],
            "missing_skills": res["missing_required_skills"] + res["missing_preferred_skills"],
            "tailored_bullets": res["tailored_bullets"],
            "breakdown": res["breakdown"],
            "eligibility_warnings": res["eligibility_warnings"],
        }
