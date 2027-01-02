"""TradeMind desktop client (Tkinter). Run: ``python -m hail.desktop``

Environment: HAIL_URL (default http://127.0.0.1:8080), HAIL_CA_BUNDLE (internal
certificate authority for TLS). It shares the backend with the browser client
and stores nothing locally.
"""

from __future__ import annotations

import os
import sys

from .api_client import HailClient, HailError, urllib_transport


def build_client() -> HailClient:
    url = os.environ.get("HAIL_URL", "http://127.0.0.1:8080")
    ca = os.environ.get("HAIL_CA_BUNDLE") or None
    return HailClient(url, transport=urllib_transport(ca_bundle=ca))


class DesktopApp:
    def __init__(self, root, client: HailClient):
        import tkinter as tk
        from tkinter import ttk, messagebox, simpledialog

        self.tk, self.ttk, self.messagebox, self.simpledialog = tk, ttk, messagebox, simpledialog
        self.root, self.client = root, client
        root.title("TradeMind — Made by HAIL · Desktop")
        root.geometry("1100x720")
        self._login()

    def _clear(self):
        for w in self.root.winfo_children():
            w.destroy()

    def _login(self):
        tk, ttk = self.tk, self.ttk
        f = ttk.Frame(self.root, padding=40); f.pack(fill="both", expand=True)
        ttk.Label(f, text="TradeMind", font=("Segoe UI", 18, "bold")).pack(pady=(0, 4))
        ttk.Label(f, text="Made by HAIL · HAIL AI infrastructure", foreground="#555").pack(pady=(0, 16))
        ttk.Label(f, text=f"Sign in to {self.client.base_url}").pack(pady=(0, 20))
        ttk.Label(f, text="Username").pack(anchor="w"); u = ttk.Entry(f); u.pack(fill="x", pady=(0, 8))
        ttk.Label(f, text="Password").pack(anchor="w"); p = ttk.Entry(f, show="*"); p.pack(fill="x", pady=(0, 16))
        err = ttk.Label(f, text="", foreground="#c0392b"); err.pack()

        def go():
            try:
                self.client.login(u.get().strip(), p.get())
                self._shell()
            except HailError as exc:
                err.config(text=exc.detail)
        ttk.Button(f, text="Sign in", command=go).pack()
        p.bind("<Return>", lambda e: go())

    def _shell(self):
        tk, ttk = self.tk, self.ttk
        self._clear()
        top = ttk.Frame(self.root, padding=(12, 8)); top.pack(fill="x")
        ttk.Label(top, text="TRADEMIND", font=("Segoe UI", 13, "bold")).pack(side="left")
        ttk.Label(top, text=f"  {self.client.user['username']} · {self.client.user['role']}  ·  backend {self.client.base_url}",
                  foreground="#555").pack(side="left")
        ttk.Button(top, text="Sign out", command=self._logout).pack(side="right")
        nb = ttk.Notebook(self.root); nb.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.tabs = {}
        for name in ("Memory", "Market", "Agents"):
            self.tabs[name] = ttk.Frame(nb, padding=12); nb.add(self.tabs[name], text=name)
        self._memory_tab(); self._market_tab(); self._agents_tab()

    def _logout(self):
        try:
            self.client.logout()
        except HailError:
            pass
        self._clear(); self._login()

    # ------------------------------------------------------------ memory
    def _memory_tab(self):
        tk, ttk = self.tk, self.ttk
        t = self.tabs["Memory"]
        row = ttk.Frame(t); row.pack(fill="x")
        self.q = ttk.Entry(row); self.q.pack(side="left", fill="x", expand=True)
        self.q.insert(0, "liquidity")
        ttk.Button(row, text="Search", command=self._search).pack(side="left", padx=6)
        ttk.Button(row, text="New document…", command=self._new_doc).pack(side="left")
        self.results = tk.Text(t, height=22, wrap="word", font=("Consolas", 10)); self.results.pack(fill="both", expand=True, pady=8)

    def _search(self):
        try:
            hits = self.client.search(self.q.get())
        except HailError as exc:
            self.messagebox.showerror("Search failed", exc.detail); return
        self.results.delete("1.0", "end")
        if not hits:
            self.results.insert("end", "No accessible documents matched.\n")
        for h in hits:
            self.results.insert("end", f"[{h['sensitivity']}] {h['title']}\n")
            self.results.insert("end", f"   source: {h['source']} · document {h['document_id']} · version {h['version']} · "
                                       f"author #{h['author_id']} · {h['created_at'][:10]}\n")
            self.results.insert("end", f"   {h['snippet'][:200]}\n\n")

    def _new_doc(self):
        sd, mb = self.simpledialog, self.messagebox
        title = sd.askstring("New document", "Title:", parent=self.root)
        if not title:
            return
        content = sd.askstring("New document", "Content:", parent=self.root)
        if not content:
            return
        try:
            d = self.client.create_document(title, content)
            mb.showinfo("Saved", f"Document {d['id']} saved as version {d['current_version']}.")
        except HailError as exc:
            mb.showerror("Save failed", exc.detail)

    # ------------------------------------------------------------ market
    def _market_tab(self):
        tk, ttk = self.tk, self.ttk
        t = self.tabs["Market"]
        row = ttk.Frame(t); row.pack(fill="x")
        ttk.Label(row, text="Source").pack(side="left"); self.src = ttk.Entry(row, width=12); self.src.insert(0, "yahoo"); self.src.pack(side="left", padx=4)
        ttk.Label(row, text="Symbol").pack(side="left"); self.key = ttk.Entry(row, width=14); self.key.insert(0, "GC=F"); self.key.pack(side="left", padx=4)
        ttk.Button(row, text="Fetch", command=self._fetch_market).pack(side="left")
        self.market_badge = ttk.Label(t, text="", font=("Segoe UI", 12, "bold")); self.market_badge.pack(anchor="w", pady=8)
        self.market_out = tk.Text(t, height=14, wrap="word", font=("Consolas", 10)); self.market_out.pack(fill="both", expand=True)

    def _fetch_market(self):
        import json

        try:
            d = self.client.market(self.src.get().strip(), self.key.get().strip())
        except HailError as exc:
            self.market_badge.config(text="UNAVAILABLE", foreground="#c0392b")
            self.market_out.delete("1.0", "end")
            self.market_out.insert("end", f"Source unavailable and no usable cached data.\n{exc.detail}")
            return
        if d["is_live"]:
            self.market_badge.config(text="● LIVE — fetched just now", foreground="#1e8449")
        else:
            age = d["age_seconds"]
            self.market_badge.config(text=f"● CACHED — NOT live · fetched {age}s ago · source {d['source']}", foreground="#b9770e")
        self.market_out.delete("1.0", "end")
        self.market_out.insert("end", json.dumps(d["data"], indent=2))

    # ------------------------------------------------------------ agents
    def _agents_tab(self):
        tk, ttk = self.tk, self.ttk
        t = self.tabs["Agents"]
        row = ttk.Frame(t); row.pack(fill="x")
        ttk.Label(row, text="Agent").pack(side="left"); self.agent = ttk.Entry(row, width=16); self.agent.insert(0, "research-agent-1"); self.agent.pack(side="left", padx=4)
        ttk.Label(row, text="Task").pack(side="left"); self.task_type = ttk.Combobox(row, width=18); self.task_type.pack(side="left", padx=4)
        ttk.Label(row, text="Mode").pack(side="left"); self.mode = ttk.Combobox(row, values=["approval", "autonomous"], width=11, state="readonly"); self.mode.set("approval"); self.mode.pack(side="left", padx=4)
        ttk.Label(row, text="Payload JSON").pack(side="left"); self.payload = ttk.Entry(row, width=30); self.payload.insert(0, '{"query": "liquidity"}'); self.payload.pack(side="left", padx=4)
        ttk.Button(row, text="Submit", command=self._submit).pack(side="left")
        self.tasks_box = tk.Text(t, height=12, wrap="word", font=("Consolas", 10)); self.tasks_box.pack(fill="both", expand=True, pady=8)
        appr = ttk.Frame(t); appr.pack(fill="x")
        ttk.Button(appr, text="Refresh", command=self._refresh_tasks).pack(side="left")
        ttk.Button(appr, text="Approve next", command=lambda: self._decide(True)).pack(side="left", padx=4)
        ttk.Button(appr, text="Reject next", command=lambda: self._decide(False)).pack(side="left")
        try:
            self.task_type["values"] = self.client.request("GET", "/api/agents/tools")["task_types"]
            self.task_type.current(0)
        except HailError:
            pass
        self._refresh_tasks()

    def _submit(self):
        import json

        try:
            payload = json.loads(self.payload.get() or "{}")
            task = self.client.submit_task(self.agent.get().strip(), self.task_type.get(), payload, self.mode.get())
            self.messagebox.showinfo("Task", f"Task {task['id']}: {task['status']}" + (f" · {task['model_used']}" if task.get("model_used") else ""))
        except (HailError, ValueError) as exc:
            self.messagebox.showerror("Task failed", getattr(exc, "detail", str(exc)))
        self._refresh_tasks()

    def _refresh_tasks(self):
        self.tasks_box.delete("1.0", "end")
        try:
            for t in self.client.tasks():
                model = t.get("model_used") or "—"
                switched = " (switched)" if (t.get("provider_report") or {}).get("switched") else ""
                self.tasks_box.insert("end", f"#{t['id']} {t['task_type']:<18} mode {t['mode']:<10} {t['status']:<17} model {model}{switched}")
                if t.get("error"):
                    self.tasks_box.insert("end", f"\n      error: {t['error']}")
                self.tasks_box.insert("end", "\n")
            pend = self.client.approvals()
            if pend:
                self.tasks_box.insert("end", "\nPending approvals:\n")
                for a in pend:
                    self.tasks_box.insert("end", f"  approval {a['id']} task {a['task_id']} step {a['step_index']}: {a['action']} → {a['target']}\n"
                                                f"      expected: {a['expected_changes']} | permission: {a['permission']} | risks: {'; '.join(a['risks'])}\n")
        except HailError as exc:
            self.tasks_box.insert("end", f"Could not load tasks: {exc.detail}")

    def _decide(self, approve: bool):
        try:
            pend = self.client.approvals()
            if not pend:
                self.messagebox.showinfo("Approvals", "Nothing pending."); return
            a = pend[0]
            ok = self.messagebox.askyesno("Approval", f"{a['action']}\nTarget: {a['target']}\nExpected: {a['expected_changes']}\n"
                                                        f"Risks: {'; '.join(a['risks'])}\n\n{'Approve' if approve else 'Reject'}?")
            if ok:
                self.client.decide(a["id"], approve)
        except HailError as exc:
            self.messagebox.showerror("Decision failed", exc.detail)
        self._refresh_tasks()


def main() -> int:
    try:
        import tkinter as tk
    except ImportError:
        print("Tkinter is not available on this system; use the browser client instead.", file=sys.stderr)
        return 1
    root = tk.Tk()
    DesktopApp(root, build_client())
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
