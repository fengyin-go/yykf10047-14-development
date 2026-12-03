"""测试使用独立临时数据库，避免污染运行库。"""
import os
import tempfile
from pathlib import Path

os.environ.setdefault(
    "WORKBENCH_DB",
    str(Path(tempfile.mkdtemp(prefix="workbench-test-")) / "test.sqlite3"),
)
