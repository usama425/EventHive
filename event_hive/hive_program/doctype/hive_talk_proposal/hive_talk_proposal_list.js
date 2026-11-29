frappe.listview_settings["Hive Talk Proposal"] = {
	add_fields: ["status", "weighted_score"],
	get_indicator: (doc) => hive.indicator(doc.status),
};
