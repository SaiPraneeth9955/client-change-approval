"""Versioned project configuration. Existing order prices stay on the orders."""

from typing import Annotated, Literal

from fastapi import HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator

DEMO_CODE = "DEMO-01"
RATE_CODE = "DEV-USD"
CURRENCY = "USD"
ProjectCode = Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{2,31}$")]
ClauseID = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,15}$")]


class Clause(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: ClauseID
    kind: Literal["Included", "Excluded"]
    text: str = Field(min_length=3, max_length=1200)


class ProjectConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    project_name: str = Field(min_length=2, max_length=120)
    client: str = Field(min_length=2, max_length=120)
    rate_cents: int = Field(strict=True, ge=1, le=10_000_000)
    scope_clauses: list[Clause] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def unique_clauses(self):
        if len({clause.id.casefold() for clause in self.scope_clauses}) != len(self.scope_clauses):
            raise ValueError("Each scope clause needs a unique ID.")
        return self


class NewProject(ProjectConfig):
    project_code: ProjectCode


class UpdateProject(ProjectConfig):
    scope_version: int = Field(strict=True, ge=1)


DEMO = ProjectConfig(
    project_name="Northstar Customer Portal",
    client="Northstar Studio",
    rate_cents=10000,
    scope_clauses=[
        Clause(id="2.1", kind="Included", text="responsive customer portal, account profile and dashboard reporting."),
        Clause(id="2.2", kind="Included", text="email/password authentication and two rounds of visual revisions."),
        Clause(id="2.3", kind="Excluded", text="CSV exports, third-party integrations and payment processing. Additional work requires separate written approval."),
    ],
)


def migrate_projects(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            project_code text PRIMARY KEY,
            active_version integer NOT NULL CHECK (active_version > 0)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS project_scopes (
            project_code text NOT NULL REFERENCES projects(project_code),
            scope_version integer NOT NULL CHECK (scope_version > 0),
            project_name text NOT NULL,
            client text NOT NULL,
            rate_cents integer NOT NULL CHECK (rate_cents > 0),
            scope_clauses jsonb NOT NULL,
            PRIMARY KEY (project_code, scope_version)
        )
    """)
    conn.execute("""
        INSERT INTO projects (project_code, active_version) VALUES (%s, 1)
        ON CONFLICT (project_code) DO NOTHING
    """, (DEMO_CODE,))
    conn.execute("""
        INSERT INTO project_scopes
            (project_code, scope_version, project_name, client, rate_cents, scope_clauses)
        VALUES (%s, 1, %s, %s, %s, %s)
        ON CONFLICT (project_code, scope_version) DO NOTHING
    """, (DEMO_CODE, DEMO.project_name, DEMO.client, DEMO.rate_cents, serialized_clauses(DEMO)))


def serialized_clauses(config):
    return Jsonb([clause.model_dump() for clause in config.scope_clauses])


def public_scope(row):
    return row | {
        "clauses": {clause["id"]: f"{clause['kind']}: {clause['text']}" for clause in row["scope_clauses"]},
        "rate_code": RATE_CODE,
        "currency": CURRENCY,
    }


def scope_at(conn, code, version):
    row = conn.execute("""
        SELECT * FROM project_scopes WHERE project_code=%s AND scope_version=%s
    """, (code, version)).fetchone()
    if row is None:
        raise HTTPException(404, "Project scope not found.")
    return public_scope(row)


def active_scope(conn, code, lock=False):
    if lock:
        project = conn.execute(
            "SELECT active_version FROM projects WHERE project_code=%s FOR SHARE", (code,)
        ).fetchone()
        if project is None:
            raise HTTPException(404, "Unknown project code.")
        return scope_at(conn, code, project["active_version"])
    row = conn.execute("""
        SELECT scope.* FROM projects p JOIN project_scopes scope
          ON scope.project_code=p.project_code AND scope.scope_version=p.active_version
        WHERE p.project_code=%s
    """, (code,)).fetchone()
    if row is None:
        raise HTTPException(404, "Unknown project code.")
    return public_scope(row)


def list_projects(conn):
    return conn.execute("""
        SELECT s.project_code, s.project_name, s.client
        FROM projects p JOIN project_scopes s
          ON s.project_code=p.project_code AND s.scope_version=p.active_version
        ORDER BY s.project_code
    """).fetchall()


def write_scope(conn, code, version, config):
    row = conn.execute("""
        INSERT INTO project_scopes
            (project_code, scope_version, project_name, client, rate_cents, scope_clauses)
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING *
    """, (code, version, config.project_name, config.client, config.rate_cents, serialized_clauses(config))).fetchone()
    return public_scope(row)


def create_project(conn, config):
    added = conn.execute("""
        INSERT INTO projects (project_code, active_version) VALUES (%s, 1)
        ON CONFLICT (project_code) DO NOTHING RETURNING project_code
    """, (config.project_code,)).fetchone()
    if added is None:
        raise HTTPException(409, "This project code already exists.")
    return write_scope(conn, config.project_code, 1, config)


def update_project(conn, code, config):
    current = conn.execute(
        "SELECT active_version FROM projects WHERE project_code=%s FOR UPDATE", (code,)
    ).fetchone()
    if current is None:
        raise HTTPException(404, "Unknown project code.")
    if current["active_version"] != config.scope_version:
        raise HTTPException(409, "Project settings changed. Reopen settings before saving.")
    previous = scope_at(conn, code, config.scope_version)
    if all(previous[field] == value for field, value in config.model_dump(exclude={"scope_version"}).items()):
        return previous
    version = config.scope_version + 1
    scope = write_scope(conn, code, version, config)
    conn.execute("UPDATE projects SET active_version=%s WHERE project_code=%s", (version, code))
    return scope
