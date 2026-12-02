"""Money rules of a booking, in one place.

Every amount is a whole number of đồng. A booking's position is derived from
its cash book lines (voided lines ignored), never typed in by hand:

  rent_paid      = deposits + rent − refunds          (part of the rental price)
  security_held  = security − security refunds − deductions  (customer's money)
  charges_paid   = charges paid + deductions
"""

from dataclasses import dataclass

IN = {"deposit", "rent", "security", "charge_paid"}
OUT = {"security_refund", "refund"}
NO_CASH = {"deduct"}


@dataclass(frozen=True)
class Position:
    rental_total: int
    security_total: int
    deposit_required: int
    rent_paid: int
    security_held: int
    security_received: int
    charges_total: int
    charges_paid: int
    refunded: int

    @property
    def rent_due(self):
        return max(self.rental_total - self.rent_paid, 0)

    @property
    def rent_after_deposit(self):
        """What is left to pay at pickup once the deposit has been paid."""
        return max(self.rental_total - max(self.rent_paid, self.deposit_required), 0)

    @property
    def deposit_due(self):
        return max(self.deposit_required - self.rent_paid, 0)

    @property
    def charges_due(self):
        return max(self.charges_total - self.charges_paid, 0)

    @property
    def security_due(self):
        """Still to collect at pickup."""
        return max(self.security_total - self.security_received, 0)

    @property
    def settled(self):
        return self.rent_due == 0 and self.charges_due == 0 and self.security_held == 0


def totals(payments):
    sums = {}
    for payment in payments:
        if payment.voided_at is None:
            sums[payment.kind] = sums.get(payment.kind, 0) + payment.amount
    return sums


def position(booking, payments=None, charges=None):
    payments = list(booking.payments.all()) if payments is None else payments
    charges = list(booking.charges.all()) if charges is None else charges
    s = totals(payments)
    return Position(
        rental_total=booking.rental_total,
        security_total=booking.security_total,
        deposit_required=booking.deposit_required,
        rent_paid=s.get("deposit", 0) + s.get("rent", 0) - s.get("refund", 0),
        security_held=s.get("security", 0)
        - s.get("security_refund", 0)
        - s.get("deduct", 0),
        security_received=s.get("security", 0),
        charges_total=sum(c.amount for c in charges),
        charges_paid=s.get("charge_paid", 0) + s.get("deduct", 0),
        refunded=s.get("refund", 0),
    )


def cash_effect(payment):
    """+amount for money in, −amount for money out, 0 for an offset."""
    if payment.voided_at is not None or payment.kind in NO_CASH:
        return 0
    return payment.amount if payment.kind in IN else -payment.amount


def vnd(amount):
    """1.234.567 đ"""
    return f"{int(amount or 0):,}".replace(",", ".") + " đ"
