// Hive Talk Proposal: reviewers score it (without seeing the speaker when blind review is on, or each
// other's scores); organisers decide.
frappe.ui.form.on("Hive Talk Proposal", {
	refresh(frm) {
		if (frm.is_new()) return;
		const open = ["Submitted", "Under Review", "Waitlisted"].includes(frm.doc.status);
		if (open && hive.can("Hive Organizer", "Hive Reviewer")) {
			frm.add_custom_button(__("Review"), () => hive.review_dialog(frm.doc.name, () => frm.reload_doc())).addClass("btn-primary");
		}
		if (open && hive.can("Hive Organizer")) {
			["Accepted", "Waitlisted", "Rejected"].forEach((decision) =>
				frm.add_custom_button(__(decision === "Accepted" ? "Accept" : decision === "Waitlisted" ? "Put on the Reserve List" : "Decline"), () =>
					frappe.prompt(
						{ fieldname: "notes", fieldtype: "Small Text", label: __("Note for the Speaker"), default: frm.doc.decision_notes || "" },
						(v) => frappe.xcall("event_hive.api.decide_proposal", { proposal: frm.doc.name, decision, notes: v.notes || null }).then(() => frm.reload_doc()),
						__(decision),
						__("Send")
					), __("Decide"))
			);
		}
		if (frm.doc.session) {
			frm.add_custom_button(__("Session"), () => frappe.set_route("Form", "Hive Session", frm.doc.session), __("Open"));
		}
		if (!frm.perm[1] || !frm.perm[1].read) {
			frappe.xcall("event_hive.api.proposal_identity", { proposal: frm.doc.name }).then((who) => {
				if (who) {
					frm.set_intro(`${__("Speaker")}: <b>${hive.escape(who.speaker_name)}</b> · ${hive.escape(who.speaker_designation || "")} ${hive.escape(who.speaker_company || "")}`, "blue");
				} else {
					frm.set_intro(__("Blind review: the speaker's details are hidden from reviewers."), "gray");
				}
			});
		}
		frappe.xcall("event_hive.api.my_review", { proposal: frm.doc.name }).then((mine) => {
			if (mine) frm.dashboard.set_headline(__("Your review: {0} / 5 ({1})", [mine.score, __(mine.recommendation)]));
		});
	},
});
