from dataclasses import replace
from itertools import permutations, product
import unittest

from ledger_model import Request, State, check, transfer

START = State((100, 0, 0), (30, 0, 0), (10, 0, 0))
ORDER = Request("A", "1", 0, 1, 80)


class TransferChecks(unittest.TestCase):
    def test_boundary_retry_and_conflict(self):
        posted, result = transfer(START, ORDER)
        self.assertEqual(result, "posted")
        self.assertEqual(posted.balances, (20, 80, 0))
        self.assertEqual(posted.available(0), 0)
        self.assertEqual(transfer(posted, ORDER), (posted, result))
        for changed in (replace(ORDER, amount=1), replace(ORDER, destination=2)):
            self.assertEqual(transfer(posted, changed), (posted, "conflict"))
        other = replace(ORDER, principal="B", source=1, destination=2)
        final, result = transfer(posted, other)
        self.assertEqual(result, "posted")
        check(START, final)

    def test_abort_then_retry(self):
        self.assertEqual(transfer(START, ORDER, abort=True), (START, "aborted"))
        self.assertEqual(transfer(START, ORDER)[1], "posted")

    def test_decline_survives_new_deposit(self):
        start = replace(START, balances=(100, 10, 0))
        request = replace(ORDER, amount=81)
        state, answer = transfer(start, request)
        self.assertEqual(answer, "declined")
        state, _ = transfer(state, Request("B", "2", 1, 0, 10))
        self.assertEqual(transfer(state, request), (state, "declined"))
        check(start, state)

    def test_serial_orders_with_retries(self):
        # Distinct arrangements of AABB cover both orders and both retries.
        for a, b in product((1, 40, 41, 80, 81), repeat=2):
            first = replace(ORDER, amount=a)
            second = replace(ORDER, key="2", destination=2, amount=b)
            for order in set(permutations([first, first, second, second])):
                state = START
                for req in order:
                    state, _ = transfer(state, req)
                    check(START, state)
                expected = 2 if a + b <= 80 else int(min(a, b) <= 80)
                self.assertEqual(len(state.journals), expected)

    def test_bad_inputs_and_corrupted_states(self):
        for value in (0, -1, True, 1.1):
            with self.assertRaises(ValueError):
                transfer(START, replace(ORDER, amount=value))
        posted, _ = transfer(START, ORDER)
        for bad in [replace(posted, outbox=()), replace(posted, balances=(19, 81, 0)),
                    replace(posted, rejected=(ORDER,))]:
            with self.assertRaises(ValueError):
                check(START, bad)
