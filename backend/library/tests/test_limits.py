from django.db import connection
from django.test.utils import CaptureQueriesContext

from ..limits import lock_users
from .base import BaseTests


class LockUsersTests(BaseTests):
    def test_locks_the_rows_in_the_order_of_their_ids(self):
        with CaptureQueriesContext(connection) as queries:
            lock_users(self.bob, self.alice, self.bob)
        self.assertEqual(len(queries), 1)
        sql = queries[0]["sql"]
        self.assertTrue(sql.endswith("ORDER BY 1 ASC FOR UPDATE"), sql)  # column 1 is the id
        self.assertIn(f"IN ({self.alice.pk}, {self.bob.pk})", sql)
