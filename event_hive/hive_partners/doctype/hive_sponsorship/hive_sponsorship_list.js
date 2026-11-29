frappe.listview_settings["Hive Sponsorship"] = {
	add_fields: ["status", "payment_status"],
	get_indicator: (doc) => hive.indicator(doc.status),
};
