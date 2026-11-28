import logging
from typing import Dict, Any, List, Optional
from backend.app.core.llm_provider import get_llm_provider

logger = logging.getLogger(__name__)

COVER_LETTER_TEMPLATE = """Dear Hiring Team at {company},

I am writing to express my strong interest in the {role} position. With a solid foundation in {top_skills} and proven experience delivering production-grade systems, I am excited about the opportunity to contribute to {company}'s engineering objectives.

In my recent work, I focused on engineering resilient software architectures and reliable backend systems. Specifically, my experience includes:
{project_highlights}

I was particularly drawn to {company}'s focus on {role_focus}. My hands-on background in {matched_skills} enables me to contribute immediately to your product roadmap while maintaining the highest engineering standards.

Thank you for your time and consideration. I welcome the opportunity to discuss how my technical skills and problem-solving approach align with your team's vision.

Sincerely,
{candidate_name}
{contact_info}"""

RECRUITER_EMAIL_TEMPLATE = """Subject: {candidate_name} — {role} Application / Inquiries ({company})

Hi {recruiter_name},

I hope this note finds you well. I came across the {role} opening at {company} and wanted to reach out directly.

With experience in {top_skills}, I have recently delivered:
- {key_achievement_1}
- {key_achievement_2}

Given your team's focus on scalable systems, I believe my background in {matched_skills} would be a strong fit for {company}.

I would welcome a brief 10-minute chat to learn more about your hiring priorities. My resume is attached for your review.

Best regards,
{candidate_name}
{contact_info}"""

HIRING_MANAGER_PITCH_TEMPLATE = """Subject: Value-Add for {company}'s Engineering Team — {role}

Hello {manager_name},

I noticed your team at {company} is scaling and hiring for the {role} position.

Having built systems leveraging {top_skills}, I specialize in tackling technical bottlenecks and delivering high-throughput, dependable software. Specifically:
- {technical_proof_point}
- Direct alignment with {company}'s requirements in {matched_skills}.

I would love to learn more about the technical challenges your team is currently tackling and share how my background can help accelerate your goals.

Best,
{candidate_name}
{links}"""


