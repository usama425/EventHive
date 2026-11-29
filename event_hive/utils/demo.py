"""Load Sample Data (EventHive Settings): three events built through the same code the desk and the
website use, so every page, report and chart has something to show.

- Lakeside Developer Summit 2025: two days that are over, with bookings, payments, a refund, check-ins,
  feedback, sponsors, workshop seats and expenses against the budget.
- Lakeside Developer Summit 2026: on sale now, with an agenda across five rooms, a call for papers with
  reviews, sponsors and booths, discount and access codes, a sold-out workshop day and its waitlist.
- Data Meetup: a free online evening.

All people and companies are made up; emails use example.com."""

import random

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, flt, get_datetime, getdate, now_datetime, nowdate

from event_hive.utils import calculations as calc
from event_hive.utils import cfp, payments, registrations, sponsors, stats, waitlist

FIRST = [
	"Ava",
	"Noah",
	"Mia",
	"Liam",
	"Zara",
	"Ethan",
	"Leila",
	"Oscar",
	"Ines",
	"Kai",
	"Nora",
	"Theo",
	"Ruby",
	"Arjun",
	"Elena",
	"Samir",
	"Chloe",
	"Jonas",
	"Priya",
	"Mateo",
	"Yuki",
	"Freya",
	"Omar",
	"Lena",
]
LAST = [
	"Hart",
	"Novak",
	"Okoro",
	"Silva",
	"Brandt",
	"Rossi",
	"Khan",
	"Moreau",
	"Fischer",
	"Costa",
	"Nyberg",
	"Patel",
	"Dubois",
	"Kowalski",
	"Haddad",
	"Larsen",
]
COMPANIES = [
	"Harbor Fintech",
	"Orbitly",
	"Greenfield Health",
	"Copperline Retail",
	"Bluequay Logistics",
	"Tidewater Media",
	"Summit Insurance",
	"Brightpath Schools",
	"Nimbus Games",
	"Atlas Mobility",
]
TITLES = [
	"Software Engineer",
	"Engineering Manager",
	"Product Manager",
	"Data Scientist",
	"Designer",
	"CTO",
	"DevOps Engineer",
	"Frontend Developer",
	"Analyst",
	"Founder",
]
SPEAKERS = [
	(
		"Amara Okafor",
		"Principal Engineer",
		"Northbeam Cloud",
		"Builds the platform teams that keep a few thousand services running.",
	),
	(
		"Lucas Brennan",
		"VP of Product",
		"Quillstack",
		"Has shipped product at three start-ups and one very large company.",
	),
	(
		"Mei Tanaka",
		"Staff Data Scientist",
		"Vantor Analytics",
		"Works on forecasting and on making models explain themselves.",
	),
	(
		"Diego Alvarez",
		"Design Lead",
		"Pebble Labs",
		"Designs tools for designers, and writes about accessibility.",
	),
	(
		"Sofia Lindqvist",
		"Security Engineer",
		"Harbor Fintech",
		"Breaks things for a living, then helps fix them.",
	),
	(
		"Ravi Menon",
		"Open Source Maintainer",
		"Independent",
		"Maintains a popular web framework and its community.",
	),
	(
		"Hannah Weiss",
		"Head of Engineering",
		"Orbitly",
		"Grew an engineering team from five to eighty people.",
	),
	(
		"Kwame Mensah",
		"ML Engineer",
		"Greenfield Health",
		"Puts machine learning into production in healthcare.",
	),
]


def _at(day, hhmm: str):
	return get_datetime(f"{getdate(day)} {hhmm}:00")


def _person(i: int):
	first, last = FIRST[i % len(FIRST)], LAST[(i * 7) % len(LAST)]
	return frappe._dict(
		name=f"{first} {last}",
		email=f"{first.lower()}.{last.lower()}{i}@example.com",
		company=COMPANIES[(i * 3) % len(COMPANIES)],
		job_title=TITLES[(i * 5) % len(TITLES)],
	)


def _user(email: str, first: str, roles: tuple) -> str:
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": first,
				"last_name": "(sample)",
				"send_welcome_email": 0,
				"roles": [{"role": r} for r in roles],
			}
		).insert(ignore_permissions=True)
	return email


def load():
	if frappe.db.exists("Hive Event", {"event_name": "Lakeside Developer Summit 2026"}):
		frappe.throw(_("The sample data is already loaded."))
	random.seed(2026)
	frappe.flags.in_hive_demo = True
	try:
		venue, rooms = _venue()
		reviewers = [
			_user("rina.reviewer@example.com", "Rina", ("Hive Reviewer",)),
			_user("omar.reviewer@example.com", "Omar", ("Hive Reviewer",)),
			_user("door.staff@example.com", "Dana", ("Hive Check-in Staff",)),
		]
		speakers = _speakers()
		past = _past_summit(venue, rooms, speakers, reviewers)
		upcoming = _upcoming_summit(venue, rooms, speakers, reviewers)
		meetup = _meetup()
	finally:
		frappe.flags.in_hive_demo = False
	return {"events": [past, upcoming, meetup]}


