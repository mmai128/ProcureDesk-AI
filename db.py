"""PostgreSQL business data; all writes use parameterized SQL."""
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse, unquote
import pg8000.dbapi as pg
from config import database_url
from validation import clean, validate, money

class DatabaseUnavailable(RuntimeError):
    """Local PostgreSQL connection or query could not be completed."""

class Result:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

class Session:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, params=()):
        cursor = self.connection.cursor()
        try:
            cursor.execute(query, params)
            if cursor.description:
                names = [column[0] for column in cursor.description]
                return Result([dict(zip(names, row)) for row in cursor.fetchall()])
            return Result([])
        finally:
            cursor.close()

def connection_settings():
    try:
        parsed = urlparse(database_url())
        if parsed.scheme not in ("postgresql", "postgres"):
            raise ValueError("Use a postgresql:// connection URL.")
        if parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError("This version only connects to PostgreSQL on the local computer.")
        if not parsed.username or not parsed.path.strip("/"):
            raise ValueError("DATABASE_URL must include the user and database name.")
        return dict(host=parsed.hostname, port=parsed.port or 5432,
                    user=unquote(parsed.username), password=unquote(parsed.password or ""),
                    database=unquote(parsed.path.lstrip("/")), timeout=5)
    except (ValueError, RuntimeError) as exc:
        raise DatabaseUnavailable(str(exc)) from exc

def error_message(exc):
    if exc.args and isinstance(exc.args[0], dict):
        info = exc.args[0]
        return str(info.get("M", type(exc).__name__))
    if isinstance(exc, OSError):
        return "Could not reach PostgreSQL. Check the service and port."
    return type(exc).__name__ + ": check PostgreSQL account, password and database permissions."

@contextmanager
def connection():
    conn = None
    try:
        conn = pg.connect(**connection_settings())
        yield Session(conn)
        conn.commit()
    except (pg.Error, OSError) as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        raise DatabaseUnavailable(error_message(exc)) from exc
    except BaseException:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        raise
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

def initialize():
    """Create business tables only. No LangGraph checkpoint tables."""
    sql = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with connection() as conn:
        # Our schema contains only static DDL, without embedded semicolons.
        for statement in sql.split(";"):
            if statement.strip():
                conn.execute(statement)

def ensure_user(user_id):
    user_id = clean(user_id, "User ID", 80)
    with connection() as conn:
        conn.execute("INSERT INTO users(user_id) VALUES (%s) ON CONFLICT DO NOTHING", (user_id,))
    return user_id

def preferences(user_id):
    with connection() as conn:
        return conn.execute("SELECT preference_key,preference_value FROM preferences WHERE user_id=%s ORDER BY preference_key", (user_id,)).fetchall()

OFFER_SELECT = """
SELECT o.offer_id,s.name AS supplier,p.name AS product,o.unit_price,
       o.currency,o.source,o.notes,o.created_at
FROM supplier_offers o
JOIN suppliers s ON (s.user_id,s.supplier_id)=(o.user_id,o.supplier_id)
JOIN products p ON (p.user_id,p.product_id)=(o.user_id,o.product_id)
"""

def offers(user_id, query=""):
    term = "%" + query + "%"
    with connection() as conn:
        return conn.execute(OFFER_SELECT + """
            WHERE o.user_id=%s AND (s.name ILIKE %s OR p.name ILIKE %s)
            ORDER BY o.created_at DESC LIMIT 100""", (user_id,term,term)).fetchall()

def get_offer(user_id, offer_id):
    with connection() as conn:
        return conn.execute(OFFER_SELECT + " WHERE o.user_id=%s AND o.offer_id=%s",
                            (user_id,offer_id)).fetchone()

