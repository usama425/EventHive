# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe

from event_hive.tests import factories as f
from event_hive.tests.base import EventHiveTestCase
from event_hive.utils import agenda, cfp


class TestAgenda(EventHiveTestCase):
	def test_a_room_cannot_hold_two_sessions_at_once(self):
		ev = f.event()
		f.session(ev.name, "First", start="10:00", end="11:00")
		with self.assertRaises(frappe.ValidationError):
			f.session(ev.name, "Second", start="10:30", end="11:30")
		back_to_back = f.session(ev.name, "Third", start="11:00", end="12:00")
		self.assertEqual(back_to_back.status, "Scheduled")

	def test_a_speaker_in_two_places_is_flagged_not_refused(self):
		ev = f.event()
		rooms = f.rooms()
		amara = f.speaker("Amara Test")
		f.session(ev.name, "Talk A", room=rooms["Hall"], speakers=[amara])
		other = f.session(ev.name, "Talk B", room=rooms["Room A"], speakers=[amara])
		self.assertEqual(other.status, "Scheduled")
		self.assertEqual([c["kind"] for c in agenda.clashes(ev.name)], ["speaker"])

	def test_sessions_must_be_on_the_event_days_and_at_its_venue(self):
		ev = f.event()
		with self.assertRaises(frappe.ValidationError):
			f.session(ev.name, "Too late", day=3)
		frappe.get_doc({"doctype": "Hive Venue", "venue_name": "Elsewhere Hall"}).insert()
		elsewhere = frappe.get_doc(
			{"doctype": "Hive Room", "venue": "Elsewhere Hall", "room_name": "Stage"}
		).insert()
		with self.assertRaises(frappe.ValidationError):
			f.session(ev.name, "Wrong venue", room=elsewhere.name)

	def test_moving_a_session_on_the_agenda_builder(self):
		ev = f.event()
		rooms = f.rooms()
		talk = f.session(ev.name, "Movable", start="10:00", end="11:00", room=rooms["Hall"])
		result = agenda.schedule(talk.name, str(talk.session_date), 14 * 60, 15 * 60 + 30, rooms["Room A"])
		talk.reload()
		self.assertEqual((str(talk.start_time), talk.duration, talk.room), ("14:00:00", 90, rooms["Room A"]))
		self.assertEqual(result["clashes"], [])
		agenda.unschedule(talk.name)
		self.assertEqual(frappe.db.get_value("Hive Session", talk.name, "status"), "Draft")

	def test_workshop_seats_and_their_waitlist(self):
		ev = f.event()
		free = f.ticket_type(ev.name, "Free", kind="Free")
		first, second = (t.name for t in f.tickets_of(f.booking(ev.name, [free, free]).name))
		workshop = f.session(
			ev.name,
			"Workshop",
			room=f.rooms()["Lab"],
			session_type="Workshop",
			requires_booking=1,
			capacity=1,
		)
		self.assertEqual(agenda.book_seat(first, workshop.name), "Booked")
		self.assertEqual(agenda.book_seat(second, workshop.name), "Waitlisted")
		agenda.cancel_seat(first, workshop.name)
		self.assertEqual(
			frappe.db.get_value(
				"Hive Session Booking", {"ticket": second, "session": workshop.name}, "status"
			),
			"Booked",
		)

	def test_no_two_workshops_at_the_same_time(self):
		ev = f.event()
		rooms = f.rooms()
		free = f.ticket_type(ev.name, "Free", kind="Free")
		ticket = f.tickets_of(f.booking(ev.name, [free]).name)[0].name
		one = f.session(ev.name, "One", room=rooms["Lab"], requires_booking=1, capacity=5)
		two = f.session(
			ev.name, "Two", start="10:30", end="11:30", room=rooms["Room A"], requires_booking=1, capacity=5
		)
		agenda.book_seat(ticket, one.name)
		with self.assertRaises(frappe.ValidationError):
			agenda.book_seat(ticket, two.name)


