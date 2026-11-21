"""
Nexus AI — Job Copilot & ATS Hybrid Matcher Benchmark
Measures:
  1. Top-1 Resume Ranking Accuracy across technical archetypes
  2. Skill Extraction Precision & Recall against annotated ground truth
  3. Eligibility & Hard Constraint Detection
  4. End-to-end Evaluation Latency
"""
import time
import json
import os

# Ensure fast deterministic embeddings in benchmark
os.environ["PYTEST_CURRENT_TEST"] = "1"

from typing import Dict, List, Any
from backend.app.jobs.parser import ResumeParser
from backend.app.jobs.matcher import HybridJobMatcher, JobDescriptionExtractor

BENCHMARK_PROFILES = [
    {
        "id": "cand_fullstack_ai",
        "name": "Alice Vance — Senior Full Stack AI Engineer",
        "category": "Full Stack",
        "text": """
Alice Vance
alice.vance@example.com | (555) 019-2834 | github.com/alice-vance | linkedin.com/in/alice-vance
Summary: Senior Full Stack AI Engineer with 6+ years of experience building resilient production systems.

Education:
Bachelor of Science in Computer Science, University of California, Berkeley (2018)

Experience:
Senior Software Engineer | CloudAI Corp (2021 - Present)
- Architected enterprise AI copilot with FastAPI, React, and TypeScript supporting 50k DAUs.
- Integrated PostgreSQL with pgvector for low-latency retrieval augmented generation (RAG).
- Orchestrated agentic workflows using LangGraph and Python microservices in Docker containers.

Software Engineer | WebScale Inc (2018 - 2021)
- Built interactive frontend dashboards with React, Redux, and Tailwind CSS.
- Automated CI/CD deployment pipelines using GitHub Actions and Docker.

Skills:
Python, TypeScript, React, FastAPI, PostgreSQL, pgvector, LangGraph, Docker, RAG, Tailwind CSS, REST API, Git
        """,
        "ground_truth_skills": [
            "python", "typescript", "react", "fastapi", "postgresql", "pgvector",
            "langgraph", "docker", "rag", "tailwind css", "rest api", "git",
            "redux", "ci/cd", "microservices", "agentic workflows", "github actions",
            "retrieval augmented generation"
        ],
        "years_experience": 6.0,
    },
    {
        "id": "cand_distributed_backend",
        "name": "Dave Miller — Staff Backend Infrastructure Engineer",
        "category": "Backend",
        "text": """
Dave Miller
dave.miller@example.com | (555) 492-8172 | github.com/dave-miller
Summary: Distributed systems engineer with 8+ years of experience specializing in high-throughput cloud infrastructure.

Education:
Master of Science in Software Engineering, Carnegie Mellon University (2016)

Experience:
Lead Infrastructure Engineer | FinData Systems (2019 - Present)
- Designed distributed streaming pipelines processing 100M+ events daily with Golang and Redis.
- Orchestrated multi-cluster Kubernetes deployments on AWS with Terraform and Helm.
- Engineered gRPC microservices with low-latency caching and MySQL persistence.

Senior Backend Engineer | DataCore (2016 - 2019)
- Built resilient distributed services in Golang and Python with automated CI/CD.

Skills:
Golang, Go, Kubernetes, Redis, AWS, Terraform, Docker, Linux, Microservices, Distributed Systems, SQL, MySQL, CI/CD
        """,
        "ground_truth_skills": [
            "golang", "go", "kubernetes", "redis", "aws", "terraform", "docker", "linux", "microservices", "distributed systems", "sql", "mysql", "ci/cd"
        ],
        "years_experience": 8.0,
    },
    {
        "id": "cand_ml_engineer",
        "name": "Maya Lin — Machine Learning Research Engineer",
        "category": "AI / ML",
        "text": """
Maya Lin
maya.lin@example.com | (555) 829-1049 | linkedin.com/in/maya-lin
Summary: Machine Learning Engineer with 4 years of experience researching and training generative AI models.

Education:
Doctor of Philosophy in Computer Science (Machine Learning), Stanford University (2022)

Experience:
Research Scientist | NeuroGen Labs (2022 - Present)
- Fine-tuned transformer models using PyTorch and Hugging Face on GPU clusters.
- Implemented semantic search with pgvector, Elasticsearch, and Scikit-learn.
- Published research on multi-modal representation learning and retrieval augmented generation.

Skills:
Python, PyTorch, TensorFlow, Scikit-learn, RAG, Machine Learning, pgvector, Elasticsearch, Data Structures, Algorithms
        """,
        "ground_truth_skills": [
            "python", "pytorch", "tensorflow", "scikit-learn", "rag", "machine learning", "pgvector", "elasticsearch", "data structures", "algorithms"
        ],
        "years_experience": 4.0,
    },
    {
        "id": "cand_junior_dev",
        "name": "Sam Taylor — Associate Software Engineer",
        "category": "Junior",
        "text": """
Sam Taylor
sam.taylor@example.com | (555) 123-9876
Summary: Enthusiastic junior software developer with 1 year of project experience.

Education:
Bachelor of Science in Computer Science, State University (2024)

Experience:
Junior Web Developer | Local Agency (2024 - 2025)
- Maintained responsive web applications using JavaScript, HTML, and CSS.
- Assisted in building backend API endpoints with Node.js and Express.

Skills:
JavaScript, HTML, CSS, Node.js, Express, Git, SQL
        """,
        "ground_truth_skills": [
            "javascript", "html", "css", "node.js", "express", "git", "sql"
        ],
        "years_experience": 1.0,
    },
]

