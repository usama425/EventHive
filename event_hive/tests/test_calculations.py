"""Pure-logic tests: no database needed."""

from datetime import date, datetime, time, timedelta

try:
	from frappe.tests import UnitTestCase
except ImportError:  # Frappe 15
	from frappe.tests.utils import FrappeTestCase as UnitTestCase

from event_hive.utils.calculations import (
	ALPHABET,
	agenda_bounds,
	answer_problems,
	check_character,
	checkin_decision,
	checkin_window,
	code_body,
	find_clashes,
	format_code,
	ics_calendar,
	is_valid_code,
	minutes_to_time,
	money,
	net_promoter_score,
	new_code_body,
	new_key,
	outstanding,
	overlaps,
	parse_days,
	payment_status,
	pick_offers,
	price_order,
	project_sellout,
	question_key,
	refund_amount,
	refund_percent,
	remaining,
	split_name,
	tax_on,
	tightest,
	to_minutes,
	weighted_score,
)


class TestMoneyAndLists(UnitTestCase):
	def test_money_rounds_half_up(self):
		self.assertEqual(money(0.125), 0.13)
		self.assertEqual(money(2.675), 2.68)
		self.assertEqual(money(None), 0.0)

	def test_parse_days(self):
		self.assertEqual(parse_days("7, 1"), [7, 1])
		self.assertEqual(parse_days("1;14 7 7"), [14, 7, 1])
		self.assertEqual(parse_days(""), [])


class TestTicketCodes(UnitTestCase):
	def test_new_codes_are_valid_and_formatted(self):
		for _i in range(200):
			body = new_code_body()
			self.assertEqual(len(body), 8)
			self.assertTrue(is_valid_code(body))
			code = format_code("eh", body)
			self.assertTrue(code.startswith("EH-") and code.count("-") == 2)
			self.assertEqual(code_body(code), body)

	def test_every_single_typo_is_caught(self):
		body = new_code_body("7KQ2M9X")
		for position in range(8):
			for char in ALPHABET:
				if char != body[position]:
					typo = body[:position] + char + body[position + 1 :]
					self.assertFalse(is_valid_code(typo), typo)

	def test_reading_a_code_forgives_case_spaces_and_lookalikes(self):
		body = new_code_body("0011K2M")
		self.assertEqual(body, "0011K2M" + check_character("0011K2M"))
		self.assertTrue(is_valid_code("eh-" + body[:4].lower() + " " + body[4:].lower()))
		# O is read as 0 and L as 1, so a code copied from a printout still works
		self.assertEqual(code_body("EH-OO1L-" + body[4:]), body)

	def test_rejects_rubbish(self):
		self.assertIsNone(code_body("hello"))
		self.assertIsNone(code_body("EH-UUUU-UUUU"))  # U is not in the alphabet
		self.assertFalse(is_valid_code(""))


