"""Load test for ShopSense (Milestone 4, plan step 11).

Run against a running API with demo data loaded:

    locust -f locustfile.py --host http://localhost:8000
    # open http://localhost:8089, e.g. Users 500, Spawn rate 25

Headless (used by scripts/evaluate_milestone4.py):

    locust -f locustfile.py --host http://localhost:8000 --headless -u 500 -r 25 -t 2m --csv reports/load/run

Each simulated person signs in once, then clicks through the pages they would
use, pausing 3-10 s between clicks as a person reading a dashboard does.
The mix is 20% admins, 40% vendors and 40% shoppers; shoppers also place
orders, so the data keeps changing during the test.
"""
import itertools
import os
import random

from locust import HttpUser, between, events, task

PASSWORD = {'admin': 'DemoAdmin123!', 'vendor': 'DemoVendor123!', 'customer': 'DemoShopper123!'}
VENDORS = int(os.getenv('LOAD_VENDORS', '5'))
SHOPPERS = int(os.getenv('LOAD_SHOPPERS', '2000'))
_shopper_ids = itertools.count(1)
RAW_PATH = os.getenv('LOCUST_RAW')  # optional: write every response time here for exact percentiles
_raw = []


@events.request.add_listener
def _record(request_type, name, response_time, exception, **_):
    if RAW_PATH:
        _raw.append((name, round(response_time, 1), 0 if exception is None else 1))


@events.reset_stats.add_listener
def _reset(**_):
    _raw.clear()  # with --reset-stats, keep only steady-state requests


@events.quitting.add_listener
def _write(**_):
    if RAW_PATH:
        with open(RAW_PATH, 'w') as fh:
            fh.write('name,ms,failed\n')
            fh.writelines(f'{n},{ms},{f}\n' for n, ms, f in _raw)


class SignedIn(HttpUser):
    abstract = True
    wait_time = between(3, 10)
    email = ''
    role = 'admin'

    def on_start(self):
        r = self.client.post('/api/auth/login', json={'email': self.email, 'password': PASSWORD[self.role]},
                             name='POST /api/auth/login')
        token = r.json().get('access_token') if r.ok else None
        self.client.headers['Authorization'] = f'Bearer {token}'

    def get(self, path, name=None):
        self.client.get(path, name=name or path)


class Admin(SignedIn):
    weight = 2
    role = 'admin'
    email = 'demo.admin@example.com'

    @task(4)
    def executive(self):
        self.get('/api/executive')

    @task(4)
    def live(self):
        self.get('/api/live/kpis')

    @task(2)
    def status(self):
        self.get('/api/system-status')

    @task(2)
    def revenue(self):
        self.get('/api/revenue/overview')

    @task(1)
    def benchmark(self):
        self.get('/api/revenue/benchmark')

    @task(1)
    def customers(self):
        self.get('/api/customer-intelligence/overview')

    @task(1)
    def inventory(self):
        self.get('/api/inventory/alerts')

    @task(1)
    def models(self):
        self.get('/api/monitoring/models')


class Vendor(SignedIn):
    weight = 4
    role = 'vendor'

    def on_start(self):
        self.email = f'vendor{random.randint(1, VENDORS)}@shopsense.example'
        super().on_start()
        mine = self.client.get('/api/products/mine', name='/api/products/mine')
        self.products = [p['id'] for p in mine.json()] if mine.ok else []

    @task(4)
    def live(self):
        self.get('/api/live/kpis')

    @task(3)
    def executive(self):
        self.get('/api/executive')

    @task(2)
    def benchmark(self):
        self.get('/api/revenue/benchmark')

    @task(2)
    def reorder(self):
        self.get('/api/inventory/replenishment')

    @task(2)
    def status(self):
        self.get('/api/inventory/status')

    @task(2)
    def forecast(self):
        if self.products:
            self.get(f'/api/forecast/{random.choice(self.products)}', name='/api/forecast/{product_id}')


class Shopper(SignedIn):
    weight = 4
    role = 'customer'

    def on_start(self):
        self.email = f'shopper{next(_shopper_ids) % SHOPPERS + 1}@shopsense.example'
        super().on_start()
        catalogue = self.client.get('/api/products', name='/api/products')
        self.products = [p['id'] for p in catalogue.json() if p['quantity'] > 50] if catalogue.ok else []

    @task(5)
    def picks(self):
        self.get('/api/recommendations/me')

    @task(3)
    def browse(self):
        self.get('/api/products')

    @task(2)
    def orders(self):
        self.get('/api/orders')

    @task(1)
    def buy(self):
        if self.products:
            self.client.post('/api/orders', json={'items': [{'product_id': random.choice(self.products), 'quantity': 1}]},
                             name='POST /api/orders')