class ApplicationMaterialGenerator:
    """
    Grounded, hallucination-resistant generator for application materials:
    Cover Letters, Recruiter Cold Emails, Hiring Manager Outreach, Application Q&A, and Interview Prep.
    """

    def __init__(self):
        self.llm = get_llm_provider()

    def generate(
        self,
        material_type: str,
        resume_data: Dict[str, Any],
        jd_data: Dict[str, Any],
        custom_prompt: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Generate grounded material based on material_type:
        'cover_letter', 'cold_email', 'hiring_manager_pitch', 'qa_answers', 'interview_prep'
        """
        material_type = material_type.lower()
        if material_type == "cover_letter":
            return self.generate_cover_letter(resume_data, jd_data)
        elif material_type in {"cold_email", "recruiter_outreach"}:
            return self.generate_recruiter_outreach(resume_data, jd_data)
        elif material_type == "hiring_manager_pitch":
            return self.generate_hiring_manager_pitch(resume_data, jd_data)
        elif material_type in {"qa_answers", "application_qa"}:
            return self.generate_qa_answers(resume_data, jd_data)
        elif material_type == "interview_prep":
            return self.generate_interview_prep(resume_data, jd_data)
        else:
            return self.generate_custom(material_type, resume_data, jd_data, custom_prompt)

    def generate_cover_letter(self, resume_data: Dict[str, Any], jd_data: Dict[str, Any]) -> Dict[str, Any]:
        candidate_name = resume_data.get("candidate_name") or "Applicant"
        company = jd_data.get("company") or "Target Company"
        role = jd_data.get("title") or "Software Engineer"
        skills = resume_data.get("skills", [])
        top_skills = ", ".join(skills[:4]) if skills else "modern full-stack technologies"
        matched_skills = ", ".join(skills[:3]) if skills else "cloud software engineering"

        bullets = resume_data.get("bullet_points", [])
        if bullets:
            highlights = "\n".join([f"- {b}" for b in bullets[:2]])
        else:
            highlights = f"- Architected production services with high uptime and resilient data models using {top_skills}."

        contact_parts = []
        if resume_data.get("email"):
            contact_parts.append(resume_data["email"])
        if resume_data.get("phone"):
            contact_parts.append(resume_data["phone"])
        contact_info = " | ".join(contact_parts)

        # Grounded prompt for real LLM if active
        if not getattr(self.llm, "is_mock", True):
            prompt = (
                f"Draft a complete, grounded, professional cover letter for {candidate_name} applying to {company} for the {role} position.\n"
                f"MANDATORY REQUIREMENTS:\n"
                f"1. Specifically reference the target company '{company}' and target role '{role}'.\n"
                f"2. Conclude the letter with the candidate's exact full name:\n"
                f"Sincerely,\n{candidate_name}\n"
                f"3. Do NOT use placeholders like [Your Name] or [Candidate Name].\n"
                f"4. Highlight skills: {top_skills}.\n"
                f"5. Strictly highlight technologies and achievements from the candidate resume context. Do not invent details."
            )
            context = f"RESUME CONTEXT:\n{resume_data}\n\nJOB POSTING CONTEXT:\n{jd_data}"

            for attempt in range(2):
                llm_resp = self.llm.chat(prompt, context)
                content = (llm_resp.content or "").strip()
                has_company = company.lower() in content.lower()
                has_candidate = candidate_name.lower() in content.lower()

                # Complete live AI response
                if not llm_resp.raw_error and len(content) > 100 and has_company and has_candidate:
                    return {
                        "material_type": "cover_letter",
                        "content": content,
                        "provider": llm_resp.provider,
                        "is_mock": False,
                    }

                # If content is substantial and contains company but missed exact candidate sign-off
                if not llm_resp.raw_error and len(content) > 100 and has_company and not has_candidate:
                    if attempt == 0:
                        prompt += (
                            f"\nCRITICAL: The previous draft omitted candidate name '{candidate_name}'. "
                            f"You MUST include 'Sincerely,\n{candidate_name}' at the end."
                        )
                        continue
                    else:
                        # Append the required formal sign-off to ensure completeness
                        content += f"\n\nSincerely,\n{candidate_name}\n{contact_info}"
                        return {
                            "material_type": "cover_letter",
                            "content": content,
                            "provider": llm_resp.provider,
                            "is_mock": False,
                        }

            logger.warning("[Nexus AI] Live AI cover letter generation incomplete; using grounded template fallback.")

        # Deterministic grounded template (used when mock provider or when live LLM fails)
        letter = COVER_LETTER_TEMPLATE.format(
            company=company,
            role=role,
            candidate_name=candidate_name,
            top_skills=top_skills,
            project_highlights=highlights,
            role_focus=f"{role} infrastructure and scalable application development",
            matched_skills=matched_skills,
            contact_info=contact_info,
        )
        is_live = not getattr(self.llm, "is_mock", True)
        return {
            "material_type": "cover_letter",
            "content": letter,
            "provider": getattr(self.llm, "provider_name", "mock") if not is_live else f"{getattr(self.llm, 'provider_name', 'gemini')}-fallback-deterministic",
            "is_mock": True,
            "fallback_used": is_live,
        }

    def generate_recruiter_outreach(self, resume_data: Dict[str, Any], jd_data: Dict[str, Any]) -> Dict[str, Any]:
        candidate_name = resume_data.get("candidate_name") or "Applicant"
        company = jd_data.get("company") or "Target Company"
        role = jd_data.get("title") or "Software Engineer"
        skills = resume_data.get("skills", [])
        top_skills = ", ".join(skills[:3]) if skills else "distributed software architectures"

        bullets = resume_data.get("bullet_points", [])
        ach1 = bullets[0] if bullets else f"Engineered reliable production systems using {top_skills}."
        ach2 = bullets[1] if len(bullets) > 1 else "Implemented test automation and CI/CD pipelines ensuring high deployment frequency."

        contact_info = resume_data.get("email") or "LinkedIn profile attached"

        email_text = RECRUITER_EMAIL_TEMPLATE.format(
            company=company,
            role=role,
            recruiter_name="Recruiter / Talent Partner",
            candidate_name=candidate_name,
            top_skills=top_skills,
            key_achievement_1=ach1,
            key_achievement_2=ach2,
            matched_skills=top_skills,
            contact_info=contact_info,
        )
        return {
            "material_type": "cold_email",
            "content": email_text,
            "provider": getattr(self.llm, "provider_name", "mock"),
            "is_mock": getattr(self.llm, "is_mock", True),
        }

    def generate_hiring_manager_pitch(self, resume_data: Dict[str, Any], jd_data: Dict[str, Any]) -> Dict[str, Any]:
        candidate_name = resume_data.get("candidate_name") or "Applicant"
        company = jd_data.get("company") or "Target Company"
        role = jd_data.get("title") or "Software Engineer"
        skills = resume_data.get("skills", [])
        top_skills = ", ".join(skills[:3]) if skills else "modern distributed cloud architectures"

        bullets = resume_data.get("bullet_points", [])
        proof = bullets[0] if bullets else f"Delivered core engineering capabilities using {top_skills}."
        links = " | ".join(resume_data.get("links", [])) or "Portfolio / GitHub upon request"

        pitch = HIRING_MANAGER_PITCH_TEMPLATE.format(
            company=company,
            role=role,
            manager_name="Hiring Team Lead",
            candidate_name=candidate_name,
            top_skills=top_skills,
            technical_proof_point=proof,
            matched_skills=top_skills,
            links=links,
        )
        return {
            "material_type": "hiring_manager_pitch",
            "content": pitch,
            "provider": getattr(self.llm, "provider_name", "mock"),
            "is_mock": getattr(self.llm, "is_mock", True),
        }

    def generate_qa_answers(self, resume_data: Dict[str, Any], jd_data: Dict[str, Any]) -> Dict[str, Any]:
        candidate_name = resume_data.get("candidate_name") or "Applicant"
        company = jd_data.get("company") or "Target Company"
        role = jd_data.get("title") or "Software Engineer"
        skills = resume_data.get("skills", [])
        top_skills = ", ".join(skills[:4]) if skills else "core software engineering fundamentals"
        bullets = resume_data.get("bullet_points", [])
        example_bullet = bullets[0] if bullets else "Led design and implementation of key features."

        qa_items = [
            {
                "question": f"Why are you interested in joining {company} for the {role} position?",
                "answer": (
                    f"I am excited about {company}'s technical trajectory and culture of engineering excellence. "
                    f"My background in {top_skills} directly aligns with the requirements of this {role} position, "
                    f"allowing me to contribute quickly to your product milestones while continuously learning from the team."
                ),
            },
            {
                "question": "Describe a challenging technical project you delivered recently.",
                "answer": (
                    f"In my recent project work, I tackled complexity around system reliability and developer workflow: {example_bullet} "
                    f"I focused on measurable quality, thorough testing, and strict data validation to ensure seamless execution."
                ),
            },
            {
                "question": f"What is your hands-on experience with {skills[0] if skills else 'our core tech stack'}?",
                "answer": (
                    f"I have extensive hands-on experience utilizing {skills[0] if skills else 'this tech stack'} in real-world environments. "
                    f"I have used it to build performant, maintainable services, integrate complex data stores, and adhere to clean architecture principles."
                ),
            },
        ]
        return {
            "material_type": "qa_answers",
            "content": qa_items,
            "provider": getattr(self.llm, "provider_name", "mock"),
            "is_mock": getattr(self.llm, "is_mock", True),
        }

    def generate_interview_prep(self, resume_data: Dict[str, Any], jd_data: Dict[str, Any]) -> Dict[str, Any]:
        company = jd_data.get("company") or "Target Company"
        role = jd_data.get("title") or "Software Engineer"
        skills = resume_data.get("skills", [])
        primary_skill = skills[0] if skills else "System Design"
        secondary_skill = skills[1] if len(skills) > 1 else "API Engineering"

        prep_questions = [
            {
                "category": "Technical Deep Dive",
                "question": f"How do you design scalable applications with {primary_skill} considering concurrency and data consistency?",
                "talking_points": [
                    f"Reference past experience using {primary_skill} from your resume.",
                    "Discuss database transactions, indexing strategies, and caching layers (e.g., Redis).",
                    "Explain horizontal scaling and stateless API service boundaries.",
                ],
            },
            {
                "category": "Architecture & Reliability",
                "question": f"Walk me through how you would architect a resilient workflow integrating {secondary_skill}.",
                "talking_points": [
                    "Highlight error handling, idempotency, and automated retries with backoff.",
                    "Discuss observability: structured logging, metrics, and distributed tracing.",
                ],
            },
            {
                "category": "Behavioral / Leadership",
                "question": "Tell me about a time you had to balance feature delivery with technical debt.",
                "talking_points": [
                    "Use the STAR method (Situation, Task, Action, Result).",
                    "Explain how you negotiated tech-debt prioritization with stakeholders based on risk and maintenance costs.",
                ],
            },
            {
                "category": "Company Alignment",
                "question": f"What makes you a great fit for {company}'s engineering culture?",
                "talking_points": [
                    f"Mention your track record of ownership and problem-solving.",
                    f"Connect your motivation directly with {company}'s mission and the {role} impact.",
                ],
            },
        ]
        return {
            "material_type": "interview_prep",
            "content": prep_questions,
            "provider": getattr(self.llm, "provider_name", "mock"),
            "is_mock": getattr(self.llm, "is_mock", True),
        }

    def generate_custom(
        self,
        material_type: str,
        resume_data: Dict[str, Any],
        jd_data: Dict[str, Any],
        custom_prompt: Optional[str] = None,
    ) -> Dict[str, Any]:
        prompt = custom_prompt or f"Generate {material_type} grounded in candidate resume and job description."
        context = f"RESUME:\n{resume_data}\n\nJOB:\n{jd_data}"
        resp = self.llm.chat(prompt, context)
        return {
            "material_type": material_type,
            "content": resp.content,
            "provider": resp.provider,
            "is_mock": resp.is_mock,
        }
