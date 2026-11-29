# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe

from event_hive.tests import factories as f
from event_hive.tests.base import EventHiveTestCase
from event_hive.utils import checkin, permissions


class TestEventTeams(EventHiveTestCase):
	def setUp(self):
		super().setUp()
		self.organiser = f.user("Ola", ("Hive Organizer",))
		self.door = f.user("Dan", ("Hive Check-in Staff",))
		self.manager = f.user("Mona", ("Hive Manager",))
		self.mine = f.event(team=[(self.organiser, "Organizer"), (self.door, "Check-in")])
		self.theirs = f.event()
		free_mine = f.ticket_type(self.mine.name, "Free", kind="Free")
		free_theirs = f.ticket_type(self.theirs.name, "Free", kind="Free")
		self.my_booking = f.booking(self.mine.name, [free_mine])
		self.their_booking = f.booking(self.theirs.name, [free_theirs], buyer="Tom")

	def as_user(self, user, fn):
		frappe.set_user(user)
		try:
			return fn()
		finally:
			frappe.set_user("Administrator")

	def test_organisers_only_see_their_events(self):
		events = self.as_user(self.organiser, lambda: frappe.get_list("Hive Event", pluck="name"))
		self.assertIn(self.mine.name, events)
		self.assertNotIn(self.theirs.name, events)
		bookings = self.as_user(self.organiser, lambda: frappe.get_list("Hive Registration", pluck="name"))
		self.assertEqual(bookings, [self.my_booking.name])
		self.assertFalse(
			self.as_user(
				self.organiser,
				lambda: frappe.has_permission("Hive Registration", "read", self.their_booking.name),
			)
		)
		self.assertTrue(
			self.as_user(
				self.organiser,
				lambda: frappe.has_permission("Hive Registration", "read", self.my_booking.name),
			)
		)

	def test_an_organiser_sees_the_event_they_create(self):
		def create():
			doc = frappe.get_doc(
				{
					"doctype": "Hive Event",
					"event_name": "Ola's Meetup",
					"event_format": "Online",
					"starts_on": "2030-01-10 18:00:00",
					"ends_on": "2030-01-10 20:00:00",
					"currency": "USD",
				}
			).insert()
			return doc.name, frappe.get_list("Hive Event", pluck="name")

		name, visible = self.as_user(self.organiser, create)
		self.assertIn(name, visible)

	def test_managers_see_everything(self):
		events = self.as_user(self.manager, lambda: frappe.get_list("Hive Event", pluck="name"))
		self.assertTrue({self.mine.name, self.theirs.name} <= set(events))
		self.assertEqual(self.as_user(self.manager, lambda: permissions.event_condition("e.name")), "")
		self.assertIn(
			"tabHive Event Team Member",
			self.as_user(self.organiser, lambda: permissions.event_condition("e.name")),
		)

	def test_door_staff_only_scan_their_events(self):
		code = f.tickets_of(self.their_booking.name)[0].ticket_code
		with self.assertRaises(frappe.PermissionError):
			self.as_user(self.door, lambda: checkin.scan(code, self.theirs.name))

	def test_attendees_follow_their_tickets(self):
		attendees = self.as_user(self.organiser, lambda: frappe.get_list("Hive Attendee", pluck="email"))
		self.assertIn("bea.1@hivetest.example", attendees)
		self.assertNotIn("tom.1@hivetest.example", attendees)
