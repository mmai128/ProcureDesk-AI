"""Read-only summary queries for the ProcureDesk dashboard."""
import db

def summary(user_id):
    """Count all saved business records (not just the most recent 100)."""
    with db.connection() as conn:
        counts = conn.execute("""
            SELECT
                (SELECT COUNT(*) FROM suppliers WHERE user_id=%s) AS suppliers,
                (SELECT COUNT(*) FROM products WHERE user_id=%s) AS products,
                (SELECT COUNT(*) FROM supplier_offers WHERE user_id=%s) AS offers,
                (SELECT COUNT(*) FROM purchase_requests WHERE user_id=%s) AS requests
        """, (user_id, user_id, user_id, user_id)).fetchone()
        totals = conn.execute("""
            SELECT currency, COUNT(*) AS requests, COALESCE(SUM(total),0) AS total
            FROM purchase_requests
            WHERE user_id=%s AND status='approved_internal'
            GROUP BY currency ORDER BY currency
        """, (user_id,)).fetchall()
    return counts, totals
