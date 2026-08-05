from __future__ import annotations

from pathlib import Path

import yaml

from agentcv.config.settings import Settings, get_settings
from agentcv.domain.entities.models import UserProfile


def load_profile(settings: Settings | None = None) -> UserProfile:
    settings = settings or get_settings()
    path = Path(settings.profile_path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return UserProfile.model_validate(data)


def load_cv_text(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    return Path(settings.cv_path).read_text(encoding="utf-8")
