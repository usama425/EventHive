frappe.listview_settings["Hive Ticket"] = {
	add_fields: ["status", "checked_in"],
	get_indicator(doc) {
		if (doc.status === "Cancelled") return [__("Cancelled"), "red", "status,=,Cancelled"];
		if (doc.checked_in) return [__("Checked In"), "green", "checked_in,=,1"];
		return [__("Valid"), "blue", "status,=,Valid"];
	},
	onload(listview) {
		listview.page.add_inner_button(__("Check-in"), () => {
			const event = (listview.filters.find((f) => f[1] === "event") || [])[3];
			frappe.route_options = event ? { event } : null;
			frappe.set_route("hive-check-in");
		});
	},
};
