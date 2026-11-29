"""Call for papers.

Speakers submit talks at /call-for-papers. Reviewers score each proposal from 1 to 5 with a
recommendation. With blind review on (EventHive Settings) they never see who submitted it: the speaker's
details sit at permission level 1, which reviewers don't have. They don't see each other's scores either
(level 2), so every review is independent. Proposals are ranked by a weighted score that pulls the average
of a proposal with few reviews towards the mean of all proposals. Accepting a proposal creates the speaker
(or finds them by email) and an unscheduled session, ready for the Agenda Builder."""

import frappe
from frappe import _
from frappe.utils import cint, get_datetime, now_datetime, validate_email_address

from event_hive.utils import calculations as calc
from event_hive.utils import notify
from event_hive.utils.permissions import can_access_event, has_any_role
from event_hive.utils.settings import get_settings

DECISIONS = ("Accepted", "Waitlisted", "Rejected")
RECOMMENDATIONS = ("Strong Accept", "Accept", "Neutral", "Reject", "Strong Reject")
MAX_PER_SPEAKER = 5


def closed_reason(event) -> str | None:
	ev = frappe.get_cached_doc("Hive Event", event) if isinstance(event, str) else event
	if not cint(ev.accepting_proposals) or ev.status in ("Cancelled", "Completed"):
		return _("This event is not taking talk proposals.")
	if ev.proposal_deadline and get_datetime(ev.proposal_deadline) < now_datetime():
		return _("The call for papers closed on {0}.").format(frappe.format(ev.proposal_deadline, "Datetime"))
	return None


def validate_proposal(doc):
	doc.speaker_email = (doc.speaker_email or "").strip().lower()
	if doc.speaker_email:
		validate_email_address(doc.speaker_email, throw=True)
	if cint(doc.duration) <= 0:
		frappe.throw(_("Enter how many minutes the talk needs."))
	doc.review_count = len(doc.reviews)


def submit(event: str, data: dict):
	"""A proposal from the website."""
	reason = closed_reason(event)
	if reason:
		frappe.throw(reason)
	email = (data.get("speaker_email") or "").strip().lower()
	if not email:
		frappe.throw(_("Enter your email address."))
	active = frappe.db.count(
		"Hive Talk Proposal", {"event": event, "speaker_email": email, "status": ("!=", "Withdrawn")}
	)
	if active >= MAX_PER_SPEAKER:
		frappe.throw(_("You can send at most {0} proposals for one event.").format(MAX_PER_SPEAKER))
	track = data.get("track")
	if track and not frappe.db.exists("Hive Track", {"name": track, "is_active": 1}):
		track = None
	doc = frappe.get_doc(
		{
			"doctype": "Hive Talk Proposal",
			"event": event,
			"title": (data.get("title") or "").strip()[:140],
			"session_type": data.get("session_type") or "Talk",
			"track": track,
			"level": data.get("level") or "All Levels",
			"duration": cint(data.get("duration")) or 30,
			"abstract": data.get("abstract"),
			"outline": data.get("outline"),
			"takeaways": data.get("takeaways"),
			"speaker_name": (data.get("speaker_name") or "").strip(),
			"speaker_email": email,
			"speaker_company": data.get("speaker_company"),
			"speaker_designation": data.get("speaker_designation"),
			"speaker_bio": data.get("speaker_bio"),
			"user": frappe.session.user if frappe.session.user != "Guest" else None,
		}
	)
	doc.insert(ignore_permissions=True)
	from event_hive.utils import emails
	from event_hive.utils.permissions import grant_role

	grant_role(doc.user or email, "Hive Speaker")
	emails.proposal_received(doc)
	notify.notify(
		notify.event_team(event, ("Organizer", "Program")),
		_("New talk proposal for {0}: {1}").format(
			frappe.get_cached_value("Hive Event", event, "event_name"), doc.title
		),
		doctype="Hive Talk Proposal",
		name=doc.name,
	)
	return doc


def withdraw(proposal: str, email: str):
	doc = frappe.get_doc("Hive Talk Proposal", proposal)
	if doc.speaker_email != (email or "").lower():
		frappe.throw(_("Not permitted."), frappe.PermissionError)
	if doc.status in ("Accepted", "Rejected", "Withdrawn"):
		frappe.throw(
			_("A proposal that has been decided can't be withdrawn here. Please contact the organisers.")
		)
	doc.db_set("status", "Withdrawn")


def proposals_of(email: str) -> list:
	return frappe.get_all(
		"Hive Talk Proposal",
		filters={"speaker_email": email},
		fields=["name", "event", "title", "session_type", "status", "submitted_on", "session"],
		order_by="submitted_on desc",
	)


# ---------------------------------------------------------------- reviewing


def can_review(proposal, user: str | None = None) -> bool:
	user = user or frappe.session.user
	return has_any_role(
		"System Manager", "Hive Manager", "Hive Organizer", "Hive Reviewer", user=user
	) and can_access_event(proposal.event, user)


def can_decide(proposal, user: str | None = None) -> bool:
	user = user or frappe.session.user
	return has_any_role("System Manager", "Hive Manager", "Hive Organizer", user=user) and can_access_event(
		proposal.event, user
	)