class TestPricing(UnitTestCase):
	def lines(self, *prices, eligible=True):
		return [{"price": p, "eligible": eligible} for p in prices]

	def test_percentage_goes_to_the_dearest_tickets_first(self):
		r = price_order(
			self.lines(100, 50, 0),
			{"type": "Percentage", "percentage": 10, "min_tickets": 1, "uses_left": 1},
			0,
			False,
		)
		self.assertEqual([line["discount"] for line in r["lines"]], [10.0, 0.0, 0.0])
		self.assertEqual((r["subtotal"], r["discount_amount"], r["grand_total"]), (150.0, 10.0, 140.0))

	def test_group_discount_needs_enough_tickets(self):
		code = {"type": "Percentage", "percentage": 15, "min_tickets": 5, "uses_left": None}
		r = price_order(self.lines(100, 100, 100, 100), code, 0, False)
		self.assertEqual(r["discount_amount"], 0.0)
		self.assertEqual(r["note"], ("min_tickets", 5))
		r = price_order(self.lines(100, 100, 100, 100, 100), code, 0, False)
		self.assertEqual(r["discount_amount"], 75.0)

	def test_amount_off_never_goes_below_zero(self):
		r = price_order(
			self.lines(30, 80),
			{"type": "Amount per Ticket", "amount": 50, "min_tickets": 1, "uses_left": None},
			0,
			False,
		)
		self.assertEqual([line["amount"] for line in r["lines"]], [0.0, 30.0])

	def test_used_up_code(self):
		r = price_order(
			self.lines(100),
			{"type": "Percentage", "percentage": 10, "min_tickets": 1, "uses_left": 0},
			0,
			False,
		)
		self.assertEqual(r["discount_amount"], 0.0)
		self.assertEqual(r["note"], ("used_up", 0))

	def test_only_eligible_ticket_types_get_the_discount(self):
		lines = [{"price": 100, "eligible": False}, {"price": 60, "eligible": True}]
		r = price_order(
			lines, {"type": "Percentage", "percentage": 50, "min_tickets": 1, "uses_left": None}, 0, False
		)
		self.assertEqual([line["discount"] for line in r["lines"]], [0.0, 30.0])

	def test_tax_added_or_included(self):
		added = price_order(self.lines(100), None, 20, False)
		self.assertEqual((added["tax_amount"], added["grand_total"]), (20.0, 120.0))
		included = price_order(self.lines(120), None, 20, True)
		self.assertEqual((included["tax_amount"], included["grand_total"]), (20.0, 120.0))
		self.assertEqual(tax_on(1000, 7.5), 75.0)


class TestPaymentsAndRefunds(UnitTestCase):
	def test_payment_status(self):
		self.assertEqual(payment_status(0, 0, 0), "Not Required")
		self.assertEqual(payment_status(100, 0, 0), "Unpaid")
		self.assertEqual(payment_status(100, 40, 0), "Partly Paid")
		self.assertEqual(payment_status(100, 100, 0), "Paid")
		self.assertEqual(payment_status(100, 100, 30), "Partly Refunded")
		self.assertEqual(payment_status(100, 100, 100), "Refunded")
		self.assertEqual(outstanding(100, 100, 30), 30.0)

	def test_refund_tiers(self):
		start = datetime(2026, 12, 20, 9)
		self.assertEqual(refund_percent(start, datetime(2026, 12, 1), 14, 3, 50), (100.0, "full"))
		self.assertEqual(refund_percent(start, datetime(2026, 12, 15), 14, 3, 50), (50.0, "partial"))
		self.assertEqual(refund_percent(start, datetime(2026, 12, 19), 14, 3, 50), (0.0, "none"))
		self.assertEqual(refund_percent(start, datetime(2026, 12, 20, 10), 14, 3, 50), (0.0, "started"))
		self.assertEqual(refund_percent(start, datetime(2026, 12, 20, 8), 0, 0, 0), (100.0, "full"))

	def test_refund_amount_keeps_the_fee_and_stays_in_bounds(self):
		self.assertEqual(refund_amount(200, 50, 5, 2), 90.0)
		self.assertEqual(refund_amount(200, 100, 0, 2), 200.0)
		self.assertEqual(refund_amount(10, 100, 20, 1), 0.0)
		self.assertEqual(refund_amount(0, 100, 0, 1), 0.0)


class TestAvailability(UnitTestCase):
	def test_remaining_and_tightest(self):
		self.assertIsNone(remaining(0, 10, 5))
		self.assertEqual(remaining(20, 12, 5), 3)
		self.assertEqual(remaining(20, 19, 5), 0)
		self.assertEqual(tightest(None, 7, 3), 3)
		self.assertIsNone(tightest(None, None))

	def test_sellout_projection(self):
		self.assertEqual(project_sellout([10] * 14, 100), 10)
		self.assertIsNone(project_sellout([0, 0, 0], 50))
		self.assertEqual(project_sellout([5], 0), 0)
		self.assertIsNone(project_sellout([5], None))

	def test_waitlist_offers_skip_requests_that_do_not_fit(self):
		entries = [
			{"name": "W1", "quantity": 3, "ticket_type": "A"},
			{"name": "W2", "quantity": 1, "ticket_type": "A"},
			{"name": "W3", "quantity": 2, "ticket_type": None},
			{"name": "W4", "quantity": 1, "ticket_type": "A"},
		]
		self.assertEqual(
			pick_offers(entries, {"A": 2, "B": None}, 4), [("W2", "A"), ("W3", "B"), ("W4", "A")]
		)
		self.assertEqual(pick_offers(entries, {"A": 2}, 1), [("W2", "A")])


