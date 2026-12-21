from pathlib import Path
import re, shutil

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / "templates"
STATIC_CSS = ROOT / "static" / "css"

if not TEMPLATES.is_dir():
    raise SystemExit("templates folder nahi mila. Is script ko CampusVibes project root mein rakho.")
if not (ROOT / "app.py").exists():
    raise SystemExit("Updated app.py ko project root mein replace karo, phir script run karo.")

STATIC_CSS.mkdir(parents=True, exist_ok=True)
for name in ("admin-theme.css", "student-pages.css"):
    source = ROOT / name
    if not source.exists():
        raise SystemExit(f"{name} ko is script ke saath project root mein rakho.")
    shutil.copy2(source, STATIC_CSS / name)

admin_pages = {"admin_dashboard.html", "add_event.html", "manage_events.html",
               "manage_students.html", "manage_registrations.html", "reports.html"}
student_pages = {"student_dashboard.html", "my_registrations.html", "my_wishlist.html",
                 "notification.html", "notifications.html", "my_profile.html",
                 "my_qr_pass.html", "my_certificates.html", "event_calendar.html",
                 "leaderboard.html", "feedback.html"}
shared = '<link rel="stylesheet" href="{{ url_for(\'static\', filename=\'css/theme.css\') }}">'
admin_link = '<link rel="stylesheet" href="{{ url_for(\'static\', filename=\'css/admin-theme.css\') }}">'
student_link = '<link rel="stylesheet" href="{{ url_for(\'static\', filename=\'css/student-pages.css\') }}">'
script_link = '<script src="{{ url_for(\'static\', filename=\'js/script.js\') }}" defer></script>'

for page in TEMPLATES.glob("*.html"):
    text = page.read_text(encoding="utf-8")
    if "css/theme.css" not in text:
        pos = text.lower().rfind("</head>")
        if pos >= 0:
            text = text[:pos] + shared + "\n" + text[pos:]
    if page.name in admin_pages:
        def admin_body(match):
            attrs = match.group(1)
            if "admin-theme" not in attrs:
                attrs += ' class="admin-theme"'
            return "<body" + attrs + ">"
        text = re.sub(r"<body([^>]*)>", admin_body, text, count=1, flags=re.I)
        if "css/admin-theme.css" not in text:
            text = text.replace(shared, shared + "\n" + admin_link, 1)
    if page.name in student_pages:
        def student_body(match):
            attrs = match.group(1)
            if "student-pages" not in attrs:
                attrs += ' class="student-pages"'
            return "<body" + attrs + ">"
        text = re.sub(r"<body([^>]*)>", student_body, text, count=1, flags=re.I)
        if "css/student-pages.css" not in text:
            text = text.replace(shared, shared + "\n" + student_link, 1)
    if "js/script.js" not in text:
        pos = text.lower().rfind("</body>")
        if pos >= 0:
            text = text[:pos] + script_link + "\n" + text[pos:]
    if page.name == "scan_attendance.html":
        text = text.replace("session.get('name', 'Organizer')", "session.get('name', 'Administrator')")
        text = text.replace("Event Organizer", "Administrator")
    if page.name == "events.html":
        text = text.replace("event.organizer_name or 'Campus Organizer'", "'CampusVibe Admin Team'")
    if page.name == "manage_events.html":
        text = text.replace("Organizer</th>", "Created By</th>")
        text = text.replace("event.organizer_name or 'Admin'", "'Admin'")
    if page.name in admin_pages and "url_for('scan_attendance_page')" not in text:
        anchor = '<a href="{{ url_for(\'manage_registrations\') }}">'
        pos = text.find(anchor)
        if pos >= 0:
            end = text.find("</a>", pos)
            if end >= 0:
                end += 4
                text = text[:end] + '\n  <a href="{{ url_for(\'scan_attendance_page\') }}">▣ Scan Attendance</a>' + text[end:]
    page.write_text(text, encoding="utf-8")

if not (TEMPLATES / "notifications.html").exists() and (TEMPLATES / "notification.html").exists():
    shutil.copy2(TEMPLATES / "notification.html", TEMPLATES / "notifications.html")

print("CampusVibe UI fixes applied. Existing layouts were preserved; refresh the browser with Ctrl+F5.")
