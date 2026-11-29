frappe.provide("hive.forms");

// Hive Ticket: one admission. Print the badge, pass the ticket on, book a workshop seat, cancel it.
frappe.ui.form.on("Hive Ticket", {
	refresh(frm) {
		if (frm.is_new()) return;
		const valid = frm.doc.status === "Valid";
		frm.add_custom_button(__("Print Badge"), () => hive.print_badge(frm.doc.name));
		if (valid && !frm.doc.checked_in) {
			frm.add_custom_button(__("Pass the Ticket On"), () => hive.transfer_dialog(frm.doc.name, () => frm.reload_doc()), __("Actions"));
		}
		if (valid) {
			frm.add_custom_button(__("Book a Workshop Seat"), () => hive.forms.ticket.book_seat(frm), __("Actions"));
			frm.add_custom_button(__("Email the Ticket Again"), () =>
				frappe.xcall("event_hive.api.resend_ticket", { ticket: frm.doc.name }).then(() => frappe.show_alert({ message: __("Email queued"), indicator: "green" })), __("Actions"));
			frm.add_custom_button(__("Copy the Ticket Link"), () =>
				frappe.xcall("event_hive.api.ticket_link", { ticket: frm.doc.name }).then((url) => hive.copy(url, __("Ticket link copied"))), __("Actions"));
		}
		if (valid && hive.can("Hive Organizer", "Hive Finance")) {
			frm.add_custom_button(__("Cancel Ticket"), () =>
				frappe.prompt(
					[
						{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
						{ fieldname: "refund", fieldtype: "Currency", label: __("Refund"), options: frm.doc.currency, default: 0, description: __("Left as a draft refund for the finance team. 0 = no refund.") },
					],
					(v) => frappe.xcall("event_hive.api.cancel_ticket", { ticket: frm.doc.name, reason: v.reason, refund: flt(v.refund) }).then(() => frm.reload_doc()),
					__("Cancel Ticket"),
					__("Cancel Ticket")
				), __("Actions"));
		}
		frm.add_custom_button(__("Booking"), () => frappe.set_route("Form", "Hive Registration", frm.doc.registration), __("Open"));
		frm.add_custom_button(__("Check-ins"), () => frappe.set_route("List", "Hive Check In", { ticket: frm.doc.name }), __("Open"));
		frm.add_custom_button(__("Workshop Seats"), () => frappe.set_route("List", "Hive Session Booking", { ticket: frm.doc.name }), __("Open"));
		if (frm.doc.checked_in) {
			frm.dashboard.set_headline(__("Checked in {0} time(s), first at {1}.", [frm.doc.check_ins, frappe.datetime.str_to_user(frm.doc.first_check_in)]), "green");
		}
	},

});

hive.forms.ticket = {
	book_seat(frm) {
		frappe.prompt(
			{
				fieldname: "session",
				fieldtype: "Link",
				options: "Hive Session",
				label: __("Session"),
				reqd: 1,
				get_query: () => ({ filters: { event: frm.doc.event, requires_booking: 1, status: "Scheduled" } }),
			},
			(v) =>
				frappe.xcall("event_hive.api.book_seat", { ticket: frm.doc.name, session: v.session }).then((status) =>
					frappe.show_alert({ message: status === "Booked" ? __("Seat booked") : __("The session is full: added to its waitlist"), indicator: status === "Booked" ? "green" : "orange" })
				),
			__("Book a Workshop Seat"),
			__("Book")
		);
	},
};
