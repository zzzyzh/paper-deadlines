import os
import tempfile

os.environ['PAPER_DEADLINES_DATA'] = tempfile.mkdtemp(prefix='paper-deadlines-test-')
os.environ['PAPER_DEADLINES_DISABLE_SCHEDULER'] = '1'

import pytest  # noqa: E402

from paper_deadlines import store  # noqa: E402
from paper_deadlines.config import Settings, save_settings  # noqa: E402


@pytest.fixture(autouse=True)
def clean_store():
    store.init_db()
    with store.connection() as db:
        for table in ('venues', 'editions', 'calendar', 'kv', 'runs'): db.execute('DELETE FROM ' + table)
    save_settings(Settings(auto_sync=False, llm_enabled=False))
