// Hive Registration: a booking. Place it, approve it, take its payment, cancel it with a refund, or send the
// buyer their link again.
frappe.ui.form.on("Hive Registration", {
	setup(frm) {
		frm.set_query("ticket_type", "lines", () => ({ filters: { event: frm.doc.event, is_active: 1 } }));
		frm.set_query("discount_code", () => ({ filters: { is_active: 1 } }));
	},

	refresh(frm) {
		if (frm.is_new()) return;
		const s = frm.doc.status;
		const call = (method, args, done) =>
			frappe.xcall(`event_hive.api.${method}`, { registration: frm.doc.name, ...(args || {}) }).then((r) => {
				done && done(r);
				frm.reload_doc();
			});
		if (s === "Draft") {
			frm.add_custom_button(__("Book: Paying at the Desk"), () => call("place_booking", { payment_method: "At the Desk" })).addClass("btn-primary");
			frm.add_custom_button(__("Book: Send Bank Transfer Details"), () => call("place_booking", { payment_method: "Bank Transfer" }));
		}
		if (s === "Pending Approval" && hive.can("Hive Organizer")) {
			frm.add_custom_button(__("Approve"), () => call("approve_booking")).addClass("btn-primary");
			frm.add_custom_button(__("Turn Down"), () =>
				frappe.prompt({ fieldname: "reason", fieldtype: "Small Text", label: __("Reason (sent to the buyer)"), reqd: 1 }, (v) => call("reject_booking", v), __("Turn Down"))
			);
		}
		if (s === "Pending Payment" && flt(frm.doc.outstanding_amount) > 0) {
			frm.add_custom_button(__("Take Payment"), () =>
				hive.payment_dialog({ doctype: frm.doctype, name: frm.doc.name, amount: frm.doc.outstanding_amount, currency: frm.doc.currency, after: () => frm.reload_doc() })
			).addClass("btn-primary");
			if (hive.can("Hive Organizer")) {
				frm.add_custom_button(__("Confirm Without Payment"), () =>
					frappe.confirm(__("Issue the tickets now and collect the payment later?"), () => call("confirm_booking")), __("Actions"));
			}
		}
		if (["Confirmed", "Pending Payment", "Pending Approval"].includes(s) && hive.can("Hive Organizer", "Hive Finance")) {
			frm.add_custom_button(__("Cancel Booking"), () => hive.cancel_booking_dialog(frm.doc.name, () => frm.reload_doc()), __("Actions"));
		}
		if (["Confirmed", "Pending Payment", "Pending Approval"].includes(s)) {
			frm.add_custom_button(__("Email the Buyer Again"), () =>
				call("resend_confirmation", {}, () => frappe.show_alert({ message: __("Email queued"), indicator: "green" })), __("Actions"));
			frm.add_custom_button(__("Copy the Booking Link"), () =>
				frappe.xcall("event_hive.api.booking_link", { registration: frm.doc.name }).then((url) => hive.copy(url, __("Booking link copied"))), __("Actions"));
		}
		if (s === "Confirmed") {
			frm.add_custom_button(__("Tickets"), () => frappe.set_route("List", "Hive Ticket", { registration: frm.doc.name }), __("Open"));
		}
		frm.add_custom_button(__("Payments"), () => frappe.set_route("List", "Hive Payment", { against: frm.doc.name }), __("Open"));
		if (s === "Pending Payment" && frm.doc.hold_until) {
			frm.dashboard.set_headline(__("Tickets held until {0}; then they go back on sale.", [frappe.datetime.str_to_user(frm.doc.hold_until)]));
		}
		if (s === "Cancelled" && flt(frm.doc.refund_due) > 0) {
			frm.dashboard.set_headline(__("Refund owed: {0}", [format_currency(frm.doc.refund_due, frm.doc.currency)]), "orange");
		}
	},

	buyer_name(frm) {
		const first = (frm.doc.lines || [])[0];
		if (first && !first.attendee_name) frappe.model.set_value(first.doctype, first.name, "attendee_name", frm.doc.buyer_name);
	},
});
