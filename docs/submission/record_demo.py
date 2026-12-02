"""Record the capstone demo video and the user-manual screenshots.

Drives the real app (local demo database) with Playwright + Chrome. Each scene
is recorded in its own browser context; ffmpeg joins them into one MP4.
"""
import email
import json
import re
import shutil
import subprocess
import sys
import time
from email import policy
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
MAIL = HERE / "mail"
SEG = HERE / "segments"
SHOTS = HERE / "shots"
REPO = Path(sys.argv[1])
BACKEND = REPO / "backend"
for d in (SEG, SHOTS):
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir()

WEB = "http://localhost:3000"
WEB2 = "http://127.0.0.1:3000"     # second origin = second, separate session
API = "http://127.0.0.1:8000/api"
W, H = 1600, 900
SAMPLE_PDF = REPO / "docs" / "submission" / "pdf" / "FeatureEvidence.pdf"
SUPPLIER_NEW_PW = "Supplier-Demo-2026!"
STAFF_NEW_PW = "Staff-Own-Pass-2026!"

segments = []
CUES = {}          # segment path -> [(offset seconds, audio path)]
CUR = None         # the scene being recorded
VOICE = "en-US-AndrewNeural"
VOICE_DIR = HERE / "voice"
VOICE_DIR.mkdir(exist_ok=True)
EDGE_TTS = Path(sys.executable).parent / "edge-tts.exe"

# What the narrator says on each title card, by its kicker.
CARD_SAY = {
    "Capstone Project · Final Demo": (
        "Welcome to the final demonstration of our capstone project, the E-Procurement Blockchain System. "
        "It is a web-based system that digitizes Philippine public procurement under Republic Act 9184, "
        "and records every step of a procurement on the Ethereum Sepolia blockchain, so the history is "
        "transparent and can't be secretly changed. It serves six kinds of users: the Administrator, the "
        "Department Head, Procurement Staff, the BAC Committee, Suppliers, and the public."),
    "What this video shows": (
        "In this video we will show every module and every user role: supplier registration and email "
        "verification, accounts created by the administrator with a forced password change, forgot and "
        "reset password with branded emails, real-time notifications, the full procurement lifecycle, "
        "the activity logs and audit trail, scheduled notifications, and public blockchain verification."),
    "Module 1": ("Module one: supplier registration and email verification. A new supplier registers "
                 "with their compliance documents, and must confirm that their email address is real."),
    "Registration submitted": ("The registration is submitted. The system automatically sends a "
                               "verification email, and the account stays pending until the address is confirmed."),
    "Module 2": ("Module two: accounts created by the administrator. The administrator never chooses "
                 "the password. The system generates a secure temporary password, emails it, and forces "
                 "the person to change it the first time they sign in."),
    "Module 3": ("Module three: forgot and reset password. Any user can recover their account through "
                 "a secure email link that expires, and can only be used once."),
    "Module 4": ("Module four: real-time notifications. Here we have two different users side by side, "
                 "each in their own browser. Watch how notifications arrive instantly, without anyone "
                 "refreshing the page. This uses Server-Sent Events."),
    "Module 5": ("Module five: procurement management by the administrator. Let's walk through the "
                 "main pages of the administrator's workspace."),
    "Module 6": ("Module six: the other roles. The Head, the BAC Committee, Procurement Staff and the "
                 "Supplier each have their own dashboard and permissions."),
    "Module 7": ("Module seven: scheduled notifications. A daily background job reminds suppliers "
                 "before a bidding closes, and closes biddings whose deadline has passed."),
    "Server output": ("This is the output of the scheduled job on the server. One deadline reminder was "
                      "sent. In production it runs every day from a scheduler."),
    "Module 8": ("Module eight: the activity logs and audit trail. Every important action in the system "
                 "is recorded automatically, and the records can't be edited or deleted."),
    "Module 9": ("Module nine: the blockchain audit trail. Each step of a procurement is fingerprinted "
                 "and anchored on the Ethereum Sepolia testnet, and anyone can verify it from the "
                 "public portal without an account."),
    "Summary": ("To summarize: the system delivers real-time notifications and scheduled reminders, "
                "email verification, generated temporary passwords with a forced password change, "
                "forgot and reset password with branded emails, a complete activity log and audit trail, "
                "and the full procurement lifecycle for every role, anchored on the blockchain. "
                "Thank you for watching."),
}


def speakable(text):
    return (text.replace("→", " then ").replace("·", ",").replace("...", ".").replace("…", ".")
            .replace("Users then Add account", "Users, then Add account"))


