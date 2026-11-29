frappe.listview_settings["Hive Event"] = {
	add_fields: ["status", "starts_on"],
	get_indicator: (doc) => hive.indicator(doc.status),
};
