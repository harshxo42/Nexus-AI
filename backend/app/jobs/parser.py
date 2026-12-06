import re
import io
import logging
from typing import Dict, List, Any, Optional, Set, Tuple
from datetime import datetime
import pypdf
import docx

logger = logging.getLogger(__name__)

MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

# Canonical skill aliases -> normalized single token (prevents double-counting)
SKILL_ALIASES: Dict[str, str] = {
    "postgres": "postgresql",
    "postgresql": "postgresql",
    "k8s": "kubernetes",
    "kubernetes": "kubernetes",
    "tailwind": "tailwind css",
    "tailwind css": "tailwind css",
    "retrieval augmented generation": "rag",
    "rag": "rag",
    "generative ai": "genai",
    "genai": "genai",
    "llms": "llm",
    "llm": "llm",
    "large language model": "llm",
    "large language models": "llm",
    "golang": "go",
    "go": "go",
    "rest api": "rest api",
    "rest apis": "rest api",
    "rest-api": "rest api",
    "restful": "rest api",
    "restful api": "rest api",
    "restful apis": "rest api",
    "ai/ml": "machine learning",
    "ml": "machine learning",
    "machine learning": "machine learning",
    "artificial intelligence": "ai",
    "ai": "ai",
    "natural language processing": "nlp",
    "nlp": "nlp",
    "vector database": "vector db",
    "vector databases": "vector db",
    "vector db": "vector db",
    "cicd": "ci/cd",
    "ci/cd": "ci/cd",
    "continuous integration": "ci/cd",
    "continuous delivery": "ci/cd",
    "continuous integration and delivery": "ci/cd",
    "continuous integration/continuous delivery": "ci/cd",
    "oop": "oop",
    "oops": "oop",
    "object-oriented programming": "oop",
    "object oriented programming": "oop",
    "dsa": "dsa",
    "data structures and algorithms": "dsa",
    "data structures & algorithms": "dsa",
    "algorithms and data structures": "dsa",
    "google cloud": "gcp",
    "google cloud platform": "gcp",
    "gcp": "gcp",
    "amazon web services": "aws",
    "aws": "aws",
    "microsoft azure": "azure",
    "azure": "azure",
    "nodejs": "node.js",
    "node.js": "node.js",
    "nextjs": "next.js",
    "next.js": "next.js",
    "reactjs": "react",
    "react.js": "react",
    "react": "react",
}

# Comprehensive technology skill taxonomy
TECH_SKILLS_TAXONOMY = {
    "languages": {
        "python", "typescript", "javascript", "golang", "go", "java", "c++", "c#", "rust",
        "ruby", "php", "swift", "kotlin", "scala", "sql", "bash", "shell", "html", "css"
    },
    "frameworks": {
        "react", "reactjs", "react.js", "next.js", "nextjs", "vue", "angular", "fastapi", "flask", "django", "express",
        "node.js", "nodejs", "nestjs", "spring boot", "tailwind css", "tailwind", "redux", "graphql",
        "rest api", "rest apis", "rest-api", "restful", "restful api", "restful apis",
        "pytest", "unittest",
        "langchain", "langgraph", "pytorch", "tensorflow", "scikit-learn", "pandas", "numpy"
    },
    "ai_ml": {
        "ai", "ml", "ai/ml", "artificial intelligence", "machine learning", "deep learning",
        "genai", "generative ai", "llm", "llms", "large language model", "large language models",
        "nlp", "natural language processing", "computer vision", "transformers", "hugging face",
        "openai", "gemini", "embeddings", "prompt engineering", "fine-tuning", "mlops"
    },
    "databases": {
        "postgresql", "postgres", "mysql", "mongodb", "redis", "elasticsearch", "sqlite",
        "dynamodb", "cassandra", "pgvector", "vector db", "vector database", "vector databases",
        "neo4j", "snowflake", "bigquery"
    },
    "devops_cloud": {
        "docker", "kubernetes", "k8s", "aws", "amazon web services", "gcp", "google cloud", "google cloud platform",
        "azure", "microsoft azure", "terraform", "ci/cd", "cicd", "continuous integration", "continuous delivery",
        "continuous integration and delivery", "continuous integration/continuous delivery",
        "github actions", "gitlab ci", "jenkins", "helm", "linux", "git", "nginx", "prometheus",
        "grafana", "opentelemetry"
    },
    "concepts": {
        "microservices", "system design", "data structures", "algorithms", "dsa",
        "data structures and algorithms", "data structures & algorithms", "algorithms and data structures",
        "oop", "oops", "object-oriented programming", "object oriented programming",
        "asynchronous programming", "networking",
        "rag", "retrieval augmented generation", "agentic workflows", "distributed systems",
        "event driven architecture", "chrome extension", "manifest v3", "web scraping"
    }
}

