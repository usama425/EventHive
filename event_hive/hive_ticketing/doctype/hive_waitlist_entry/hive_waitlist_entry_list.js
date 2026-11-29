frappe.listview_settings["Hive Waitlist Entry"] = {
	add_fields: ["status"],
	get_indicator: (doc) => hive.indicator(doc.status),
};
