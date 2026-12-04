import json
import logging
import re
from typing import Dict, Any, List, Optional, Tuple
from backend.app.core.llm_provider import get_llm_provider

logger = logging.getLogger(__name__)

COVER_LETTER_TEMPLATE = """Dear Hiring Team at {company},

I am writing to express my interest in the {role} position at {company}. With a background in {top_skills}, I am excited about the opportunity to contribute to your team.

Relevant highlights from my background include:
{project_highlights}

My experience with {matched_skills} aligns with the technical requirements for {role_focus}, and I welcome the opportunity to discuss how I can contribute to {company}.

Thank you for your time and consideration.

Sincerely,
{candidate_name}
{contact_info}"""

RECRUITER_EMAIL_TEMPLATE = """Subject: {candidate_name} — {role} Application ({company})

Hi {recruiter_name},

I came across the {role} opening at {company} and wanted to reach out regarding my background in {top_skills}.

Relevant highlights from my resume include:
- {key_achievement_1}
- {key_achievement_2}

I would welcome a brief conversation to learn more about your team's priorities for the {role} role at {company}.

Best regards,
{candidate_name}
{contact_info}"""

HIRING_MANAGER_PITCH_TEMPLATE = """Subject: Interest in {role} at {company} — {candidate_name}

Hello {manager_name},

I noticed your team at {company} is hiring for the {role} position.

My technical work centers on {top_skills}, including:
- {technical_proof_point}
- Direct alignment with {company}'s focus on {matched_skills}.

I would appreciate the chance to learn more about the challenges your team is working on and discuss how my background fits the {role} role.

Best,
{candidate_name}
{links}"""

_PLACEHOLDER_RE = re.compile(r"\[(?:Company|Role|Your Name|Target Company|Hiring Manager|Recruiter|Date|Insert [^\]]+)\]", re.IGNORECASE)
_UNGROUNDED_CLAIM_PATTERNS = [
    "high uptime",
    "high deployment frequency",
    "99.9%",
    "99.99%",
    "sla targets",
    "my resume is attached",
]


