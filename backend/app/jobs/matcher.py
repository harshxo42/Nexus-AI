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

        # 7. Partition Required vs Preferred Skills + Alternative Requirement Groups
        required_skills, preferred_skills = cls._partition_skills(text)
        alternative_groups = cls._extract_alternative_groups(text)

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
            "alternative_groups": alternative_groups,
            "raw_text": text,
        }

    @classmethod
    def _extract_alternative_groups(cls, text: str) -> List[Dict[str, Any]]:
        """
        Detect explicit alternative requirement groups such as
        'Django, Flask, or FastAPI', 'MySQL or PostgreSQL', 'AWS / Azure / GCP'.
        """
        groups: List[Dict[str, Any]] = []
        seen_keys: Set[Tuple[str, ...]] = set()
        # Look for segments containing ' or ' or ' / ' across lines/clauses
        clauses = re.split(r"[\n;•▪►]+", text)
        for clause in clauses:
            if not re.search(r"\b(?:or|\/)\b", clause, re.IGNORECASE):
                continue
            # Split on 'or', '/', ',' to inspect candidate skill tokens in the clause
            sub_clauses = re.split(r"\b(?:and|with|plus)\b", clause, flags=re.IGNORECASE)
            for sub in sub_clauses:
                if not re.search(r"(?:\bor\b|\/)", sub, re.IGNORECASE):
                    continue
                parts = re.split(r"\s*(?:,|\bor\b|\/)\s*", sub, flags=re.IGNORECASE)
                opts: List[str] = []
                for part in parts:
                    extracted = ResumeParser.extract_skills(part)
                    if len(extracted) == 1 and extracted[0] not in opts:
                        opts.append(extracted[0])
                if len(opts) >= 2:
                    key = tuple(sorted(opts))
                    if key not in seen_keys:
                        seen_keys.add(key)
                        groups.append({
                            "label": " OR ".join(opts),
                            "options": opts,
                        })
        return groups

    @classmethod
    def _partition_skills(cls, text: str) -> Tuple[List[str], List[str]]:
        lines = text.split("\n")
        req_lines: List[str] = []
        pref_lines: List[str] = []
        preamble_lines: List[str] = []
        current_section = "preamble"
        saw_section_header = False

        req_triggers = (
            "requirements", "required skills", "required qualifications", "minimum qualifications",
            "what you need", "must have", "qualifications", "what you'll bring",
            "who you are", "technical skills", "skills & experience", "responsibilities",
            "what you'll do", "role requirements",
        )
        pref_triggers = (
            "preferred", "nice to have", "good to have", "bonus",
            "desired skills", "desired qualifications", "plus:", "optional",
        )
        ignore_triggers = (
            "about us", "about the company", "who we are", "why join",
            "why cisco", "our company", "equal opportunity", "benefits",
            "perks", "compensation", "diversity",
        )

        for line in lines:
            line_clean = line.strip().lower()
            is_short_header = len(line_clean) <= 60
            if is_short_header and any(t in line_clean for t in pref_triggers):
                current_section = "pref"
                saw_section_header = True
                continue
            elif is_short_header and any(t in line_clean for t in req_triggers):
                current_section = "req"
                saw_section_header = True
                continue
            elif is_short_header and any(t in line_clean for t in ignore_triggers):
                current_section = "ignore"
                saw_section_header = True
                continue

            if current_section == "pref":
                pref_lines.append(line)
            elif current_section == "req":
                req_lines.append(line)
            elif current_section == "preamble":
                preamble_lines.append(line)

        if not saw_section_header or (not req_lines and not pref_lines):
            req_lines = preamble_lines + req_lines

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
        # 1. Skill Extraction (normalized to prevent alias double-counting) + Alternative Groups
        def _expand_dsa(skill_set: Set[str]) -> Set[str]:
            if "dsa" in skill_set:
                skill_set = set(skill_set)
                skill_set.discard("dsa")
                skill_set.update({"data structures", "algorithms"})
            return skill_set

        resume_skills = _expand_dsa(set(ResumeParser.normalize_skills(resume_data.get("skills", []))))
        raw_req_skills = _expand_dsa(set(ResumeParser.normalize_skills(jd_data.get("required_skills", []))))
        pref_skills = _expand_dsa(set(ResumeParser.normalize_skills(jd_data.get("preferred_skills", []))))
        pref_skills -= raw_req_skills

        alt_groups = jd_data.get("alternative_groups") or []
        alt_option_pool: Set[str] = set()
        for g in alt_groups:
            alt_option_pool.update(ResumeParser.normalize_skills(g.get("options", [])))

        mandatory_req = raw_req_skills - alt_option_pool
        if not mandatory_req and not alt_groups:
            mandatory_req = {"python", "fastapi", "react", "typescript"}

        matched_mandatory = mandatory_req.intersection(resume_skills)
        missing_mandatory = mandatory_req.difference(resume_skills)

        matched_alternatives: List[Dict[str, Any]] = []
        missing_alternatives: List[str] = []
        matched_alt_skills: Set[str] = set()
        for g in alt_groups:
            opts = ResumeParser.normalize_skills(g.get("options", []))
            if not opts:
                continue
            satisfied_by = [opt for opt in opts if opt in resume_skills]
            if satisfied_by:
                matched_alternatives.append({
                    "label": g.get("label") or " OR ".join(opts),
                    "options": opts,
                    "satisfied_by": satisfied_by,
                })
                matched_alt_skills.update(satisfied_by)
            else:
                missing_alternatives.append(g.get("label") or " OR ".join(opts))

        matched_required = matched_mandatory.union(matched_alt_skills)
        missing_required = missing_mandatory.union(set(missing_alternatives))

        matched_preferred = pref_skills.intersection(resume_skills)
        missing_preferred = pref_skills.difference(resume_skills)

        total_req_units = len(mandatory_req) + len([g for g in alt_groups if g.get("options")])
        satisfied_req_units = len(matched_mandatory) + len(matched_alternatives)
        req_score = (satisfied_req_units / total_req_units * 100.0) if total_req_units else 100.0
        pref_score = (len(matched_preferred) / len(pref_skills) * 100.0) if pref_skills else 100.0

        # 2. Semantic Vector Similarity
        exp_val = resume_data.get("professional_years_experience")
        if exp_val is None:
            exp_val = resume_data.get("estimated_years_experience")
        exp_summary = f"{exp_val} years" if exp_val is not None else "unknown experience"
        resume_summary = (
            f"Candidate: {resume_data.get('candidate_name') or 'Candidate'}. "
            f"Skills: {', '.join(sorted(resume_skills))}. "
            f"Experience: {exp_summary}. "
            f"Projects: {' '.join([p.get('title', '') + ' ' + p.get('description', '') for p in resume_data.get('projects', [])])}"
        )
        jd_summary = (
            f"Role: {jd_data.get('title', '')} at {jd_data.get('company', '')}. "
            f"Required Skills: {', '.join(sorted(raw_req_skills))}. "
            f"Preferred: {', '.join(sorted(pref_skills))}. "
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
            all_target = mandatory_req.union(alt_option_pool).union(pref_skills)
            overlap = len(resume_skills.intersection(all_target))
            union = len(resume_skills.union(all_target)) or 1
            semantic_score = round((overlap / union) * 100.0, 1)

        # 3. Experience & Eligibility Verification (never treat academic projects as full-time employment)
        raw_cand_years = resume_data.get("professional_years_experience")
        if raw_cand_years is None:
            raw_cand_years = resume_data.get("estimated_years_experience")
        req_years = float(jd_data.get("min_years_experience", 2.0))
        eligibility_warnings = []

        if req_years <= 0.0:
            eligibility_score = 100.0
            eligibility_rationale = (
                "Fresher-friendly or 0+ years requirement: full eligibility credit (100%)."
            )
        elif raw_cand_years is None:
            eligibility_score = 60.0
            eligibility_rationale = (
                f"Professional experience could not be reliably determined (scored at neutral 60% vs {req_years:.0f}+ required years)."
            )
            eligibility_warnings.append(
                f"Professional experience could not be reliably determined from resume; JD requests {req_years:.0f}+ years."
            )
        else:
            cand_years = float(raw_cand_years)
            if cand_years >= req_years:
                eligibility_score = 100.0
                eligibility_rationale = (
                    f"Resume shows {cand_years:.1f} professional years, meeting the {req_years:.0f}+ year requirement (100%)."
                )
            else:
                diff = req_years - cand_years
                eligibility_score = max(30.0, 100.0 - (diff * 20.0))
                eligibility_rationale = (
                    f"JD requires {req_years:.0f}+ professional years; resume shows {cand_years:.1f} years "
                    f"(gap of {diff:.1f} yrs -> {eligibility_score:.0f}% = max(30%, 100% - 20%/yr))."
                )
                if diff >= 1.5:
                    eligibility_warnings.append(
                        f"Experience gap: JD requires {req_years:.0f}+ years of professional experience, "
                        f"while resume shows {cand_years:.1f} years (academic projects are not counted as full-time employment)."
                    )

        # 4. Project Evidence Check & Unverified Skills
        projects = resume_data.get("projects", [])
        bullets = resume_data.get("bullet_points", [])
        evidence_text = (" ".join([p.get("description", "") + " " + p.get("title", "") for p in projects]) + " " + " ".join(bullets)).lower()

        evidence_count = 0
        all_matched = matched_required.union(matched_preferred)
        for skill in all_matched:
            pattern = rf"(?<!\w){re.escape(skill)}(?!\w)"
            if re.search(pattern, evidence_text):
                evidence_count += 1

        unverified_skills = sorted(
            s for s in resume_skills
            if not re.search(rf"(?<!\w){re.escape(s)}(?!\w)", evidence_text)
        )

        evidence_score = (evidence_count / len(all_matched) * 100.0) if all_matched else 75.0
        evidence_score = min(100.0, max(40.0, evidence_score))

        # 5. Composite Final Score (exact 100% weight reconciliation)
        # Formula: 35% Req + 15% Pref + 20% Semantic + 15% Eligibility + 15% Evidence
        c_req = round(req_score, 1)
        c_pref = round(pref_score, 1)
        c_sem = round(semantic_score, 1)
        c_elig = round(eligibility_score, 1)
        c_evid = round(evidence_score, 1)

        final_score = round(
            max(
                10.0,
                min(
                    99.0,
                    (c_req * 0.35) + (c_pref * 0.15) + (c_sem * 0.20) + (c_elig * 0.15) + (c_evid * 0.15),
                ),
            ),
            1,
        )

        # 6. Actionable tailored bullets
        tailored_bullets = self._generate_tailored_bullets(matched_required, matched_preferred, jd_data)

        return {
            "match_score": final_score,
            "breakdown": {
                "required_skills_score": c_req,
                "preferred_skills_score": c_pref,
                "semantic_similarity_score": c_sem,
                "eligibility_score": c_elig,
                "project_evidence_score": c_evid,
                "weights": {
                    "required_skills": 0.35,
                    "preferred_skills": 0.15,
                    "semantic_similarity": 0.20,
                    "eligibility": 0.15,
                    "project_evidence": 0.15,
                },
                "weighted_contributions": {
                    "required_skills": round(c_req * 0.35, 2),
                    "preferred_skills": round(c_pref * 0.15, 2),
                    "semantic_similarity": round(c_sem * 0.20, 2),
                    "eligibility": round(c_elig * 0.15, 2),
                    "project_evidence": round(c_evid * 0.15, 2),
                },
            },
            "matched_required_skills": sorted(list(matched_required)),
            "missing_required_skills": sorted(list(missing_required)),
            "matched_preferred_skills": sorted(list(matched_preferred)),
            "missing_preferred_skills": sorted(list(missing_preferred)),
            "alternative_requirement_groups": {
                "satisfied": matched_alternatives,
                "missing": missing_alternatives,
            },
            "unverified_skills": unverified_skills,
            "eligibility_warnings": eligibility_warnings,
            "eligibility_rationale": eligibility_rationale,
            "tailored_bullets": tailored_bullets,
            "candidate_name": resume_data.get("candidate_name") or "[Your Name]",
            "role_title": jd_data.get("title", "Role"),
            "company": jd_data.get("company", "Company"),
            "disclaimer": "Internal heuristic alignment score for preparation only — not an official employer ATS score.",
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

        # Annotate rank and accurate comparative explanation
        top_matched = set(ranked[0]["matched_required_skills"]) if ranked else set()
        for i, item in enumerate(ranked):
            item["rank"] = i + 1
            if i == 0:
                item["rank_rationale"] = (
                    f"Top recommendation ({item['resume_name']}): Strongest alignment with "
                    f"{len(item['matched_required_skills'])} matched required skill(s), "
                    f"{item['breakdown']['project_evidence_score']:.0f}% project evidence, and "
                    f"{item['breakdown']['semantic_similarity_score']:.0f}% semantic alignment."
                )
            else:
                top_diff = round(ranked[0]["match_score"] - item["match_score"], 1)
                top_only = sorted(top_matched - set(item["matched_required_skills"]))
                if top_only:
                    item["rank_rationale"] = (
                        f"Rank #{i + 1} (-{top_diff}% from top): Top resume ({ranked[0]['resume_name']}) "
                        f"matches {', '.join(top_only[:4])} not matched here; "
                        f"{len(item['missing_required_skills'])} required requirement(s) missing."
                    )
                else:
                    item["rank_rationale"] = (
                        f"Rank #{i + 1} (-{top_diff}% from top): Comparable required skills, but lower "
                        f"preferred/project/semantic alignment ({item['breakdown']['project_evidence_score']:.0f}% evidence, "
                        f"{item['breakdown']['semantic_similarity_score']:.0f}% semantic)."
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