def tts(text):
    import hashlib
    key = hashlib.sha1(f"{VOICE}|{text}".encode()).hexdigest()[:16]
    mp3 = VOICE_DIR / f"{key}.mp3"
    if not mp3.exists():
        for attempt in range(3):
            r = subprocess.run([str(EDGE_TTS), "--voice", VOICE, "--rate", "+4%", "--text", text,
                                "--write-media", str(mp3)], capture_output=True)
            if r.returncode == 0 and mp3.exists():
                break
            time.sleep(2)
    out = subprocess.run([ffmpeg_exe(), "-i", str(mp3)], capture_output=True, text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return mp3, dur


def narrate(text):
    """Queue a spoken line at the current moment of the scene; returns its length."""
    if not text or CUR is None:
        return 0.0
    mp3, dur = tts(speakable(text))
    CUR.cues.append((time.monotonic() - CUR.t0, mp3))
    return dur


def log(*a):
    print(*a, flush=True)


def slug(label):
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


HIDE_CAP = "v => { const el = document.getElementById('__demo_caption'); if (el) el.style.visibility = v }"


def clean_shot(page, path):
    try:
        page.evaluate(HIDE_CAP, "hidden")
    except Exception:
        pass
    page.screenshot(path=str(path))
    try:
        page.evaluate(HIDE_CAP, "visible")
    except Exception:
        pass


def shot(page, label):
    path = SHOTS / f"{slug(label)}.png"
    clean_shot(page, path)
    log("  shot:", path.name)


# ── emails written by Django's file backend ───────────────────────────────────
def mails():
    out = []
    for f in sorted(MAIL.glob("*.log"), key=lambda p: p.stat().st_mtime):
        for chunk in f.read_text(encoding="utf-8", errors="replace").split("-" * 79):
            chunk = chunk.strip()
            if chunk:
                out.append(email.message_from_string(chunk, policy=policy.default))
    return out


def latest_mail(subject_part, to=None):
    for msg in reversed(mails()):
        if subject_part in str(msg["subject"]) and (to is None or to in str(msg["to"])):
            html = msg.get_body(preferencelist=("html",))
            text = msg.get_body(preferencelist=("plain",))
            return {"subject": str(msg["subject"]), "to": str(msg["to"]),
                    "html": html.get_content() if html else "", "text": text.get_content() if text else ""}
    raise RuntimeError(f"no email with subject {subject_part!r}")


# ── API helpers (actions the script performs behind the scenes) ───────────────
class Api:
    def __init__(self, pw):
        self.req = pw.request.new_context()

    def token(self, user, password):
        r = self.req.post(f"{API}/auth/login/", data={"username": user, "password": password})
        assert r.ok, r.text()
        return r.json()["access"]

    def call(self, method, path, token=None, **kw):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        r = self.req.fetch(f"{API}{path}", method=method, headers=headers, **kw)
        return r


def manage(*args):
    env = {"PYTHONPATH": str(HERE), "DJANGO_SETTINGS_MODULE": "demo_settings"}
    import os
    full_env = {**os.environ, **env}
    full_env.pop("DB_HOST", None)
    res = subprocess.run([str(BACKEND / "venv/Scripts/python"), "manage.py", *args], cwd=BACKEND,
                         env=full_env, capture_output=True, text=True, encoding="utf-8")
    return (res.stdout + res.stderr).strip()


# ── presentation helpers ──────────────────────────────────────────────────────
CARD_CSS = """
body{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;
background:#0a0f1e;font-family:'Segoe UI',Roboto,Arial,sans-serif;color:#fff}
.box{width:1200px} .bar{height:6px;width:120px;background:#10b981;border-radius:3px;margin:18px 0 26px}
.kicker{color:#34d399;font-weight:700;letter-spacing:.12em;text-transform:uppercase;font-size:18px}
h1{font-size:54px;margin:10px 0 0;line-height:1.15} p{font-size:24px;color:#cbd5e1;line-height:1.55;margin:6px 0}
li{font-size:22px;color:#cbd5e1;margin:8px 0} pre{background:#111827;border:1px solid #1e2d40;border-radius:10px;
padding:20px;font-size:18px;color:#a7f3d0;white-space:pre-wrap}
img{width:84px;height:84px;border-radius:18px}
"""


def card(page, kicker, title, body_html="", seconds=4.5):
    page.set_content(f"<html><head><style>{CARD_CSS}</style></head><body><div class='box'>"
                     f"<img src='{WEB}/email-logo.png'><div class='kicker' style='margin-top:22px'>{kicker}</div>"
                     f"<h1>{title}</h1><div class='bar'></div>{body_html}</div></body></html>")
    page.wait_for_timeout(300)
    dur = narrate(CARD_SAY.get(kicker, ""))
    page.wait_for_timeout(int(max(seconds - 0.3, dur + 0.7) * 1000))


CAPTION_JS = """(text) => {
  let el = document.getElementById('__demo_caption');
  if (!el) {
    el = document.createElement('div'); el.id = '__demo_caption';
    el.style.cssText = 'position:fixed;left:50%;top:76px;transform:translateX(-50%);z-index:2147483647;' +
      'background:rgba(10,15,30,.92);color:#fff;font:600 20px "Segoe UI",Arial,sans-serif;padding:12px 22px;' +
      'border-radius:12px;border-left:6px solid #10b981;max-width:80%;text-align:center;box-shadow:0 8px 30px rgba(0,0,0,.35);pointer-events:none';
    document.body.appendChild(el);
  }
  el.textContent = text; el.style.display = text ? 'block' : 'none';
}"""


def caption(page, text, wait=2.2, say=None):
    try:
        page.evaluate(CAPTION_JS, text)
    except Exception:
        pass
    dur = narrate(say if say is not None else text) if text else 0.0
    page.wait_for_timeout(int(max(wait, dur + 0.5) * 1000))


def show_email(page, mail, label=None, note=""):
    page.set_content(f"""<html><head><style>body{{margin:0;background:#e2e8f0;font-family:'Segoe UI',Arial}}
      .chrome{{background:#fff;border-bottom:1px solid #cbd5e1;padding:14px 28px}}
      .chrome b{{font-size:18px}} .chrome div{{color:#475569;font-size:14px;margin-top:4px}}
      iframe{{border:0;width:100%;height:calc(100vh - 78px);background:#f1f5f9}}</style></head><body>
      <div class='chrome'><b>{mail['subject']}</b><div>From: E-Procurement Blockchain System &nbsp;·&nbsp; To: {mail['to']}</div></div>
      <iframe id='m'></iframe></body></html>""")
    page.eval_on_selector("#m", "(f, html) => { f.srcdoc = html }", mail["html"])
    page.wait_for_timeout(1500)
    if note:
        caption(page, note, 0.5)
    page.wait_for_timeout(3000)
    if label:
        shot(page, label)


def type_into(locator, text):
    locator.click()
    locator.press_sequentially(text, delay=35)


def login(page, user, password, base=WEB):
    page.goto(f"{base}/login")
    page.wait_for_selector("#login-identifier")
    type_into(page.locator("#login-identifier"), user)
    type_into(page.locator("#login-password"), password)
    page.click("button[type=submit]")
    try:
        page.wait_for_url(lambda u: "/login" not in u, timeout=25000)
        page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:
        pass   # a refused sign-in stays on /login on purpose
    page.wait_for_timeout(1500)


def flogin(frame, user, password):
    frame.locator("#login-identifier").wait_for()
    type_into(frame.locator("#login-identifier"), user)
    type_into(frame.locator("#login-password"), password)
    frame.locator("button[type=submit]").click()
    frame.locator(".nbell-btn").wait_for(timeout=25000)


class Scene:
    """One recorded browser context -> one video segment."""

    def __init__(self, browser, name):
        self.name = name
        self.ctx = browser.new_context(viewport={"width": W, "height": H},
                                       record_video_dir=str(SEG / name), record_video_size={"width": W, "height": H})
        self.page = self.ctx.new_page()
        self.t0 = time.monotonic()
        self.cues = []

    def __enter__(self):
        global CUR
        CUR = self
        log("scene:", self.name)
        return self.page

    def __exit__(self, *exc):
        video = self.page.video
        self.ctx.close()
        src = Path(video.path())
        dst = SEG / f"{len(segments):02d}_{self.name}.webm"
        src.replace(dst)
        segments.append(dst)
        CUES[dst] = self.cues
        return False


LABEL_JS = """(() => { const add = () => { if (document.getElementById('__lbl')) return;
  const d = document.createElement('div'); d.id = '__lbl'; d.textContent = %s;
  d.style.cssText = 'position:fixed;top:0;left:50%%;transform:translateX(-50%%);z-index:2147483647;background:#10b981;' +
    'color:#fff;font:700 13px "Segoe UI",Arial;letter-spacing:.06em;padding:4px 16px;border-radius:0 0 10px 10px;pointer-events:none';
  document.documentElement.appendChild(d); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', add); else add(); })()"""


def ffmpeg_exe():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


ENC = ["-c:v", "libx264", "-preset", "medium", "-crf", "22", "-pix_fmt", "yuv420p", "-r", "30", "-an"]


class SplitScene:
    """Two users in two separate browsers, recorded at the same time and joined side by side."""

    def __init__(self, browser, name, left_label, right_label):
        self.name = name
        self.ctxs, self.pages = [], []
        for i, label in enumerate((left_label, right_label)):
            ctx = browser.new_context(viewport={"width": W // 2, "height": H},
                                      record_video_dir=str(SEG / f"{name}_{i}"),
                                      record_video_size={"width": W // 2, "height": H})
            ctx.add_init_script(LABEL_JS % json.dumps(label))
            self.ctxs.append(ctx)
            self.pages.append(ctx.new_page())
            if i == 0:
                self.t0 = time.monotonic()
        self.cues = []

    def __enter__(self):
        global CUR
        CUR = self
        log("split scene:", self.name)
        return self.pages

    def __exit__(self, *exc):
        videos = [pg.video for pg in self.pages]
        for ctx in self.ctxs:
            ctx.close()
        a, b = (Path(v.path()) for v in videos)
        dst = SEG / f"{len(segments):02d}_{self.name}.mp4"
        subprocess.run([ffmpeg_exe(), "-y", "-i", str(a), "-i", str(b), "-filter_complex",
                        "[0:v]pad=iw+6:ih:0:0:color=0x0a0f1e[l];[l][1:v]hstack=inputs=2,scale=1600:900",
                        *ENC, "-shortest", str(dst)], check=True, capture_output=True)
        segments.append(dst)
        CUES[dst] = self.cues
        return False


def shot2(pl, pr, label):
    from PIL import Image
    a, b = SHOTS / "_l.png", SHOTS / "_r.png"
    clean_shot(pl, a)
    clean_shot(pr, b)
    ia, ib = Image.open(a), Image.open(b)
    out = Image.new("RGB", (ia.width + ib.width + 6, max(ia.height, ib.height)), (10, 15, 30))
    out.paste(ia, (0, 0))
    out.paste(ib, (ia.width + 6, 0))
    out.save(SHOTS / f"{slug(label)}.png")
    a.unlink()
    b.unlink()
    log("  shot:", f"{slug(label)}.png")


def split_page(page, left, right, left_title, right_title):
    page.set_content(f"""<html><head><style>
      body{{margin:0;background:#0a0f1e;font-family:'Segoe UI',Arial}}
      .wrap{{display:flex;height:100vh;gap:6px}} .pane{{flex:1;display:flex;flex-direction:column}}
      .lbl{{color:#fff;font-weight:700;font-size:16px;padding:8px 14px;background:#111827;border-bottom:3px solid #10b981}}
      iframe{{flex:1;border:0;background:#fff;width:100%}}</style></head><body><div class='wrap'>
      <div class='pane'><div class='lbl'>{left_title}</div><iframe id='left' src='{left}'></iframe></div>
      <div class='pane'><div class='lbl'>{right_title}</div><iframe id='right' src='{right}'></iframe></div>
      </div></body></html>""")
    page.wait_for_timeout(2500)
    return page.frame_locator("#left"), page.frame_locator("#right")


def reset_demo_data():
    for f in MAIL.glob("*"):
        f.unlink()
    manage("shell", "-c", "from accounts.models import User; "
                          "User.objects.filter(username__in=['jsantos','mabuhay.medical@example.com']).delete()")
    log(manage("seed", "--wipe-local-data").splitlines()[-1])
    manage("shell", "-c", "from procurement.models import Supplier; s=Supplier.objects.get(user__username='supplier'); "
                          "s.business_types=list(s.business_types)+['Medical Supplies']; s.save()")
    manage("shell", "-c", "from procurement.models import Project; from accounts.models import User; "
                          "Project.objects.update(created_by=User.objects.get(username='admin'))")


def main():
    reset_demo_data()
    with sync_playwright() as pw:
        api = Api(pw)
        browser = pw.chromium.launch(channel="chrome")
        admin_t = api.token("admin", "admin123")

        # 1. Introduction ─────────────────────────────────────────────────────
        with Scene(browser, "intro") as page:
            card(page, "Capstone Project · Final Demo", "E-Procurement Blockchain System",
                 "<p>A web-based e-procurement system for Philippine public procurement (RA 9184) "
                 "with a blockchain audit trail on Ethereum Sepolia.</p>"
                 "<p>Roles: Administrator · Head · Procurement Staff · BAC Committee · Supplier · Public</p>", 7)
            card(page, "What this video shows", "Every module, every role",
                 "<ul><li>Accounts: registration, email verification, admin-created accounts, forced password change</li>"
                 "<li>Forgot / reset password with branded emails</li><li>Real-time notifications without page refresh</li>"
                 "<li>Procurement lifecycle: planning → Head approval → publishing → bidding → award</li>"
                 "<li>Activity Logs and Audit Trail · scheduled notifications · public blockchain verification</li></ul>", 7)
            page.goto(WEB)
            page.wait_for_timeout(2000)
            caption(page, "Landing page of the hosted system", 2.5)
            shot(page, "landing page")
            for _ in range(5):
                page.mouse.wheel(0, 650)
                page.wait_for_timeout(900)
            page.goto(f"{WEB}/public")
            page.wait_for_timeout(2500)
            caption(page, "Public transparency portal: open biddings and awarded contracts, no login needed", 3.5)
            shot(page, "public portal")

        # 2. Supplier registration + email verification ──────────────────────
        with Scene(browser, "registration") as page:
            card(page, "Module 1", "Supplier registration and email verification",
                 "<p>A new supplier registers with compliance documents and must confirm their email address.</p>")
            page.goto(f"{WEB}/register")
            page.wait_for_timeout(2500)
            caption(page, "Supplier self-registration: company details, categories and compliance documents", 3)
            shot(page, "registration form, documents step")
            for _ in range(3):
                page.mouse.wheel(0, 500)
                page.wait_for_timeout(700)
            docs = ["sec_dti_certificate", "mayors_permit", "philgeps_certificate", "valid_id",
                    "tax_clearance_certificate", "audited_financial_statements",
                    "bank_reference_letter", "authorization_letter"]
            pdf = SAMPLE_PDF.read_bytes()
            form = {"first_name": "Maria", "last_name": "Dela Cruz", "full_name": "Maria Dela Cruz",
                    "email": "mabuhay.medical@example.com", "password": "Mabuhay-Supply-2026!",
                    "confirm_password": "Mabuhay-Supply-2026!", "company_name": "Mabuhay Medical Supply",
                    "company_address": "45 Rizal Avenue, Tagum City, Davao del Norte",
                    "phone_number": "09171234567", "tin": "123-456-789", "representative_name": "Maria Dela Cruz",
                    "business_types": '["Medical Supplies"]', "declaration_accepted": "true",
                    "catdoc_fda_lto_expiry": "2027-12-31"}
            docs = docs + ["catdoc_fda_lto"]
            multipart = {**form, **{d: {"name": f"{d}.pdf", "mimeType": "application/pdf", "buffer": pdf} for d in docs}}
            r = api.call("POST", "/auth/register/supplier/", multipart=multipart)
            log("  register:", r.status, r.text()[:200])
            card(page, "Registration submitted", "A verification email is sent automatically",
                 "<p>The account stays pending: the procurement office can't approve it until the email is confirmed.</p>", 4)
            mail = latest_mail("Verify your", "mabuhay")
            show_email(page, mail, "verification email",
                       "Branded verification email: logo, system name, colours and a one-time link (valid 3 days)")
            link = re.search(r"https?://\S+/verify-email\?\S+", mail["text"]).group(0)
            page.goto(link.replace("http://localhost:3000", WEB))
            page.wait_for_timeout(3000)
            caption(page, "The link confirms the address", 3)
            shot(page, "Email verified page")
            page.goto(link.replace("http://localhost:3000", WEB))
            page.wait_for_timeout(2500)
            caption(page, "The same link can't be used twice", 3)

        # 3. Admin-created account + forced password change ─────────────────
        with Scene(browser, "admin_created") as page:
            card(page, "Module 2", "Administrator-created accounts",
                 "<p>The system generates a secure temporary password, emails it, and forces a change at first sign-in.</p>")
            login(page, "admin", "admin123")
            caption(page, "Signed in as the Administrator", 2)
            shot(page, "admin dashboard")
            page.goto(f"{WEB}/admin/users")
            page.wait_for_timeout(2000)
            page.locator("button:has-text('Add account')").click(timeout=20000)
            page.wait_for_timeout(800)
            caption(page, "Users → Add account. There is no password field: the system creates one", 3)
            page.select_option("#nu-role", "staff")
            type_into(page.locator("#nu-first"), "Juan")
            type_into(page.locator("#nu-last"), "Santos")
            type_into(page.locator("#nu-user"), "jsantos")
            type_into(page.locator("#nu-email"), "juan.santos@example.com")
            shot(page, "users page add account")
            page.get_by_role("button", name="Create account").click()
            page.wait_for_timeout(2500)
            caption(page, "Account created: a temporary password was emailed", 3)
            shot(page, "users page")
            mail = latest_mail("account is ready", "juan.santos")
            show_email(page, mail, "credentials email",
                       "Branded email with the username and a generated temporary password (expires in 72 hours)")
            temp = re.search(r"Temporary password: (\S+)", mail["text"]).group(1)

        with Scene(browser, "forced_change") as page:
            login(page, "jsantos", temp)
            caption(page, "First sign-in with the temporary password → the system requires a new password", 3.5)
            shot(page, "Set your own password screen")
            page.goto(f"{WEB}/staff")
            page.wait_for_timeout(2000)
            caption(page, "Typing a dashboard address doesn't work: the server only allows the password change", 3.5)
            type_into(page.locator("#cp-current"), temp)
            type_into(page.locator("#cp-new"), STAFF_NEW_PW)
            type_into(page.locator("#cp-confirm"), STAFF_NEW_PW)
            page.get_by_role("button", name="Save new password").click()
            page.wait_for_timeout(3000)
            caption(page, "Password changed: the Procurement Staff dashboard opens", 3)
            page.evaluate("localStorage.clear()")
            login(page, "jsantos", temp)
            caption(page, "The emailed temporary password no longer works", 3.5)

        # 4. Forgot / reset password ─────────────────────────────────────────
        with Scene(browser, "reset") as page:
            card(page, "Module 3", "Forgot and reset password",
                 "<p>Users recover their account through a secure, single-use email link.</p>")
            page.goto(f"{WEB}/login")
            page.wait_for_timeout(1500)
            shot(page, "sign-in page")
            page.get_by_text("Forgot password?").click()
            page.wait_for_timeout(1500)
            type_into(page.locator("input[type=email]"), "supplier@gmail.com")
            page.click("button[type=submit]")
            page.wait_for_timeout(2500)
            caption(page, "A reset link is sent to the registered email address", 3)
            shot(page, "forgot password page")
            mail = latest_mail("Reset your", "supplier@gmail.com")
            show_email(page, mail, "reset email", "Branded password reset email (link valid 3 days, single use)")
            link = re.search(r"https?://\S+/reset-password\?\S+", mail["text"]).group(0)
            page.goto(link)
            page.wait_for_timeout(1500)
            pw_inputs = page.locator("input[type=password]")
            type_into(pw_inputs.nth(0), SUPPLIER_NEW_PW)
            type_into(pw_inputs.nth(1), SUPPLIER_NEW_PW + "x")
            page.click("button[type=submit]")
            page.wait_for_timeout(1500)
            caption(page, "Error message: the passwords don't match", 3)
            pw_inputs.nth(1).fill("")
            type_into(pw_inputs.nth(1), SUPPLIER_NEW_PW)
            page.click("button[type=submit]")
            page.wait_for_timeout(1800)
            caption(page, "Success: the password is reset", 2.5)
            shot(page, "reset page")
            page.goto(link)
            page.wait_for_timeout(1000)
            pw_inputs = page.locator("input[type=password]")
            pw_inputs.nth(0).fill("Another-Pass-2026!")
            pw_inputs.nth(1).fill("Another-Pass-2026!")
            page.click("button[type=submit]")
            page.wait_for_timeout(1800)
            caption(page, "Using the same link again is refused: it works only once", 3.5)

        # 5. Real-time notifications: Admin publishes -> Supplier sees it live
        with Scene(browser, "realtime_intro") as page:
            card(page, "Module 4", "Real-time notifications",
                 "<p>Two users side by side, each in their own browser. Notifications arrive instantly "
                 "over Server-Sent Events, with no page refresh.</p>", 5)
        def clear_bells(*users):
            for u, pw_ in users:
                api.call("POST", "/notifications/mark-read/", api.token(u, pw_))

        clear_bells(("admin", "admin123"), ("supplier", SUPPLIER_NEW_PW), ("head", "head123"))
        with SplitScene(browser, "realtime_publish", "ADMINISTRATOR", "SUPPLIER (PA co.)") as (pl, pr):
            login(pl, "admin", "admin123")
            login(pr, "supplier", SUPPLIER_NEW_PW)
            pl.goto(f"{WEB}/admin/projects")
            pl.wait_for_selector(".ad-btn-publish", timeout=20000)
            caption(pl, "The Administrator publishes a Head-approved procurement", 3,
                    say="On the left, the administrator publishes a procurement that the Head already approved.")
            pl.locator(".ad-btn-publish").first.click()
            caption(pl, "", 0.1)
            caption(pr, "The supplier's bell and pop-up update instantly. Nobody refreshed the page", 6,
                    say="On the right, the supplier's notification bell and a pop-up update instantly. "
                        "Nobody refreshed the page. The server pushed the notification the moment it was created.")
            shot2(pl, pr, "bell with badge")
            caption(pr, "", 0.1)
            pr.locator(".nbell-btn").click()
            pr.wait_for_timeout(1500)
            caption(pr, "The panel shows the Live connection", 3)
            shot2(pl, pr, "open notification panel with Live indicator")
            pr.locator(".nbell-toggle").first.click()
            caption(pr, "Mark a notification read...", 2)
            pr.locator(".nbell-toggle").first.click()
            caption(pr, "...or unread again", 2)
            pr.locator(".nbell-markall").click()
            caption(pr, "Mark all read clears the badge", 3)

        # 6. Supplier bids -> Admin notified live; Head approves -> Admin notified
        sup_t = api.token("supplier", SUPPLIER_NEW_PW)
        projects = api.call("GET", "/projects/", sup_t).json()
        projects = projects.get("results", projects) if isinstance(projects, dict) else projects
        target = next(p for p in projects if p["status"] == "published")
        clear_bells(("admin", "admin123"), ("supplier", SUPPLIER_NEW_PW))
        with SplitScene(browser, "realtime_bid", "ADMINISTRATOR", "SUPPLIER (PA co.)") as (pl, pr):
            login(pl, "admin", "admin123")
            login(pr, "supplier", SUPPLIER_NEW_PW)
            pr.goto(f"{WEB}/supplier/projects")
            pr.wait_for_timeout(3000)
            caption(pr, "The supplier opens Bid Opportunities and submits a bid with documents", 3.5)
            shot(pr, "Bid Opportunities, bid form, My Bids")
            caption(pr, "", 0.1)
            bid = {"amount": "1850000", "notes": "Brand-new units with on-site installation and training.",
                   "terms_accepted": "true", "interest_declared": "true", "scm_declared": "true",
                   "accuracy_confirmed": "true",
                   "quotation_document": {"name": "quotation.pdf", "mimeType": "application/pdf",
                                          "buffer": SAMPLE_PDF.read_bytes()}}
            detail = api.call("GET", f"/projects/{target['id']}/", sup_t).json()
            if detail.get("delivery_options"):
                bid["delivery_days"] = str(detail["delivery_options"][0])
            else:
                bid["delivery_timeline"] = "30 calendar days"
            if detail.get("warranty_options"):
                bid["warranty_months"] = str(detail["warranty_options"][0])
            r = api.call("POST", f"/projects/{target['id']}/bid/", sup_t, multipart=bid)
            log("  bid:", r.status, r.text()[:300])
            caption(pl, "The Administrator is notified of the new bid immediately", 6)
            pr.goto(f"{WEB}/supplier/bids")
            pr.wait_for_timeout(2500)
            caption(pr, "The bid appears under My Bids", 3)

        clear_bells(("admin", "admin123"), ("head", "head123"))
        with SplitScene(browser, "realtime_head", "DEPARTMENT HEAD", "ADMINISTRATOR") as (pl, pr):
            login(pl, "head", "head123")
            login(pr, "admin", "admin123")
            approve = pl.get_by_role("button", name="Approve", exact=True).first
            approve.wait_for(timeout=20000)
            caption(pl, "The Head reviews a procurement submitted by the Administrator", 3)
            shot(pl, "Approvals list, review page, award approval")
            caption(pl, "", 0.1)
            approve.click()
            pl.get_by_role("button", name="Approve procurement").click(timeout=10000)
            caption(pr, "The Administrator is told at once that the project was approved", 6)

        # 7. Procurement lifecycle tour: every role ───────────────────────────
        with Scene(browser, "admin_tour") as page:
            card(page, "Module 5", "Procurement management: Administrator",
                 "<p>Planning, projects, bids, awards, suppliers, BAC committee and reports.</p>")
            login(page, "admin", "admin123")
            for path, text in [("/admin/planning", "Planning: create a procurement with its five required documents"),
                               ("/admin/projects", "Projects by status: Head review, ready to publish, published, awarded"),
                               ("/admin/bids", "Bids: evaluate, qualify or disqualify, select the winner"),
                               ("/admin/awards", "Awards: BAC Resolution, Notice of Award and Notice to Proceed"),
                               ("/admin/suppliers", "Suppliers: review registrations and documents, verify or request revisions"),
                               ("/admin/bac-committee", "BAC Committee: Chairperson, Vice-Chairperson and Members"),
                               ("/admin/reports", "Reports: statistics with CSV and PDF export")]:
                page.goto(f"{WEB}{path}")
                page.wait_for_timeout(2200)
                caption(page, text, 2.8)
                if path == "/admin/projects":
                    shot(page, "one per menu item")

        with Scene(browser, "roles_tour") as page:
            card(page, "Module 6", "Head, BAC Committee, Procurement Staff and Supplier",
                 "<p>Each role has its own dashboard and permissions.</p>")
            login(page, "head", "head123")
            caption(page, "Head: approvals, award approvals and reviewed projects", 3)
            page.goto(f"{WEB}/head/reviewed")
            page.wait_for_timeout(2000)
            page.evaluate("localStorage.clear()")
            login(page, "bac1", "bac123")
            caption(page, "BAC Committee (Chairperson): evaluations, resolutions and voting", 3.5)
            shot(page, "evaluation page, voting page")
            page.evaluate("localStorage.clear()")
            login(page, "jsantos", STAFF_NEW_PW)
            caption(page, "Procurement Staff: prepares projects, BAC meetings and post-award documents", 3.5)
            shot(page, "BAC Meetings, resolution draft")
            page.evaluate("localStorage.clear()")
            login(page, "supplier", SUPPLIER_NEW_PW)
            caption(page, "Supplier: opportunities, bids, documents and reports", 3)
            page.goto(f"{WEB}/supplier/bids")
            page.wait_for_timeout(2200)
            caption(page, "My Bids: status of every bid", 2.5)

        # 8. Scheduled notifications (cron) ───────────────────────────────────
        manage("shell", "-c",
               "from procurement.models import Project; from django.utils import timezone; from datetime import timedelta; "
               "Project.objects.filter(status='published').update(deadline=timezone.localdate()+timedelta(days=1))")
        with Scene(browser, "cron") as page:
            card(page, "Module 7", "Scheduled (cron) notifications",
                 "<p>A daily scheduled job reminds suppliers before a bidding closes and closes expired biddings.</p>")
            login(page, "supplier", SUPPLIER_NEW_PW)
            page.wait_for_timeout(2500)
            caption(page, "The supplier's dashboard is open. Now the daily scheduled job runs on the server…", 3)
            output = manage("send_deadline_reminders")
            log("  cron:", output)
            caption(page, "…and the deadline reminder arrives in the bell right away", 6)
            card(page, "Server output", "python manage.py send_deadline_reminders",
                 f"<pre>{output}</pre><p>Run daily by Heroku Scheduler / Render Cron Job / Windows Task Scheduler.</p>", 6)

        # 9. Activity Logs ─────────────────────────────────────────────────────
        api.call("POST", "/auth/login/", data={"username": "head", "password": "wrong-password"})
        with Scene(browser, "activity_logs") as page:
            card(page, "Module 8", "Activity Logs and Audit Trail",
                 "<p>Every significant action is recorded automatically. Entries can't be edited or deleted.</p>")
            login(page, "admin", "admin123")
            page.goto(f"{WEB}/admin/activity-logs")
            page.wait_for_timeout(2500)
            caption(page, "User, role, module, activity, date and time, and status for every action in this demo", 4,
                    say="Here is every action from this demo: who did it, their role, the module, what happened, "
                        "the date and time, and whether it succeeded, failed or was denied.")
            type_into(page.locator("#al-q"), "password")
            page.wait_for_timeout(1800)
            caption(page, "Search: every password change and reset", 3)
            page.locator("#al-q").fill("")
            page.select_option("#al-status", "failed")
            page.wait_for_timeout(1800)
            caption(page, "Filter by status: failed sign-in attempts", 3)
            page.select_option("#al-status", "")
            page.select_option("#al-role", "supplier")
            page.wait_for_timeout(1800)
            caption(page, "Filter by role: everything suppliers did", 3)
            shot(page, "Activity Logs with filters")
            page.select_option("#al-role", "")
            page.select_option("#al-module", "Procurement Projects")
            page.wait_for_timeout(1800)
            caption(page, "Filter by module: procurement transactions", 3)
            page.get_by_role("button", name="Clear filters").click()
            page.wait_for_timeout(1500)
            caption(page, "Export to CSV, page through results. Only the Administrator can open this page", 3.5)
            page.evaluate("localStorage.clear()")
            login(page, "supplier", SUPPLIER_NEW_PW)
            page.goto(f"{WEB}/admin/activity-logs")
            page.wait_for_timeout(2000)
            caption(page, "A supplier who types the address is sent back to their own dashboard", 3.5)

        # 10. Blockchain + public verification ────────────────────────────────
        with Scene(browser, "public_verify") as page:
            card(page, "Module 9", "Blockchain audit trail and public verification",
                 "<p>Each lifecycle step is fingerprinted (SHA-256) and anchored on Ethereum Sepolia. "
                 "Anyone can replay and verify the trail without an account.</p>")
            page.goto(f"{WEB}/public")
            page.wait_for_timeout(2500)
            link = page.locator("a[href*='/public/procurement/']").first
            if link.count():
                link.click()
            else:
                page.goto(f"{WEB}/public/procurement/PC-4QVF-NB6P-2MJQ")
            page.wait_for_timeout(3500)
            caption(page, "Public procurement record with its blockchain trail and document check", 4)
            shot(page, "public portal, verification result")
            page.mouse.wheel(0, 700)
            page.wait_for_timeout(2000)

        with Scene(browser, "outro") as page:
            card(page, "Summary", "E-Procurement Blockchain System",
                 "<ul><li>Real-time notifications (Server-Sent Events) + scheduled reminders</li>"
                 "<li>Email verification, generated temporary passwords, forced password change</li>"
                 "<li>Forgot / reset password · branded email templates</li>"
                 "<li>Activity Logs and Audit Trail with search and filters</li>"
                 "<li>Full procurement lifecycle for every role, anchored on the blockchain</li></ul>"
                 "<p>Thank you!</p>", 8)

        browser.close()

    # ── join into one MP4 ─────────────────────────────────────────────────────
    parts = []
    for i, seg in enumerate(segments):
        video = seg
        if seg.suffix != ".mp4":
            video = SEG / f"video_{i:02d}.mp4"
            subprocess.run([ffmpeg_exe(), "-y", "-i", str(seg), "-vf", "scale=1600:900", *ENC, str(video)],
                           check=True, capture_output=True)
        out = SEG / f"part_{i:02d}.mp4"
        cues = CUES.get(seg, [])
        if cues:
            inputs, chains = [], []
            for k, (offset, mp3) in enumerate(cues, start=1):
                inputs += ["-i", str(mp3)]
                ms = max(0, int(offset * 1000))
                chains.append(f"[{k}:a]aresample=48000,adelay={ms}|{ms}[a{k}]")
            mix = "".join(f"[a{k}]" for k in range(1, len(cues) + 1))
            graph = ";".join(chains) + f";{mix}amix=inputs={len(cues)}:normalize=0,apad[aout]"
            cmd = [ffmpeg_exe(), "-y", "-i", str(video), *inputs, "-filter_complex", graph,
                   "-map", "0:v", "-map", "[aout]"]
        else:
            cmd = [ffmpeg_exe(), "-y", "-i", str(video), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                   "-map", "0:v", "-map", "1:a"]
        subprocess.run(cmd + ["-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
                              "-shortest", str(out)], check=True, capture_output=True)
        parts.append(out)
    listing = SEG / "list.txt"
    listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    out = HERE / "DemoVideo.mp4"
    subprocess.run([ffmpeg_exe(), "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy",
                    "-movflags", "+faststart", str(out)], check=True, capture_output=True)
    log("video:", out, round(out.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
