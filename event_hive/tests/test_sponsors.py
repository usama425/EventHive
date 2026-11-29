# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe

from event_hive.tests import factories as f
from event_hive.tests.base import EventHiveTestCase
from event_hive.utils import sponsors


class TestSponsorships(EventHiveTestCase):
	def setUp(self):
		super().setUp()
		self.ev = f.event()
		self.pass_type = f.ticket_type(self.ev.name, "Sponsor Guest", kind="Complimentary")
		self.gold = frappe.get_doc(
			{
				"doctype": "Hive Sponsorship Package",
				"event": self.ev.name,
				"package_name": "Gold",
				"price": 5000,
				"slots": 1,
				"complimentary_passes": 2,
				"pass_ticket_type": self.pass_type,
				"includes_booth": 1,
				"benefits": [
					{"benefit": "Logo on the website", "benefit_type": "Digital"},
					{"benefit": "Booth", "benefit_type": "Booth"},
				],
			}
		).insert()
		self.booth = frappe.get_doc(
			{"doctype": "Hive Booth", "event": self.ev.name, "booth_number": "B1"}
		).insert()

	def deal(self, name, booth=None):
		return frappe.get_doc(
			{
				"doctype": "Hive Sponsorship",
				"event": self.ev.name,
				"sponsor": f.sponsor(name),
				"package": self.gold.name,
				"booth": booth,
			}
		).insert()

	def test_confirming_takes_the_booth_issues_passes_and_copies_benefits(self):
		deal = self.deal("Acme Test", self.booth.name)
		self.assertEqual(frappe.db.get_value("Hive Booth", self.booth.name, "status"), "Reserved")
		self.assertEqual(len(deal.benefits), 2)
		sponsors.confirm(deal)
		self.assertEqual(
			frappe.db.get_value("Hive Booth", self.booth.name, ["status", "sponsor"]), ("Taken", "Acme Test")
		)
		passes = frappe.get_all(
			"Hive Ticket", filters={"sponsorship": deal.name, "status": "Valid"}, pluck="ticket_type"
		)
		self.assertEqual(passes, [self.pass_type, self.pass_type])
		self.assertEqual(frappe.db.get_value("Hive Sponsorship", deal.name, "passes_issued"), 2)
		wall = sponsors.sponsor_wall(self.ev.name)
		self.assertEqual([s.sponsor for s in wall[0]["sponsors"]], ["Acme Test"])

	def test_package_slots_cannot_be_oversold(self):
		sponsors.confirm(self.deal("First Co"))
		with self.assertRaises(frappe.ValidationError):
			sponsors.confirm(self.deal("Second Co"))

	def test_a_booth_goes_to_one_sponsor(self):
		self.deal("Booth One", self.booth.name)
		with self.assertRaises(frappe.ValidationError):
			self.deal("Booth Two", self.booth.name)

	def test_cancelling_frees_the_booth_and_the_passes(self):
		deal = self.deal("Gone Co", self.booth.name)
		sponsors.confirm(deal)
		sponsors.cancel(frappe.get_doc("Hive Sponsorship", deal.name), "Budget cut")
		self.assertEqual(frappe.db.get_value("Hive Booth", self.booth.name, "status"), "Available")
		self.assertFalse(frappe.db.exists("Hive Ticket", {"sponsorship": deal.name, "status": "Valid"}))

	def test_tax_and_discount(self):
		f.settings(tax_rate=10)
		deal = frappe.get_doc(
			{
				"doctype": "Hive Sponsorship",
				"event": self.ev.name,
				"sponsor": f.sponsor("Taxed Co"),
				"package": self.gold.name,
				"discount_amount": 1000,
			}
		).insert()
		self.assertEqual((deal.amount, deal.tax_amount, deal.total), (5000, 400, 4400))

	def test_exhibitor_leads(self):
		staff = f.user("Booth", website=True)
		sponsor = frappe.get_doc("Hive Sponsor", f.sponsor("Leadgen Co"))
		sponsor.append("users", {"user": staff})
		sponsor.save()
		self.assertIn("Hive Exhibitor", frappe.get_roles(staff))
		deal = self.deal("Leadgen Co")
		sponsors.confirm(deal)
		visitor = f.ticket_type(self.ev.name, "Visitor", kind="Free")
		code = f.tickets_of(f.booking(self.ev.name, [visitor], buyer="Vic").name)[0].ticket_code
		frappe.set_user(staff)
		try:
			lead = sponsors.capture_lead("Leadgen Co", self.ev.name, code, "Hot", "Wants a demo")
			again = sponsors.capture_lead("Leadgen Co", self.ev.name, code, "Warm")
		finally:
			frappe.set_user("Administrator")
		self.assertEqual((lead["again"], again["again"]), (False, True))
		self.assertEqual(
			frappe.db.get_value("Hive Lead", lead["name"], ["rating", "notes"]), ("Warm", "Wants a demo")
		)
		with self.assertRaises(frappe.PermissionError):
			sponsors.capture_lead("Leadgen Co", self.ev.name, code)  # Administrator is not booth staff