class TestCheckIn(UnitTestCase):
	def decide(self, **over):
		args = {
			"ticket_status": "Valid",
			"booking_status": "Confirmed",
			"event_status": "Live",
			"now": datetime(2026, 12, 20, 9, 30),
			"opens_at": datetime(2026, 12, 20, 7),
			"ends_at": datetime(2026, 12, 21, 18),
			"valid_days": [],
			"last_admitted": None,
			"allow_reentry": True,
		}
		args.update(over)
		return checkin_decision(**args)

	def test_every_rule(self):
		self.assertEqual(self.decide(), ("Admitted", "ok"))
		self.assertEqual(self.decide(ticket_status="Cancelled"), ("Rejected", "cancelled"))
		self.assertEqual(self.decide(booking_status="Pending Payment"), ("Rejected", "not_confirmed"))
		self.assertEqual(self.decide(event_status="Cancelled"), ("Rejected", "event_cancelled"))
		self.assertEqual(self.decide(now=datetime(2026, 12, 20, 6)), ("Rejected", "too_early"))
		self.assertEqual(self.decide(now=datetime(2026, 12, 22, 9)), ("Rejected", "ended"))
		self.assertEqual(self.decide(valid_days=[date(2026, 12, 21)]), ("Rejected", "wrong_day"))
		earlier = datetime(2026, 12, 20, 8, 45)
		self.assertEqual(self.decide(last_admitted=earlier), ("Re-entry", "reentry"))
		self.assertEqual(self.decide(last_admitted=earlier, allow_reentry=False), ("Rejected", "already_in"))
		self.assertEqual(self.decide(last_admitted=datetime(2026, 12, 19, 9)), ("Admitted", "ok"))


class TestAgenda(UnitTestCase):
	def test_times(self):
		self.assertEqual(to_minutes("09:30:00"), 570)
		self.assertEqual(to_minutes(timedelta(hours=13, minutes=15)), 795)
		self.assertEqual(to_minutes(time(8, 5)), 485)
		self.assertIsNone(to_minutes(None))
		self.assertEqual(minutes_to_time(570), "09:30:00")
		self.assertFalse(overlaps(540, 600, 600, 660))
		self.assertTrue(overlaps(540, 601, 600, 660))

	def test_clashes(self):
		sessions = [
			{"name": "a", "date": "d1", "start": 540, "end": 600, "room": "R1", "speakers": ["s1"]},
			{"name": "b", "date": "d1", "start": 570, "end": 630, "room": "R1", "speakers": ["s1", "s2"]},
			{"name": "c", "date": "d1", "start": 600, "end": 660, "room": "R2", "speakers": ["s2"]},
			{"name": "d", "date": "d2", "start": 540, "end": 600, "room": "R1", "speakers": ["s1"]},
			{"name": "e", "date": "d1", "start": 660, "end": 720, "room": "R1", "speakers": ["s2"]},
		]
		found = {(c["kind"], c["a"], c["b"], c["what"]) for c in find_clashes(sessions)}
		self.assertEqual(
			found, {("room", "a", "b", "R1"), ("speaker", "a", "b", "s1"), ("speaker", "b", "c", "s2")}
		)

	def test_bounds(self):
		self.assertEqual(agenda_bounds([]), (540, 1080))
		self.assertEqual(agenda_bounds([{"start": 495, "end": 1170}]), (480, 1200))