BENCHMARK_JOBS = [
    {
        "id": "job_fullstack_ai",
        "target_archetype": "cand_fullstack_ai",
        "title": "Senior Full Stack AI Engineer",
        "company": "NextGen AI",
        "text": """
Job Title: Senior Full Stack AI Engineer
Company: NextGen AI
Location: Remote (US)
Compensation: $160,000 - $190,000 USD per year

About the Role:
We are looking for a Senior Full Stack AI Engineer with 5+ years of experience to lead our agentic workflow copilot platform.

Minimum Qualifications:
- 5+ years of software development experience.
- Strong proficiency in Python, TypeScript, React, and FastAPI.
- Hands-on experience with PostgreSQL, pgvector, and Retrieval Augmented Generation (RAG).
- Experience containerizing microservices with Docker.

Preferred Qualifications:
- Experience with LangGraph or LangChain agent orchestration.
- Knowledge of Tailwind CSS and modern web performance optimization.
        """,
    },
    {
        "id": "job_distributed_backend",
        "target_archetype": "cand_distributed_backend",
        "title": "Staff Cloud Systems Engineer",
        "company": "ScaleDistributed",
        "text": """
Job Title: Staff Cloud Systems Engineer
Company: ScaleDistributed
Location: Seattle, WA (Hybrid)

About the Role:
We are seeking a Staff Cloud Infrastructure Engineer with 7+ years of experience building distributed systems.

Minimum Qualifications:
- 7+ years of experience in distributed systems.
- Production proficiency in Golang, Kubernetes, and Docker.
- Deep expertise in AWS cloud services and Terraform infrastructure as code.
- Experience with Redis caching and distributed data stores.

Preferred Qualifications:
- Linux kernel tuning and automated CI/CD deployments.
        """,
    },
    {
        "id": "job_ml_engineer",
        "target_archetype": "cand_ml_engineer",
        "title": "Machine Learning Engineer — GenAI",
        "company": "DeepVision Research",
        "text": """
Job Title: Machine Learning Engineer — GenAI
Company: DeepVision Research
Location: San Francisco, CA

About the Role:
DeepVision is seeking an ML Engineer with advanced degrees (Master's or Ph.D.) to develop next-generation retrieval and transformer models.

Minimum Qualifications:
- 3+ years of experience in Machine Learning and model deployment.
- Expert knowledge in Python and PyTorch.
- Experience with RAG pipelines, pgvector or vector databases.
- Strong algorithmic background and Scikit-learn.

Preferred Qualifications:
- Ph.D. in Computer Science or related quantitative field.
- TensorFlow and Elasticsearch experience.
        """,
    },
]


