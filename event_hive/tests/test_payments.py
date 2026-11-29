# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import json

import frappe
from frappe.utils import add_to_date, now_datetime

from event_hive import tasks
from event_hive.tests import factories as f
from event_hive.tests.base import EventHiveTestCase
from event_hive.utils import payments


def gateway_log(registration: str, amount: float, status: str = "Completed") -> str:
	"""What a Payments-app gateway leaves behind once the buyer has paid."""
	doc = frappe.get_doc(
		{
			"doctype": "Integration Request",
			"integration_request_service": "Stripe",
			"status": status,
			"data": json.dumps(
				{
					"amount": amount,
					"reference_doctype": "Hive Registration",
					"reference_docname": registration,
				}
			),
			"reference_doctype": "Hive Registration",
			"reference_docname": registration,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


class TestPayments(EventHiveTestCase):
	def test_no_overpayment_and_no_refund_beyond_what_was_paid(self):
		ev = f.event()
		std = f.ticket_type(ev.name, price=80)
		doc = f.booking(ev.name, [std])
		with self.assertRaises(frappe.ValidationError):
			payments.record_payment(doc, 100, "Cash")
		f.pay(doc)
		with self.assertRaises(frappe.ValidationError):
			payments.record_payment(doc, 90, "Cash", payment_type="Refund")

	def test_a_reference_is_needed_for_card_payments(self):
		ev = f.event()
		doc = f.booking(ev.name, [f.ticket_type(ev.name)])
		with self.assertRaises(frappe.ValidationError):
			payments.record_payment(doc, 100, "Card")

	def test_gateway_payment_confirms_the_booking_once(self):
		ev = f.event()
		doc = f.booking(ev.name, [f.ticket_type(ev.name, price=150)], method="Online")
		request = gateway_log(doc.name, 150)
		frappe.set_user("Guest")  # the gateway calls back in the buyer's (guest) session
		redirect = doc.run_method("on_payment_authorized", "Completed")
		frappe.set_user("Administrator")
		self.assertIn(f"/booking?ref={doc.name}", redirect)
		doc.reload()
		self.assertEqual((doc.status, doc.payment_status), ("Confirmed", "Paid"))
		self.assertEqual(
			frappe.db.get_value("Hive Payment", {"against": doc.name}, "integration_request"), request
		)
		doc.run_method("on_payment_authorized", "Completed")
		self.assertEqual(frappe.db.count("Hive Payment", {"against": doc.name, "docstatus": 1}), 1)

	def test_a_failed_payment_changes_nothing(self):
		ev = f.event()
		doc = f.booking(ev.name, [f.ticket_type(ev.name)], method="Online")
		self.assertIsNone(doc.run_method("on_payment_authorized", "Failed"))
		self.assertEqual(frappe.db.get_value("Hive Registration", doc.name, "status"), "Pending Payment")

	def test_late_payment_still_gets_the_tickets_when_they_are_free(self):
		ev = f.event()
		doc = f.booking(ev.name, [f.ticket_type(ev.name, quantity=1)], method="Online")
		doc.db_set("hold_until", add_to_date(now_datetime(), minutes=-5))
		tasks.expire_holds()
		gateway_log(doc.name, 100)
		doc.reload()
		doc.run_method("on_payment_authorized", "Completed")
		self.assertEqual(frappe.db.get_value("Hive Registration", doc.name, "status"), "Confirmed")

	def test_late_payment_for_tickets_sold_again_is_refunded(self):
		ev = f.event()
		std = f.ticket_type(ev.name, quantity=1)
		doc = f.booking(ev.name, [std], method="Online")
		doc.db_set("hold_until", add_to_date(now_datetime(), minutes=-5))
		tasks.expire_holds()
		f.confirmed(ev.name, [std], buyer="Quick")
		gateway_log(doc.name, 100)
		doc.reload()
		doc.run_method("on_payment_authorized", "Completed")
		doc.reload()
		self.assertEqual((doc.status, doc.refund_due), ("Cancelled", 100))
		self.assertTrue(
			frappe.db.exists("Hive Payment", {"against": doc.name, "payment_type": "Refund", "docstatus": 0})
		)

	def test_sponsorship_payments(self):
		ev = f.event()
		package = frappe.get_doc(
			{"doctype": "Hive Sponsorship Package", "event": ev.name, "package_name": "Gold", "price": 1000}
		).insert()
		deal = frappe.get_doc(
			{
				"doctype": "Hive Sponsorship",
				"event": ev.name,
				"sponsor": f.sponsor("Paycorp"),
				"package": package.name,
			}
		).insert()
		self.assertEqual((deal.total, deal.outstanding_amount), (1000, 1000))
		payments.record_payment(deal, 400, "Bank Transfer", "SPN-1")
		self.assertEqual(
			frappe.db.get_value("Hive Sponsorship", deal.name, ["paid_amount", "payment_status"]),
			(400, "Partly Paid"),
		)
		payments.record_payment(deal, 600, "Bank Transfer", "SPN-2")
		self.assertEqual(frappe.db.get_value("Hive Sponsorship", deal.name, "payment_status"), "Paid")
