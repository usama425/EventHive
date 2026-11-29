# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import add_to_date, now_datetime

from event_hive.tests import factories as f
from event_hive.tests.base import EventHiveTestCase
from event_hive.utils import registrations, waitlist


class TestWaitlist(EventHiveTestCase):
	def setUp(self):
		super().setUp()
		self.ev = f.event()
		self.std = f.ticket_type(self.ev.name, quantity=1)
		self.sold = f.confirmed(self.ev.name, [self.std], buyer="Sol")

	def test_a_cancellation_is_offered_to_the_waitlist(self):
		entry = waitlist.join(self.ev.name, "Wendy Wait", "wendy@hivetest.example", 1, self.std)
		self.assertEqual(waitlist.position(entry), 1)
		registrations.cancel_booking(self.sold, "Cannot come", refund="None")
		self.assertEqual(waitlist.process(self.ev.name), [entry.name])
		entry.reload()
		self.assertEqual((entry.status, entry.ticket_type), ("Offered", self.std))
		# the offered ticket is kept aside: nobody else can book it
		with self.assertRaises(frappe.ValidationError):
			f.booking(self.ev.name, [self.std], buyer="Pushy")
		offer = waitlist.valid_offer(entry.name, entry.offer_key, self.ev.name)
		booked = f.booking(self.ev.name, [self.std], buyer="Wendy", offer=offer, source="Waitlist Offer")
		self.assertEqual(booked.status, "Pending Payment")
		self.assertEqual(
			frappe.db.get_value("Hive Waitlist Entry", entry.name, ["status", "registration"]),
			("Booked", booked.name),
		)

	def test_an_expired_offer_moves_to_the_next_person(self):
		first = waitlist.join(self.ev.name, "First Wait", "first@hivetest.example", 1)
		second = waitlist.join(self.ev.name, "Second Wait", "second@hivetest.example", 1)
		registrations.cancel_booking(self.sold, refund="None")
		waitlist.process(self.ev.name)
		frappe.db.set_value(
			"Hive Waitlist Entry", first.name, "offer_expires", add_to_date(now_datetime(), hours=-1)
		)
		waitlist.expire_offers()
		self.assertEqual(frappe.db.get_value("Hive Waitlist Entry", first.name, "status"), "Expired")
		self.assertEqual(frappe.db.get_value("Hive Waitlist Entry", second.name, "status"), "Offered")

	def test_joining_twice_keeps_one_place(self):
		one = waitlist.join(self.ev.name, "Twice", "twice@hivetest.example", 2)
		two = waitlist.join(self.ev.name, "Twice", "TWICE@hivetest.example", 1)
		self.assertEqual(one.name, two.name)