ALL_TECH_SKILLS = set().union(*TECH_SKILLS_TAXONOMY.values())


class ResumeParsingError(Exception):
    pass


class ResumeParser:
    """
    Production-grade resume parser supporting PDF, DOCX, and TXT files.
    Performs memory-safe extraction, PII sanitization, and structured entity recognition.
    """

    @staticmethod
    def validate_file(filename: str, content: bytes) -> None:
        if len(content) > MAX_FILE_SIZE_BYTES:
            raise ResumeParsingError(f"File size exceeds maximum allowable limit of 5MB ({len(content)} bytes).")
        ext = ("." + filename.rsplit(".", 1)[-1]).lower() if "." in filename else ""
        if ext not in ALLOWED_EXTENSIONS:
            raise ResumeParsingError(f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}")

    @staticmethod
    def sanitize_pii(text: str) -> str:
        """Sanitize sensitive personal identifiers (SSN, credit cards) while keeping contact info."""
        # Mask SSN
        text = re.sub(r"\b\d{3}-\d{2}-\d{4}\b", "[REDACTED-SSN]", text)
        # Mask 16-digit credit card-like patterns
        text = re.sub(r"\b(?:\d{4}[ -]?){3}\d{4}\b", "[REDACTED-CARD]", text)
        return text

    @classmethod
    def extract_text_from_pdf(cls, content: bytes) -> str:
        try:
            reader = pypdf.PdfReader(io.BytesIO(content))
            pages_text = []
            for i, page in enumerate(reader.pages):
                extracted = page.extract_text()
                if extracted:
                    pages_text.append(extracted.strip())
            return "\n\n".join(pages_text)
        except Exception as e:
            logger.error(f"PDF extraction error: {e}")
            raise ResumeParsingError(f"Failed to parse PDF document: {str(e)}")

    @classmethod
    def extract_text_from_docx(cls, content: bytes) -> str:
        try:
            doc = docx.Document(io.BytesIO(content))
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_text:
                        paragraphs.append(row_text)
            return "\n".join(paragraphs)
        except Exception as e:
            logger.error(f"DOCX extraction error: {e}")
            raise ResumeParsingError(f"Failed to parse DOCX document: {str(e)}")

    @classmethod
    def extract_text_from_txt(cls, content: bytes) -> str:
        try:
            return content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                return content.decode("latin-1")
            except Exception as e:
                raise ResumeParsingError(f"Failed to decode text file: {str(e)}")

    @classmethod
    def parse_document(cls, filename: str, content: bytes) -> Dict[str, Any]:
        """Validate, extract, sanitize, and structure resume text."""
        cls.validate_file(filename, content)
        ext = ("." + filename.rsplit(".", 1)[-1]).lower() if "." in filename else ""

        if ext == ".pdf":
            raw_text = cls.extract_text_from_pdf(content)
        elif ext == ".docx":
            raw_text = cls.extract_text_from_docx(content)
        elif ext == ".txt":
            raw_text = cls.extract_text_from_txt(content)
        else:
            raise ResumeParsingError(f"Unsupported file type: {ext}")

        sanitized_text = cls.sanitize_pii(raw_text)
        structured = cls.extract_entities(sanitized_text, filename)
        return {
            "filename": filename,
            "raw_text": sanitized_text,
            "parsed_data": structured,
        }

    @classmethod
    def extract_entities(cls, text: str, filename: str) -> Dict[str, Any]:
        """Extract structured resume entities from text."""
        lines = [line.strip() for line in text.split("\n") if line.strip()]

        # 1. Contact / Name
        email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", text)
        email = email_match.group(0) if email_match else None

        phone_match = re.search(r"(\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}", text)
        phone = phone_match.group(0) if phone_match else None

        links = re.findall(r"(?:https?://)?(?:www\.)?(?:github\.com|linkedin\.com)/[A-Za-z0-9_-]+", text, re.IGNORECASE)

        # Candidate Name heuristic (NEVER fall back to resume filename / display label)
        _NON_NAME_HEADERS = {
            "resume", "curriculum vitae", "cv", "summary", "profile", "skills",
            "technical skills", "experience", "work experience", "education",
            "projects", "personal projects", "certifications", "contact",
        }
        _ROLE_MODIFIERS = {
            "backend", "frontend", "fullstack", "full-stack", "software", "senior", "junior",
            "lead", "principal", "staff", "associate", "python", "java", "ai", "ml",
            "data", "cloud", "devops", "web", "mobile", "systems", "platform",
        }
        _ROLE_WORDS = {
            "developer", "engineer", "architect", "scientist", "analyst",
            "manager", "intern", "student",
        }
        candidate_name = None
        for line in lines[:6]:
            low = line.lower().strip()
            words = line.split()
            is_role_heading = (
                words[0].lower().strip(",.-") in _ROLE_MODIFIERS
                and any(w.lower().strip(",.-") in _ROLE_WORDS for w in words)
            ) if words else True
            if (
                low not in _NON_NAME_HEADERS
                and len(words) in {2, 3, 4}
                and not re.search(r"[@|:|/|\\|0-9]", line)
                and not is_role_heading
                and all(re.match(r"^[A-Za-z][A-Za-z'.-]*$", w) for w in words)
            ):
                candidate_name = line
                break
        candidate_name_source = "resume" if candidate_name else "unavailable"

        # 2. Education extraction (distinguish ongoing vs completed degrees)
        education_records = []
        degree_patterns = [
            (r"(?:Bachelor of Science|Bachelor of Arts|B\.S\.|B\.A\.|B\.Tech|B\.E\.)[^\n,]*", "Bachelor's"),
            (r"(?:Master of Science|Master of Arts|M\.S\.|M\.A\.|M\.Tech|M\.E\.)[^\n,]*", "Master's"),
            (r"(?:Doctor of Philosophy|Ph\.D\.|PhD)[^\n,]*", "Ph.D."),
            (r"(?:Associate of Science|Associate Degree|A\.S\.)[^\n,]*", "Associate's"),
        ]
        current_year = datetime.now().year
        years_found = [int(y) for y in re.findall(r"\b(19\d{2}|20\d{2})\b", text)]
        max_grad_year = max(years_found) if years_found else None

        for pattern, degree_level in degree_patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for m in matches:
                surrounding = text[max(0, m.start() - 40): min(len(text), m.end() + 120)]
                grad_years = [int(y) for y in re.findall(r"\b(19\d{2}|20\d{2})\b", surrounding)]
                grad_year = max(grad_years) if grad_years else max_grad_year
                is_ongoing = bool(
                    re.search(r"\b(expected|pursuing|graduating|ongoing|present|current)\b", surrounding, re.IGNORECASE)
                    or (grad_year is not None and grad_year > current_year)
                )
                status = "ongoing" if is_ongoing else ("completed" if grad_year is not None else "unknown")
                education_records.append({
                    "degree": m.group(0).strip(),
                    "level": degree_level,
                    "graduation_year": grad_year,
                    "status": status,
                    "is_ongoing": is_ongoing,
                })

        # 3. Skills extraction
        found_skills = cls.extract_skills(text)

        # 4. Experience & Total Years Calculation (separate full-time, internship, freelance, education, projects)
        exp_breakdown = cls.analyze_experience(text, education_records)
        experience_bullets = cls.extract_bullet_points(text)
        projects = cls.extract_projects(text)

        return {
            "candidate_name": candidate_name,
            "candidate_name_source": candidate_name_source,
            "email": email,
            "phone": phone,
            "links": sorted(list(set(links))),
            "skills": found_skills,
            "skills_by_category": cls.categorize_skills(found_skills),
            "education": education_records,
            "estimated_years_experience": exp_breakdown["estimated_years_experience"],
            "professional_years_experience": exp_breakdown["professional_years_experience"],
            "internship_months": exp_breakdown["internship_months"],
            "experience_status": exp_breakdown["experience_status"],
            "bullet_points": experience_bullets[:15],
            "projects": projects[:8],
        }

    @classmethod
    def normalize_skill(cls, skill: str) -> str:
        s = (skill or "").strip().lower()
        return SKILL_ALIASES.get(s, s)

    @classmethod
    def normalize_skills(cls, skills: List[str]) -> List[str]:
        return sorted({cls.normalize_skill(s) for s in skills if s and s.strip()})

    @classmethod
    def extract_skills(cls, text: str) -> List[str]:
        text_lower = text.lower()
        found = set()
        for skill in ALL_TECH_SKILLS:
            if skill in ("c++", "c#"):
                pattern = rf"(?<!\w){re.escape(skill)}(?=\s|,|;|\.|$|/|\))"
            elif skill == "ai":
                # Avoid matching marketing phrases like "AI era" or "AI age"
                pattern = r"(?<!\w)ai(?!\s+(?:era|age|revolution|boom|hype)\b)(?!\w)"
            else:
                pattern = rf"(?<!\w){re.escape(skill)}(?!\w)"
            if re.search(pattern, text_lower):
                norm = cls.normalize_skill(skill)
                if norm == "dsa":
                    found.add("data structures")
                    found.add("algorithms")
                else:
                    found.add(norm)
        return sorted(list(found))

    @classmethod
    def categorize_skills(cls, skills: List[str]) -> Dict[str, List[str]]:
        categorized = {k: [] for k in TECH_SKILLS_TAXONOMY}
        for skill in skills:
            for cat, skill_set in TECH_SKILLS_TAXONOMY.items():
                if skill in skill_set:
                    categorized[cat].append(skill)
        return categorized

    _MONTH_MAP = {
        "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
        "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6,
        "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
        "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
    }

    @classmethod
    def _parse_month_year(cls, token: str, is_end: bool = False) -> Optional[int]:
        t = (token or "").strip().lower()
        now = datetime.now()
        if t in {"present", "current", "now"}:
            return now.year * 12 + now.month
        m_mon = re.match(r"^([a-z]{3,9})\s+(\d{4})$", t)
        if m_mon and m_mon.group(1) in cls._MONTH_MAP:
            return int(m_mon.group(2)) * 12 + cls._MONTH_MAP[m_mon.group(1)]
        m_slash = re.match(r"^(\d{1,2})/(\d{4})$", t)
        if m_slash:
            return int(m_slash.group(2)) * 12 + min(12, max(1, int(m_slash.group(1))))
        m_yr = re.match(r"^(\d{4})$", t)
        if m_yr:
            yr = int(m_yr.group(1))
            return yr * 12 + (12 if is_end else 1)
        return None

    @staticmethod
    def _merge_intervals_months(intervals: List[Tuple[int, int]]) -> int:
        if not intervals:
            return 0
        sorted_ivs = sorted(intervals)
        merged: List[List[int]] = [[sorted_ivs[0][0], sorted_ivs[0][1]]]
        for start, end in sorted_ivs[1:]:
            if start <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        return sum(max(0, end - start) for start, end in merged)

    @classmethod
    def analyze_experience(
        cls,
        text: str,
        education_records: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Separate professional full-time/freelance experience from internships,
        academic/personal projects, and education dates, merging overlapping periods.
        """
        explicit_match = re.search(r"(\d+(?:\.\d+)?)\+?\s*years?(?:\s+of)?(?:\s+professional|\s+industry|\s+work)?\s+experience", text, re.IGNORECASE)
        if explicit_match:
            try:
                yrs = float(explicit_match.group(1))
                return {
                    "professional_years_experience": yrs,
                    "estimated_years_experience": yrs,
                    "internship_months": 0,
                    "experience_status": "determined",
                }
            except ValueError:
                pass

        # Partition lines by section so Education / Projects / Certifications dates are NEVER counted as employment
        section = "preamble"
        pro_intervals: List[Tuple[int, int]] = []
        intern_intervals: List[Tuple[int, int]] = []

        date_range_re = re.compile(
            r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\s+\d{4}|\d{1,2}/\d{4}|(?:19|20)\d{2})"
            r"\s*[-–—to]+\s*"
            r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\s+\d{4}|\d{1,2}/\d{4}|(?:19|20)\d{2}|present|current|now)",
            re.IGNORECASE,
        )

        current_role_is_intern = False
        for raw_line in text.split("\n"):
            line = raw_line.strip()
            if not line:
                continue
            low = line.lower()

            if re.match(r"^(?:work\s+experience|professional\s+experience|experience|employment|work\s+history)\b[:\s]*$", low):
                section = "experience"
                current_role_is_intern = False
                continue
            if re.match(r"^(?:internships?)\b[:\s]*$", low):
                section = "internships"
                current_role_is_intern = True
                continue
            if re.match(r"^(?:education|academic\s+background|projects|personal\s+projects|academic\s+projects|technical\s+projects|key\s+projects|skills|certifications|awards)\b", low):
                section = "excluded"
                current_role_is_intern = False
                continue

            if section in ("experience", "internships"):
                if re.search(r"\b(intern|internship|trainee|co-op)\b", low):
                    current_role_is_intern = True
                elif not re.match(r"^[\*\-•▪►]", line) and not date_range_re.search(line):
                    # New non-intern role header resets intern flag
                    if len(line.split()) <= 10:
                        current_role_is_intern = False

                for m in date_range_re.finditer(line):
                    s = cls._parse_month_year(m.group(1), is_end=False)
                    e = cls._parse_month_year(m.group(2), is_end=True)
                    if s is not None and e is not None and e >= s:
                        if section == "internships" or current_role_is_intern or re.search(r"\b(intern|internship|trainee|co-op)\b", low):
                            intern_intervals.append((s, e))
                        else:
                            pro_intervals.append((s, e))

        pro_months = cls._merge_intervals_months(pro_intervals)
        intern_months = cls._merge_intervals_months(intern_intervals)

        if pro_months > 0:
            pro_years = round(min(pro_months / 12.0, 25.0), 1)
            return {
                "professional_years_experience": pro_years,
                "estimated_years_experience": pro_years,
                "internship_months": intern_months,
                "experience_status": "determined",
            }

        has_ongoing_edu = any(e.get("is_ongoing") for e in (education_records or []))
        if has_ongoing_edu or intern_months > 0 or re.search(r"\b(fresher|fresh\s+graduate|undergraduate|student|pursuing|graduating)\b", text, re.IGNORECASE):
            return {
                "professional_years_experience": 0.0,
                "estimated_years_experience": 0.0,
                "internship_months": intern_months,
                "experience_status": "fresher_or_student",
            }

        return {
            "professional_years_experience": None,
            "estimated_years_experience": None,
            "internship_months": 0,
            "experience_status": "unknown",
        }

    @classmethod
    def calculate_years_experience(cls, text: str) -> Optional[float]:
        """Estimate total professional years of experience without counting education/project dates."""
        return cls.analyze_experience(text)["estimated_years_experience"]

    @classmethod
    def extract_bullet_points(cls, text: str) -> List[str]:
        bullets = []
        for line in text.split("\n"):
            line = line.strip()
            if re.match(r"^[\*\-•▪►]\s+", line) or (re.match(r"^[A-Z][a-z]+ed\b", line) and len(line) > 30):
                cleaned = re.sub(r"^[\*\-•▪►]\s*", "", line).strip()
                if len(cleaned) > 20:
                    bullets.append(cleaned)
        return bullets

    @classmethod
    def extract_projects(cls, text: str) -> List[Dict[str, str]]:
        projects = []
        lines = text.split("\n")
        in_projects_sec = False
        current_title = None
        current_desc = []

        for line in lines:
            line_str = line.strip()
            if not line_str:
                continue
            if re.match(r"^(?:projects|personal projects|technical projects|key projects)\b", line_str, re.IGNORECASE):
                in_projects_sec = True
                continue
            if in_projects_sec and re.match(r"^(?:experience|education|skills|certifications|awards)\b", line_str, re.IGNORECASE):
                in_projects_sec = False
                if current_title:
                    projects.append({"title": current_title, "description": " ".join(current_desc).strip()})
                break

            if in_projects_sec:
                if re.match(r"^[A-Z0-9][\w\s\-\:\.\/\|]{2,40}$", line_str) and not line_str.startswith("-"):
                    if current_title:
                        projects.append({"title": current_title, "description": " ".join(current_desc).strip()})
                    current_title = line_str
                    current_desc = []
                else:
                    current_desc.append(line_str)

        if in_projects_sec and current_title:
            projects.append({"title": current_title, "description": " ".join(current_desc).strip()})

        return projects
