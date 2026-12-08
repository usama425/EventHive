"""The arithmetic and rules behind EventHive, kept free of Frappe so it can be tested on its own:
order pricing with discount codes and tax, refund policies, ticket codes with a check character,
availability, the check-in decision, agenda clashes, proposal ranking, Net Promoter Score,
iCalendar files and waitlist offers."""

import math
import re
import secrets
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

# ---------------------------------------------------------------- money


def money(value) -> float:
	"""Round half up to cents (Python's round() would turn 0.125 into 0.12)."""
	return float(Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def parse_days(text) -> list[int]:
	"""'7, 1' -> [7, 1]: the days before something when a reminder goes out, largest first."""
	days = set()
	for part in re.split(r"[,\s;]+", str(text or "")):
		if part.strip().isdigit():
			days.add(int(part))
	return sorted(days, reverse=True)


# ---------------------------------------------------------------- ticket codes
# Crockford's base 32: no I, L, O or U, so a code read aloud or typed from a printout is unambiguous.
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_LOOKALIKES = {"O": "0", "I": "1", "L": "1"}
CODE_LENGTH = 8  # seven random characters and a check character


def _luhn_sum(chars: str, double_first: bool) -> int:
	n, total, double = len(ALPHABET), 0, double_first
	for ch in reversed(chars):
		addend = ALPHABET.index(ch) * (2 if double else 1)
		total += addend // n + addend % n
		double = not double
	return total


def check_character(body: str) -> str:
	"""Luhn mod 32: catches every single mistyped character and almost every swap of two neighbours."""
	n = len(ALPHABET)
	return ALPHABET[(n - _luhn_sum(body, True) % n) % n]


def new_code_body(random_part: str | None = None) -> str:
	random_part = random_part or "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH - 1))
	return random_part + check_character(random_part)


def format_code(prefix: str, body: str) -> str:
	prefix = re.sub(r"[^A-Z0-9]", "", (prefix or "").upper())
	core = f"{body[:4]}-{body[4:]}"
	return f"{prefix}-{core}" if prefix else core


def code_body(text) -> str | None:
	"""The eight characters that identify a ticket, from whatever was scanned or typed: any prefix,
	hyphens, spaces and lower case are ignored, and O / I / L are read as 0 / 1 / 1."""
	cleaned = "".join(_LOOKALIKES.get(ch, ch) for ch in str(text or "").upper() if ch.isalnum())
	if len(cleaned) < CODE_LENGTH:
		return None
	body = cleaned[-CODE_LENGTH:]
	if any(ch not in ALPHABET for ch in body):
		return None
	return body


def is_valid_code(text) -> bool:
	body = code_body(text)
	return bool(body) and _luhn_sum(body, False) % len(ALPHABET) == 0


def new_key(length: int = 32) -> str:
	"""A secret for links that open a booking or a ticket without logging in."""
	return secrets.token_urlsafe(length)[:length]


# ---------------------------------------------------------------- pricing


def price_order(lines: list[dict], discount: dict | None, tax_rate: float, prices_include_tax: bool) -> dict:
	"""Price an order.

	``lines``: one dict per ticket with ``price`` and ``eligible`` (whether the discount code covers its
	ticket type). ``discount``: ``type`` (Percentage / Amount per Ticket / Unlock Only), ``percentage``,
	``amount``, ``min_tickets`` and ``uses_left`` (None = unlimited). The discount goes to the most
	expensive eligible tickets first, as many as the code has uses left.

	Returns the lines with ``discount`` and ``amount``, and the order totals.
	"""
	priced = [{"price": money(line.get("price")), "discount": 0.0, "amount": 0.0} for line in lines]
	note = None
	discounted = 0
	kind = (discount or {}).get("type")
	if kind in ("Percentage", "Amount per Ticket"):
		eligible = [i for i, line in enumerate(lines) if line.get("eligible")]
		needed = max(1, int(discount.get("min_tickets") or 1))
		if len(eligible) < needed:
			note = ("min_tickets", needed)
		else:
			order = sorted(
				(i for i in eligible if priced[i]["price"] > 0), key=lambda i: (-priced[i]["price"], i)
			)
			uses_left = discount.get("uses_left")
			if uses_left is not None:
				order = order[: max(0, int(uses_left))]
				if not order and eligible:
					note = ("used_up", 0)
			for i in order:
				price = priced[i]["price"]
				if kind == "Percentage":
					cut = money(price * min(100.0, max(0.0, float(discount.get("percentage") or 0))) / 100)
				else:
					cut = money(min(price, max(0.0, float(discount.get("amount") or 0))))
				priced[i]["discount"] = cut
				discounted += 1 if cut else 0
	for line in priced:
		line["amount"] = money(line["price"] - line["discount"])

	subtotal = money(sum(line["price"] for line in priced))
	discount_amount = money(sum(line["discount"] for line in priced))
	net_total = money(subtotal - discount_amount)
	rate = max(0.0, float(tax_rate or 0))
	if prices_include_tax:
		tax = money(net_total - net_total / (1 + rate / 100)) if rate else 0.0
		grand_total = net_total
	else:
		tax = money(net_total * rate / 100)
		grand_total = money(net_total + tax)
	return {
		"lines": priced,
		"subtotal": subtotal,
		"discount_amount": discount_amount,
		"net_total": net_total,
		"tax_amount": tax,
		"grand_total": grand_total,
		"discounted_tickets": discounted,
		"note": note,
	}


def tax_on(amount: float, tax_rate: float) -> float:
	"""Tax added on top of a net amount (sponsorships are always priced before tax)."""
	return money(max(0.0, float(amount or 0)) * max(0.0, float(tax_rate or 0)) / 100)


# ---------------------------------------------------------------- payments and refunds


def payment_status(grand_total: float, paid: float, refunded: float) -> str:
	grand_total, paid, refunded = money(grand_total), money(paid), money(refunded)
	if refunded > 0:
		return "Refunded" if refunded >= paid else "Partly Refunded"
	if grand_total <= 0:
		return "Not Required"
	if paid <= 0:
		return "Unpaid"
	return "Paid" if paid >= grand_total else "Partly Paid"


def outstanding(grand_total: float, paid: float, refunded: float) -> float:
	return money(max(0.0, money(grand_total) - (money(paid) - money(refunded))))


def refund_percent(
	event_start: datetime, when: datetime, full_days: int, partial_days: int, partial_percent: float
) -> tuple[float, str]:
	"""How much of the price comes back when a booking is cancelled ``when``.

	Full refund until ``full_days`` before the start, ``partial_percent`` until ``partial_days`` before,
	nothing after that or once the event has started. 0 days = until the event starts."""
	days_before = (event_start - when).total_seconds() / 86400
	if days_before < 0:
		return 0.0, "started"
	if days_before >= max(0, int(full_days or 0)):
		return 100.0, "full"
	if partial_percent and days_before >= max(0, int(partial_days or 0)):
		return min(100.0, max(0.0, float(partial_percent))), "partial"
	return 0.0, "none"


def refund_amount(paid_net: float, percent: float, fee_per_ticket: float, tickets: int) -> float:
	"""The refund owed: the policy's share of what was paid, less the processing fee per ticket."""
	paid_net = money(paid_net)
	if paid_net <= 0 or percent <= 0:
		return 0.0
	value = paid_net * percent / 100 - max(0.0, float(fee_per_ticket or 0)) * max(0, int(tickets or 0))
	return money(min(paid_net, max(0.0, value)))


# ---------------------------------------------------------------- availability


def remaining(limit: int, sold: int, held: int) -> int | None:
	"""Tickets left under a limit; None when there is no limit (0)."""
	if not limit or int(limit) <= 0:
		return None
	return max(0, int(limit) - int(sold or 0) - int(held or 0))


def tightest(*values: int | None) -> int | None:
	"""The smallest of several limits, ignoring the ones that are unlimited (None)."""
	finite = [int(v) for v in values if v is not None]
	return min(finite) if finite else None


def project_sellout(daily_sales: list[int], left: int | None, window: int = 14) -> int | None:
	"""Days until sold out at the recent pace (average of the last ``window`` days); None if unknowable."""
	if left is None or left <= 0:
		return None if left is None else 0
	recent = list(daily_sales or [])[-window:]
	if not recent:
		return None
	pace = sum(recent) / len(recent)
	if pace <= 0:
		return None
	return math.ceil(left / pace)


def pick_offers(entries: list[dict], type_left: dict, event_left: int | None) -> list[tuple[str, str]]:
	"""Which waitlist entries to offer tickets to, in the order they joined.

	``entries``: dicts with ``name``, ``quantity`` and ``ticket_type`` (None = any ticket).
	``type_left``: tickets left per ticket type on sale (None = unlimited), in order of preference.
	An entry that wants more than is left is skipped, so the people behind it still get a chance.
	Returns (entry, ticket type offered) pairs.
	"""
	left = dict(type_left)
	event_room = event_left
	offers = []
	for entry in entries:
		wanted = max(1, int(entry.get("quantity") or 1))
		if event_room is not None and wanted > event_room:
			continue
		ticket_type = entry.get("ticket_type")
		if ticket_type:
			if ticket_type not in left:
				continue
			room = left[ticket_type]
			if room is not None and wanted > room:
				continue
			chosen = ticket_type
		else:
			chosen = next((k for k, v in left.items() if v is None or v >= wanted), None)
			if chosen is None:
				continue
		if left[chosen] is not None:
			left[chosen] -= wanted
		if event_room is not None:
			event_room -= wanted
		offers.append((entry["name"], chosen))
	return offers


# ---------------------------------------------------------------- check-in


def checkin_window(starts_on: datetime, ends_on: datetime, opens_minutes: int) -> tuple[datetime, datetime]:
	return starts_on - timedelta(minutes=max(0, int(opens_minutes or 0))), ends_on


def checkin_decision(
	*,
	ticket_status: str,
	booking_status: str | None,
	event_status: str,
	now: datetime,
	opens_at: datetime,
	ends_at: datetime,
	valid_days: list[date],
	last_admitted: datetime | None,
	allow_reentry: bool,
) -> tuple[str, str]:
	"""Let a ticket in or not: (Admitted / Re-entry / Rejected, reason code).

	Reason codes: ok, reentry, cancelled, not_confirmed, event_cancelled, too_early, ended, wrong_day,
	already_in."""
	if ticket_status != "Valid":
		return "Rejected", "cancelled"
	if booking_status and booking_status != "Confirmed":
		return "Rejected", "not_confirmed"
	if event_status == "Cancelled":
		return "Rejected", "event_cancelled"
	if now < opens_at:
		return "Rejected", "too_early"
	if now > ends_at:
		return "Rejected", "ended"
	if valid_days and now.date() not in set(valid_days):
		return "Rejected", "wrong_day"
	if last_admitted and last_admitted.date() == now.date():
		return ("Re-entry", "reentry") if allow_reentry else ("Rejected", "already_in")
	return "Admitted", "ok"


# ---------------------------------------------------------------- agenda


def to_minutes(value) -> int | None:
	"""Minutes after midnight from a Time value: '09:30:00', a time or a timedelta (as the database gives)."""
	if value in (None, ""):
		return None
	if isinstance(value, timedelta):
		return int(value.total_seconds() // 60)
	if isinstance(value, time):
		return value.hour * 60 + value.minute
	parts = str(value).split(":")
	return int(parts[0]) * 60 + (int(parts[1]) if len(parts) > 1 else 0)


def minutes_to_time(minutes: int) -> str:
	minutes = max(0, min(int(minutes), 24 * 60 - 1))
	return f"{minutes // 60:02d}:{minutes % 60:02d}:00"


def overlaps(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
	"""Back-to-back sessions (one ends at 10:00, the next starts at 10:00) do not overlap."""
	return a_start < b_end and b_start < a_end


def find_clashes(sessions: list[dict]) -> list[dict]:
	"""Room double-bookings and speakers in two places at once.

	``sessions``: dicts with ``name``, ``date``, ``start``, ``end`` (minutes), ``room`` and ``speakers``.
	Returns dicts with ``kind`` (room / speaker), ``a``, ``b`` and ``what`` (the room or speaker)."""
	clashes = []
	by_day: dict = {}
	for session in sessions:
		if session.get("date") and session.get("start") is not None and session.get("end") is not None:
			by_day.setdefault(session["date"], []).append(session)
	for day in sorted(by_day, key=str):
		items = sorted(by_day[day], key=lambda s: (s["start"], s["name"]))
		for i, a in enumerate(items):
			for b in items[i + 1 :]:
				if b["start"] >= a["end"]:
					break
				if not overlaps(a["start"], a["end"], b["start"], b["end"]):
					continue
				if a.get("room") and a.get("room") == b.get("room"):
					clashes.append({"kind": "room", "a": a["name"], "b": b["name"], "what": a["room"]})
				clashes.extend(
					{"kind": "speaker", "a": a["name"], "b": b["name"], "what": speaker}
					for speaker in sorted(set(a.get("speakers") or []) & set(b.get("speakers") or []))
				)
	return clashes


def agenda_bounds(
	sessions: list[dict], default_start: int = 9 * 60, default_end: int = 18 * 60
) -> tuple[int, int]:
	"""The hours the agenda grid should show: the day's sessions rounded out to whole hours."""
	starts = [s["start"] for s in sessions if s.get("start") is not None]
	ends = [s["end"] for s in sessions if s.get("end") is not None]
	start = min([default_start, *starts])
	end = max([default_end, *ends])
	return (start // 60) * 60, min(24 * 60, math.ceil(end / 60) * 60)


# ---------------------------------------------------------------- reviews and feedback


def weighted_score(scores: list[float], prior_mean: float, prior_weight: int) -> float | None:
	"""Bayesian average: with few reviews a proposal's score is pulled towards the mean of all proposals,
	so one enthusiastic 5 does not outrank three solid 4s."""
	scores = [float(s) for s in scores if s]
	if not scores:
		return None
	weight = max(0, int(prior_weight or 0))
	return round((weight * float(prior_mean or 0) + sum(scores)) / (weight + len(scores)), 2)


def net_promoter_score(scores: list[int]) -> float | None:
	"""% promoters (9-10) minus % detractors (0-6), from -100 to 100."""
	values = [int(s) for s in scores if s is not None and str(s) != ""]
	if not values:
		return None
	promoters = sum(1 for s in values if s >= 9)
	detractors = sum(1 for s in values if s <= 6)
	return round((promoters - detractors) * 100 / len(values), 1)


# ---------------------------------------------------------------- registration questions


def question_key(label: str, taken: set) -> str:
	base = "q_" + (re.sub(r"[^a-z0-9]+", "_", (label or "").lower()).strip("_")[:30] or "question")
	key, n = base, 2
	while key in taken:
		key, n = f"{base}_{n}", n + 1
	return key


def answer_problems(questions: list[dict], answers: dict) -> list[tuple[str, str]]:
	"""(question, problem) for each unanswered required question or answer of the wrong kind.

	``questions``: dicts with ``key``, ``label``, ``question_type``, ``options`` and ``reqd``."""
	problems = []
	answers = answers or {}
	for q in questions:
		value = answers.get(q["key"])
		empty = value in (None, "", [], 0, "0") if q["question_type"] == "Check" else value in (None, "", [])
		if empty:
			if q.get("reqd"):
				problems.append((q["label"], "required"))
			continue
		if q["question_type"] == "Select":
			choices = [c.strip() for c in (q.get("options") or "").splitlines() if c.strip()]
			if choices and str(value) not in choices:
				problems.append((q["label"], "choice"))
		elif q["question_type"] == "Number":
			try:
				float(value)
			except (TypeError, ValueError):
				problems.append((q["label"], "number"))
		elif q["question_type"] == "Date":
			try:
				date.fromisoformat(str(value))
			except ValueError:
				problems.append((q["label"], "date"))
	return problems


def split_name(full_name: str) -> tuple[str, str]:
	parts = (full_name or "").strip().split()
	if not parts:
		return "", ""
	return parts[0], " ".join(parts[1:])


# ---------------------------------------------------------------- iCalendar


def _ics_escape(text) -> str:
	return (
		str(text or "")
		.replace("\\", "\\\\")
		.replace(";", "\\;")
		.replace(",", "\\,")
		.replace("\r\n", "\\n")
		.replace("\n", "\\n")
	)


def _fold(line: str) -> list[str]:
	"""RFC 5545: lines longer than 75 octets continue on the next line after a space."""
	out, current, size = [], "", 0
	for ch in line:
		width = len(ch.encode("utf-8"))
		limit = 75 if not out else 74
		if size + width > limit:
			out.append(current)
			current, size = "", 0
		current += ch
		size += width
	out.append(current)
	return [out[0]] + [" " + part for part in out[1:]]


def _utc(value: datetime, tz_name: str | None) -> str:
	if value.tzinfo is None:
		try:
			from zoneinfo import ZoneInfo

			value = value.replace(tzinfo=ZoneInfo(tz_name)) if tz_name else value.replace(tzinfo=timezone.utc)
		except Exception:
			value = value.replace(tzinfo=timezone.utc)
	return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def ics_calendar(items: list[dict], tz_name: str | None, stamp: datetime, name: str = "EventHive") -> str:
	"""An .ics file. ``items``: dicts with ``uid``, ``start``, ``end`` (datetimes in ``tz_name``),
	``summary`` and optionally ``description``, ``location`` and ``url``."""
	lines = [
		"BEGIN:VCALENDAR",
		"VERSION:2.0",
		f"PRODID:-//{_ics_escape(name)}//EventHive//EN",
		"CALSCALE:GREGORIAN",
		"METHOD:PUBLISH",
		f"X-WR-CALNAME:{_ics_escape(name)}",
	]
	for item in items:
		lines += [
			"BEGIN:VEVENT",
			f"UID:{item['uid']}",
			f"DTSTAMP:{_utc(stamp, tz_name)}",
			f"DTSTART:{_utc(item['start'], tz_name)}",
			f"DTEND:{_utc(item['end'], tz_name)}",
			f"SUMMARY:{_ics_escape(item['summary'])}",
		]
		for key, prop in (("description", "DESCRIPTION"), ("location", "LOCATION")):
			if item.get(key):
				lines.append(f"{prop}:{_ics_escape(item[key])}")
		if item.get("url"):
			lines.append(f"URL:{item['url']}")
		lines.append("END:VEVENT")
	lines.append("END:VCALENDAR")
	return "\r\n".join(part for line in lines for part in _fold(line)) + "\r\n"
