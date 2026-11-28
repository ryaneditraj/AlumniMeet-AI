"""Local heuristic mode.

Runs when NO AI provider is active (or the admin has explicitly selected
"Local heuristics"). Provides:
  - deterministic intent extraction from natural-language requests
  - deterministic feature-hashing embeddings (compatible with pgvector)

This is a functional alternative to LLM-based intelligence, clearly labelled
as `mode: "local"` everywhere it surfaces in the UI/API. It never pretends to
be an LLM, and it never invents user data: it only reorganises what the user
actually typed plus curated dictionaries.
"""
from __future__ import annotations

import hashlib
import math
import re
from typing import Any

# --------------------------------------------------------------------------- #
# Curated dictionaries (transparent, editable, not model-generated at runtime)
# --------------------------------------------------------------------------- #
DOMAIN_KEYWORDS: dict[str, list[str]] = {
    "computer vision": ["computer vision", "image recognition", "opencv", "object detection", "cnn", "yolo"],
    "cybersecurity": ["cybersecurity", "cyber security", "security", "penetration", "soc", "infosec", "malware"],
    "machine learning": ["machine learning", "ml model", "deep learning", "neural network", "nlp", "llm", "ai"],
    "robotics": ["robotics", "robot", "drone", "uav", "embedded", "ros"],
    "fintech": ["fintech", "payment", "banking", "blockchain", "trading", "insurance"],
    "manufacturing": ["manufacturing", "fabrication", "cnc", "3d printing", "injection molding", "prototype manufacturing", "supply chain"],
    "funding": ["funding", "raise money", "fundraising", "investor", "venture", "seed round", "angel", "vc", "pitch"],
    "startup": ["startup", "start-up", "founder", "launch a company", "entrepreneur"],
    "research": ["research", "paper", "publication", "phd", "thesis", "academic"],
    "agriculture": ["agriculture", "agricultural", "farming", "agritech", "crop", "drone"],
    "healthcare": ["healthcare", "medical", "clinical", "health tech", "bioinformatics"],
    "cloud": ["aws", "azure", "gcp", "cloud", "devops", "kubernetes", "docker"],
    "web development": ["web dev", "frontend", "backend", "full stack", "fullstack", "react", "next.js"],
    "mobile": ["android", "ios", "mobile app", "flutter", "react native"],
    "data science": ["data science", "data analyst", "analytics", "statistics", "sql"],
    "product management": ["product manager", "product management", "roadmap", "pm role"],
    "marketing": ["marketing", "growth", "seo", "branding", "social media"],
    "design": ["ui/ux", "ux design", "figma", "product design", "graphic design"],
    "renewable energy": ["solar", "renewable", "energy", "battery", "sustainability"],
    "cloud security": ["cloud security", "zero trust"],
}

NEED_TYPE_KEYWORDS: dict[str, list[str]] = {
    "mentorship": ["mentor", "mentorship", "guidance from", "coach", "advice from someone"],
    "internship": ["internship", "intern", "summer placement", "industrial training"],
    "funding_advice": ["funding", "fundraising", "investment", "investor", "grant"],
    "technical_guidance": ["technical help", "technical guidance", "code review", "architecture advice", "engineering help"],
    "career_advice": ["career advice", "career guidance", "job search", "resume", "cv review", "interview prep"],
    "project_collaboration": ["collaborate", "collaboration", "work together", "team up", "co-build"],
    "research_collaboration": ["research collab", "research with", "joint research", "co-author"],
    "manufacturing_help": ["manufacturing", "factory", "fabrication", "prototype build", "production line"],
    "industry_introduction": ["introduction to", "connect me with", "referral", "networking with", "contact at"],
    "internship_placement": ["placement", "referral for internship"],
    "project_review": ["review my project", "review our", "feedback on my project", "critique"],
    "startup_support": ["startup support", "founder mentor", "go to market", "gtm"],
}

CAPABILITY_KEYWORDS: dict[str, list[str]] = {
    "mentor_students": ["i can mentor", "mentor students", "happy to mentor", "mentoring"],
    "offer_internships": ["offer internship", "internships at", "hiring interns", "intern position"],
    "review_projects": ["review projects", "code review", "review student", "give feedback"],
    "technical_guidance": ["technical guidance", "help with architecture", "engineering mentor"],
    "career_advice": ["career advice", "review resumes", "mock interviews", "hiring advice"],
    "support_startups": ["support startups", "founder", "startup mentor", "advisory"],
    "funding_guidance": ["funding guidance", "investor intro", "fundraising help", "pitch feedback"],
    "industry_introductions": ["make introductions", "introduce you", "industry contacts", "referrals"],
}

SKILL_KEYWORDS: list[str] = [
    "computer vision", "pytorch", "tensorflow", "machine learning", "deep learning",
    "nlp", "llm", "python", "javascript", "typescript", "react", "next.js", "node.js",
    "java", "c++", "rust", "go", "sql", "postgresql", "mongodb", "aws", "azure", "gcp",
    "docker", "kubernetes", "devops", "ci/cd", "cybersecurity", "penetration testing",
    "network security", "embedded systems", "arduino", "raspberry pi", "robotics", "ros",
    "iot", "pcb design", "cad", "solidworks", "3d printing", "manufacturing", "supply chain",
    "fintech", "blockchain", "smart contracts", "data science", "data analysis", "powerbi",
    "tableau", "excel", "product management", "ui/ux", "figma", "marketing", "seo",
    "fundraising", "financial modeling", "valuation", "sales", "hr", "recruiting",
    "agriculture", "drone piloting", "computer graphics", "ar/vr", "unity", "unreal",
    "graphql", "redis", "kafka", "scala", "flutter", "swift", "kotlin", "angular", "vue",
    "django", "fastapi", "flask", "tensorflow serving", "mlops", "llm fine-tuning",
    "rag", "prompt engineering", "opencv", "slam", "control systems", "power electronics",
]