# ---------------------------------------------------------------- masters


def _venue():
	name = "Lakeside Conference Centre"
	if not frappe.db.exists("Hive Venue", name):
		frappe.get_doc(
			{
				"doctype": "Hive Venue",
				"venue_name": name,
				"venue_type": "Conference Centre",
				"city": "Lakeside",
				"address": "1 Harbour Walk\nLakeside",
				"capacity": 900,
				"latitude": 51.5072,
				"longitude": -0.1276,
				"directions": "Ten minutes' walk from Lakeside Central station. Parking in the Harbour garage.",
				"facilities": "Step-free access, Wi-Fi, cloakroom, quiet room, prayer room.",
			}
		).insert(ignore_permissions=True)
	rooms = {}
	for order, (room, kind, seats) in enumerate(
		[
			("Main Hall", "Main Hall", 600),
			("Room A", "Breakout Room", 140),
			("Room B", "Breakout Room", 90),
			("Workshop Lab", "Workshop Room", 30),
			("Expo Hall", "Exhibition Hall", 400),
		],
		start=1,
	):
		key = f"{room} ({name})"
		if not frappe.db.exists("Hive Room", key):
			frappe.get_doc(
				{
					"doctype": "Hive Room",
					"venue": name,
					"room_name": room,
					"room_type": kind,
					"capacity": seats,
					"sort_order": order,
				}
			).insert(ignore_permissions=True)
		rooms[room] = key
	return name, rooms


def _speakers():
	names = []
	for full_name, title, company, bio in SPEAKERS:
		names.append(
			cfp.get_or_create_speaker(
				full_name,
				f"{full_name.split()[0].lower()}@{company.lower().replace(' ', '')}.example.com",
				company,
				title,
				bio,
			)
		)
	return names


