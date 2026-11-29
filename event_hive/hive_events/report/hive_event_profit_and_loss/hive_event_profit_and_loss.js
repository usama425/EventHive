frappe.query_reports["Hive Event Profit and Loss"] = {
	filters: [
		{ fieldname: "event", label: __("Event"), fieldtype: "Link", options: "Hive Event" },
		{ fieldname: "view", label: __("View"), fieldtype: "Select", options: ["By Event", "By Category"], default: "By Event" },
		{ fieldname: "from_date", label: __("Events From"), fieldtype: "Date" },
		{ fieldname: "to_date", label: __("Events To"), fieldtype: "Date" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && ["profit", "variance"].includes(column.fieldname) && data[column.fieldname] < 0) value = `<span class="text-danger">${value}</span>`;
		return value;
	},
};