class TestReviewsAndFeedback(UnitTestCase):
	def test_weighted_score_pulls_thin_evidence_to_the_mean(self):
		self.assertEqual(weighted_score([5], 3.5, 2), 4.0)
		self.assertEqual(weighted_score([4, 4, 4], 3.5, 2), 3.8)
		self.assertLess(weighted_score([5], 3.5, 2), weighted_score([4.5, 4.5, 4.5, 4.5], 3.5, 2))
		self.assertIsNone(weighted_score([], 3.5, 2))

	def test_nps(self):
		self.assertEqual(net_promoter_score([10, 9, 8, 7, 6, 3]), 0.0)
		self.assertEqual(net_promoter_score([10, 10, 9, 0]), 50.0)
		self.assertIsNone(net_promoter_score([]))


class TestQuestions(UnitTestCase):
	def test_keys_are_unique(self):
		taken = set()
		first = question_key("Dietary needs?", taken)
		taken.add(first)
		self.assertEqual(first, "q_dietary_needs")
		self.assertEqual(question_key("Dietary needs!", taken), "q_dietary_needs_2")

	def test_answer_problems(self):
		questions = [
			{"key": "q1", "label": "Diet", "question_type": "Select", "options": "None\nVegan", "reqd": 1},
			{"key": "q2", "label": "Age", "question_type": "Number", "options": None, "reqd": 0},
			{"key": "q3", "label": "Code of conduct", "question_type": "Check", "options": None, "reqd": 1},
			{"key": "q4", "label": "Arrival", "question_type": "Date", "options": None, "reqd": 0},
		]
		self.assertEqual(
			answer_problems(questions, {"q1": "Fish", "q2": "old", "q3": 0, "q4": "soon"}),
			[("Diet", "choice"), ("Age", "number"), ("Code of conduct", "required"), ("Arrival", "date")],
		)
		self.assertEqual(answer_problems(questions, {"q1": "Vegan", "q3": 1, "q4": "2026-12-20"}), [])

	def test_split_name(self):
		self.assertEqual(split_name("Ava Mae Hart"), ("Ava", "Mae Hart"))
		self.assertEqual(split_name(""), ("", ""))


class TestCalendarFile(UnitTestCase):
	def test_ics(self):
		text = ics_calendar(
			[
				{
					"uid": "EV-1@site",
					"start": datetime(2026, 12, 20, 9),
					"end": datetime(2026, 12, 20, 17),
					"summary": "Summit, day one; keynotes",
					"description": "A long line " * 12,
					"location": "Hall A",
				}
			],
			"Europe/Berlin",
			datetime(2026, 11, 19, 10),
			"Summit",
		)
		self.assertTrue(text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n"))
		self.assertIn("DTSTART:20261220T080000Z", text)  # 09:00 in Berlin is 08:00 UTC in winter
		self.assertIn("SUMMARY:Summit\\, day one\\; keynotes", text)
		for line in text.split("\r\n"):
			self.assertLessEqual(len(line.encode()), 75)
		self.assertIn("\r\n ", text)  # the long description was folded


class TestCheckInWindowAndKeys(UnitTestCase):
	def test_check_in_opens_before_the_start(self):
		start, end = datetime(2026, 6, 1, 9, 0), datetime(2026, 6, 1, 17, 0)
		self.assertEqual(checkin_window(start, end, 60), (datetime(2026, 6, 1, 8, 0), end))
		self.assertEqual(checkin_window(start, end, -30)[0], start)
		self.assertEqual(checkin_window(start, end, None)[0], start)

	def test_keys_are_url_safe_and_unique(self):
		keys = {new_key() for _ in range(50)}
		self.assertEqual(len(keys), 50)
		self.assertTrue(all(len(k) == 32 and k.replace("-", "").replace("_", "").isalnum() for k in keys))
		self.assertEqual(len(new_key(12)), 12)