STOPWORDS = {
    "i", "me", "my", "we", "our", "you", "your", "a", "an", "the", "and", "or", "but",
    "if", "then", "so", "of", "to", "in", "on", "for", "with", "at", "by", "from",
    "is", "am", "are", "was", "were", "be", "been", "do", "does", "did", "have", "has",
    "had", "will", "would", "can", "could", "should", "may", "might", "want", "wanting",
    "need", "needs", "need to", "looking", "find", "get", "got", "who", "what", "where",
    "when", "how", "that", "this", "these", "those", "it", "its", "as", "not", "no",
    "some", "any", "all", "more", "most", "about", "into", "up", "out", "just", "also",
    "please", "help", "someone", "anyone", "something", "things", "thing", "lot", "really",
    "very", "much", "many", "own", "other", "than", "too", "only", "now", "new", "like",
}


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9+#.]+", text.lower())


def extract_intent(text: str) -> dict[str, Any]:
    """Deterministic structured intent extraction. Returns the same shape as the
    LLM path so downstream validation/matching is identical."""
    lowered = (text or "").lower()
    tokens = _tokenize(text)

    # Domains
    domains: list[str] = []
    for domain, kws in DOMAIN_KEYWORDS.items():
        if any(kw in lowered for kw in kws):
            domains.append(domain)

    # Need types
    need_types: list[str] = []
    for need, kws in NEED_TYPE_KEYWORDS.items():
        if any(kw in lowered for kw in kws):
            need_types.append(need)
    if not need_types:
        need_types = ["mentorship"]  # safe default: student asking for help

    # Skills mentioned
    skills: list[str] = []
    for skill in SKILL_KEYWORDS:
        if skill in lowered and skill not in skills:
            skills.append(skill)

    # Prefer multi-word skills first to avoid duplicates
    skills = sorted(set(skills), key=lambda s: (-len(s), s))[:12]

    # Goals: split into clauses, keep meaningful ones
    clauses = re.split(r"[.;,]|\band\b|\bplus\b", lowered)
    goals = [
        c.strip().capitalize()
        for c in clauses
        if len(c.strip()) > 12 and not c.strip().startswith(("i want to find",))
    ][:5]

    # Urgency / timeline hints
    timeline = "unspecified"
    if any(w in lowered for w in ("asap", "urgent", "immediately", "this week")):
        timeline = "immediate"
    elif any(w in lowered for w in ("next month", "soon", "in a month")):
        timeline = "short_term"
    elif any(w in lowered for w in ("long term", "over the year", "someday")):
        timeline = "long_term"

    # Preferred contact mode
    preferences: list[str] = []
    for label, kws in {
        "1:1 mentorship": ["1:1", "one on one", "one-on-one", "personal mentor"],
        "remote": ["remote", "online", "virtual", "over video"],
        "in_person": ["in person", "in-person", "on campus", "face to face"],
        "group": ["group", "workshop", "cohort"],
    }.items():
        if any(k in lowered for k in kws):
            preferences.append(label)

    keywords = [t for t in tokens if t not in STOPWORDS and len(t) > 2]
    keyword_counts: dict[str, int] = {}
    for t in keywords:
        keyword_counts[t] = keyword_counts.get(t, 0) + 1
    top_keywords = sorted(keyword_counts, key=keyword_counts.get, reverse=True)[:10]

    return {
        "need_types": need_types,
        "domains": domains,
        "skills_required": skills,
        "goals": goals,
        "preferences": preferences,
        "timeline": timeline,
        "keywords": top_keywords,
        "raw_text": text,
    }


def extract_capabilities(text: str) -> dict[str, Any]:
    """Alumni side: what can this person provide?"""
    lowered = (text or "").lower()
    capabilities: list[str] = []
    for cap, kws in CAPABILITY_KEYWORDS.items():
        if any(kw in lowered for kw in kws):
            capabilities.append(cap)

    domains: list[str] = []
    for domain, kws in DOMAIN_KEYWORDS.items():
        if any(kw in lowered for kw in kws):
            domains.append(domain)

    skills = [s for s in SKILL_KEYWORDS if s in lowered][:12]
    interests = sorted({d for d in domains})

    return {
        "capabilities": capabilities or ["mentor_students"],
        "domains": domains,
        "skills": skills,
        "interests": interests,
        "raw_text": text,
    }


# --------------------------------------------------------------------------- #
# Deterministic embeddings (feature hashing → unit vector)
# --------------------------------------------------------------------------- #
EMBEDDING_DIM = 256


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Signed feature hashing of unigrams+bigrams into a fixed-dim unit vector.
    Deterministic across processes — good enough for offline semantic retrieval
    and fully compatible with pgvector cosine distance."""
    out: list[list[float]] = []
    for text in texts:
        vec = [0.0] * EMBEDDING_DIM
        tokens = [t for t in _tokenize(text) if t not in STOPWORDS]
        grams = tokens + [f"{a} {b}" for a, b in zip(tokens, tokens[1:])]
        for g in grams:
            h = hashlib.sha1(g.encode()).digest()
            idx = int.from_bytes(h[:4], "big") % EMBEDDING_DIM
            sign = 1.0 if h[4] % 2 == 0 else -1.0
            weight = 1.0 + math.log(1 + tokens.count(g.split()[0]) if " " not in g else 1.0)
            vec[idx] += sign * weight
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        out.append([round(v / norm, 6) for v in vec])
    return out


def embed_query(text: str) -> list[float]:
    return embed_texts([text])[0]
