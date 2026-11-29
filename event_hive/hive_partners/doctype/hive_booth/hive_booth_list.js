frappe.listview_settings["Hive Booth"] = {
	add_fields: ["status"],
	get_indicator: (doc) => hive.indicator(doc.status),
};