class ApplicationMaterialGenerator:
    """
    Grounded, hallucination-resistant generator for application materials:
    Cover Letters, Recruiter Cold Emails, Hiring Manager Outreach, Application Q&A, and Interview Prep.
    """

    def __init__(self):
        self.llm = get_llm_provider()

    @staticmethod
    def _extract_grounding_inputs(
        resume_data: Dict[str, Any],
        jd_data: Dict[str, Any],
    ) -> Tuple[str, str, str, List[str], List[str], str]:
        candidate_name = (resume_data.get("candidate_name") or "").strip() or "Applicant"
        company = (jd_data.get("company") or "").strip()
        role = (jd_data.get("title") or "").strip()
        if not company:
            raise ValueError("Target company name is required to generate grounded materials.")
        if not role:
            raise ValueError("Target role title is required to generate grounded materials.")

        skills = [str(s).strip() for s in resume_data.get("skills", []) if str(s).strip()]
        req_skills = [str(s).strip() for s in jd_data.get("required_skills", []) if str(s).strip()]
        bullets = [str(b).strip() for b in resume_data.get("bullet_points", []) if str(b).strip()]
        projects = resume_data.get("projects", []) or []

        # Build strictly factual highlights from bullets, then projects, then skills — never invent metrics
        highlights: List[str] = list(bullets[:3])
        if not highlights and projects:
            for proj in projects[:2]:
                p_title = (proj.get("title") or "Technical Project").strip()
                p_desc = (proj.get("description") or "").strip()
                if p_desc:
                    highlights.append(f"{p_title}: {p_desc[:180]}")
                else:
                    highlights.append(f"Built {p_title} applying {', '.join(skills[:4]) or 'core software engineering skills'}.")
        if not highlights:
            skills_summary = ", ".join(skills[:5]) if skills else "software engineering fundamentals"
            highlights.append(f"Applied {skills_summary} in technical projects and coursework.")

        matched = [s for s in skills if s.lower() in {r.lower() for r in req_skills}]
        matched_str = ", ".join(matched[:5]) if matched else (", ".join(skills[:4]) if skills else "software engineering")
        return candidate_name, company, role, skills, highlights, matched_str

    @staticmethod
    def _validate_generated_text(
        text: str,
        company: str,
        role: str,
        candidate_name: str,
        resume_data: Dict[str, Any],
    ) -> List[str]:
        """Verify generated output is grounded and free of unresolved placeholders or invented SLA claims."""
        issues: List[str] = []
        lower = (text or "").lower()
        if not lower.strip():
            return ["Generated content is empty."]
        if company.lower() not in lower:
            issues.append(f"Missing target company '{company}'.")
        if role.lower() not in lower:
            issues.append(f"Missing target role '{role}'.")
        if candidate_name and candidate_name.lower() != "applicant" and candidate_name.lower() not in lower:
            issues.append(f"Missing candidate name '{candidate_name}'.")
        if _PLACEHOLDER_RE.search(text):
            issues.append("Contains unresolved bracket placeholder.")
        if company.lower() != "target company" and "target company" in lower:
            issues.append("Contains ungrounded 'Target Company' placeholder.")

        raw_resume_blob = json.dumps(resume_data).lower()
        for phrase in _UNGROUNDED_CLAIM_PATTERNS:
            if phrase in lower and phrase not in raw_resume_blob:
                issues.append(f"Contains ungrounded claim '{phrase}'.")
        return issues

    def _call_llm_with_validation(
        self,
        prompt: str,
        context: str,
        company: str,
        role: str,
        candidate_name: str,
        resume_data: Dict[str, Any],
    ) -> Optional[Tuple[str, str]]:
        """Invoke live LLM when configured, validate grounding, and allow 1 correction retry."""
        if getattr(self.llm, "is_mock", True):
            return None

        last_issues: List[str] = []
        for attempt in range(2):
            effective_prompt = prompt
            if attempt == 1 and last_issues:
                effective_prompt = (
                    f"{prompt}\n\n"
                    f"CORRECTION REQUIRED: Your previous draft failed validation ({'; '.join(last_issues)}). "
                    f"Explicitly mention '{candidate_name}', '{company}', and '{role}', remove any placeholders, and state ONLY facts present in the resume."
                )
            resp = self.llm.chat(effective_prompt, context)
            if not resp.raw_error and resp.content and len(resp.content.strip()) > 60:
                issues = self._validate_generated_text(resp.content, company, role, candidate_name, resume_data)
                if not issues:
                    return resp.content.strip(), resp.provider
                last_issues = issues
                logger.warning(f"[Nexus AI] Material validation failed on attempt {attempt + 1}: {issues}")
            elif resp.raw_error:
                logger.warning(f"[Nexus AI] Live LLM generation error: {resp.raw_error}")
                break
        return None

    def generate(
        self,
        material_type: str,
        resume_data: Dict[str, Any],
        jd_data: Dict[str, Any],
        custom_prompt: Optional[str] = None,
    ) -> Dict[str, Any]:
        if material_type == "cover_letter":
            return self.generate_cover_letter(resume_data, jd_data)
        elif material_type == "cold_email":
            return self.generate_recruiter_outreach(resume_data, jd_data)
        elif material_type == "hiring_manager_pitch":
            return self.generate_hiring_manager_pitch(resume_data, jd_data)
        elif material_type == "qa_answers":
            return self.generate_qa_answers(resume_data, jd_data)
        elif material_type == "interview_prep":
            return self.generate_interview_prep(resume_data, jd_data)
        else:
            return self.generate_custom(material_type, resume_data, jd_data, custom_prompt)

    def generate_cover_letter(self, resume_data: Dict[str, Any], jd_data: Dict[str, Any]) -> Dict[str, Any]:
        candidate_name, company, role, skills, highlights, matched_str = self._extract_grounding_inputs(
            resume_data, jd_data
        )
        top_skills = ", ".join(skills[:5]) if skills else "software engineering fundamentals"
        formatted_highlights = "\n".join(f"- {h}" for h in highlights[:3])
        contact_info = resume_data.get("email") or "Contact details on resume"

        prompt = (
            f"Write a concise, strictly grounded cover letter for {candidate_name} applying to the '{role}' "
            f"position at '{company}'. Mention '{company}' and '{role}' explicitly. "
            "Use ONLY skills, education, projects, and bullet points present in the resume context. "
            "Do NOT invent employment history, production metrics, uptime/SLA percentages, or bracketed placeholders.\n\n"
            f"Top matching skills: {matched_str}"
        )
        context = f"CANDIDATE RESUME:\n{json.dumps(resume_data, default=str)}\n\nJOB DESCRIPTION:\n{json.dumps(jd_data, default=str)}"

        llm_res = self._call_llm_with_validation(prompt, context, company, role, candidate_name, resume_data)
        if llm_res:
            content, provider = llm_res
            return {
                "material_type": "cover_letter",
                "content": content,
                "provider": provider,
                "is_mock": False,
                "fallback_used": False,
            }

        is_live = not getattr(self.llm, "is_mock", True)
        req_skills = jd_data.get("required_skills", [])
        role_focus = ", ".join(req_skills[:3]) if req_skills else role

        letter = COVER_LETTER_TEMPLATE.format(
            company=company,
            role=role,
            top_skills=top_skills,
            project_highlights=formatted_highlights,
            role_focus=role_focus,
            matched_skills=matched_str,
            candidate_name=candidate_name,
            contact_info=contact_info,
        )
        return {
            "material_type": "cover_letter",
            "content": letter,
            "provider": getattr(self.llm, "provider_name", "mock") if not is_live else f"{getattr(self.llm, 'provider_name', 'gemini')}-fallback-deterministic",
            "is_mock": True,
            "fallback_used": is_live,
        }

    def generate_recruiter_outreach(self, resume_data: Dict[str, Any], jd_data: Dict[str, Any]) -> Dict[str, Any]:
        candidate_name, company, role, skills, highlights, matched_str = self._extract_grounding_inputs(
            resume_data, jd_data
        )
        top_skills = ", ".join(skills[:4]) if skills else "software engineering"
        ach1 = highlights[0]
        ach2 = highlights[1] if len(highlights) > 1 else f"Hands-on technical work with {matched_str}."
        contact_info = resume_data.get("email") or "Contact details available on request"

        prompt = (
            f"Write a short recruiter outreach email from {candidate_name} for '{role}' at '{company}'. "
            "Mention both company and role explicitly. Ground every achievement strictly in the resume; "
            "never invent uptime, deployment frequency, or attachment claims."
        )
        context = f"CANDIDATE RESUME:\n{json.dumps(resume_data, default=str)}\n\nJOB DESCRIPTION:\n{json.dumps(jd_data, default=str)}"
        llm_res = self._call_llm_with_validation(prompt, context, company, role, candidate_name, resume_data)
        if llm_res:
            content, provider = llm_res
            return {
                "material_type": "cold_email",
                "content": content,
                "provider": provider,
                "is_mock": False,
                "fallback_used": False,
            }

        is_live = not getattr(self.llm, "is_mock", True)
        email_text = RECRUITER_EMAIL_TEMPLATE.format(
            company=company,
            role=role,
            recruiter_name="Recruiter / Talent Partner",
            candidate_name=candidate_name,
            top_skills=top_skills,
            key_achievement_1=ach1,
            key_achievement_2=ach2,
            matched_skills=matched_str,
            contact_info=contact_info,
        )
        return {
            "material_type": "cold_email",
            "content": email_text,
            "provider": getattr(self.llm, "provider_name", "mock") if not is_live else f"{getattr(self.llm, 'provider_name', 'gemini')}-fallback-deterministic",
            "is_mock": True,
            "fallback_used": is_live,
        }

    def generate_hiring_manager_pitch(self, resume_data: Dict[str, Any], jd_data: Dict[str, Any]) -> Dict[str, Any]:
        candidate_name, company, role, skills, highlights, matched_str = self._extract_grounding_inputs(
            resume_data, jd_data
        )
        top_skills = ", ".join(skills[:4]) if skills else "software engineering"
        proof = highlights[0]
        links = " | ".join(resume_data.get("links", [])) or "Portfolio / GitHub available upon request"

        prompt = (
            f"Write a concise hiring manager pitch from {candidate_name} for '{role}' at '{company}'. "
            "Mention both company and role explicitly. Ground all technical claims in the resume only."
        )
        context = f"CANDIDATE RESUME:\n{json.dumps(resume_data, default=str)}\n\nJOB DESCRIPTION:\n{json.dumps(jd_data, default=str)}"
        llm_res = self._call_llm_with_validation(prompt, context, company, role, candidate_name, resume_data)
        if llm_res:
            content, provider = llm_res
            return {
                "material_type": "hiring_manager_pitch",
                "content": content,
                "provider": provider,
                "is_mock": False,
                "fallback_used": False,
            }

        is_live = not getattr(self.llm, "is_mock", True)
        pitch = HIRING_MANAGER_PITCH_TEMPLATE.format(
            company=company,
            role=role,
            manager_name="Hiring Team Lead",
            candidate_name=candidate_name,
            top_skills=top_skills,
            technical_proof_point=proof,
            matched_skills=matched_str,
            links=links,
        )
        return {
            "material_type": "hiring_manager_pitch",
            "content": pitch,
            "provider": getattr(self.llm, "provider_name", "mock") if not is_live else f"{getattr(self.llm, 'provider_name', 'gemini')}-fallback-deterministic",
            "is_mock": True,
            "fallback_used": is_live,
        }

    def generate_qa_answers(self, resume_data: Dict[str, Any], jd_data: Dict[str, Any]) -> Dict[str, Any]:
        candidate_name, company, role, skills, highlights, matched_str = self._extract_grounding_inputs(
            resume_data, jd_data
        )
        top_skills = ", ".join(skills[:4]) if skills else "core software engineering fundamentals"
        example_bullet = highlights[0]
        primary_skill = skills[0] if skills else "software engineering"

        qa_items = [
            {
                "question": f"Why are you interested in joining {company} for the {role} position?",
                "answer": (
                    f"I am interested in the {role} position at {company} because my background in {matched_str} "
                    f"aligns directly with the technical requirements described for the team."
                ),
            },
            {
                "question": "Describe a technical project or problem you worked on recently.",
                "answer": (
                    f"In my recent work, I focused on the following deliverable: {example_bullet} "
                    f"Using {top_skills}, I emphasized clear structure, testing, and reliable execution."
                ),
            },
            {
                "question": f"How have you applied {primary_skill} in your work?",
                "answer": (
                    f"I have applied {primary_skill} alongside {top_skills} across my documented projects and coursework, "
                    f"building maintainable components grounded in the requirements of {role} roles."
                ),
            },
        ]
        is_live = not getattr(self.llm, "is_mock", True)
        return {
            "material_type": "qa_answers",
            "content": qa_items,
            "provider": getattr(self.llm, "provider_name", "mock") if not is_live else f"{getattr(self.llm, 'provider_name', 'gemini')}-fallback-deterministic",
            "is_mock": True,
            "fallback_used": is_live,
        }

    def generate_interview_prep(self, resume_data: Dict[str, Any], jd_data: Dict[str, Any]) -> Dict[str, Any]:
        _, company, role, skills, highlights, matched_str = self._extract_grounding_inputs(
            resume_data, jd_data
        )
        primary_skill = skills[0] if skills else "System Design"
        secondary_skill = skills[1] if len(skills) > 1 else "API Engineering"

        prep_questions = [
            {
                "category": "Technical Deep Dive",
                "question": f"How have you used {primary_skill} in your projects, and what trade-offs did you evaluate?",
                "talking_points": [
                    f"Walk through your documented work involving {primary_skill}: {highlights[0][:120]}",
                    f"Connect your implementation choices to {company}'s {role} requirements ({matched_str}).",
                ],
            },
            {
                "category": "Architecture & Implementation",
                "question": f"Walk through how you structure workflows or services using {secondary_skill}.",
                "talking_points": [
                    "Explain error handling, validation, and testing boundaries from your projects.",
                    "Discuss how you debug and verify correctness under edge cases.",
                ],
            },
            {
                "category": "Behavioral / Ownership",
                "question": "Tell me about a time you resolved a difficult technical blocker.",
                "talking_points": [
                    "Use the STAR method (Situation, Task, Action, Result) grounded in your actual project experience.",
                    "Explain how you diagnosed the root cause and verified the fix.",
                ],
            },
            {
                "category": "Role Alignment",
                "question": f"Why is the {role} role at {company} a good match for your background?",
                "talking_points": [
                    f"Highlight your strongest matched skills: {matched_str}.",
                    f"Reference specific responsibilities from {company}'s {role} posting.",
                ],
            },
        ]
        is_live = not getattr(self.llm, "is_mock", True)
        return {
            "material_type": "interview_prep",
            "content": prep_questions,
            "provider": getattr(self.llm, "provider_name", "mock") if not is_live else f"{getattr(self.llm, 'provider_name', 'gemini')}-fallback-deterministic",
            "is_mock": True,
            "fallback_used": is_live,
        }

    def generate_custom(
        self,
        material_type: str,
        resume_data: Dict[str, Any],
        jd_data: Dict[str, Any],
        custom_prompt: Optional[str] = None,
    ) -> Dict[str, Any]:
        _, company, role, _, _, _ = self._extract_grounding_inputs(resume_data, jd_data)
        prompt = custom_prompt or (
            f"Generate {material_type} for '{role}' at '{company}' grounded strictly in the candidate resume and job description."
        )
        context = f"RESUME:\n{resume_data}\n\nJOB:\n{jd_data}"
        resp = self.llm.chat(prompt, context)
        return {
            "material_type": material_type,
            "content": resp.content,
            "provider": resp.provider,
            "is_mock": resp.is_mock,
        }
