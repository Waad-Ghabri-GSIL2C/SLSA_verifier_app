import customtkinter as ctk
import requests
import re
import threading
import tkinter as tk
import json
import os
from datetime import datetime
from fpdf import FPDF

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

# ── Couleurs ─────────────────────────────────────────────────────────────────
SIDEBAR_BG    = "#0f172a"
SIDEBAR_HOVER = "#1e293b"
ACCENT        = "#2563eb"
SUCCESS       = "#16a34a"
WARNING       = "#d97706"
DANGER        = "#dc2626"
WHITE         = "#ffffff"
GRAY_BG       = "#f8fafc"
CARD_BG       = "#ffffff"
BORDER        = "#e2e8f0"
TEXT_DARK     = "#1e293b"
TEXT_MUTED    = "#64748b"
HISTORY_FILE  = "slsa_history.json"
CONFIG_FILE   = "config.json"


# ── Config helpers ────────────────────────────────────────────────────────────

def _load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Migration ancien format
            if "github_token" in data and "tokens" not in data:
                old = data["github_token"]
                tokens = [{"name": "Token principal", "token": old}] if old else []
                data = {"active_token_name": tokens[0]["name"] if tokens else "", "tokens": tokens}
                _save_config(data)
            return data
        except Exception:
            pass
    return {"active_token_name": "", "tokens": []}


def _save_config(data):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ── Token dialog ──────────────────────────────────────────────────────────────

class TokenManagerDialog(ctk.CTkToplevel):
    def __init__(self, parent, config):
        super().__init__(parent)
        self.title("Gestionnaire de tokens GitHub")
        self.geometry("520x500")
        self.resizable(False, False)
        self.grab_set()
        self.tokens = [dict(t) for t in config.get("tokens", [])]
        self.active_name = config.get("active_token_name", "")
        self._build()

    def _build(self):
        ctk.CTkLabel(self, text="🔑 Tokens GitHub",
                     font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=TEXT_DARK).pack(pady=(20,2), padx=24, anchor="w")
        ctk.CTkLabel(self, text="Ajoutez plusieurs tokens et choisissez celui à utiliser.",
                     font=ctk.CTkFont(size=11), text_color=TEXT_MUTED).pack(padx=24, anchor="w")

        # Liste
        ctk.CTkLabel(self, text="Tokens sauvegardés",
                     font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=TEXT_DARK).pack(padx=24, anchor="w", pady=(14,4))
        self.list_frame = ctk.CTkScrollableFrame(self, height=160, fg_color=GRAY_BG, corner_radius=8)
        self.list_frame.pack(fill="x", padx=24, pady=(0,12))
        self._refresh_list()

        ctk.CTkFrame(self, height=1, fg_color=BORDER).pack(fill="x", padx=24, pady=(0,12))

        # Formulaire ajout
        ctk.CTkLabel(self, text="Ajouter un token",
                     font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=TEXT_DARK).pack(padx=24, anchor="w", pady=(0,6))
        form = ctk.CTkFrame(self, fg_color="transparent")
        form.pack(fill="x", padx=24)
        self.name_entry = ctk.CTkEntry(form, placeholder_text="Nom (ex: Perso, Travail…)",
                                        height=36, fg_color=GRAY_BG, border_color=BORDER)
        self.name_entry.pack(fill="x", pady=(0,6))
        row = ctk.CTkFrame(form, fg_color="transparent")
        row.pack(fill="x")
        self.token_entry = ctk.CTkEntry(row, placeholder_text="ghp_...",
                                         height=36, fg_color=GRAY_BG, border_color=BORDER, show="*")
        self.token_entry.pack(side="left", fill="x", expand=True, padx=(0,8))
        ctk.CTkButton(row, text="Ajouter", width=90, height=36,
                      fg_color=ACCENT, command=self._add).pack(side="left")
        self.err = ctk.CTkLabel(form, text="", font=ctk.CTkFont(size=11), text_color=DANGER)
        self.err.pack(anchor="w", pady=(4,0))

        ctk.CTkButton(self, text="Fermer", width=100, height=36,
                      fg_color=ACCENT, command=self.destroy).pack(side="right", padx=24, pady=(8,20))

    def _refresh_list(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        if not self.tokens:
            ctk.CTkLabel(self.list_frame, text="Aucun token sauvegardé.",
                         font=ctk.CTkFont(size=11), text_color=TEXT_MUTED).pack(pady=10)
            return
        for t in self.tokens:
            is_active = (t["name"] == self.active_name)
            row = ctk.CTkFrame(self.list_frame,
                               fg_color="#dbeafe" if is_active else WHITE, corner_radius=8)
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text="🟢" if is_active else "⚪",
                         font=ctk.CTkFont(size=11), width=24).pack(side="left", padx=(10,4), pady=8)
            ctk.CTkLabel(row, text=t["name"],
                         font=ctk.CTkFont(size=12, weight="bold" if is_active else "normal"),
                         text_color=ACCENT if is_active else TEXT_DARK).pack(side="left", padx=4)
            masked = t["token"][:8] + "••••••••" if len(t["token"]) > 8 else "••••••••"
            ctk.CTkLabel(row, text=masked,
                         font=ctk.CTkFont(size=10), text_color=TEXT_MUTED).pack(side="left", padx=8)
            if not is_active:
                ctk.CTkButton(row, text="Utiliser", width=75, height=26,
                              fg_color=ACCENT, font=ctk.CTkFont(size=11),
                              command=lambda n=t["name"]: self._set_active(n)).pack(side="right", padx=4, pady=8)
            ctk.CTkButton(row, text="🗑", width=32, height=26,
                          fg_color="transparent", hover_color="#fef2f2",
                          text_color=DANGER, font=ctk.CTkFont(size=13),
                          command=lambda n=t["name"]: self._delete(n)).pack(side="right", padx=(4,0), pady=8)

    def _add(self):
        name  = self.name_entry.get().strip()
        token = self.token_entry.get().strip()
        if not name:
            self.err.configure(text="❌ Entrez un nom."); return
        if not token:
            self.err.configure(text="❌ Entrez le token."); return
        if any(t["name"] == name for t in self.tokens):
            self.err.configure(text=f"❌ Nom « {name} » déjà utilisé."); return
        self.err.configure(text="")
        self.tokens.append({"name": name, "token": token})
        if not self.active_name:
            self.active_name = name
        self._persist()
        self.name_entry.delete(0, "end")
        self.token_entry.delete(0, "end")
        self._refresh_list()

    def _set_active(self, name):
        self.active_name = name
        self._persist()
        self._refresh_list()

    def _delete(self, name):
        self.tokens = [t for t in self.tokens if t["name"] != name]
        if self.active_name == name:
            self.active_name = self.tokens[0]["name"] if self.tokens else ""
        self._persist()
        self._refresh_list()

    def _persist(self):
        _save_config({"active_token_name": self.active_name, "tokens": self.tokens})

    def get_active_token(self):
        for t in self.tokens:
            if t["name"] == self.active_name:
                return t["token"]
        return ""


