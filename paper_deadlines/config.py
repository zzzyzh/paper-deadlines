import json
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, field_validator

ROOT = Path(__file__).resolve().parent.parent
if not (ROOT / 'pyproject.toml').exists(): ROOT = Path.cwd()
DATA = Path(os.environ.get('PAPER_DEADLINES_DATA', ROOT / 'data')).expanduser().resolve()
DATA.mkdir(parents=True, exist_ok=True)

BEIJING = ZoneInfo('Asia/Shanghai')
SUBS = ('ML', 'CV', 'NLP', 'RO')
PORT = 8788


class Settings(BaseModel):
    auto_sync: bool = True
    sync_hour: int = Field(default=8, ge=0, le=23)
    sync_cache_hours: int = Field(default=24, ge=0, le=720)
    llm_enabled: bool = True
    llm_base_url: str = 'http://127.0.0.1:8003/v1'
    llm_model: str = 'gpt-6.2-sol-high'

    @field_validator('llm_base_url')
    @classmethod
    def check_url(cls, v):
        if not re.match(r'https?://[^/\s]+', v): raise ValueError('模型地址必须是 http(s) URL')
        return v.rstrip('/')

    @field_validator('llm_model')
    @classmethod
    def check_model(cls, v):
        if not v.strip(): raise ValueError('模型名称不能为空')
        return v.strip()


def settings():
    path = DATA / 'settings.json'
    return Settings.model_validate_json(path.read_text()) if path.exists() else Settings()


def save_settings(s):
    path = DATA / 'settings.json'
    tmp = path.with_suffix('.json.tmp')
    tmp.write_text(s.model_dump_json(indent=2))
    tmp.replace(path)


def api_key():
    if os.environ.get('PAPER_DEADLINES_API_KEY'): return os.environ['PAPER_DEADLINES_API_KEY']
    path = DATA / 'secrets.json'
    return json.loads(path.read_text()).get('api_key', '') if path.exists() else ''


def save_key(value):
    path = DATA / 'secrets.json'
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f: json.dump({'api_key': value}, f)
    path.chmod(0o600)


def now():
    return datetime.now(BEIJING)


def today():
    return now().date().isoformat()
