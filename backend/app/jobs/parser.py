import re
import io
import logging
from typing import Dict, List, Any, Optional, Set
import pypdf
import docx

logger = logging.getLogger(__name__)

MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

# Canonical skill aliases -> normalized single token (prevents double-counting)
SKILL_ALIASES: Dict[str, str] = {
    "postgres": "postgresql",
    "k8s": "kubernetes",
    "tailwind": "tailwind css",
    "retrieval augmented generation": "rag",
    "generative ai": "genai",
    "llms": "llm",
    "large language model": "llm",
    "large language models": "llm",
    "golang": "go",
    "restful api": "rest api",
    "restful apis": "rest api",
    "rest apis": "rest api",
    "ai/ml": "machine learning",
    "ml": "machine learning",
    "artificial intelligence": "ai",
    "natural language processing": "nlp",
    "vector database": "vector db",
    "vector databases": "vector db",
}

# Comprehensive technology skill taxonomy
TECH_SKILLS_TAXONOMY = {
    "languages": {
        "python", "typescript", "javascript", "golang", "go", "java", "c++", "c#", "rust",
        "ruby", "php", "swift", "kotlin", "scala", "sql", "bash", "shell", "html", "css"
    },
    "frameworks": {
        "react", "next.js", "vue", "angular", "fastapi", "flask", "django", "express",
        "node.js", "nestjs", "spring boot", "tailwind css", "tailwind", "redux", "graphql",
        "rest api", "restful api", "restful apis", "rest apis",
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
        "docker", "kubernetes", "k8s", "aws", "gcp", "azure", "terraform", "ci/cd",
        "github actions", "gitlab ci", "jenkins", "helm", "linux", "nginx", "prometheus",
        "grafana", "opentelemetry"
    },
    "concepts": {
        "microservices", "system design", "data structures", "algorithms", "rag",
        "retrieval augmented generation", "agentic workflows", "distributed systems",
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

        # Candidate Name heuristic
        candidate_name = None
        for line in lines[:5]:
            if line.lower() not in {"resume", "curriculum vitae", "cv"} and len(line.split()) in {2, 3, 4}:
                if not re.search(r"[@|:|/|\\|0-9]", line):
                    candidate_name = line
                    break
        if not candidate_name:
            candidate_name = filename.rsplit(".", 1)[0].replace("_", " ").replace("-", " ")

        # 2. Education extraction
        education_records = []
        degree_patterns = [
            (r"(?:Bachelor of Science|Bachelor of Arts|B\.S\.|B\.A\.|B\.Tech|B\.E\.)[^\n,]*", "Bachelor's"),
            (r"(?:Master of Science|Master of Arts|M\.S\.|M\.A\.|M\.Tech|M\.E\.)[^\n,]*", "Master's"),
            (r"(?:Doctor of Philosophy|Ph\.D\.|PhD)[^\n,]*", "Ph.D."),
            (r"(?:Associate of Science|Associate Degree|A\.S\.)[^\n,]*", "Associate's"),
        ]
        years_found = [int(y) for y in re.findall(r"\b(19\d{2}|20\d{2})\b", text)]
        max_grad_year = max(years_found) if years_found else None

        for pattern, degree_level in degree_patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for m in matches:
                surrounding = text[max(0, m.start() - 30): min(len(text), m.end() + 100)]
                grad_year_match = re.search(r"\b(19\d{2}|20\d{2})\b", surrounding)
                grad_year = int(grad_year_match.group(0)) if grad_year_match else max_grad_year
                education_records.append({
                    "degree": m.group(0).strip(),
                    "level": degree_level,
                    "graduation_year": grad_year,
                })

        # 3. Skills extraction
        found_skills = cls.extract_skills(text)

        # 4. Experience & Total Years Calculation
        years_experience = cls.calculate_years_experience(text)
        experience_bullets = cls.extract_bullet_points(text)
        projects = cls.extract_projects(text)

        return {
            "candidate_name": candidate_name,
            "email": email,
            "phone": phone,
            "links": list(set(links)),
            "skills": found_skills,
            "skills_by_category": cls.categorize_skills(found_skills),
            "education": education_records,
            "estimated_years_experience": years_experience,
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
            pattern = rf"(?<!\w){re.escape(skill)}(?!\w)"
            if re.search(pattern, text_lower):
                found.add(cls.normalize_skill(skill))
        return sorted(list(found))

    @classmethod
    def categorize_skills(cls, skills: List[str]) -> Dict[str, List[str]]:
        categorized = {k: [] for k in TECH_SKILLS_TAXONOMY}
        for skill in skills:
            for cat, skill_set in TECH_SKILLS_TAXONOMY.items():
                if skill in skill_set:
                    categorized[cat].append(skill)
        return categorized

    @classmethod
    def calculate_years_experience(cls, text: str) -> float:
        """Estimate total years of experience using date ranges or explicit statements."""
        explicit_match = re.search(r"(\d+(?:\.\d+)?)\+?\s*years?(?:\s+of)?\s+experience", text, re.IGNORECASE)
        if explicit_match:
            try:
                return float(explicit_match.group(1))
            except ValueError:
                pass

        # Parse year ranges outside Education section when possible
        exp_text = text
        edu_split = re.split(r"\b(?:education|academic background)\b", text, maxsplit=1, flags=re.IGNORECASE)
        if len(edu_split) > 1 and re.search(r"\b(?:experience|employment|internship|work history)\b", edu_split[0], re.IGNORECASE):
            exp_text = edu_split[0]

        ranges = re.findall(r"\b(20\d{2}|19\d{2})\s*[-–—to]+\s*(20\d{2}|present|current)\b", exp_text, re.IGNORECASE)
        total_months = 0
        current_year = 2026
        for start_str, end_str in ranges:
            start_yr = int(start_str)
            end_yr = current_year if end_str.lower() in {"present", "current"} else int(end_str)
            diff = max(0, end_yr - start_yr)
            total_months += diff * 12

        if total_months > 0:
            return round(min(total_months / 12.0, 25.0), 1)
        if re.search(r"\b(b\.?tech|bachelor|student|undergraduate|fresher|fresh graduate|intern)\b", text, re.IGNORECASE):
            return 0.5
        return 1.0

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
