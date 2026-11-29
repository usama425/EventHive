frappe.ui.form.on("EventHive Settings", {
	refresh(frm) {
		if (!frappe.user.has_role(["System Manager", "Hive Manager"])) return;
		frm.add_custom_button(__("Load Sample Data"), () =>
			frappe.confirm(
				__("Add three sample events with bookings, payments, an agenda, proposals and sponsors? Emails are not sent."),
				() =>
					frappe.call({
						method: "event_hive.api.load_sample_data",
						freeze: true,
						freeze_message: __("Building the sample events..."),
						callback: () => frappe.msgprint(__("Sample data loaded. Open the EventHive workspace to look around.")),
					})
			)
		);
	},
});