def _event(name, venue, starts, ends, **values):
	doc = frappe.get_doc(
		{
			"doctype": "Hive Event",
			"event_name": name,
			"event_type": values.pop("event_type", "Conference"),
			"event_format": values.pop("event_format", "In Person"),
			"venue": venue,
			"starts_on": starts,
			"ends_on": ends,
			"currency": frappe.db.get_default("currency") or "USD",
			"published": 1,
			"team": [{"user": frappe.session.user, "team_role": "Organizer", "notify": 1}]
			if frappe.session.user != "Administrator"
			else [],
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


def _ticket_type(event, name, kind="Paid", price=0, quantity=0, **values):
	doc = frappe.get_doc(
		{
			"doctype": "Hive Ticket Type",
			"event": event,
			"ticket_name": name,
			"ticket_class": kind,
			"price": price,
			"quantity": quantity,
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _book(event, person, lines, channel="Desk", pay=True, mode="Card", code=None):
	doc = frappe.get_doc(
		{
			"doctype": "Hive Registration",
			"event": event,
			"source": "Import" if channel == "Import" else "Desk",
			"buyer_name": person.name,
			"buyer_email": person.email,
			"company": person.company,
			"discount_code": code,
			"consent_given": 1,
			"lines": [
				{
					"ticket_type": tt,
					"attendee_name": who.name,
					"attendee_email": who.email,
					"company": who.company,
					"job_title": who.job_title,
				}
				for tt, who in lines
			],
		}
	)
	doc.flags.ignore_permissions = True
	doc.insert()
	registrations.place(doc, channel, "At the Desk")
	doc.reload()
	if pay and doc.status == "Pending Payment" and flt(doc.outstanding_amount) > 0:
		reference = None if mode == "Cash" else f"DEMO-{frappe.generate_hash(length=6).upper()}"
		payments.record_payment(doc, doc.outstanding_amount, mode, reference)
		doc.reload()
	return doc


def _session(event, title, kind, day, start, end, room=None, track=None, speakers=(), **values):
	doc = frappe.get_doc(
		{
			"doctype": "Hive Session",
			"event": event,
			"title": title,
			"session_type": kind,
			"track": track,
			"session_date": getdate(day),
			"start_time": f"{start}:00",
			"end_time": f"{end}:00",
			"room": room,
			"speakers": [{"speaker": s, "role": role} for s, role in speakers],
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _sponsor(name, industry, contact):
	if not frappe.db.exists("Hive Sponsor", name):
		frappe.get_doc(
			{
				"doctype": "Hive Sponsor",
				"sponsor_name": name,
				"industry": industry,
				"website": f"https://{name.lower().replace(' ', '')}.example.com",
				"contact_name": contact,
				"contact_email": f"{contact.split()[0].lower()}@{name.lower().replace(' ', '')}.example.com",
				"description": _("{0} is a made-up company for the sample data.").format(name),
			}
		).insert(ignore_permissions=True)
	return name


def _packages(event, pass_type):
	rows = {}
	for level, (name, price, slots, passes, booth, size, benefits) in enumerate(
		[
			(
				"Platinum",
				25000,
				1,
				8,
				1,
				"Large",
				[
					("Keynote stage mention", "Branding", 1),
					("Speaking slot", "Speaking", 1),
					("Booth 6 m x 3 m", "Booth", 1),
					("Logo on badges", "Branding", 1),
				],
			),
			(
				"Gold",
				12000,
				3,
				5,
				1,
				"Medium",
				[
					("Booth 3 m x 3 m", "Booth", 1),
					("Logo on the website", "Digital", 1),
					("Newsletter feature", "Digital", 1),
				],
			),
			(
				"Silver",
				6000,
				5,
				3,
				0,
				"Small",
				[("Logo on the website", "Digital", 1), ("Social media post", "Digital", 2)],
			),
			("Startup", 1500, 8, 2, 0, "Name Only", [("Table in the start-up corner", "Booth", 1)]),
		],
		start=1,
	):
		doc = frappe.get_doc(
			{
				"doctype": "Hive Sponsorship Package",
				"event": event,
				"package_name": name,
				"level": level,
				"price": price,
				"slots": slots,
				"complimentary_passes": passes,
				"pass_ticket_type": pass_type,
				"includes_booth": booth,
				"logo_size": size,
				"benefits": [{"benefit": b, "benefit_type": t, "quantity": q} for b, t, q in benefits],
			}
		)
		doc.insert(ignore_permissions=True)
		rows[name] = doc.name
	return rows


def _booths(event, count=6):
	names = []
	for i in range(1, count + 1):
		doc = frappe.get_doc(
			{
				"doctype": "Hive Booth",
				"event": event,
				"booth_number": f"B{i}",
				"hall": "Expo Hall",
				"size": "6 m x 3 m" if i == 1 else "3 m x 3 m",
				"price": 2500,
			}
		)
		doc.insert(ignore_permissions=True)
		names.append(doc.name)
	return names


def _sponsorship(event, sponsor, package, booth=None, paid_share=1.0, discount=0):
	doc = frappe.get_doc(
		{
			"doctype": "Hive Sponsorship",
			"event": event,
			"sponsor": sponsor,
			"package": package,
			"booth": booth,
			"discount_amount": discount,
			"due_date": add_days(nowdate(), 30),
		}
	)
	doc.insert(ignore_permissions=True)
	sponsors.confirm(doc)
	doc.reload()
	if paid_share:
		payments.record_payment(
			doc,
			calc.money(doc.total * paid_share),
			"Bank Transfer",
			f"SPN-{frappe.generate_hash(length=6).upper()}",
		)
	return doc.name


# ---------------------------------------------------------------- 2025: an event that is over


def _past_summit(venue, rooms, speakers, reviewers):
	day1 = add_days(nowdate(), -320)
	day2 = add_days(day1, 1)
	ev = _event(
		"Lakeside Developer Summit 2025",
		venue,
		_at(day1, "09:00"),
		_at(day2, "17:30"),
		capacity=500,
		short_description="Two days of talks and workshops for people who build software.",
		description="<p>The 2025 edition of the summit: talks, workshops and an expo hall.</p>",
		certificate_signatory="Ines Moreau",
		certificate_signatory_title="Programme Chair",
		certificate_hours=12,
		budget_lines=[
			{"category": "Venue", "budget_amount": 18000},
			{"category": "Catering", "budget_amount": 14000},
			{"category": "AV and Production", "budget_amount": 9000},
			{"category": "Speakers and Travel", "budget_amount": 6000},
			{"category": "Marketing", "budget_amount": 4000},
		],
	)
	standard = _ticket_type(ev.name, "Standard", price=390, sort_order=1)
	vip = _ticket_type(
		ev.name, "VIP", price=790, quantity=40, sort_order=2, badge_label="VIP", badge_color="#b45309"
	)
	comp = _ticket_type(
		ev.name, "Sponsor Guest", "Complimentary", sort_order=9, badge_label="SPONSOR", badge_color="#0f766e"
	)
	workshop = _session(
		ev.name,
		"Hands-on: Observability From Scratch",
		"Workshop",
		day2,
		"10:00",
		"12:30",
		rooms["Workshop Lab"],
		"Engineering",
		[(speakers[0], "Instructor")],
		requires_booking=1,
		capacity=30,
	)
	sessions = [
		_session(
			ev.name,
			"Opening Keynote: Software That Lasts",
			"Keynote",
			day1,
			"09:30",
			"10:15",
			rooms["Main Hall"],
			"Keynotes",
			[(speakers[6], "Speaker")],
		),
		_session(
			ev.name,
			"Shipping Product Without Burning Out",
			"Talk",
			day1,
			"10:45",
			"11:30",
			rooms["Room A"],
			"Product and Design",
			[(speakers[1], "Speaker")],
		),
		_session(
			ev.name,
			"Forecasts People Trust",
			"Talk",
			day1,
			"10:45",
			"11:30",
			rooms["Room B"],
			"Data and AI",
			[(speakers[2], "Speaker")],
		),
		_session(
			ev.name,
			"Accessible by Default",
			"Talk",
			day1,
			"14:00",
			"14:45",
			rooms["Room A"],
			"Product and Design",
			[(speakers[3], "Speaker")],
		),
		_session(
			ev.name,
			"Panel: Open Source Sustainability",
			"Panel",
			day2,
			"14:00",
			"15:00",
			rooms["Main Hall"],
			"Community",
			[(speakers[5], "Moderator"), (speakers[6], "Panelist")],
		),
		workshop,
	]
	sponsor_names = [
		_sponsor("Northbeam Cloud", "Cloud Infrastructure", "Grace Holm"),
		_sponsor("Quillstack", "Developer Tools", "Felix Grant"),
		_sponsor("Vantor Analytics", "Data Platforms", "Maya Chen"),
	]
	packages = _packages(ev.name, comp)
	booths = _booths(ev.name, 4)
	_sponsorship(ev.name, sponsor_names[0], packages["Gold"], booths[1])
	_sponsorship(ev.name, sponsor_names[1], packages["Silver"])
	_sponsorship(ev.name, sponsor_names[2], packages["Startup"])

	tickets = []
	for i in range(36):
		person = _person(i)
		lines = [(vip if i % 6 == 0 else standard, person)]
		if i % 9 == 4:
			lines.append((standard, _person(i + 100)))
		booking = _book(
			ev.name, person, lines, channel="Import", mode="Bank Transfer" if i % 4 == 0 else "Card"
		)
		tickets += [row.ticket for row in booking.lines if row.ticket]
	refunded = _book(ev.name, _person(60), [(standard, _person(60))], channel="Import")
	registrations.cancel_booking(refunded, _("Could not travel"), refund="Full")
	refund = frappe.db.get_value(
		"Hive Payment", {"against": refunded.name, "payment_type": "Refund", "docstatus": 0}, "name"
	)
	if refund:
		doc = frappe.get_doc("Hive Payment", refund)
		doc.reference_no = "REFUND-DEMO"
		doc.submit()

	# the two days, as if the doors had been scanned
	for n, ticket in enumerate(tickets):
		if n % 5 == 4:
			continue  # no-shows
		doc = frappe.get_doc("Hive Ticket", ticket)
		first = add_to_date(_at(day1 if n % 7 else day2, "08:20"), minutes=(n * 3) % 70)
		_scan_log(doc, first)
		if n % 3 == 0:
			_scan_log(doc, add_to_date(_at(day2, "08:30"), minutes=(n * 2) % 50), "Re-entry")
		if n % 4 == 0 and n < 60:
			frappe.get_doc(
				{
					"doctype": "Hive Session Booking",
					"session": workshop,
					"ticket": ticket,
					"status": "Attended",
					"checked_in_on": _at(day2, "09:55"),
				}
			).insert(ignore_permissions=True)
	_scan_log(
		None,
		_at(day1, "08:45"),
		"Rejected",
		ev.name,
		code="EH-0000-0000",
		reason="That is not a valid ticket code. Check it for a typo.",
	)

	# feedback from about half of those who came
	for n, ticket in enumerate(tickets[:28]):
		if n % 5 == 4:
			continue
		doc = frappe.get_doc("Hive Ticket", ticket)
		overall = random.choice([5, 5, 4, 4, 4, 3, 5])
		frappe.get_doc(
			{
				"doctype": "Hive Feedback",
				"event": ev.name,
				"ticket": ticket,
				"attendee_name": doc.attendee_name,
				"overall_rating": overall,
				"recommend_score": min(10, overall * 2 - random.choice([0, 0, 1, 2])),
				"liked": random.choice(
					["The workshop", "Great speakers", "Well organised", "The hallway track"]
				),
				"improve": random.choice(["", "More coffee", "Bigger rooms for the data talks", ""]),
				"submitted_on": add_to_date(_at(day2, "19:00"), hours=n),
				"session_ratings": [
					{"session": s, "rating": random.choice([4, 5, 5, 3])} for s in sessions[: 2 + n % 3]
				],
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("Hive Ticket", ticket, "feedback_given", 1, update_modified=False)
	for s in sessions:
		stats.refresh_session(s)

	for category, description, supplier, amount in [
		("Venue", "Hall and rooms, two days", "Lakeside Conference Centre", 17500),
		("Catering", "Lunch, coffee and the evening reception", "Harbour Kitchen", 15200),
		("AV and Production", "Stage, sound and streaming", "Brightlight AV", 8600),
		("Speakers and Travel", "Flights and hotels", "Various", 5200),
		("Marketing", "Ads and printed programme", "Various", 3100),
		("Printing and Badges", "Badges and lanyards", "PrintWorks", 900),
	]:
		frappe.get_doc(
			{
				"doctype": "Hive Event Expense",
				"event": ev.name,
				"category": category,
				"description": description,
				"supplier": supplier,
				"amount": amount,
				"expense_date": add_days(day1, -20),
				"status": "Paid",
			}
		).insert(ignore_permissions=True)
	frappe.db.set_value(
		"Hive Event",
		ev.name,
		{"status": "Completed", "feedback_requested_on": add_days(day2, 1)},
		update_modified=False,
	)
	stats.refresh_event(ev.name)
	return ev.name


def _scan_log(ticket, when, result="Admitted", event=None, code=None, reason=None):
	frappe.get_doc(
		{
			"doctype": "Hive Check In",
			"ticket": ticket.name if ticket else None,
			"code": code or (ticket.ticket_code if ticket else None),
			"event": event or ticket.event,
			"attendee_name": ticket.attendee_name if ticket else None,
			"ticket_type": ticket.ticket_type if ticket else None,
			"scanned_at": when,
			"result": result,
			"reason": reason,
			"gate": "Main entrance",
			"method": "Scan",
			"scanned_by": "door.staff@example.com",
		}
	).insert(ignore_permissions=True)
	if ticket and result in ("Admitted", "Re-entry"):
		values = {"last_check_in": when, "check_ins": (ticket.check_ins or 0) + 1, "checked_in": 1}
		if not ticket.first_check_in:
			values["first_check_in"] = when
		frappe.db.set_value("Hive Ticket", ticket.name, values, update_modified=False)
		ticket.update(values)


# ---------------------------------------------------------------- 2026: on sale now


def _upcoming_summit(venue, rooms, speakers, reviewers):
	day1 = add_days(nowdate(), 45)
	day2 = add_days(day1, 1)
	ev = _event(
		"Lakeside Developer Summit 2026",
		venue,
		_at(day1, "09:00"),
		_at(day2, "17:30"),
		capacity=600,
		short_description="Two days of talks, workshops and an expo hall, by and for people who build software.",
		description=(
			"<p>The summit is back for its second edition with three tracks, hands-on workshops and an expo hall."
			" Meet the people behind the tools you use every day.</p><ul><li>40+ talks across three rooms</li>"
			"<li>Workshops with limited seats: book yours from your ticket page</li><li>Evening reception on day one</li></ul>"
		),
		registration_closes=_at(add_days(day1, -1), "23:59"),
		questions=[
			{
				"label": "Dietary requirements",
				"question_type": "Select",
				"options": "None\nVegetarian\nVegan\nGluten free\nHalal\nKosher",
				"reqd": 1,
				"applies_to": "Each Attendee",
			},
			{
				"label": "T-shirt size",
				"question_type": "Select",
				"options": "XS\nS\nM\nL\nXL\nXXL",
				"applies_to": "Each Attendee",
			},
			{
				"label": "Pronouns",
				"question_type": "Short Text",
				"applies_to": "Each Attendee",
				"show_on_badge": 1,
			},
			{
				"label": "How did you hear about us?",
				"question_type": "Select",
				"options": "Friend or colleague\nSocial media\nNewsletter\nSearch\nOther",
				"applies_to": "Buyer",
			},
		],
		accepting_proposals=1,
		proposal_deadline=_at(add_days(nowdate(), 14), "23:59"),
		proposal_guidelines="We want practical talks with real stories: what you tried, what broke and what you learned.",
		certificate_signatory="Ines Moreau",
		certificate_signatory_title="Programme Chair",
		certificate_hours=12,
		budget_lines=[
			{"category": "Venue", "budget_amount": 22000},
			{"category": "Catering", "budget_amount": 18000},
			{"category": "AV and Production", "budget_amount": 11000},
			{"category": "Speakers and Travel", "budget_amount": 8000},
			{"category": "Marketing", "budget_amount": 6000},
		],
	)
	early = _ticket_type(
		ev.name,
		"Early Bird",
		price=290,
		quantity=120,
		sales_end=add_to_date(now_datetime(), days=-3),
		sort_order=1,
		description="Sold before the early-bird deadline.",
	)
	standard = _ticket_type(
		ev.name,
		"Standard",
		price=420,
		sort_order=2,
		description="Both days, all talks, lunch and the reception.",
	)
	vip = _ticket_type(
		ev.name,
		"VIP",
		price=890,
		quantity=40,
		sort_order=3,
		badge_label="VIP",
		badge_color="#b45309",
		description="Front-row seats, the speakers' dinner and a seat guaranteed in one workshop.",
	)
	student = _ticket_type(
		ev.name,
		"Student",
		price=120,
		quantity=50,
		requires_approval=1,
		sort_order=4,
		badge_label="STUDENT",
		description="For full-time students: we check your student ID before you pay.",
	)
	day_pass = _ticket_type(
		ev.name,
		"Workshop Day Pass",
		price=250,
		quantity=12,
		sort_order=5,
		valid_days=[{"event_date": getdate(day2)}],
		description="Day two only: the workshop day.",
	)
	partner = _ticket_type(
		ev.name,
		"Community Partner",
		price=199,
		visibility="Hidden",
		sort_order=6,
		description="For members of our community partners.",
	)
	comp = _ticket_type(
		ev.name, "Sponsor Guest", "Complimentary", sort_order=9, badge_label="SPONSOR", badge_color="#0f766e"
	)
	speaker_pass = _ticket_type(
		ev.name,
		"Speaker",
		"Complimentary",
		sort_order=10,
		badge_label="SPEAKER",
		badge_color="#be123c",
		includes_workshops=1,
	)

	for code, kind, value, extra in [
		("EARLY10", "Percentage", 10, {"max_uses": 50, "valid_until": add_to_date(now_datetime(), days=20)}),
		(
			"TEAM5",
			"Percentage",
			15,
			{"min_tickets": 5, "description": "Group discount for teams of five or more."},
		),
		(
			"COMMUNITY",
			"Unlock Only",
			0,
			{
				"ticket_types": [{"ticket_type": partner}],
				"description": "Shared with our community partners.",
			},
		),
	]:
		frappe.get_doc(
			{
				"doctype": "Hive Discount Code",
				"code": code,
				"event": ev.name,
				"discount_type": kind,
				"percentage": value if kind == "Percentage" else 0,
				**extra,
			}
		).insert(ignore_permissions=True)

	# the agenda
	s = speakers
	main, a, b, lab = rooms["Main Hall"], rooms["Room A"], rooms["Room B"], rooms["Workshop Lab"]
	for title, kind, day, start, end, room, track, who in [
		("Registration and Coffee", "Registration", day1, "08:00", "09:00", main, None, []),
		(
			"Opening Keynote: The Next Ten Years of the Web",
			"Keynote",
			day1,
			"09:00",
			"09:45",
			main,
			"Keynotes",
			[(s[5], "Speaker")],
		),
		("Platform Teams That Scale", "Talk", day1, "10:15", "11:00", a, "Engineering", [(s[0], "Speaker")]),
		(
			"Product Bets and How to Size Them",
			"Talk",
			day1,
			"10:15",
			"11:00",
			b,
			"Product and Design",
			[(s[1], "Speaker")],
		),
		("Explainable Forecasting", "Talk", day1, "11:15", "12:00", a, "Data and AI", [(s[2], "Speaker")]),
		(
			"Designing for Everyone",
			"Talk",
			day1,
			"11:15",
			"12:00",
			b,
			"Product and Design",
			[(s[3], "Speaker")],
		),
		("Lunch", "Lunch", day1, "12:00", "13:00", main, None, []),
		(
			"Threat Modelling for Busy Teams",
			"Talk",
			day1,
			"13:00",
			"13:45",
			a,
			"Engineering",
			[(s[4], "Speaker")],
		),
		(
			"Panel: Hiring and Growing Engineers",
			"Panel",
			day1,
			"14:00",
			"15:00",
			main,
			"Community",
			[(s[6], "Moderator"), (s[1], "Panelist"), (s[0], "Panelist")],
		),
		(
			"Machine Learning in the Clinic",
			"Talk",
			day1,
			"15:15",
			"16:00",
			b,
			"Data and AI",
			[(s[7], "Speaker")],
		),
		(
			"Workshop: Build a Design System in a Day",
			"Workshop",
			day2,
			"09:30",
			"12:30",
			lab,
			"Product and Design",
			[(s[3], "Instructor")],
		),
		(
			"Workshop: Shipping ML Models Safely",
			"Workshop",
			day2,
			"13:30",
			"16:30",
			lab,
			"Data and AI",
			[(s[7], "Instructor")],
		),
		("Lightning Talks", "Lightning Talk", day2, "10:00", "11:00", a, "Community", []),
		(
			"Closing Keynote: Maintainers Are People Too",
			"Keynote",
			day2,
			"16:45",
			"17:30",
			main,
			"Keynotes",
			[(s[6], "Speaker")],
		),
	]:
		_session(
			ev.name,
			title,
			kind,
			day,
			start,
			end,
			room,
			track,
			who,
			requires_booking=1 if kind == "Workshop" else 0,
			capacity=24 if kind == "Workshop" else 0,
		)
	# one session still waiting for a slot: it shows in the Agenda Builder's list
	frappe.get_doc(
		{
			"doctype": "Hive Session",
			"event": ev.name,
			"title": "Fireside Chat: A Maintainer's Week",
			"session_type": "Fireside Chat",
			"track": "Community",
			"speakers": [{"speaker": s[5], "role": "Speaker"}],
		}
	).insert(ignore_permissions=True)

	# speaker passes
	speaker_booking = frappe.get_doc(
		{
			"doctype": "Hive Registration",
			"event": ev.name,
			"source": "Speaker Pass",
			"buyer_name": "Programme Team",
			"buyer_email": "programme@example.com",
			"lines": [
				{
					"ticket_type": speaker_pass,
					"attendee_name": full,
					"attendee_email": frappe.db.get_value("Hive Speaker", sp, "email"),
					"company": company,
					"job_title": title,
				}
				for sp, (full, title, company, _bio) in zip(s, SPEAKERS, strict=True)
			],
		}
	)
	speaker_booking.flags.ignore_permissions = True
	speaker_booking.insert()
	registrations.place(speaker_booking, "Desk")
	for row in frappe.get_doc("Hive Registration", speaker_booking.name).lines:
		speaker = frappe.db.get_value("Hive Speaker", {"email": row.attendee_email}, "name")
		if speaker and row.ticket:
			frappe.db.set_value("Hive Ticket", row.ticket, "speaker", speaker, update_modified=False)

	# sponsors, packages and booths
	sponsor_names = [
		_sponsor("Northbeam Cloud", "Cloud Infrastructure", "Grace Holm"),
		_sponsor("Quillstack", "Developer Tools", "Felix Grant"),
		_sponsor("Vantor Analytics", "Data Platforms", "Maya Chen"),
		_sponsor("Pebble Labs", "Design Software", "Tom Ashby"),
		_sponsor("Harbor Fintech", "Financial Services", "Lina Park"),
	]
	packages = _packages(ev.name, comp)
	booths = _booths(ev.name, 6)
	_sponsorship(ev.name, sponsor_names[0], packages["Platinum"], booths[0])
	_sponsorship(ev.name, sponsor_names[1], packages["Gold"], booths[1], paid_share=0.5)
	_sponsorship(ev.name, sponsor_names[2], packages["Gold"], booths[2], paid_share=0)
	_sponsorship(ev.name, sponsor_names[3], packages["Silver"])
	prospect = frappe.get_doc(
		{
			"doctype": "Hive Sponsorship",
			"event": ev.name,
			"sponsor": sponsor_names[4],
			"package": packages["Gold"],
			"status": "Proposal Sent",
			"booth": booths[3],
		}
	)
	prospect.insert(ignore_permissions=True)
	booth_user = _user("booth@northbeamcloud.example.com", "Grace", ())
	northbeam = frappe.get_doc("Hive Sponsor", sponsor_names[0])
	northbeam.append("users", {"user": booth_user})
	northbeam.save(ignore_permissions=True)

	# bookings: early birds sold out, the rest selling
	for i in range(60):
		person = _person(200 + i)
		kind = early if i < 30 else (vip if i % 7 == 0 else standard)
		lines = [(kind, person)]
		if i % 10 == 3:
			lines += [(kind, _person(400 + i)), (kind, _person(500 + i))]
		code = "EARLY10" if i in (31, 33, 35) else None
		_book(ev.name, person, lines, channel="Import" if kind == early else "Desk", code=code)
	team = [_person(700 + i) for i in range(5)]
	_book(ev.name, team[0], [(standard, p) for p in team], code="TEAM5", mode="Bank Transfer")
	_book(ev.name, _person(800), [(standard, _person(800))], pay=False)  # waiting for a bank transfer
	pending = frappe.get_doc(
		{
			"doctype": "Hive Registration",
			"event": ev.name,
			"source": "Website",
			"buyer_name": _person(810).name,
			"buyer_email": _person(810).email,
			"consent_given": 1,
			"lines": [
				{
					"ticket_type": student,
					"attendee_name": _person(810).name,
					"attendee_email": _person(810).email,
				}
			],
		}
	)
	pending.flags.ignore_permissions = True
	pending.insert()
	registrations.place(pending, "Website", "Bank Transfer")  # waits for approval
	# the workshop day sells out and people join the waitlist
	for i in range(12):
		_book(ev.name, _person(900 + i), [(day_pass, _person(900 + i))])
	for i in range(3):
		person = _person(950 + i)
		waitlist.join(ev.name, person.name, person.email, 1, day_pass)

	# workshop seats
	workshop = frappe.db.get_value(
		"Hive Session", {"event": ev.name, "title": ("like", "Workshop: Build%")}, "name"
	)
	for ticket in frappe.get_all(
		"Hive Ticket",
		filters={"event": ev.name, "ticket_type": ("in", (vip, day_pass)), "status": "Valid"},
		pluck="name",
		limit=10,
	):
		from event_hive.utils import agenda

		agenda.book_seat(ticket, workshop)

	# call for papers: proposals, reviews and decisions
	for i, (title, kind, track) in enumerate(
		[
			("Zero-Downtime Database Migrations", "Talk", "Engineering"),
			("What We Learned Running LLMs in Production", "Talk", "Data and AI"),
			("The Design Review That Saved a Launch", "Lightning Talk", "Product and Design"),
			("Contributing to Open Source at Work", "Talk", "Community"),
			("Testing Strategies That Survive Real Teams", "Workshop", "Engineering"),
		]
	):
		person = _person(1000 + i)
		proposal = cfp.submit(
			ev.name,
			{
				"title": title,
				"session_type": kind,
				"track": track,
				"duration": 90 if kind == "Workshop" else (10 if kind == "Lightning Talk" else 40),
				"abstract": _(
					"A practical session about {0}, with real examples and the mistakes along the way."
				).format(title.lower()),
				"speaker_name": person.name,
				"speaker_email": person.email,
				"speaker_company": person.company,
				"speaker_designation": person.job_title,
			},
		)
		doc = frappe.get_doc("Hive Talk Proposal", proposal.name)
		for j, reviewer in enumerate(reviewers[:2] if i < 4 else reviewers[:1]):
			score = [5, 4, 3, 4, 5][i] - (j if i % 2 else 0)
			doc.append(
				"reviews",
				{
					"reviewer": reviewer,
					"score": max(1, score),
					"recommendation": "Accept" if score >= 4 else "Neutral",
					"comments": _("Solid topic."),
					"reviewed_on": now_datetime(),
				},
			)
		doc.status = "Under Review"
		doc.flags.ignore_permissions = True
		doc.save()
	cfp.recompute(ev.name)
	best = frappe.get_all(
		"Hive Talk Proposal",
		filters={"event": ev.name},
		order_by="weighted_score desc",
		pluck="name",
		limit=1,
	)
	if best:
		cfp.decide(best[0], "Accepted", _("Great fit for the engineering track."))

	frappe.get_doc(
		{
			"doctype": "Hive Announcement",
			"event": ev.name,
			"subject": "Your workshop seat and what to bring",
			"audience": "Confirmed Attendees",
			"message": "<p>Hello {{ attendee_name }},</p><p>Workshops at {{ event_name }} have limited seats. Book yours here: {{ booking_link }}</p>",
		}
	).insert(ignore_permissions=True)
	for category, description, amount, status in [
		("Venue", "Hall and rooms, deposit", 11000, "Paid"),
		("AV and Production", "Stage and streaming", 10500, "Committed"),
		("Marketing", "Ads", 2800, "Paid"),
	]:
		frappe.get_doc(
			{
				"doctype": "Hive Event Expense",
				"event": ev.name,
				"category": category,
				"description": description,
				"amount": amount,
				"status": status,
				"expense_date": nowdate(),
			}
		).insert(ignore_permissions=True)
	stats.refresh_event(ev.name)
	return ev.name


# ---------------------------------------------------------------- a free online meetup


def _meetup():
	day = add_days(nowdate(), 10)
	ev = _event(
		"Data Meetup: Forecasting in Practice",
		None,
		_at(day, "18:30"),
		_at(day, "20:00"),
		event_type="Meetup",
		event_format="Online",
		online_platform="Video call",
		online_url="https://meet.example.com/data-meetup",
		short_description="An evening of short talks about forecasting, online and free.",
		attendee_details="Buyer Only",
		collect_company=0,
	)
	free = _ticket_type(ev.name, "Free Ticket", "Free", quantity=300)
	for i in range(18):
		person = _person(1200 + i)
		_book(ev.name, person, [(free, person)], pay=False)
	stats.refresh_event(ev.name)
	return ev.name
