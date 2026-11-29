# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import add_to_date, now_datetime

from event_hive import tasks
from event_hive.tests import factories as f
from event_hive.tests.base import EventHiveTestCase
from event_hive.utils import checkin, registrations
from event_hive.utils.calculations import is_valid_code


class TestBookings(EventHiveTestCase):
	def test_free_booking_is_confirmed_with_a_valid_ticket_each(self):
		ev = f.event()
		free = f.ticket_type(ev.name, "Free", kind="Free")
		doc = f.booking(ev.name, [free, free])
		self.assertEqual(doc.status, "Confirmed")
		tickets = f.tickets_of(doc.name)
		self.assertEqual(len(tickets), 2)
		self.assertTrue(all(is_valid_code(t.ticket_code) for t in tickets))
		self.assertEqual(frappe.db.get_value("Hive Event", ev.name, "tickets_sold"), 2)

	def test_paid_booking_waits_for_its_payment(self):
		ev = f.event()
		std = f.ticket_type(ev.name, price=120)
		doc = f.booking(ev.name, [std])
		self.assertEqual(
			(doc.status, doc.outstanding_amount, doc.payment_status), ("Pending Payment", 120, "Unpaid")
		)
		self.assertFalse(f.tickets_of(doc.name))
		f.pay(doc, 50)
		self.assertEqual((doc.status, doc.payment_status), ("Pending Payment", "Partly Paid"))
		f.pay(doc)
		self.assertEqual((doc.status, doc.payment_status, doc.outstanding_amount), ("Confirmed", "Paid", 0))
		self.assertEqual(len(f.tickets_of(doc.name)), 1)

	def test_ticket_and_event_limits(self):
		ev = f.event(capacity=3)
		std = f.ticket_type(ev.name, quantity=2)
		vip = f.ticket_type(ev.name, "VIP", price=300)
		f.booking(ev.name, [std, std], buyer="Ann")
		with self.assertRaises(frappe.ValidationError):
			f.booking(ev.name, [std], buyer="Ben")
		f.booking(ev.name, [vip], buyer="Cal")
		with self.assertRaises(frappe.ValidationError):  # the event itself is full now
			f.booking(ev.name, [vip], buyer="Dot")

	def test_unpaid_holds_expire_and_free_their_tickets(self):
		ev = f.event()
		std = f.ticket_type(ev.name, quantity=1)
		doc = f.booking(ev.name, [std], method="Online")
		self.assertTrue(doc.hold_until)
		with self.assertRaises(frappe.ValidationError):
			f.booking(ev.name, [std], buyer="Ben")
		doc.db_set("hold_until", add_to_date(now_datetime(), minutes=-1))
		tasks.expire_holds()
		self.assertEqual(frappe.db.get_value("Hive Registration", doc.name, "status"), "Expired")
		self.assertEqual(f.booking(ev.name, [std], buyer="Ben").status, "Pending Payment")

	def test_website_rules(self):
		ev = f.event()
		hidden = f.ticket_type(ev.name, "Partner", visibility="Hidden")
		limited = f.ticket_type(ev.name, "Limited", max_per_order=2)
		ended = f.ticket_type(ev.name, "Early", sales_end=add_to_date(now_datetime(), days=-1))
		with self.assertRaises(frappe.ValidationError):
			f.booking(ev.name, [hidden], channel="Website", method="Bank Transfer")
		frappe.get_doc(
			{
				"doctype": "Hive Discount Code",
				"code": "PARTNER",
				"event": ev.name,
				"discount_type": "Unlock Only",
				"ticket_types": [{"ticket_type": hidden}],
			}
		).insert()
		unlocked = registrations.resolve_code("partner", ev.name).unlocks
		self.assertEqual(
			f.booking(
				ev.name, [hidden], channel="Website", method="Bank Transfer", unlocked=unlocked, buyer="Uma"
			).status,
			"Pending Payment",
		)
		with self.assertRaises(frappe.ValidationError):
			f.booking(ev.name, [limited] * 3, channel="Website", method="Bank Transfer", buyer="Max")
		with self.assertRaises(frappe.ValidationError):
			f.booking(ev.name, [ended], channel="Website", method="Bank Transfer", buyer="Eve")
		# an organiser can still book what the website no longer sells
		self.assertEqual(f.booking(ev.name, [ended], buyer="Org").status, "Pending Payment")

	def test_group_discount_and_usage_limit(self):
		ev = f.event()
		std = f.ticket_type(ev.name, price=100)
		frappe.get_doc(
			{
				"doctype": "Hive Discount Code",
				"code": "TEAM3",
				"event": ev.name,
				"discount_type": "Percentage",
				"percentage": 15,
				"min_tickets": 3,
			}
		).insert()
		with self.assertRaises(frappe.ValidationError):  # the website refuses a code that does not apply
			f.booking(
				ev.name, [std, std], channel="Website", method="Bank Transfer", code="TEAM3", buyer="Two"
			)
		team = f.booking(ev.name, [std] * 3, code="TEAM3", buyer="Three")
		self.assertEqual((team.subtotal, team.discount_amount, team.grand_total), (300, 45, 255))
		frappe.get_doc(
			{
				"doctype": "Hive Discount Code",
				"code": "ONCE",
				"event": ev.name,
				"discount_type": "Amount per Ticket",
				"amount": 30,
				"max_uses": 1,
			}
		).insert()
		first = f.booking(ev.name, [std, std], code="ONCE", buyer="First")
		self.assertEqual(first.discount_amount, 30)  # one use: the code covers one ticket
		self.assertEqual(frappe.db.get_value("Hive Discount Code", "ONCE", "used"), 1)
		second = f.booking(ev.name, [std], code="ONCE", buyer="Second")
		self.assertEqual(second.discount_amount, 0)

	def test_prices_are_fixed_when_the_booking_is_placed(self):
		ev = f.event()
		std = f.ticket_type(ev.name, price=100)
		doc = f.booking(ev.name, [std])
		frappe.db.set_value("Hive Ticket Type", std, "price", 150)
		doc.reload()
		doc.notes = "called the buyer"
		doc.save()
		self.assertEqual(doc.grand_total, 100)

	def test_approval(self):
		ev = f.event()
		student = f.ticket_type(ev.name, "Student", price=40, requires_approval=1)
		doc = f.booking(ev.name, [student], channel="Website", method="Bank Transfer")
		self.assertEqual(doc.status, "Pending Approval")
		registrations.approve(doc)
		self.assertEqual(doc.status, "Pending Payment")
		self.assertTrue(doc.hold_until)
		other = f.booking(ev.name, [student], channel="Website", method="Bank Transfer", buyer="Rex")
		registrations.reject(other, "Not a student")
		self.assertEqual(frappe.db.get_value("Hive Registration", other.name, "status"), "Cancelled")

	def test_cancelling_follows_the_refund_policy(self):
		early = f.event(days_ahead=30)
		std = f.ticket_type(early.name, price=200)
		doc = f.confirmed(early.name, [std])
		registrations.cancel_booking(doc, "Plans changed", by_buyer=True)
		doc.reload()
		self.assertEqual((doc.status, doc.refund_due), ("Cancelled", 200))
		self.assertTrue(all(t.status == "Cancelled" for t in f.tickets_of(doc.name)))
		refund = frappe.get_all(
			"Hive Payment",
			filters={"against": doc.name, "payment_type": "Refund", "docstatus": 0},
			pluck="amount",
		)
		self.assertEqual(refund, [200])
		self.assertEqual(frappe.db.get_value("Hive Event", early.name, "tickets_sold"), 0)

		late = f.event(days_ahead=5)
		std = f.ticket_type(late.name, price=200)
		doc = f.confirmed(late.name, [std], buyer="Lou")
		self.assertEqual(registrations.refund_for_buyer(doc), (50.0, 100.0))
		registrations.cancel_booking(doc, by_buyer=True)
		self.assertEqual(frappe.db.get_value("Hive Registration", doc.name, "refund_due"), 100)

	def test_passing_a_ticket_on_gives_it_a_new_code(self):
		ev = f.event()
		free = f.ticket_type(ev.name, "Free", kind="Free")
		doc = f.booking(ev.name, [free])
		ticket = frappe.get_doc("Hive Ticket", f.tickets_of(doc.name)[0].name)
		old_code, old_key = ticket.ticket_code, ticket.access_key
		registrations.transfer_ticket(ticket.name, "Nia New", "nia@hivetest.example", by_holder=True)
		ticket.reload()
		self.assertNotEqual(ticket.ticket_code, old_code)
		self.assertNotEqual(ticket.access_key, old_key)
		self.assertEqual((ticket.attendee_name, ticket.transfers), ("Nia New", 1))
		self.assertEqual(checkin.find_ticket(old_code), (None, "unknown"))
		self.assertEqual(checkin.find_ticket(ticket.ticket_code)[0], ticket.name)

	def test_no_transfers_close_to_the_event(self):
		ev = f.event(days_ahead=0.4)
		free = f.ticket_type(ev.name, "Free", kind="Free")
		doc = f.booking(ev.name, [free])
		with self.assertRaises(frappe.ValidationError):
			registrations.transfer_ticket(
				f.tickets_of(doc.name)[0].name, "Late Larry", "larry@hivetest.example", by_holder=True
			)
