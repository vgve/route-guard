"""Fixed, parameterized read-only PostgreSQL handler."""

import re

from knowledge_platform.security import Principal, visible

TICKET_SQL = """
SELECT id, status, equipment_id, allowed_roles
FROM tickets
WHERE id = %s AND %s = ANY(allowed_roles)
LIMIT 1
"""


class TransientSourceError(Exception):
    """Only bounded retries of read-only operations are allowed."""


class PermanentSourceError(Exception):
    """Configuration/schema/other database errors must not be retried."""


def ticket_id(query: str) -> str | None:
    matches = set(re.findall(r"(?<!\w)ТО-\d{3,6}(?!\w)", query.upper()))
    return next(iter(matches)) if len(matches) == 1 else None


def project_ticket(row: dict | None, principal: Principal) -> dict:
    if not row or not visible(principal, row.get("allowed_roles")):
        return {"status": "not_found", "items": []}
    return {
        "status": "ok",
        "items": [{
            "id": row["id"],
            "status": row["status"],
            "equipment_id": row["equipment_id"],
            "source": {"system": "postgresql", "id": row["id"]},
        }],
    }


class TicketHandler:
    def __init__(self, dsn: str):
        self.dsn = dsn

    async def execute(self, query: str, principal: Principal) -> dict:
        import psycopg
        from psycopg.rows import dict_row

        identifier = ticket_id(query)
        if identifier is None:
            return {"status": "invalid_input", "items": [], "message": "Укажите один ID заявки ТО-104."}
        try:
            async with await psycopg.AsyncConnection.connect(
                self.dsn, connect_timeout=2, row_factory=dict_row,
                options="-c statement_timeout=2000 -c default_transaction_read_only=on",
            ) as connection, connection.cursor() as cursor:
                await cursor.execute(TICKET_SQL, (identifier, principal.role))
                return project_ticket(await cursor.fetchone(), principal)
        except (psycopg.errors.QueryCanceled, psycopg.errors.SerializationFailure):
            raise TransientSourceError() from None
        except psycopg.OperationalError as exc:
            # Auth/database configuration errors are permanent, not transient.
            if exc.sqlstate and not exc.sqlstate.startswith("08"):
                raise PermanentSourceError() from None
            raise TransientSourceError() from None
        except psycopg.Error:
            raise PermanentSourceError() from None