class TestCallForPapers(EventHiveTestCase):
	def setUp(self):
		super().setUp()
		self.reviewers = [f.user(name, ("Hive Reviewer",)) for name in ("Rina", "Omar", "Ivy")]
		self.ev = f.event(accepting_proposals=1, team=[(r, "Reviewer") for r in self.reviewers])

	def propose(self, title, email):
		return cfp.submit(
			self.ev.name,
			{
				"title": title,
				"abstract": "What we learned.",
				"speaker_name": f"Speaker {title}",
				"speaker_email": email,
				"duration": 30,
			},
		)

	def review(self, proposal, reviewer, score):
		frappe.set_user(reviewer)
		try:
			cfp.add_review(proposal.name, score, "Accept" if score >= 4 else "Neutral")
		finally:
			frappe.set_user("Administrator")

	def test_weighted_ranking_and_acceptance(self):
		one = self.propose("One Perfect Review", "one@hivetest.example")
		two = self.propose("Three Strong Reviews", "two@hivetest.example")
		weak = self.propose("Three Weak Reviews", "weak@hivetest.example")
		self.review(one, self.reviewers[0], 5)
		for reviewer, score in zip(self.reviewers, (5, 4, 5), strict=True):
			self.review(two, reviewer, score)
		for reviewer, score in zip(self.reviewers, (2, 2, 3), strict=True):
			self.review(weak, reviewer, score)
		# mean of all 7 reviews = 26 / 7; weighted = (2 x mean + sum) / (2 + reviews)
		ranked = frappe.get_all(
			"Hive Talk Proposal",
			filters={"event": self.ev.name},
			order_by="weighted_score desc",
			pluck="name",
		)
		self.assertEqual(ranked, [two.name, one.name, weak.name])
		self.assertEqual(
			frappe.db.get_value("Hive Talk Proposal", one.name, ["average_score", "weighted_score"]),
			(5, 4.14),
		)
		self.assertEqual(frappe.db.get_value("Hive Talk Proposal", two.name, "weighted_score"), 4.29)
		cfp.decide(two.name, "Accepted", "Welcome aboard")
		two.reload()
		self.assertEqual(two.status, "Accepted")
		session = frappe.get_doc("Hive Session", two.session)
		self.assertEqual(
			(session.title, session.status, session.speakers[0].speaker), (two.title, "Draft", two.speaker)
		)
		self.assertEqual(frappe.db.get_value("Hive Speaker", two.speaker, "email"), "two@hivetest.example")

	def test_a_reviewer_reviews_once_and_cannot_decide(self):
		proposal = self.propose("Repeat", "rep@hivetest.example")
		self.review(proposal, self.reviewers[0], 2)
		self.review(proposal, self.reviewers[0], 4)
		proposal.reload()
		self.assertEqual([(r.reviewer, r.score) for r in proposal.reviews], [(self.reviewers[0], 4)])
		frappe.set_user(self.reviewers[0])
		try:
			with self.assertRaises(frappe.PermissionError):
				cfp.decide(proposal.name, "Accepted")
		finally:
			frappe.set_user("Administrator")

	def test_blind_review_hides_the_speaker(self):
		proposal = self.propose("Secret", "secret@hivetest.example")
		frappe.set_user(self.reviewers[0])
		try:
			self.assertIsNone(cfp.identity(proposal.name))
		finally:
			frappe.set_user("Administrator")
		f.settings(blind_review=0)
		frappe.set_user(self.reviewers[0])
		try:
			self.assertEqual(cfp.identity(proposal.name)["speaker_name"], "Speaker Secret")
		finally:
			frappe.set_user("Administrator")

	def test_closed_call_for_papers(self):
		frappe.db.set_value("Hive Event", self.ev.name, "accepting_proposals", 0)
		f.reset_caches()
		with self.assertRaises(frappe.ValidationError):
			self.propose("Too late", "late@hivetest.example")
