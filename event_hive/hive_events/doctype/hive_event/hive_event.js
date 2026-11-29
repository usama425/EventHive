frappe.provide("hive.forms");

// Hive Event: the event's own buttons (publish, open its pages, copy to next year's edition, cancel) and a
// headline with live ticket figures.
frappe.ui.form.on("Hive Event", {
	setup(frm) {
		frm.set_query("venue", () => ({ filters: { is_active: 1 } }));
	},

	refresh(frm) {
		if (frm.is_new()) return;
		const go = (page) => {
			frappe.route_options = { event: frm.doc.name };
			frappe.set_route(page);
		};
		frm.add_custom_button(__("Event Hub"), () => go("hive-event-hub"), __("Open"));
		frm.add_custom_button(__("Agenda Builder"), () => go("hive-agenda-builder"), __("Open"));
		frm.add_custom_button(__("Check-in"), () => go("hive-check-in"), __("Open"));
		frm.add_custom_button(__("Bookings"), () => frappe.set_route("List", "Hive Registration", { event: frm.doc.name }), __("Open"));
		frm.add_custom_button(__("Tickets"), () => frappe.set_route("List", "Hive Ticket", { event: frm.doc.name }), __("Open"));
		if (frm.doc.published && frm.doc.route) {
			frm.add_custom_button(__("Event Page"), () => window.open(`/${frm.doc.route}`, "_blank"), __("Open"));
		}

		if (frm.doc.status !== "Cancelled" && frm.doc.status !== "Completed") {
			const label = frm.doc.published ? __("Unpublish") : __("Publish");
			frm.add_custom_button(label, () =>
				frappe.xcall("event_hive.api.publish_event", { event: frm.doc.name, published: frm.doc.published ? 0 : 1 }).then(() => frm.reload_doc())
			);
			if (!frm.doc.published) frm.change_custom_button_type(label, null, "primary");
			frm.add_custom_button(__("Offer Freed Tickets to the Waitlist"), () =>
				frappe.xcall("event_hive.api.process_waitlist", { event: frm.doc.name }).then((r) =>
					frappe.show_alert({ message: __("{0} waitlist offer(s) sent", [r.offered.length]), indicator: "green" })
				), __("Actions"));
			frm.add_custom_button(__("Cancel the Event"), () => hive.forms.event.cancel_event(frm), __("Actions"));
		}
		frm.add_custom_button(__("Copy to a New Edition"), () => hive.forms.event.copy_event(frm), __("Actions"));
		frm.add_custom_button(__("Send an Announcement"), () => frappe.new_doc("Hive Announcement", { event: frm.doc.name }), __("Actions"));

		["Hive Ticket Type", "Hive Session", "Hive Sponsorship Package", "Hive Booth", "Hive Discount Code", "Hive Registration"].forEach((doctype) =>
			frm.add_custom_button(__(doctype.replace("Hive ", "")), () => frappe.new_doc(doctype, { event: frm.doc.name }), __("Create"))
		);
		hive.forms.event.show_stock(frm);
	},

});

hive.forms.event = {
	show_stock(frm) {
		frappe.xcall("event_hive.api.event_stock", { event: frm.doc.name }).then((stock) => {
			const left = stock.event_left == null ? __("no overall limit") : __("{0} left", [stock.event_left]);
			frm.dashboard.set_headline(
				`${__("{0} tickets sold", [stock.sold])} · ${__("{0} held for payment or approval", [stock.held])} · ${left}` +
					(frm.doc.checked_in_count ? ` · ${__("{0} checked in", [frm.doc.checked_in_count])}` : "")
			);
		});
	},

	copy_event(frm) {
		frappe.prompt(
			[
				{ fieldname: "event_name", fieldtype: "Data", label: __("Name of the New Edition"), reqd: 1, default: frm.doc.event_name.replace(/\d{4}/, (y) => String(cint(y) + 1)) },
				{ fieldname: "starts_on", fieldtype: "Datetime", label: __("Starts"), reqd: 1 },
			],
			(v) => frappe.xcall("event_hive.api.copy_event", { event: frm.doc.name, ...v }).then((name) => frappe.set_route("Form", "Hive Event", name)),
			__("Copy to a New Edition"),
			__("Copy")
		);
	},

	cancel_event(frm) {
		frappe.prompt(
			[
				{ fieldname: "reason", fieldtype: "Small Text", label: __("Why"), reqd: 1 },
				{ fieldname: "refund", fieldtype: "Select", label: __("Refund"), options: [{ value: "Full", label: __("Refund everything paid") }, { value: "None", label: __("No refunds") }], default: "Full" },
			],
			(v) =>
				frappe.confirm(__("Cancel {0} and every booking? This can't be undone.", [frm.doc.event_name.bold()]), () =>
					frappe.xcall("event_hive.api.cancel_event", { event: frm.doc.name, ...v }).then((r) => {
						frappe.msgprint(__("{0} booking(s) cancelled. Refunds are waiting for the finance team.", [r.cancelled_bookings]));
						frm.reload_doc();
					})
				),
			__("Cancel the Event"),
			__("Cancel Event")
		);
	},
};