def identity(proposal: str) -> dict | None:
	"""Who submitted a proposal, for reviewers when blind review is off (organisers see it on the form)."""
	doc = frappe.get_doc("Hive Talk Proposal", proposal)
	if not can_review(doc):
		frappe.throw(_("Not permitted."), frappe.PermissionError)
	if cint(get_settings().blind_review) and not can_decide(doc):
		return None
	return {
		"speaker_name": doc.speaker_name,
		"speaker_company": doc.speaker_company,
		"speaker_designation": doc.speaker_designation,
		"speaker_bio": doc.speaker_bio,
	}


def my_review(proposal: str) -> dict | None:
	rows = frappe.get_all(
		"Hive Proposal Review",
		filters={"parent": proposal, "parenttype": "Hive Talk Proposal", "reviewer": frappe.session.user},
		fields=["score", "recommendation", "comments", "reviewed_on"],
	)
	return rows[0] if rows else None


def add_review(proposal: str, score: int, recommendation: str, comments: str | None = None):
	doc = frappe.get_doc("Hive Talk Proposal", proposal)
	if not can_review(doc):
		frappe.throw(_("You are not a reviewer for this event."), frappe.PermissionError)
	if doc.status not in ("Submitted", "Under Review", "Waitlisted"):
		frappe.throw(_("This proposal has already been decided."))
	score = cint(score)
	if not 1 <= score <= 5:
		frappe.throw(_("Give a score from 1 to 5."))
	if recommendation not in RECOMMENDATIONS:
		frappe.throw(_("Choose a recommendation."))
	row = next((r for r in doc.reviews if r.reviewer == frappe.session.user), None) or doc.append(
		"reviews", {"reviewer": frappe.session.user}
	)
	row.update(
		{
			"score": score,
			"recommendation": recommendation,
			"comments": comments,
			"reviewed_on": now_datetime(),
		}
	)
	if doc.status == "Submitted":
		doc.status = "Under Review"
	doc.flags.ignore_permissions = True
	doc.save()
	recompute(doc.event)
	return my_review(doc.name)


def recompute(event: str):
	"""Average and weighted scores of every proposal of the event (the weighting uses the overall mean)."""
	reviews = frappe.db.sql(
		"""select r.parent, r.score from `tabHive Proposal Review` r
		inner join `tabHive Talk Proposal` p on p.name = r.parent and r.parenttype = 'Hive Talk Proposal'
		where p.event = %s and r.score > 0""",
		event,
		as_dict=True,
	)
	scores: dict = {}
	for r in reviews:
		scores.setdefault(r.parent, []).append(cint(r.score))
	everything = [s for values in scores.values() for s in values]
	mean = sum(everything) / len(everything) if everything else 0
	weight = cint(get_settings().min_reviews) or 2
	for name in frappe.get_all("Hive Talk Proposal", filters={"event": event}, pluck="name"):
		values = scores.get(name, [])
		frappe.db.set_value(
			"Hive Talk Proposal",
			name,
			{
				"average_score": round(sum(values) / len(values), 2) if values else 0,
				"weighted_score": calc.weighted_score(values, mean, weight) or 0,
				"review_count": len(values),
			},
			update_modified=False,
		)


# ---------------------------------------------------------------- deciding


def get_or_create_speaker(name, email, company=None, designation=None, bio=None) -> str:
	existing = frappe.db.get_value("Hive Speaker", {"email": email}, "name") if email else None
	if existing:
		return existing
	speaker = frappe.get_doc(
		{
			"doctype": "Hive Speaker",
			"full_name": name,
			"email": email,
			"company": company,
			"designation": designation,
			"bio": bio,
			"user": email if email and frappe.db.exists("User", email) else None,
		}
	)
	speaker.insert(ignore_permissions=True)
	return speaker.name


def decide(proposal: str, decision: str, notes: str | None = None):
	doc = frappe.get_doc("Hive Talk Proposal", proposal)
	if not can_decide(doc):
		frappe.throw(_("Only the event's organisers can decide on proposals."), frappe.PermissionError)
	if decision not in DECISIONS:
		frappe.throw(_("Choose Accepted, Waitlisted or Rejected."))
	if doc.status in ("Accepted", "Withdrawn"):
		frappe.throw(_("This proposal is already {0}.").format(_(doc.status).lower()))
	minimum = cint(get_settings().min_reviews)
	if decision == "Accepted" and minimum and len(doc.reviews) < minimum:
		frappe.msgprint(
			_("Accepted with {0} review(s); {1} are usually needed.").format(len(doc.reviews), minimum),
			indicator="orange",
			alert=True,
		)
	doc.status = decision
	doc.decision_notes = notes or doc.decision_notes
	doc.decided_by = frappe.session.user
	doc.decided_on = now_datetime()
	if decision == "Accepted":
		doc.speaker = get_or_create_speaker(
			doc.speaker_name, doc.speaker_email, doc.speaker_company, doc.speaker_designation, doc.speaker_bio
		)
		session = frappe.get_doc(
			{
				"doctype": "Hive Session",
				"event": doc.event,
				"title": doc.title,
				"session_type": doc.session_type,
				"track": doc.track,
				"level": doc.level,
				"description": frappe.utils.escape_html(doc.abstract or "").replace("\n", "<br>"),
				"proposal": doc.name,
				"requires_booking": 1 if doc.session_type == "Workshop" else 0,
				"speakers": [
					{
						"speaker": doc.speaker,
						"role": "Instructor" if doc.session_type == "Workshop" else "Speaker",
					}
				],
			}
		)
		session.insert(ignore_permissions=True)
		doc.session = session.name
	doc.flags.ignore_permissions = True
	doc.save()
	from event_hive.utils import emails

	emails.proposal_decision(doc)
	return doc
