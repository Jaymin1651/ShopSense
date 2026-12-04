"""Load the demo shop into an empty database when DEMO_DATA=true (public demo deployments only).

    DEMO_DATA=true python -m scripts.demo_bootstrap

Does nothing unless DEMO_DATA is "true", and nothing if the database already has orders, so it is safe to run
on every container start. The demo logins are the same as on a laptop:

    admin    demo.admin@example.com       / DemoAdmin123!
    vendor   vendor1..5@shopsense.example / DemoVendor123!
    customer shopper1..1400@shopsense.example / DemoShopper123!

Never set DEMO_DATA on a deployment with real users: these passwords are public.
"""
import os

from sqlalchemy import func, select

from app.database import SessionLocal
from app.models import Order


def main() -> None:
    if os.getenv('DEMO_DATA', '').lower() != 'true':
        return
    with SessionLocal() as db:
        if db.scalar(select(func.count(Order.id))):
            print('demo_bootstrap: database already has orders; nothing to do', flush=True)
            return
    print('demo_bootstrap: loading demo data (a few minutes on a small server) ...', flush=True)
    from scripts import seed_milestone2
    seed_milestone2.main()
    print('demo_bootstrap: done', flush=True)


if __name__ == '__main__':
    main()
