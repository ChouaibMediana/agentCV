from enum import StrEnum


class JobSource(StrEnum):
    LINKEDIN = "linkedin"
    INDEED = "indeed"
    WELCOME_TO_THE_JUNGLE = "welcome_to_the_jungle"
    GLASSDOOR = "glassdoor"
    REKRUTE = "rekrute"
    EMPLOI_MA = "emploi_ma"
    REMOTEOK = "remoteok"
    WELLFOUND = "wellfound"
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    SMARTRECRUITERS = "smartrecruiters"


class ContractType(StrEnum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    INTERNSHIP = "internship"
    FREELANCE = "freelance"
    UNKNOWN = "unknown"


class ApplicationChannel(StrEnum):
    EMAIL = "email"
    FORM = "form"
    DRY_RUN = "dry_run"


class ApplicationStatus(StrEnum):
    PENDING = "pending"
    MATCHED = "matched"
    SKIPPED_LOW_SCORE = "skipped_low_score"
    DOCUMENTS_READY = "documents_ready"
    SENT = "sent"
    FAILED = "failed"
    DRY_RUN_LOGGED = "dry_run_logged"


class ResponseClassification(StrEnum):
    INTERVIEW = "Interview"
    CODING_TEST = "Coding Test"
    ASSESSMENT = "Assessment"
    OFFER = "Offer"
    REJECTION = "Rejection"
    INFORMATION_REQUEST = "Information Request"
    UNKNOWN = "Unknown"


class EmailType(StrEnum):
    CAREERS = "careers"
    JOBS = "jobs"
    RECRUITMENT = "recruitment"
    HR = "hr"
    TALENT = "talent"
    CONTACT = "contact"
    OTHER = "other"


class CompanySector(StrEnum):
    AI = "Intelligence Artificielle"
    ML = "Machine Learning"
    DATA_SCIENCE = "Data Science"
    DEEP_LEARNING = "Deep Learning"
    LLM = "LLM"
    NLP = "NLP"
    COMPUTER_VISION = "Computer Vision"
    ROBOTICS = "Robotics"
    CYBERSECURITY = "Cybersecurity"
    CLOUD = "Cloud"
    DEVOPS = "DevOps"
    SOFTWARE = "Software Engineering"
    FINTECH = "FinTech"
    BANKING = "Banking"
    HEALTHTECH = "HealthTech"
    EDTECH = "EdTech"
    SAAS = "SaaS"
    STARTUP = "Startups Tech"