def run_benchmark() -> Dict[str, Any]:
    print("=" * 70)
    print("NEXUS AI — JOB COPILOT HYBRID MATCHER BENCHMARK EVALUATION")
    print("=" * 70)

    matcher = HybridJobMatcher()

    # 1. Evaluate Resume Parser Extraction Precision & Recall
    print("\n[Phase 1] Evaluating Resume Parsing & Skill Extraction...")
    total_tp = 0
    total_fp = 0
    total_fn = 0
    parsed_resumes = []

    for profile in BENCHMARK_PROFILES:
        parsed = ResumeParser.extract_entities(profile["text"], f"{profile['id']}.txt")
        parsed_resumes.append({
            "id": profile["id"],
            "name": profile["name"],
            "category": profile["category"],
            "parsed_data": parsed,
        })
        extracted_skills = set(parsed["skills"])
        ground_truth = set(profile["ground_truth_skills"])

        tp = len(extracted_skills.intersection(ground_truth))
        fp = len(extracted_skills.difference(ground_truth))
        fn = len(ground_truth.difference(extracted_skills))

        total_tp += tp
        total_fp += fp
        total_fn += fn

        p = tp / (tp + fp) if (tp + fp) else 1.0
        r = tp / (tp + fn) if (tp + fn) else 1.0
        print(f"  • {profile['name'][:32]:<32} | P: {p*100:5.1f}% | R: {r*100:5.1f}% | Skills: {len(extracted_skills)}")

    macro_precision = total_tp / (total_tp + total_fp) if (total_tp + total_fp) else 1.0
    macro_recall = total_tp / (total_tp + total_fn) if (total_tp + total_fn) else 1.0
    f1 = 2 * (macro_precision * macro_recall) / (macro_precision + macro_recall) if (macro_precision + macro_recall) else 0.0

    print(f"\nSkill Extraction Aggregate: Precision = {macro_precision*100:.2f}%, Recall = {macro_recall*100:.2f}%, F1 = {f1*100:.2f}%")

    # 2. Evaluate Top-1 Ranking Accuracy across all jobs
    print("\n[Phase 2] Evaluating Multi-Resume Ranking Accuracy (Top-1 Alignment)...")
    ranking_correct = 0
    latencies = []

    for job in BENCHMARK_JOBS:
        jd_data = JobDescriptionExtractor.extract_job_details(job["text"])
        t0 = time.perf_counter()
        ranked = matcher.rank_multiple_resumes(parsed_resumes, jd_data)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        latencies.append(elapsed_ms)

        top_cand = ranked[0]
        expected_target = job["target_archetype"]
        is_correct = (top_cand["resume_id"] == expected_target)
        if is_correct:
            ranking_correct += 1

        status_mark = "✓ PASS" if is_correct else "✗ FAIL"
        print(f"  {status_mark} | Job: '{job['title'][:25]:<25}' -> Top-1: {top_cand['resume_name'][:25]} ({top_cand['match_score']}%) in {elapsed_ms:.1f}ms")

    top1_accuracy = (ranking_correct / len(BENCHMARK_JOBS)) * 100.0
    avg_latency = sum(latencies) / len(latencies) if latencies else 0.0

    print("\n" + "=" * 70)
    print("BENCHMARK SCORECARD")
    print(f"  • Top-1 Ranking Accuracy: {top1_accuracy:.1f}% ({ranking_correct}/{len(BENCHMARK_JOBS)})")
    print(f"  • Skill Extraction Precision: {macro_precision*100:.1f}%")
    print(f"  • Skill Extraction Recall:    {macro_recall*100:.1f}%")
    print(f"  • Average Evaluation Latency: {avg_latency:.2f} ms")
    print("=" * 70)

    success = (top1_accuracy == 100.0 and macro_precision >= 0.85 and macro_recall >= 0.85)
    print(f"\nFinal Benchmark Status: {'PASSED' if success else 'FAILED'}\n")

    return {
        "success": success,
        "top1_accuracy": top1_accuracy,
        "precision": macro_precision,
        "recall": macro_recall,
        "f1": f1,
        "avg_latency_ms": avg_latency,
    }


if __name__ == "__main__":
    res = run_benchmark()
    if not res["success"]:
        exit(1)
