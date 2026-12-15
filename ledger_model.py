"""Finite model of one internal transfer. Amounts are integer minor units."""
from dataclasses import dataclass, replace
from typing import Tuple


@dataclass(frozen=True)
class Request:
    principal: str
    key: str
    source: int
    destination: int
    amount: int


@dataclass(frozen=True)
class State:
    balances: Tuple[int, ...]
    holds: Tuple[int, ...]
    overdrafts: Tuple[int, ...]
    journals: Tuple[Request, ...] = ()
    rejected: Tuple[Request, ...] = ()
    outbox: Tuple[Request, ...] = ()

    def available(self, account):
        return self.balances[account] + self.overdrafts[account] - self.holds[account]


def transfer(state, request, abort=False):
    """One serialized transition after authorization, in one currency."""
    r = request
    for status, records in (("posted", state.journals), ("declined", state.rejected)):
        for old in records:
            if (r.principal, r.key) == (old.principal, old.key):
                return state, status if old == r else "conflict"

    if (type(r.amount) is not int or r.amount <= 0 or r.source == r.destination or
            any(type(i) is not int or not 0 <= i < len(state.balances)
                for i in (r.source, r.destination))):
        raise ValueError("Use different valid accounts and a positive integer amount.")
    if state.available(r.source) < r.amount:
        return replace(state, rejected=state.rejected + (r,)), "declined"

    balances = list(state.balances)
    balances[r.source] -= r.amount
    if abort:  # Staged debit is discarded before either posting is visible.
        return state, "aborted"
    balances[r.destination] += r.amount
    return replace(state, balances=tuple(balances), journals=state.journals + (r,),
                   outbox=state.outbox + (r,)), "posted"


def check(initial, state):
    """Independently reconstruct net postings and reject duplicate results."""
    keys = [(r.principal, r.key) for r in state.journals + state.rejected]
    if len(keys) != len(set(keys)) or state.journals != state.outbox:
        raise ValueError("Each key needs one result and each posting one event.")
    if state.holds != initial.holds or state.overdrafts != initial.overdrafts:
        raise ValueError("A transfer cannot change holds or limits.")
    for i, opening in enumerate(initial.balances):
        debits = sum(r.amount for r in state.journals if r.source == i)
        credits = sum(r.amount for r in state.journals if r.destination == i)
        if state.balances[i] != opening + credits - debits or state.available(i) < 0:
            raise ValueError("The journal, balance or available funds disagree.")
    if sum(state.balances) != sum(initial.balances):
        raise ValueError("Total funds changed.")
