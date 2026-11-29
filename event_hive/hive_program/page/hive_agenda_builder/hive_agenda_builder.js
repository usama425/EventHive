// Agenda Builder: the event's days as a grid of rooms (columns) and time (rows, 15 minutes each).
// Drag a session from the list on the right onto the grid, or move it to another room or time; click it to
// change its times or take it off the agenda; click an empty slot to add a break or a new session.
// A room can't be double-booked; a speaker booked in two places at once is outlined in red. Other
// organisers' changes appear live.
frappe.pages["hive-agenda-builder"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Agenda Builder"), single_column: true });
	wrapper.builder = new hive.AgendaBuilder(page);
};

frappe.pages["hive-agenda-builder"].on_page_show = function (wrapper) {
	if (!wrapper.builder) return;
	if (frappe.route_options && frappe.route_options.event) {
		wrapper.builder.event_field.set_value(frappe.route_options.event);
		frappe.route_options = null;
		return;
	}
	wrapper.builder.load();
};

hive.SLOT = 15; // minutes per row
hive.ROW = 18; // pixels per row

hive.AgendaBuilder = class AgendaBuilder {
	constructor(page) {
		this.page = page;
		this.day = null;
		this.make();
		frappe.realtime.on("hive_agenda", (data) => {
			if (data && data.event === this.event && frappe.get_route()[0] === "hive-agenda-builder" && !this.busy) this.load();
		});
	}

	make() {
		this.event_field = this.page.add_field({
			fieldtype: "Link",
			fieldname: "event",
			options: "Hive Event",
			label: __("Event"),
			default: localStorage.getItem("hive_agenda_event") || "",
			change: () => {
				this.event = this.event_field.get_value();
				localStorage.setItem("hive_agenda_event", this.event || "");
				this.day = null;
				this.load();
			},
		});
		this.event = this.event_field.get_value();
		this.page.set_primary_action(__("New Session"), () => this.new_session({}));
		this.page.add_inner_button(__("Sessions"), () => frappe.set_route("List", "Hive Session", { event: this.event }));
		this.page.add_inner_button(__("Print Run Sheet"), () => {
			if (!this.event) return;
			window.open(`/printview?doctype=${encodeURIComponent("Hive Event")}&name=${encodeURIComponent(this.event)}&format=${encodeURIComponent("EventHive Run Sheet")}`);
		});
		this.$body = $(`<div class="hive-agenda"></div>`).appendTo(this.page.body);
	}

	load() {
		if (!this.event) {
			this.$body.html(`<div class="hive-empty">${__("Choose an event above.")}</div>`);
			return;
		}
		frappe.xcall("event_hive.api.agenda_data", { event: this.event }).then((data) => {
			this.data = data;
			if (!this.day || !data.days.find((d) => d.date === this.day)) this.day = data.days.length ? data.days[0].date : null;
			this.render();
		});
	}

	columns() {
		const rooms = this.data.rooms.length ? this.data.rooms : [{ name: "", room_name: __("Sessions") }];
		return rooms;
	}

	render() {
		const data = this.data;
		const day = data.days.find((d) => d.date === this.day);
		this.page.set_title(`${__("Agenda Builder")} · ${data.event.title}`);
		const clash_names = new Set(data.clashes.flatMap((c) => [c.a, c.b]));
		const tabs = data.days
			.map((d) => `<button class="btn btn-sm ${d.date === this.day ? "btn-primary" : "btn-default"}" data-day="${d.date}">${hive.escape(d.label)}</button>`)
			.join(" ");
		const rows = day ? (day.end - day.start) / hive.SLOT : 0;
		const hours = [];
		if (day) for (let m = day.start; m < day.end; m += 60) hours.push(`<div class="hive-agenda__hour" style="top:${((m - day.start) / hive.SLOT) * hive.ROW}px">${hive.minutes(m)}</div>`);
		const cols = this.columns()
			.map((room) => {
				const items = data.sessions.filter((s) => s.session_date === this.day && (s.room || "") === (room.name || "") && s.start != null);
				const blocks = items.map((s) => this.block(s, day, clash_names.has(s.name))).join("");
				return `<div class="hive-agenda__col">
					<div class="hive-agenda__room">${hive.escape(room.room_name)}${room.capacity ? `<span class="text-muted small"> · ${room.capacity}</span>` : ""}</div>
					<div class="hive-agenda__lane" data-room="${hive.escape(room.name || "")}" style="height:${rows * hive.ROW}px">${blocks}</div>
				</div>`;
			})
			.join("");
		const unscheduled = data.sessions
			.filter((s) => !s.session_date || s.start == null)
			.map(
				(s) => `<div class="hive-agenda__card" draggable="true" data-session="${hive.escape(s.name)}" style="border-left-color:${s.color}">
					<b>${hive.escape(s.title)}</b><div class="text-muted small">${hive.escape(__(s.session_type))} · ${this.duration(s)} ${__("min")}${s.speakers.length ? " · " + hive.escape(s.speakers.map((p) => p.name).join(", ")) : ""}</div>
				</div>`
			)
			.join("");
		const clashes = data.clashes
			.map((c) => {
				const a = data.sessions.find((s) => s.name === c.a) || {};
				const b = data.sessions.find((s) => s.name === c.b) || {};
				const what = c.kind === "room" ? __("Same room") : __("Same speaker");
				return `<li><b>${what}</b>: ${hive.escape(a.title)} / ${hive.escape(b.title)}</li>`;
			})
			.join("");
		this.$body.html(`
			<div class="hive-agenda__toolbar">${tabs || `<span class="text-muted">${__("The event has no days yet: set its start and end.")}</span>`}</div>
			<div class="hive-agenda__layout">
				<div class="hive-agenda__grid">
					<div class="hive-agenda__hours" style="height:${rows * hive.ROW + 34}px">${hours.join("")}</div>
					<div class="hive-agenda__cols">${cols}</div>
				</div>
				<div class="hive-agenda__side">
					<div class="hive-agenda__side-title">${__("Not on the agenda yet")}</div>
					<div class="hive-agenda__unscheduled" data-room="__list">${unscheduled || `<div class="text-muted small">${__("Every session has a slot.")}</div>`}</div>
					${clashes ? `<div class="hive-agenda__side-title text-danger">${__("Clashes")}</div><ul class="hive-agenda__clashes">${clashes}</ul>` : ""}
					<div class="hive-agenda__legend">${data.tracks.map((t) => `<span><i style="background:${t.color}"></i>${hive.escape(t.name)}</span>`).join("")}</div>
				</div>
			</div>`);
		this.bind(day);
	}

	duration(s) {
		if (s.start != null && s.end != null) return s.end - s.start;
		return { Workshop: 180, Keynote: 45, Panel: 60, "Lightning Talk": 15, Break: 30, Lunch: 60, Networking: 60 }[s.session_type] || 45;
	}

	block(s, day, clash) {
		const top = ((s.start - day.start) / hive.SLOT) * hive.ROW;
		const height = Math.max(hive.ROW, ((s.end - s.start) / hive.SLOT) * hive.ROW - 2);
		const speakers = s.speakers.map((p) => p.name).join(", ");
		const seats = s.requires_booking ? ` · ${s.booked}/${s.capacity || "∞"}` : "";
		return `<div class="hive-agenda__session ${clash ? "hive-agenda__session--clash" : ""} ${s.published ? "" : "hive-agenda__session--hidden"}"
			draggable="true" data-session="${hive.escape(s.name)}" style="top:${top}px;height:${height}px;border-left-color:${s.color}" title="${hive.escape(s.title)}">
			<div class="hive-agenda__time">${hive.minutes(s.start)}–${hive.minutes(s.end)}${seats}</div>
			<div class="hive-agenda__title">${hive.escape(s.title)}</div>
			${speakers ? `<div class="hive-agenda__speakers">${hive.escape(speakers)}</div>` : ""}
		</div>`;
	}

	bind(day) {
		const me = this;
		this.$body.find("[data-day]").on("click", function () {
			me.day = $(this).data("day");
			me.render();
		});
		this.$body.find("[draggable=true]").on("dragstart", function (e) {
			e.originalEvent.dataTransfer.setData("text/plain", $(this).data("session"));
			const rect = this.getBoundingClientRect();
			me.grab = $(this).hasClass("hive-agenda__session") ? e.originalEvent.clientY - rect.top : 0;
		});
		this.$body.find(".hive-agenda__lane, .hive-agenda__unscheduled")
			.on("dragover", (e) => {
				e.preventDefault();
				$(e.currentTarget).addClass("hive-agenda--over");
			})
			.on("dragleave", (e) => $(e.currentTarget).removeClass("hive-agenda--over"))
			.on("drop", function (e) {
				e.preventDefault();
				$(this).removeClass("hive-agenda--over");
				const name = e.originalEvent.dataTransfer.getData("text/plain");
				const session = me.data.sessions.find((s) => s.name === name);
				if (!session) return;
				const room = $(this).data("room");
				if (room === "__list") {
					me.save(frappe.xcall("event_hive.api.unschedule_session", { session: name }));
					return;
				}
				if (!day) return;
				const y = e.originalEvent.clientY - this.getBoundingClientRect().top - (me.grab || 0);
				const start = Math.max(day.start, day.start + Math.round(y / hive.ROW) * hive.SLOT);
				const length = me.duration(session);
				me.schedule(name, me.day, start, Math.min(24 * 60 - 1, start + length), room || null);
			});
		this.$body.find(".hive-agenda__session").on("click", function (e) {
			e.stopPropagation();
			me.edit(me.data.sessions.find((s) => s.name === $(this).data("session")));
		});
		this.$body.find(".hive-agenda__card").on("click", function () {
			me.edit(me.data.sessions.find((s) => s.name === $(this).data("session")));
		});
		this.$body.find(".hive-agenda__lane").on("click", function (e) {
			if (e.target !== this || !day) return;
			const y = e.originalEvent ? e.originalEvent.offsetY : e.offsetY;
			const start = day.start + Math.floor(y / hive.ROW) * hive.SLOT;
			me.new_session({ session_date: me.day, start, end: start + 45, room: $(this).data("room") || null });
		});
	}

	save(promise) {
		this.busy = true;
		return promise
			.then((r) => {
				if (r && r.clashes && r.clashes.length) frappe.show_alert({ message: __("{0} clash(es) on the agenda", [r.clashes.length]), indicator: "orange" });
				this.load();
			})
			.finally(() => (this.busy = false));
	}

	schedule(session, date, start, end, room) {
		return this.save(frappe.xcall("event_hive.api.schedule_session", { session, session_date: date, start, end, room }));
	}

	time_options() {
		const out = [];
		for (let m = 6 * 60; m <= 23 * 60; m += hive.SLOT) out.push(hive.minutes(m));
		return out;
	}

	to_minutes(text) {
		const [h, m] = (text || "0:0").split(":").map(cint);
		return h * 60 + m;
	}

	edit(s) {
		if (!s) return;
		const length = this.duration(s);
		const start = s.start != null ? s.start : this.data.days.length ? this.data.days.find((d) => d.date === this.day).start : 9 * 60;
		const rooms = this.columns();
		const d = new frappe.ui.Dialog({
			title: s.title,
			fields: [
				{ fieldname: "date", fieldtype: "Select", label: __("Day"), options: this.data.days.map((x) => ({ value: x.date, label: x.label })), default: s.session_date || this.day },
				{ fieldname: "room", fieldtype: "Select", label: __("Room"), options: rooms.map((r) => ({ value: r.name || "", label: r.room_name })), default: s.room || (rooms[0] || {}).name || "" },
				{ fieldname: "col", fieldtype: "Column Break" },
				{ fieldname: "start", fieldtype: "Select", label: __("Starts"), options: this.time_options(), default: hive.minutes(start) },
				{ fieldname: "end", fieldtype: "Select", label: __("Ends"), options: this.time_options(), default: hive.minutes(Math.min(23 * 60, start + length)) },
			],
			primary_action_label: __("Save"),
			primary_action: (v) => {
				d.hide();
				this.schedule(s.name, v.date, this.to_minutes(v.start), this.to_minutes(v.end), v.room || null);
			},
			secondary_action_label: s.start != null ? __("Take Off the Agenda") : __("Open Session"),
			secondary_action: () => {
				d.hide();
				if (s.start != null) this.save(frappe.xcall("event_hive.api.unschedule_session", { session: s.name }));
				else frappe.set_route("Form", "Hive Session", s.name);
			},
		});
		d.show();
		if (s.start != null) {
			d.add_custom_action(__("Open Session"), () => frappe.set_route("Form", "Hive Session", s.name));
		}
	}

	new_session(slot) {
		if (!this.event) return;
		const rooms = this.columns();
		const d = new frappe.ui.Dialog({
			title: __("New Session"),
			fields: [
				{ fieldname: "title", fieldtype: "Data", label: __("Title"), reqd: 1 },
				{ fieldname: "session_type", fieldtype: "Select", label: __("Type"), options: ["Talk", "Keynote", "Panel", "Workshop", "Lightning Talk", "Fireside Chat", "Break", "Lunch", "Networking", "Registration", "Other"], default: "Talk" },
				{ fieldname: "track", fieldtype: "Link", options: "Hive Track", label: __("Track") },
				{ fieldname: "col", fieldtype: "Column Break" },
				{ fieldname: "date", fieldtype: "Select", label: __("Day"), options: [{ value: "", label: __("Not on the agenda yet") }, ...this.data.days.map((x) => ({ value: x.date, label: x.label }))], default: slot.session_date || "" },
				{ fieldname: "start", fieldtype: "Select", label: __("Starts"), options: this.time_options(), default: hive.minutes(slot.start || 9 * 60) },
				{ fieldname: "end", fieldtype: "Select", label: __("Ends"), options: this.time_options(), default: hive.minutes(slot.end || 9 * 60 + 45) },
				{ fieldname: "room", fieldtype: "Select", label: __("Room"), options: rooms.map((r) => ({ value: r.name || "", label: r.room_name })), default: slot.room || (rooms[0] || {}).name || "" },
			],
			primary_action_label: __("Add"),
			primary_action: (v) => {
				d.hide();
				const args = { event: this.event, title: v.title, session_type: v.session_type, track: v.track || null };
				if (v.date) Object.assign(args, { session_date: v.date, start: this.to_minutes(v.start), end: this.to_minutes(v.end), room: v.room || null });
				this.save(frappe.xcall("event_hive.api.add_session", args));
			},
		});
		d.show();
	}
};