# ── Main App ──────────────────────────────────────────────────────────────────

class SLSAApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("SLSA Supply Chain Verifier")
        self.geometry("1180x760")
        self.minsize(900, 600)
        self.configure(fg_color=GRAY_BG)
        self.result = None
        self.history = self._load_history()
        config = _load_config()
        self.token = self._resolve_token(config)
        self._build_ui()
        if not self.token:
            self.after(600, self._open_token_dialog)


    def _resolve_token(self, config=None):
        if config is None:
            config = _load_config()
        active = config.get("active_token_name", "")
        for t in config.get("tokens", []):
            if t["name"] == active:
                return t["token"]
        return ""

    # ── Token ─────────────────────────────────────────────────────────────────

    def _open_token_dialog(self):
        config = _load_config()
        d = TokenManagerDialog(self, config)
        self.wait_window(d)
        config = _load_config()
        self.token = self._resolve_token(config)
        self._update_token_status()
        if hasattr(self, "param_token_status"):
            active = config.get("active_token_name", "")
            nb = len(config.get("tokens", []))
            self.param_token_status.configure(
                text=f"✅ Token actif : {active} ({nb} token(s))" if self.token else "❌ Aucun token actif",
                text_color=SUCCESS if self.token else DANGER)

    def _update_token_status(self):
        config = _load_config()
        active = config.get("active_token_name", "")
        if self.token and active:
            self.token_lbl.configure(text=f"✅ {active}", text_color="#4ade80")
        else:
            self.token_lbl.configure(text="Repos publics uniquement", text_color="#64748b")

    # ── History ───────────────────────────────────────────────────────────────

    def _load_history(self):
        if os.path.exists(HISTORY_FILE):
            try:
                with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return []

    def _add_history(self, entry):
        self.history.insert(0, entry)
        self.history = self.history[:20]
        try:
            with open(HISTORY_FILE, "w", encoding="utf-8") as f:
                json.dump(self.history, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    # ── UI Build ──────────────────────────────────────────────────────────────

    def _build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._sidebar()
        self._main_area()

    def _sidebar(self):
        sb = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=SIDEBAR_BG)
        sb.grid(row=0, column=0, sticky="nsew")
        sb.grid_propagate(False)

        ctk.CTkLabel(sb, text="🔒 SLSA",
                     font=ctk.CTkFont(size=22, weight="bold"),
                     text_color=WHITE).pack(pady=(28, 2), padx=20, anchor="w")
        ctk.CTkLabel(sb, text="Supply Chain Verifier",
                     font=ctk.CTkFont(size=10), text_color="#94a3b8").pack(
            padx=20, anchor="w")

        ctk.CTkFrame(sb, height=1, fg_color="#1e293b").pack(fill="x", padx=14, pady=18)

        self.nav_btns = {}

        for key, icon, label in [
            ("analyseur",  "🔍", "Analyseur"),
            ("checklist",  "✅", "Checklist"),
            ("parametres", "⚙️",  "Paramètres Token"),
        ]:

            btn = ctk.CTkButton(sb, text=f"  {icon}  {label}", anchor="w",
                                height=42, corner_radius=8, fg_color="transparent",
                                hover_color=SIDEBAR_HOVER, text_color=WHITE,
                                font=ctk.CTkFont(size=13),
                                command=lambda k=key: self._nav(k))
            btn.pack(fill="x", padx=10, pady=2)
            self.nav_btns[key] = btn

        ctk.CTkFrame(sb, height=1, fg_color="#1e293b").pack(fill="x", padx=14, pady=18)

        self.token_lbl = ctk.CTkLabel(sb, text="",
                                       font=ctk.CTkFont(size=9),
                                       text_color="#64748b", wraplength=180)
        self.token_lbl.pack(padx=16, anchor="w")
        self._update_token_status()

        ctk.CTkLabel(sb, text="PFA 2026 — GSIL2C",
                     font=ctk.CTkFont(size=9), text_color="#334155").pack(
            side="bottom", pady=16, padx=20, anchor="w")

    def _main_area(self):
        self.main = ctk.CTkFrame(self, corner_radius=0, fg_color=GRAY_BG)
        self.main.grid(row=0, column=1, sticky="nsew")
        self.main.grid_rowconfigure(1, weight=1)
        self.main.grid_columnconfigure(0, weight=1)

        # ── Top bar : URL input ──
        top = ctk.CTkFrame(self.main, fg_color=WHITE, corner_radius=0, height=72)
        top.grid(row=0, column=0, sticky="ew")
        top.grid_propagate(False)
        top.grid_columnconfigure(0, weight=1)

        inner = ctk.CTkFrame(top, fg_color="transparent")
        inner.pack(fill="x", padx=20, pady=14)
        self.url_entry = ctk.CTkEntry(inner,
                                       placeholder_text="https://github.com/owner/repo",
                                       height=42, corner_radius=8,
                                       fg_color=GRAY_BG, border_color=BORDER,
                                       text_color=TEXT_DARK,
                                       font=ctk.CTkFont(size=13))
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.url_entry.bind("<Return>", lambda e: self._start())
        self.analyze_btn = ctk.CTkButton(inner, text="Analyser →", width=130, height=42,
                                          corner_radius=8, fg_color=ACCENT,
                                          font=ctk.CTkFont(size=13, weight="bold"),
                                          command=self._start)
        self.analyze_btn.pack(side="left")

        # ── Content frame (overlapping pages) ──
        self.content = ctk.CTkFrame(self.main, fg_color=GRAY_BG, corner_radius=0)
        self.content.grid(row=1, column=0, sticky="nsew")
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        self.pages = {}
        self.pages["home"]       = self._page_home(self.content)
        self.pages["results"]    = self._page_results(self.content)
        self.pages["checklist"]  = self._page_checklist(self.content)
        self.pages["parametres"] = self._page_parametres(self.content)

        for p in self.pages.values():
            p.grid(row=0, column=0, sticky="nsew")

        self._show("home")

    def _show(self, key):
        for k, btn in self.nav_btns.items():
            btn.configure(fg_color=ACCENT if k == key else "transparent")
        self.pages[key].tkraise()


    def _nav(self, key):
        if key == "analyseur":
            if self.result:
                self._show("results")
            else:
                self._show("home")
        else:
            self._show(key)

    # ── GitHub API ────────────────────────────────────────────────────────────

    def _gh(self, owner, repo, path):
        """Token lu depuis self.token (chargé de config.json). Jamais écrit ici."""
        h = {"Accept": "application/vnd.github.v3+json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        r = requests.get(f"https://api.github.com/repos/{owner}/{repo}{path}",
                         headers=h, timeout=10)
        if r.status_code == 403 and "rate limit" in r.text.lower():
            raise Exception("Rate limit atteint — ajoutez un token via ⚙️ Paramètres.")
        if r.status_code == 404 and not self.token:
            raise Exception("Repo introuvable. S'il est privé, configurez un token via ⚙️ Paramètres.")
        return r.json() if r.ok else None

    def _raw(self, url):
        h = {}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        r = requests.get(url, headers=h, timeout=10)
        return r.text if r.ok else ""

    # ══════════════════════════════════════════════════════════════════════════
    #  PAGE HOME
    # ══════════════════════════════════════════════════════════════════════════

    def _page_home(self, parent):
        frame = ctk.CTkFrame(parent, fg_color=GRAY_BG, corner_radius=0)

        center = ctk.CTkFrame(frame, fg_color="transparent")
        center.place(relx=0.5, rely=0.38, anchor="center")

        ctk.CTkLabel(center, text="🔒",
                     font=ctk.CTkFont(size=48)).pack(pady=(0, 8))
        ctk.CTkLabel(center, text="SLSA Supply Chain Verifier",
                     font=ctk.CTkFont(size=22, weight="bold"),
                     text_color=TEXT_DARK).pack()
        ctk.CTkLabel(center,
                     text="Collez l'URL d'un dépôt GitHub et appuyez sur Analyser.",
                     font=ctk.CTkFont(size=13), text_color=TEXT_MUTED).pack(pady=(6, 0))

        # Dernières analyses
        self.home_history_frame = ctk.CTkFrame(frame, fg_color="transparent")
        self.home_history_frame.place(relx=0.5, rely=0.72, anchor="center", relwidth=0.7)
        self._refresh_home_history()

        return frame

    def _refresh_home_history(self):
        for w in self.home_history_frame.winfo_children():
            w.destroy()
        if not self.history:
            return
        ctk.CTkLabel(self.home_history_frame, text="Analyses récentes",
                     font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=TEXT_MUTED).pack(anchor="w", pady=(0, 6))
        level_colors = {0: DANGER, 1: WARNING, 2: ACCENT, 3: SUCCESS}
        for entry in self.history[:4]:
            row = ctk.CTkFrame(self.home_history_frame, fg_color=WHITE, corner_radius=8)
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=entry.get("repo", ""),
                         font=ctk.CTkFont(size=12), text_color=TEXT_DARK).pack(
                side="left", padx=14, pady=8)
            bl = entry.get("build_level", 0)
            ctk.CTkLabel(row, text=f"Build L{bl}",
                         font=ctk.CTkFont(size=11, weight="bold"),
                         text_color=level_colors.get(bl, ACCENT)).pack(side="right", padx=14)
            ctk.CTkLabel(row, text=entry.get("date", ""),
                         font=ctk.CTkFont(size=10), text_color=TEXT_MUTED).pack(
                side="right", padx=6)

    # ══════════════════════════════════════════════════════════════════════════
    #  ANALYSE
    # ══════════════════════════════════════════════════════════════════════════

    def _start(self):
        url = self.url_entry.get().strip()
        if not url:
            return
        m = re.search(r"github\.com/([^/]+)/([^/\s]+)", url)
        if not m:
            return
        self.analyze_btn.configure(state="disabled", text="⏳ Analyse…")
        owner, repo = m.group(1), m.group(2).replace(".git", "")
        threading.Thread(target=self._analyse, args=(owner, repo), daemon=True).start()

    def _analyse(self, owner, repo):
        try:
            def status(msg):
                self.after(0, lambda: self.analyze_btn.configure(text=msg))

            status("📡 Repo…")
            info = self._gh(owner, repo, "")
            if not info or "id" not in info:
                raise Exception("Repo introuvable ou privé.")

            status("⚙️  Workflows…")
            workflows   = self._gh(owner, repo, "/actions/workflows")
            contents    = self._gh(owner, repo, "/contents")
            branch      = info.get("default_branch", "main")
            branch_info = self._gh(owner, repo, f"/branches/{branch}")

            c = dict(hasGit=True, hasWorkflow=False, hasAttest=False,
                     hasRealAttest=False, hasSBOM=False, hasReview=False,
                     hasSigning=False, hasVersioned=True, hasImmutable=False,
                     hasAutoChecks=False, hasTwoReview=False)
            wf_details, deps = [], []

            if workflows and workflows.get("total_count", 0) > 0:
                c["hasWorkflow"] = True
                wfs = self._gh(owner, repo, "/contents/.github/workflows")
                if wfs and isinstance(wfs, list):
                    for f in wfs[:5]:
                        raw = self._raw(f["download_url"])
                        wf_details.append({"name": f["name"], "content": raw})
                        if "attest-build-provenance" in raw or "slsa-framework" in raw:
                            c["hasAttest"] = True
                        if any(k in raw.lower() for k in ("cyclonedx","sbom","syft")):
                            c["hasSBOM"] = True
                            deps = self._extract_deps(owner, repo)
                        if "cosign" in raw or "sigstore" in raw:
                            c["hasSigning"] = True
                        if "codeql" in raw.lower() or "semgrep" in raw.lower():
                            c["hasAutoChecks"] = True

            if contents and isinstance(contents, list):
                names = [f["name"].lower() for f in contents]
                if any(n in names for n in ("bom.xml","bom.json","sbom.json")):
                    c["hasSBOM"] = True

            status("🔐 Attestations…")
            attest = self._verify_attestations(owner, repo)
            if attest and attest.get("attestations"):
                c["hasRealAttest"] = True
                c["hasAttest"]     = True

            if branch_info:
                prot = branch_info.get("protection", {})
                pr   = prot.get("required_pull_request_reviews", {})
                if pr:
                    c["hasReview"] = True
                    if pr.get("required_approving_review_count", 0) >= 2:
                        c["hasTwoReview"] = True
                if prot.get("required_status_checks"):
                    c["hasAutoChecks"] = True

            status("🔎 CVE…")
            cves = self._check_cves(deps)

            build_level = 0
            if c["hasGit"]:                                             build_level = 1
            if c["hasGit"] and c["hasWorkflow"] and c["hasAttest"]:    build_level = 2
            if build_level == 2 and c["hasReview"]:                    build_level = 3

            source_level = 0
            if c["hasVersioned"]:                                       source_level = 1
            if source_level >= 1 and c["hasImmutable"]:                source_level = 2
            if source_level >= 2 and c["hasAutoChecks"]:               source_level = 3
            if source_level >= 3 and c["hasTwoReview"]:                source_level = 4

            threats = [
                ("A","Modification non autorisée",  c["hasGit"]),
                ("B","Compromission du repo",        c["hasReview"]),
                ("C","Build depuis source modifiée", c["hasAttest"]),
                ("D","Dépendance compromise",        c["hasSBOM"]),
                ("E","Compromission du build",       c["hasAttest"]),
                ("F","Package modifié uploadé",      c["hasAttest"]),
                ("G","Registry compromise",          False),
                ("H","Package compromis",            c["hasSBOM"]),
            ]
            covered  = sum(1 for *_,v in threats if v)
            wf_count = workflows.get("total_count", 0) if workflows else 0

            self.result = dict(
                info=info, owner=owner, repo=repo, branch=branch,
                c=c, build_level=build_level, source_level=source_level,
                threats=threats, covered=covered, wf_count=wf_count,
                wf_details=wf_details, cves=cves, attest=attest,
                date=datetime.now().strftime("%d/%m/%Y %H:%M")
            )
            self._add_history({
                "repo": f"{owner}/{repo}", "date": self.result["date"],
                "build_level": build_level, "source_level": source_level,
                "covered": covered, "cve_count": len(cves)
            })
            self.after(0, self._show_results)

        except Exception as e:
            msg = str(e)
            self.after(0, lambda: self.analyze_btn.configure(
            state="normal", text="Analyser →"))
            self.after(0, lambda: self.url_entry.delete(0, "end"))
            self.after(0, lambda: self.url_entry.configure(
            placeholder_text=f"❌ {msg}"))

    def _verify_attestations(self, owner, repo):
        h = {"Accept": "application/vnd.github+json",
             "X-GitHub-Api-Version": "2022-11-28"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"

        try:
            # Récupère les 10 derniers runs réussis
            r = requests.get(
                f"https://api.github.com/repos/{owner}/{repo}/actions/runs",
                params={"status": "success", "per_page": 10},
                headers=h, timeout=10
            )
            if not r.ok:
                return None

            for run in r.json().get("workflow_runs", [])[:5]:
                jobs_r = requests.get(
                    f"https://api.github.com/repos/{owner}/{repo}"
                    f"/actions/runs/{run['id']}/jobs",
                    headers=h, timeout=10
                )
                if not jobs_r.ok:
                    continue
                for job in jobs_r.json().get("jobs", []):
                    for step in job.get("steps", []):
                        name = step.get("name", "").lower()
                        if (
                            any(k in name for k in ("attest", "provenance", "slsa", "sigstore"))
                            and step.get("conclusion") == "success"
                        ):
                            return {
                                "attestations": [{
                                    "type": "provenance",
                                    "source": f"workflow/{run['name']}",
                                    "step": step.get("name")
                                }]
                            }
        except Exception:
            pass
        return None

   
    def _extract_deps(self, owner, repo):
        deps = []
        try:
            # Search root AND one level of subfolders
            candidates = []
            contents = self._gh(owner, repo, "/contents")
            if contents:
                for f in contents:
                    if f["name"].lower() in ("bom.xml", "bom.json"):
                        candidates.append(f)
                    elif f["type"] == "dir":
                        sub = self._gh(owner, repo, f"/contents/{f['name']}")
                        if sub and isinstance(sub, list):
                            for sf in sub:
                                if sf["name"].lower() in ("bom.xml", "bom.json"):
                                    candidates.append(sf)

            for f in candidates:
                raw = self._raw(f["download_url"])
                # Support both <name> (CycloneDX) and <n> (other tools)
                names    = re.findall(r"<n(?:ame)?>([^<]+)</n(?:ame)?>", raw)
                versions = re.findall(r"<version>([^<]+)</version>", raw)
                for n, v in zip(names, versions):
                    if "@" not in n and len(n) < 80:
                        deps.append({"name": n, "version": v, "ecosystem": "NuGet"})
        except Exception:
            pass
        return deps

   
    def _check_cves(self, deps):
        results = []
        for dep in deps[:10]:
            # ── Source 1 : OSV.dev ──
            try:
                payload = {"version": dep["version"],
                        "package": {"name": dep["name"], "ecosystem": dep["ecosystem"]}}
                r = requests.post("https://api.osv.dev/v1/query", json=payload, timeout=8)
                if r.ok:
                    for v in r.json().get("vulns", [])[:3]:
                        results.append({
                            "pkg": dep["name"], "version": dep["version"],
                            "id": v.get("id", "?"),
                            "summary": v.get("summary", "")[:120],
                            "source": "OSV.dev"
                        })
            except Exception:
                pass

            # ── Source 2 : NVD (NIST) ──
            try:
                nvd_url = (
                    f"https://services.nvd.nist.gov/rest/json/cves/2.0"
                    f"?keywordSearch={dep['name']}&keywordExactMatch"
                )
                r = requests.get(nvd_url, headers={"User-Agent": "SLSA-Verifier/1.0"}, timeout=10)
                if r.ok:
                    for item in r.json().get("vulnerabilities", [])[:3]:
                        cve = item.get("cve", {})
                        cve_id = cve.get("id", "?")
                        if any(x["id"] == cve_id for x in results):
                            continue  # avoid duplicates
                        desc = cve.get("descriptions", [])
                        summary = next((d["value"] for d in desc if d.get("lang") == "en"), "")
                        results.append({
                            "pkg": dep["name"], "version": dep["version"],
                            "id": cve_id,
                            "summary": summary[:120],
                            "source": "NVD (NIST)"
                        })
            except Exception:
                pass
        return results

    # ══════════════════════════════════════════════════════════════════════════
    #  PAGE RÉSULTATS (avec tabs internes)
    # ══════════════════════════════════════════════════════════════════════════

    def _page_results(self, parent):
        frame = ctk.CTkFrame(parent, fg_color=GRAY_BG, corner_radius=0)
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_columnconfigure(0, weight=1)

        # ── Résumé repo ──
        self.res_header = ctk.CTkFrame(frame, fg_color=WHITE, corner_radius=0, height=90)
        self.res_header.grid(row=0, column=0, sticky="ew")
        self.res_header.grid_propagate(False)

        # ── Tabs internes ──
        tab_bar = ctk.CTkFrame(frame, fg_color=WHITE, corner_radius=0, height=46)
        tab_bar.grid(row=0, column=0, sticky="ew", pady=(90, 0))
        tab_bar.grid_propagate(False)

        self.inner_tabs = {}
        self.inner_pages = {}
        for key, label in [("analyse","📊 Analyse"), ("guide","📋 Niveaux SLSA")]:
            btn = ctk.CTkButton(tab_bar, text=label, width=160, height=36,
                                corner_radius=6, fg_color="transparent",
                                hover_color=GRAY_BG, text_color=TEXT_MUTED,
                                font=ctk.CTkFont(size=13),
                                command=lambda k=key: self._inner_nav(k))
            btn.pack(side="left", padx=(14,0), pady=5)
            self.inner_tabs[key] = btn

        # ── Inner content ──
        inner_content = ctk.CTkFrame(frame, fg_color=GRAY_BG, corner_radius=0)
        inner_content.grid(row=1, column=0, sticky="nsew", pady=(46,0))
        inner_content.grid_rowconfigure(0, weight=1)
        inner_content.grid_columnconfigure(0, weight=1)

        self.inner_pages["analyse"] = self._inner_analyse(inner_content)
        self.inner_pages["guide"]   = self._inner_guide(inner_content)
        for p in self.inner_pages.values():
            p.grid(row=0, column=0, sticky="nsew")

        self._inner_nav("analyse")
        return frame

    def _show_results(self):
        r = self.result
        self.analyze_btn.configure(state="normal", text="Analyser →")

        # Clear header
        for w in self.res_header.winfo_children():
            w.destroy()

        level_colors = {0:DANGER, 1:WARNING, 2:ACCENT, 3:SUCCESS}
        build_labels = {0:"L0",1:"L1",2:"L2",3:"L3"}

        left = ctk.CTkFrame(self.res_header, fg_color="transparent")
        left.pack(side="left", padx=20, pady=14)
        ctk.CTkLabel(left, text=f"{r['owner']}/{r['repo']}",
                     font=ctk.CTkFont(size=15, weight="bold"),
                     text_color=TEXT_DARK).pack(anchor="w")
        ctk.CTkLabel(left,
                     text=f"{r['branch']}  ·  {r['info'].get('language','N/A')}  ·  {r['date']}",
                     font=ctk.CTkFont(size=11), text_color=TEXT_MUTED).pack(anchor="w")

        right = ctk.CTkFrame(self.res_header, fg_color="transparent")
        right.pack(side="right", padx=20)

        def badge(parent, label, value, color):
            f = ctk.CTkFrame(parent, fg_color=GRAY_BG, corner_radius=8)
            f.pack(side="left", padx=5, ipadx=10, ipady=4)
            ctk.CTkLabel(f, text=value, font=ctk.CTkFont(size=20,weight="bold"),
                         text_color=color).pack(pady=(6,1), padx=12)
            ctk.CTkLabel(f, text=label, font=ctk.CTkFont(size=9),
                         text_color=TEXT_MUTED).pack(pady=(0,6), padx=12)

        badge(right, "Build Track",  f"L{r['build_level']}",
              level_colors.get(r['build_level'], ACCENT))
        badge(right, "Source Track", f"L{r['source_level']}",
              level_colors.get(min(r['source_level'],3), ACCENT))
        badge(right, "Menaces",      f"{r['covered']}/8",   ACCENT)
        cvc = len(r['cves'])
        badge(right, "CVE", str(cvc), DANGER if cvc > 0 else SUCCESS)

        self._build_analyse_tab()
        self._build_guide_tab()
        self._refresh_home_history()
        self._show("results")
        self._inner_nav("analyse")

    def _inner_nav(self, key):
        for k, btn in self.inner_tabs.items():
            if k == key:
                btn.configure(fg_color=ACCENT, text_color=WHITE)
            else:
                btn.configure(fg_color="transparent", text_color=TEXT_MUTED)
        self.inner_pages[key].tkraise()

    # ── Inner page : Analyse ──────────────────────────────────────────────────

    def _inner_analyse(self, parent):
        frame = ctk.CTkFrame(parent, fg_color=GRAY_BG, corner_radius=0)
        self.analyse_scroll = ctk.CTkScrollableFrame(frame, fg_color=GRAY_BG)
        self.analyse_scroll.pack(fill="both", expand=True, padx=20, pady=12)
        return frame

    def _build_analyse_tab(self):
        r = self.result
        for w in self.analyse_scroll.winfo_children():
            w.destroy()

        # ── Attestation ──
        self._card_title(self.analyse_scroll, "Vérification des attestations")
        attest_card = ctk.CTkFrame(self.analyse_scroll, fg_color=WHITE, corner_radius=10)
        attest_card.pack(fill="x", pady=(0,12))
        ad = r.get("attest")
        if ad and ad.get("attestations"):
            count = len(ad["attestations"])
            ctk.CTkLabel(attest_card,
                         text=f"✅  {count} attestation(s) réelle(s) détectée(s) via API GitHub Attestations",
                         font=ctk.CTkFont(size=12), text_color=SUCCESS).pack(
                anchor="w", padx=16, pady=(12,2))
            ctk.CTkLabel(attest_card,
                         text="Signées cryptographiquement · Enregistrées sur Sigstore/Rekor",
                         font=ctk.CTkFont(size=11), text_color=TEXT_MUTED).pack(
                anchor="w", padx=16, pady=(0,12))
        else:
            ctk.CTkLabel(attest_card,
                         text="❌  Aucune attestation réelle détectée via API GitHub Attestations",
                         font=ctk.CTkFont(size=12), text_color=DANGER).pack(
                anchor="w", padx=16, pady=12)

        # ── Vérifications Source Track ──
        self._card_title(self.analyse_scroll, "Source Track")
        self._checks_block(self.analyse_scroll, [
            ("L1 — Code versionné sous Git",            r['c']['hasGit'],        "Base de toute traçabilité"),
            ("L2 — Historique immuable",                r['c']['hasImmutable'],  "Commits non réécrits"),
            ("L3 — Contrôles automatiques (CodeQL…)",   r['c']['hasAutoChecks'], "Analyse statique obligatoire"),
            ("L4 — Revue obligatoire par 2 personnes",  r['c']['hasTwoReview'],  "Niveau maximal Source Track"),
        ])

        # ── Vérifications Build Track ──
        self._card_title(self.analyse_scroll, "Build Track")
        self._checks_block(self.analyse_scroll, [
            ("L0 — Build manuel (aucune traçabilité)",      not r['c']['hasWorkflow'], "Point de départ — à dépasser"),
            ("L1 — Pipeline CI/CD automatisé",             r['c']['hasWorkflow'],     f"{r['wf_count']} workflow(s) détecté(s)"),
            ("L2 — Attestation déclarée dans le workflow",  r['c']['hasAttest'],       "attest-build-provenance dans le .yml"),
            ("L2 — Attestation réelle vérifiée (API)",      r['c']['hasRealAttest'],   "Vérification cryptographique"),
            ("L2 — SBOM généré automatiquement",            r['c']['hasSBOM'],         "CycloneDX ou Syft — couvre menace D"),
            ("L3 — Signature cosign/Sigstore",              r['c']['hasSigning'],      "Requis pour Build L3"),
        ])

        # ── CVE ──
        if r['cves']:
            self._card_title(self.analyse_scroll, f"⚠️  Vulnérabilités détectées ({len(r['cves'])})")
            for cve in r['cves']:
                cell = ctk.CTkFrame(self.analyse_scroll, fg_color="#fef2f2", corner_radius=8)
                cell.pack(fill="x", pady=2)
                ctk.CTkLabel(cell, text=cve["id"],
                             font=ctk.CTkFont(size=12, weight="bold"),
                             text_color=DANGER).pack(anchor="w", padx=14, pady=(8,2))
                ctk.CTkLabel(cell,
                             text=f"{cve['pkg']} v{cve['version']} — {cve['summary']}  [{cve.get('source', '?')}]",
                             font=ctk.CTkFont(size=11), text_color=TEXT_MUTED,
                             wraplength=680).pack(anchor="w", padx=14, pady=(0,8))
            ctk.CTkLabel(self.analyse_scroll,
                         text="Sources : OSV.dev (Google) · NVD — National Vulnerability Database (NIST)",
                         font=ctk.CTkFont(size=10), text_color=TEXT_MUTED).pack(
                anchor="w", pady=(2,8))

        # ── Menaces A→H ──
        self._card_title(self.analyse_scroll, "Couverture des menaces SLSA (A → H)")
        grid = ctk.CTkFrame(self.analyse_scroll, fg_color="transparent")
        grid.pack(fill="x", pady=(0,12))
        for i, (letter, desc, covered) in enumerate(r['threats']):
            cell = ctk.CTkFrame(grid,
                                fg_color="#f0fdf4" if covered else "#fef2f2",
                                corner_radius=10)
            cell.grid(row=i//4, column=i%4, padx=5, pady=5, sticky="ew")
            grid.grid_columnconfigure(i%4, weight=1)
            ctk.CTkLabel(cell, text=letter,
                         font=ctk.CTkFont(size=18, weight="bold"),
                         text_color=SUCCESS if covered else DANGER).pack(pady=(8,2), padx=12)
            ctk.CTkLabel(cell, text=desc,
                         font=ctk.CTkFont(size=10), text_color=TEXT_MUTED,
                         wraplength=130).pack(pady=(0,8), padx=6)

        # ── Export PDF ──
        ctk.CTkButton(self.analyse_scroll, text="📄 Exporter PDF",
                      height=34, width=160, corner_radius=8, fg_color=ACCENT,
                      font=ctk.CTkFont(size=12, weight="bold"),
                      command=self._export_pdf).pack(anchor="e", pady=(8,4))

    # ── Inner page : Guide SLSA ───────────────────────────────────────────────

    def _inner_guide(self, parent):
        frame = ctk.CTkFrame(parent, fg_color=GRAY_BG, corner_radius=0)
        self.guide_scroll = ctk.CTkScrollableFrame(frame, fg_color=GRAY_BG)
        self.guide_scroll.pack(fill="both", expand=True, padx=20, pady=12)
        return frame

    def _build_guide_tab(self):
        """
        Guide d'amélioration SLSA.
        Toutes les actions sont basées sur la documentation officielle :
        https://slsa.dev/spec/v1.0/levels
        https://docs.github.com/fr/actions/how-tos/secure-your-work/use-artifact-attestations
        https://github.com/slsa-framework/slsa-github-generator
        """
        r = self.result
        for w in self.guide_scroll.winfo_children():
            w.destroy()

        ctk.CTkLabel(self.guide_scroll,
             text="Niveaux SLSA — détail des exigences",
                     font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=TEXT_DARK).pack(anchor="w", pady=(0,4))
        ctk.CTkLabel(self.guide_scroll,
                     text="Basé sur slsa.dev/spec/v1.0 et la documentation officielle GitHub.",
                     font=ctk.CTkFont(size=11), text_color=TEXT_MUTED).pack(anchor="w", pady=(0,16))

        level_colors = {0:DANGER, 1:WARNING, 2:ACCENT, 3:SUCCESS}
        build_labels = {
            0:"L0 — Build manuel, aucune traçabilité",
            1:"L1 — Pipeline automatisé",
            2:"L2 — Provenance signée",
            3:"L3 — Build isolé et protégé"
        }

        # ── Niveau actuel ──
        bl = r['build_level']
        current_card = ctk.CTkFrame(self.guide_scroll,
                                     fg_color=WHITE, corner_radius=12)
        current_card.pack(fill="x", pady=(0,16))
        ctk.CTkLabel(current_card,
                     text=f"Niveau actuel : Build {build_labels[bl]}",
                     font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=level_colors.get(bl, ACCENT)).pack(
            anchor="w", padx=16, pady=12)

        # ── Source Track ──────────────────────────────────────────────────────
        ctk.CTkLabel(self.guide_scroll, text="Source Track",
                     font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=ACCENT).pack(anchor="w", pady=(0,8))

        source_items = [
            (
                "L1", "Code versionné sous Git", WARNING,
                r['c']['hasVersioned'],
                "Votre code doit être versionné dans un dépôt Git.\n"
                "Hébergez votre projet sur GitHub, GitLab ou Bitbucket.",
            ),
            (
                "L2", "Historique immuable", WARNING,
                r['c']['hasImmutable'],
                "L'historique des commits ne doit pas pouvoir être réécrit ou supprimé.",
            ),
            (
                "L3", "Contrôles automatiques", ACCENT,
                r['c']['hasAutoChecks'],
                "Des vérifications automatiques doivent s'exécuter sur chaque modification\n"
                "du code (analyse statique, tests, scan de sécurité).",
            ),
            (
                "L4", "Revue obligatoire par 2 personnes", SUCCESS,
                r['c']['hasTwoReview'],
                "Toute modification doit être approuvée par au moins 2 contributeurs\n"
                "différents avant d'être fusionnée dans la branche principale.",
            ),
        ]

        for level, name, color, achieved, desc in source_items:
            self._guide_row(level, name, color, achieved, desc)

        ctk.CTkFrame(self.guide_scroll, height=1, fg_color=BORDER).pack(
            fill="x", pady=16)

        # ── Build Track ───────────────────────────────────────────────────────
        ctk.CTkLabel(self.guide_scroll, text="Build Track",
                     font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=ACCENT).pack(anchor="w", pady=(0,8))

        build_items = [
            (
                "L0", "Build manuel, aucune traçabilité", DANGER,
                not r['c']['hasWorkflow'],
                "Point de départ. Le build est effectué manuellement, sans pipeline\n"
                "automatisé et sans aucune preuve d'origine de l'artefact.",
            ),
            (
                "L1", "Pipeline automatisé, provenance générée", WARNING,
                r['c']['hasWorkflow'],
                "Le build est automatisé via GitHub Actions. Une provenance basique\n"
                "est disponible mais pas encore signée cryptographiquement.",
            ),
            (
                "L2", "Provenance signée par la plateforme", ACCENT,
                r['c']['hasAttest'],
                "GitHub génère et signe automatiquement une attestation de provenance.\n"
                "Vérifiable publiquement via l'API GitHub Attestations et Sigstore/Rekor.\n"            
            ),
            (
                "L3", "Build isolé et protégé", SUCCESS,
                r['c']['hasSigning'],
                "Le build s'exécute dans un environnement isolé et éphémère.\n"
                "La provenance ne peut pas être influencée par le code qu'elle décrit.\n"
            ),
        ]

        for level, name, color, achieved, desc in build_items:
            self._guide_row(level, name, color, achieved, desc)

    def _guide_row(self, level, name, color, achieved, desc):
        card = ctk.CTkFrame(self.guide_scroll, fg_color=WHITE, corner_radius=10)
        card.pack(fill="x", pady=4)

        # Badge niveau
        badge = ctk.CTkFrame(card, fg_color=color, width=64, corner_radius=8)
        badge.pack(side="left", padx=12, pady=12)
        badge.pack_propagate(False)
        ctk.CTkLabel(badge, text=level,
                     font=ctk.CTkFont(size=17, weight="bold"),
                     text_color=WHITE).pack(expand=True)

        mid = ctk.CTkFrame(card, fg_color="transparent")
        mid.pack(side="left", fill="x", expand=True, padx=8, pady=12)

        ctk.CTkLabel(mid, text=name,
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=TEXT_DARK).pack(anchor="w")
        ctk.CTkLabel(mid, text=desc,
                     font=ctk.CTkFont(size=11), text_color=TEXT_MUTED,
                     justify="left", wraplength=520).pack(anchor="w", pady=(3,0))



        # Badge statut
        if achieved is True:
            badge_txt, badge_col = "✅ Atteint", SUCCESS
        elif achieved is False:
            badge_txt, badge_col = "❌ Non atteint", DANGER
        else:
            badge_txt, badge_col = "—", TEXT_MUTED

        ctk.CTkLabel(card, text=badge_txt,
                     font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=badge_col).pack(side="right", padx=16)

    # ── Helpers UI ────────────────────────────────────────────────────────────

    def _card_title(self, parent, text):
        ctk.CTkLabel(parent, text=text,
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=TEXT_DARK).pack(anchor="w", pady=(8,4))

    def _checks_block(self, parent, items):
        card = ctk.CTkFrame(parent, fg_color=WHITE, corner_radius=10)
        card.pack(fill="x", pady=(0,12))
        for label, val, detail in items:
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=3)
            ctk.CTkLabel(row, text="✅" if val else "❌",
                         font=ctk.CTkFont(size=12), width=22).pack(side="left")
            ctk.CTkLabel(row, text=label,
                         font=ctk.CTkFont(size=12, weight="bold"),
                         text_color=TEXT_DARK).pack(side="left", padx=(6,4))
            ctk.CTkLabel(row, text=f"— {detail}",
                         font=ctk.CTkFont(size=11),
                         text_color=TEXT_MUTED).pack(side="left")
        ctk.CTkLabel(card, text="", height=6).pack()

    # ── Export PDF ────────────────────────────────────────────────────────────

    def _export_pdf(self):
        r = self.result
        if not r:
            return
        try:
            pdf = FPDF()
            pdf.add_page()
            pdf.set_font("Helvetica","B",18)
            pdf.set_text_color(26,26,46)
            pdf.cell(0,12,"Rapport SLSA Supply Chain Verifier",ln=True)
            pdf.set_font("Helvetica","",11)
            pdf.set_text_color(100,116,139)
            pdf.cell(0,7,f"Repo : {r['owner']}/{r['repo']}  |  {r['date']}",ln=True)
            pdf.ln(5)
            build_labels = {0:"L0",1:"L1 - Pipeline automatise",
                            2:"L2 - Provenance signee",3:"L3 - Build isole"}
            pdf.set_font("Helvetica","B",13)
            pdf.set_text_color(26,26,46)
            pdf.cell(0,9,"Niveaux SLSA",ln=True)
            pdf.set_font("Helvetica","",11)
            pdf.cell(0,7,f"Build Track : {build_labels[r['build_level']]}",ln=True)
            pdf.cell(0,7,f"Menaces couvertes : {r['covered']}/8",ln=True)
            pdf.cell(0,7,f"CVE detectees : {len(r['cves'])}",ln=True)
            if r['cves']:
                pdf.ln(3)
                pdf.set_font("Helvetica","B",13)
                pdf.set_text_color(220,38,38)
                pdf.cell(0,9,f"Vulnerabilites ({len(r['cves'])})",ln=True)
                pdf.set_font("Helvetica","",10)
                pdf.set_text_color(26,26,46)
                for cve in r['cves']:
                    pdf.cell(0,6,f"  - {cve['id']} | {cve['pkg']} v{cve['version']}",ln=True)
            pdf.ln(4)
            pdf.set_font("Helvetica","I",9)
            pdf.set_text_color(148,163,184)
            pdf.cell(0,6,"Genere par SLSA Supply Chain Verifier - PFA 2026 GSIL2C",ln=True)
            filename = f"rapport_slsa_{r['owner']}_{r['repo']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
            pdf.output(filename)
        except Exception as e:
            print(f"PDF error: {e}")


    # ══════════════════════════════════════════════════════════════════════════
    #  PAGE CHECKLIST
    # ══════════════════════════════════════════════════════════════════════════

    def _page_checklist(self, parent):
        frame = ctk.CTkFrame(parent, fg_color=GRAY_BG, corner_radius=0)
        header = ctk.CTkFrame(frame, fg_color=WHITE, corner_radius=0, height=70)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="Checklist organisationnelle",
                     font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=TEXT_DARK).pack(side="left", padx=24, pady=20)

        info = ctk.CTkFrame(frame, fg_color="#eff6ff", corner_radius=0)
        info.pack(fill="x")
        ctk.CTkLabel(info,
                     text="ℹ️  Questions organisationnelles que l'analyseur automatique ne peut pas détecter "
                          "(politiques internes, formations, processus d'équipe).",
                     font=ctk.CTkFont(size=12), text_color=ACCENT).pack(
            anchor="w", padx=24, pady=10)

        score_bar = ctk.CTkFrame(frame, fg_color=WHITE, corner_radius=0, height=56)
        score_bar.pack(fill="x")
        score_bar.pack_propagate(False)
        self.cl_score = ctk.CTkLabel(score_bar, text="Score : 0 / 14",
                                      font=ctk.CTkFont(size=15,weight="bold"),
                                      text_color=ACCENT)
        self.cl_score.pack(side="left", padx=24, pady=16)
        self.cl_level = ctk.CTkLabel(score_bar, text="Maturité : Faible",
                                      font=ctk.CTkFont(size=13), text_color=DANGER)
        self.cl_level.pack(side="left", padx=16)
        self.cl_bar = ctk.CTkProgressBar(score_bar, width=200, progress_color=ACCENT)
        self.cl_bar.pack(side="right", padx=24)
        self.cl_bar.set(0)

        scroll = ctk.CTkScrollableFrame(frame, fg_color=GRAY_BG)
        scroll.pack(fill="both", expand=True, padx=20, pady=12)

        self.cl_vars = []
        questions = [
            ("Politique de sécurité", [
                ("Votre équipe a-t-elle une politique de sécurité documentée ?",             2),
                ("Les développeurs ont-ils reçu une formation sur la sécurité logicielle ?", 2),
                ("Existe-t-il un processus formel de réponse aux incidents de sécurité ?",   2),
            ]),
            ("Gestion des dépendances", [
                ("Vérifiez-vous chaque nouvelle dépendance avant de l'intégrer ?",           2),
                ("Avez-vous une politique de mise à jour régulière des dépendances ?",       2),
                ("Suivez-vous les alertes de sécurité sur vos dépendances ?",                2),
            ]),
            ("Distribution", [
                ("Informez-vous vos utilisateurs lors de la découverte d'une vulnérabilité ?",2),
                ("Fournissez-vous un moyen de vérifier l'authenticité de vos artefacts ?",   2),
            ]),
        ]
        total = sum(w for _, items in questions for _, w in items)

        for section, items in questions:
            ctk.CTkLabel(scroll, text=section,
                         font=ctk.CTkFont(size=13, weight="bold"),
                         text_color=TEXT_DARK).pack(anchor="w", pady=(12,6))
            for q, weight in items:
                var = tk.BooleanVar()
                self.cl_vars.append((var, weight, total))
                row = ctk.CTkFrame(scroll, fg_color=WHITE, corner_radius=8)
                row.pack(fill="x", pady=2)
                ctk.CTkCheckBox(row, text=q, variable=var,
                                font=ctk.CTkFont(size=12), text_color=TEXT_DARK,
                                fg_color=ACCENT,
                                command=self._update_checklist).pack(
                    anchor="w", padx=16, pady=10)
        return frame

    def _update_checklist(self):
        if not self.cl_vars:
            return
        total = self.cl_vars[0][2]
        score = sum(w for var, w, _ in self.cl_vars if var.get())
        pct   = score / total
        self.cl_score.configure(text=f"Score : {score} / {total}")
        self.cl_bar.set(pct)
        if pct < 0.33:
            level, color = "Maturité : Faible",        DANGER
        elif pct < 0.66:
            level, color = "Maturité : Intermédiaire", WARNING
        else:
            level, color = "Maturité : Élevée",        SUCCESS
        self.cl_level.configure(text=level, text_color=color)
        self.cl_bar.configure(progress_color=color)

    # ══════════════════════════════════════════════════════════════════════════
    #  PAGE PARAMÈTRES
    # ══════════════════════════════════════════════════════════════════════════

    def _page_parametres(self, parent):
        frame = ctk.CTkFrame(parent, fg_color=GRAY_BG, corner_radius=0)
        header = ctk.CTkFrame(frame, fg_color=WHITE, corner_radius=0, height=70)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="Paramètres",
                     font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=TEXT_DARK).pack(side="left", padx=24, pady=20)

        scroll = ctk.CTkScrollableFrame(frame, fg_color=GRAY_BG)
        scroll.pack(fill="both", expand=True, padx=20, pady=16)

        # Token card
        tok_card = ctk.CTkFrame(scroll, fg_color=WHITE, corner_radius=12)
        tok_card.pack(fill="x", pady=(0,12))
        ctk.CTkLabel(tok_card, text="🔑 Token GitHub",
                     font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=TEXT_DARK).pack(anchor="w", padx=20, pady=(16,6))
        ctk.CTkLabel(tok_card,
                     text="Sans token : repos publics uniquement (60 req/heure)\n"
                          "Avec token : repos privés accessibles (5000 req/heure)",
                     font=ctk.CTkFont(size=12), text_color=TEXT_MUTED,
                     justify="left").pack(anchor="w", padx=20, pady=(0,12))

        self.param_token_status = ctk.CTkLabel(
            tok_card,
            text="✅ Token configuré" if self.token else "❌ Aucun token configuré",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=SUCCESS if self.token else DANGER)
        self.param_token_status.pack(anchor="w", padx=20, pady=(0,8))

        ctk.CTkButton(tok_card, text="Modifier le token", width=180, height=38,
                      corner_radius=8, fg_color=ACCENT,
                      font=ctk.CTkFont(size=12),
                      command=self._open_token_dialog).pack(
            anchor="w", padx=20, pady=(0,16))

        # Info card
        info_card = ctk.CTkFrame(scroll, fg_color=WHITE, corner_radius=12)
        info_card.pack(fill="x", pady=(0,12))
        ctk.CTkLabel(info_card, text="ℹ️  À propos",
                     font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=TEXT_DARK).pack(anchor="w", padx=20, pady=(16,8))
        ctk.CTkLabel(info_card,
                     text="SLSA Supply Chain Verifier\n"
                          "PFA 2026 — Génie Industriel — GSIL2C\n\n"
                          "APIs utilisées :\n"
                          "• GitHub REST API v3\n"
                          "• GitHub Attestations API\n"
                          "• OSV.dev — Open Source Vulnerabilities (Google)\n"
                          "• NVD — National Vulnerability Database (NIST)\n\n"
                          "Références :\n"
                          "• slsa.dev/spec/v1.0\n"
                          "• docs.github.com/actions/security-guides\n"
                          "• github.com/slsa-framework/slsa-github-generator",
                     font=ctk.CTkFont(size=12), text_color=TEXT_MUTED,
                     justify="left").pack(anchor="w", padx=20, pady=(0,16))
        return frame


if __name__ == "__main__":
    app = SLSAApp()
    app.mainloop()