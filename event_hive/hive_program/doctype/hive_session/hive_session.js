frappe.provide("hive.forms");

// Hive Session: rooms are limited to the event's venue; speakers come from the speaker records.
frappe.ui.form.on("Hive Session", {
	setup(frm) {
		frm.set_query("room", () => ({ filters: { venue: frm.venue || "", is_active: 1 } }));
		frm.set_query("speaker", "speakers", () => ({ filters: { is_active: 1 } }));
	},
	onload(frm) {
		hive.forms.session.load_venue(frm);
	},
	event(frm) {
		hive.forms.session.load_venue(frm);
	},
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Agenda Builder"), () => {
			frappe.route_options = { event: frm.doc.event };
			frappe.set_route("hive-agenda-builder");
		});
		if (frm.doc.requires_booking) {
			frm.add_custom_button(__("Seat Bookings"), () => frappe.set_route("List", "Hive Session Booking", { session: frm.doc.name }), __("Open"));
			frm.add_custom_button(
				__("Check-in at the Door"),
				() => {
					frappe.route_options = { event: frm.doc.event, session: frm.doc.name };
					frappe.set_route("hive-check-in");
				},
				__("Open")
			);
			frm.dashboard.set_headline(__("{0} of {1} seats booked · {2} checked in", [frm.doc.booked, frm.doc.capacity || "∞", frm.doc.checked_in]));
		}
	},
});

hive.forms.session = {
	load_venue(frm) {
		if (!frm.doc.event) return;
		frappe.db.get_value("Hive Event", frm.doc.event, "venue").then((r) => (frm.venue = (r.message || {}).venue));
	},
};
