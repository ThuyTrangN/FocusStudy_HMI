"""Reconcile only the known pre-merge 0003 shape, on a NEW copy only.

Does not stamp, upgrade head, modify the source, or touch PDF storage.
Run the normal migration on the returned copy with isolated runtime settings.
"""
from pathlib import Path
import importlib.util
import sqlite3
from sqlalchemy import create_engine, URL
from alembic.migration import MigrationContext
from alembic.operations import Operations

EVALUATION_TABLES = {"evaluations", "annotations", "session_surveys", "evaluation_surveys",
                     "interaction_batches", "interaction_items", "session_survey_revisions", "evaluation_survey_revisions"}


def reconcile_copy(source, destination):
    source=Path(source).resolve(strict=True)
    destination=Path(destination).resolve()
    if source == destination or destination.exists():
        raise ValueError("Destination must be a new database, never the source")
    with sqlite3.connect(source.as_uri()+"?mode=ro", uri=True) as src:
        src.execute("BEGIN")
        revision=src.execute("SELECT version_num FROM alembic_version").fetchall()
        tables={r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if revision != [("0003_session_docs_admin",)] or tables & EVALUATION_TABLES:
            raise ValueError("Not the known legacy 0003 without Evaluation; manual schema review required")
        if "session_documents" not in tables or "role" not in {r[1] for r in src.execute("PRAGMA table_info(users)")}:
            raise ValueError("Missing expected legacy role/document-link structure")
        if src.execute("SELECT 1 FROM study_sessions WHERE evaluation_id IS NOT NULL LIMIT 1").fetchone():
            raise ValueError("Legacy evaluation links need explicit ownership reconciliation")
        if src.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or src.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("Source integrity or foreign keys need manual reconciliation")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb"): pass  # refuse concurrent destination/overwrite
        with sqlite3.connect(destination) as target: src.backup(target)
    engine=create_engine(URL.create("sqlite",database=str(destination)))
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            try:
                with Operations.context(MigrationContext.configure(conn)):
                    for name in ("evaluation_001_evaluation", "evaluation_002_idempotency"):
                        spec=importlib.util.spec_from_file_location(name,Path(__file__).parent/'versions'/(name+'.py'))
                        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
                        module.upgrade()
                if conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
                    raise ValueError("Copy foreign key validation failed")
                conn.commit()
            except Exception:
                conn.rollback()
                raise
    finally: engine.dispose()
    return destination


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",required=True)
    parser.add_argument("--destination",required=True)
    args=parser.parse_args()
    reconcile_copy(args.source,args.destination)
    print("New reconciled copy created; source unchanged. Review before isolated upgrade head.")
