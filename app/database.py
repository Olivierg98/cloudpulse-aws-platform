import json
import logging
import threading
import time

import boto3
import psycopg
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger(__name__)


class DatabaseProbe:
    def __init__(self):
        self._lock = threading.Lock()
        self._key = None
        self._secret = None
        self._secret_until = 0
        self._result_until = 0
        self._reachable = False

    def check(self, secret_arn, region):
        with self._lock:
            key = (secret_arn, region)

            if key != self._key:
                self._key = key
                self._secret = None
                self._secret_until = 0
                self._result_until = 0

            now = time.monotonic()

            if now < self._result_until:
                return self._reachable

            try:
                if self._secret is None or now >= self._secret_until:
                    client = boto3.client(
                        "secretsmanager",
                        region_name=region,
                        config=Config(
                            connect_timeout=2,
                            read_timeout=3,
                            retries={"total_max_attempts": 2},
                        ),
                    )
                    self._secret = json.loads(
                        client.get_secret_value(
                            SecretId=secret_arn
                        )["SecretString"]
                    )
                    self._secret_until = time.monotonic() + 300

                secret = self._secret

                with psycopg.connect(
                    host=secret["host"],
                    port=secret["port"],
                    dbname=secret["dbname"],
                    user=secret["username"],
                    password=secret["password"],
                    connect_timeout=3,
                    options="-c statement_timeout=3000",
                ) as connection:
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT 1")
                        self._reachable = cursor.fetchone() == (1,)

            except (BotoCoreError, ClientError, psycopg.Error,
                    KeyError, TypeError, ValueError):
                logger.warning("Database connectivity check failed")
                self._secret = None
                self._secret_until = 0
                self._reachable = False

            self._result_until = time.monotonic() + (
                30 if self._reachable else 5
            )

            return self._reachable
