frappe.ui.form.on("Hive Announcement", {
	setup(frm) {
		frm.set_query("ticket_type", () => ({ filters: { event: frm.doc.event } }));
	},
	refresh(frm) {
		if (frm.is_new() || frm.doc.status === "Sent") return;
		frm.add_custom_button(frm.doc.send_after ? __("Schedule") : __("Send Now"), () =>
			frappe.xcall("event_hive.api.announcement_count", { name: frm.doc.name }).then((count) =>
				frappe.confirm(__("Send this announcement to {0} people?", [count]), () =>
					frappe.xcall("event_hive.api.send_announcement", { name: frm.doc.name }).then((r) => {
						frappe.show_alert({ message: r.status === "Sent" ? __("Sent to {0} people", [r.recipients]) : __("Scheduled"), indicator: "green" });
						frm.reload_doc();
					})
				)
			)
		).addClass("btn-primary");
	},
});
