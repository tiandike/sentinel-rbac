"""Read-only environment, dependency and migration checks. Never prints credentials."""

import argparse
import json
import os
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(
        description="Check Sentinel dependencies without changing data"
    )
    parser.add_argument(
        "--json", action="store_true", help="Print machine-readable results"
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    os.chdir(root / "backend")
    sys.path.insert(0, str(root / "backend"))
    report = {"scope": "environment-dependencies-migrations", "checks": [], "notes": []}

    def record(name, passed, detail):
        report["checks"].append(
            {"name": name, "passed": bool(passed), "detail": detail}
        )

    record(
        "python",
        sys.version_info >= (3, 12),
        f"{sys.version_info.major}.{sys.version_info.minor}",
    )
    try:
        from app.config import get_settings

        cfg = get_settings()
        report["environment"] = cfg.app_env
        record("configuration", True, "配置校验通过，密钥与连接地址不输出")
    except Exception as error:
        record(
            "configuration", False, f"{type(error).__name__}：请检查 backend/.env 配置"
        )
        cfg = None

    if cfg:
        try:
            from sqlalchemy import text
            from alembic.config import Config
            from alembic.migration import MigrationContext
            from alembic.script import ScriptDirectory
            from app.db import engine

            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
                record("database", True, engine.dialect.name)
                current = set(
                    MigrationContext.configure(connection).get_current_heads()
                )
            expected = set(
                ScriptDirectory.from_config(Config("alembic.ini")).get_heads()
            )
            record(
                "migrations",
                current == expected,
                f"数据库 {','.join(sorted(current)) or '未迁移'} / 源码 {','.join(sorted(expected))}",
            )
            if current != expected:
                report["notes"].append(
                    "请在 backend 目录执行 python -m alembic upgrade head 后重新检查。"
                )
        except Exception as error:
            record(
                "database-or-migrations",
                False,
                f"{type(error).__name__}：检查数据库服务与迁移状态",
            )
        try:
            from app.cache import get_store

            get_store().ping()
            record("session-store", True, cfg.cache_backend)
        except Exception as error:
            record("session-store", False, f"{type(error).__name__}：检查会话服务")
        if cfg.cache_backend == "memory":
            report["notes"].append(
                "当前为单进程内存开发会话，重启 API 后需要重新登录。"
            )
        if cfg.app_env != "production":
            report["notes"].append("当前是开发或测试环境；这些检查不代表生产部署验收。")

    report["passed"] = all(item["passed"] for item in report["checks"])
    if args.json:
        print(json.dumps(report, ensure_ascii=True))
    else:
        for item in report["checks"]:
            print(
                f"{'OK' if item['passed'] else 'FAIL'}  {item['name']}: {item['detail']}"
            )
        for note in report["notes"]:
            print(note)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