def purchases(user_id):
    with connection() as conn:
        return conn.execute("""
        SELECT r.request_id, r.offer_id, s.name AS supplier,p.name AS product,
               r.quantity,r.unit_price,r.total,r.currency,r.status,r.created_at
        FROM purchase_requests r
        JOIN supplier_offers o ON (r.user_id,r.offer_id)=(o.user_id,o.offer_id)
        JOIN suppliers s ON (s.user_id,s.supplier_id)=(o.user_id,o.supplier_id)
        JOIN products p ON (p.user_id,p.product_id)=(o.user_id,o.product_id)
        WHERE r.user_id=%s ORDER BY r.created_at DESC LIMIT 100""", (user_id,)).fetchall()

def audit(user_id):
    with connection() as conn:
        return conn.execute("SELECT action,outcome,summary,created_at FROM approvals WHERE user_id=%s ORDER BY created_at DESC LIMIT 100", (user_id,)).fetchall()

def apply_decision(user_id, event_id, action, args, approved):
    """Atomic, replay-safe persistence AFTER the human decision."""
    data = validate(action,args)
    ensure_user(user_id)
    with connection() as conn:
        # This unique row serializes replays of the same interruption.
        created = conn.execute("""
            INSERT INTO approvals(event_id,user_id,action,outcome,summary)
            VALUES (%s,%s,%s,%s,'Processing')
            ON CONFLICT(event_id) DO NOTHING RETURNING event_id
        """, (event_id,user_id,action,"approved" if approved else "rejected")).fetchone()
        if not created:
            previous = conn.execute("SELECT summary FROM approvals WHERE event_id=%s AND user_id=%s", (event_id,user_id)).fetchone()
            if not previous:
                raise ValueError("Approval identifier conflict.")
            return previous["summary"]
        if not approved:
            summary = "Rejected. No offer, purchase request or preference was changed."
        elif action == "propose_offer":
            supplier = conn.execute("""
                INSERT INTO suppliers(user_id,name,name_key) VALUES (%s,%s,%s)
                ON CONFLICT(user_id,name_key) DO UPDATE SET name=EXCLUDED.name
                RETURNING supplier_id""", (user_id,data["supplier"],data["supplier"].casefold())).fetchone()
            product = conn.execute("""
                INSERT INTO products(user_id,name,name_key) VALUES (%s,%s,%s)
                ON CONFLICT(user_id,name_key) DO UPDATE SET name=EXCLUDED.name
                RETURNING product_id""", (user_id,data["product"],data["product"].casefold())).fetchone()
            offer = conn.execute("""
                INSERT INTO supplier_offers(user_id,supplier_id,product_id,unit_price,currency,source,notes)
                VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING offer_id
                """, (user_id,supplier["supplier_id"],product["product_id"],money(data["unit_price"]),
                      data["currency"],data["source"],data["notes"])).fetchone()
            summary = f"Saved offer #{offer['offer_id']} to PostgreSQL."
        elif action == "propose_purchase":
            offer = conn.execute("SELECT unit_price,currency FROM supplier_offers WHERE user_id=%s AND offer_id=%s",
                                 (user_id,data["offer_id"])).fetchone()
            if not offer:
                raise ValueError("Offer not found for this user.")
            req = conn.execute("""
                INSERT INTO purchase_requests(user_id,offer_id,quantity,unit_price,currency)
                VALUES (%s,%s,%s,%s,%s) RETURNING request_id,total
                """, (user_id,data["offer_id"],data["quantity"],offer["unit_price"],offer["currency"])).fetchone()
            summary = f"Internal purchase request #{req['request_id']} approved: {req['total']} {offer['currency']}. No order was sent."
        else:
            conn.execute("""
                INSERT INTO preferences(user_id,preference_key,preference_value)
                VALUES (%s,%s,%s) ON CONFLICT(user_id,preference_key) DO UPDATE
                SET preference_value=EXCLUDED.preference_value,updated_at=now()
                """, (user_id,data["key"],data["value"]))
            summary = "Preference saved to PostgreSQL."
        conn.execute("UPDATE approvals SET summary=%s WHERE event_id=%s", (summary,event_id))
    return summary
