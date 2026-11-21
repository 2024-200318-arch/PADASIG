from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate, Frame, Image, KeepTogether, PageBreak, PageTemplate,
    Paragraph, Spacer, Table, TableStyle,
)


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "output" / "pdf" / "PADASIG_Project_Status_and_Roadmap.pdf"
LOGO = ROOT / "accounts" / "static" / "accounts" / "images" / "padasig.png"

NAVY = colors.HexColor("#123B82")
DEEP = colors.HexColor("#0B2A6B")
BLUE = colors.HexColor("#1E6FE0")
PALE = colors.HexColor("#EAF4FF")
SOFT = colors.HexColor("#F5F9FE")
INK = colors.HexColor("#172B4D")
MUTED = colors.HexColor("#4B5563")
GREEN = colors.HexColor("#1B5E20")
BORDER = colors.HexColor("#C8D8EB")
AMBER = colors.HexColor("#8A5700")


class ReportDoc(BaseDocTemplate):
    def __init__(self, filename):
        super().__init__(
            filename,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=22 * mm,
            bottomMargin=18 * mm,
            title="PADASIG Portal Project Status and Roadmap",
            author="PADASIG Development Project",
            subject="Completed work, current phase, and recommended next phases",
        )
        frame = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="main")
        self.addPageTemplates(PageTemplate(id="standard", frames=[frame], onPage=self.decorate))

    def decorate(self, canvas, doc):
        canvas.saveState()
        if doc.page > 1:
            canvas.setStrokeColor(BORDER)
            canvas.setLineWidth(0.6)
            canvas.line(18 * mm, A4[1] - 14 * mm, A4[0] - 18 * mm, A4[1] - 14 * mm)
            canvas.setFont("Helvetica-Bold", 8)
            canvas.setFillColor(NAVY)
            canvas.drawString(18 * mm, A4[1] - 11 * mm, "PADASIG PORTAL")
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(MUTED)
            canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()


styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name="CoverTitle", parent=styles["Title"], fontName="Helvetica-Bold",
    fontSize=29, leading=33, textColor=DEEP, alignment=TA_CENTER, spaceAfter=8,
))
styles.add(ParagraphStyle(
    name="CoverSub", parent=styles["Normal"], fontName="Helvetica",
    fontSize=13, leading=19, textColor=MUTED, alignment=TA_CENTER,
))
styles.add(ParagraphStyle(
    name="H1Navy", parent=styles["Heading1"], fontName="Helvetica-Bold",
    fontSize=20, leading=24, textColor=DEEP, spaceBefore=3, spaceAfter=12,
))
styles.add(ParagraphStyle(
    name="H2Navy", parent=styles["Heading2"], fontName="Helvetica-Bold",
    fontSize=13, leading=17, textColor=NAVY, spaceBefore=12, spaceAfter=7,
))
styles.add(ParagraphStyle(
    name="BodyReport", parent=styles["BodyText"], fontName="Helvetica",
    fontSize=9.5, leading=14, textColor=INK, spaceAfter=7,
))
styles.add(ParagraphStyle(
    name="SmallReport", parent=styles["BodyText"], fontName="Helvetica",
    fontSize=8, leading=11, textColor=MUTED,
))
styles.add(ParagraphStyle(
    name="BulletReport", parent=styles["BodyText"], fontName="Helvetica",
    fontSize=9.2, leading=13.2, textColor=INK, leftIndent=12, firstLineIndent=-8,
    bulletIndent=2, spaceAfter=4,
))
styles.add(ParagraphStyle(
    name="Callout", parent=styles["BodyText"], fontName="Helvetica-Bold",
    fontSize=10, leading=15, textColor=DEEP, alignment=TA_LEFT,
))
styles.add(ParagraphStyle(
    name="TableHead", parent=styles["BodyText"], fontName="Helvetica-Bold",
    fontSize=8.3, leading=10.5, textColor=colors.white,
))
styles.add(ParagraphStyle(
    name="TableCell", parent=styles["BodyText"], fontName="Helvetica",
    fontSize=7.8, leading=10.5, textColor=INK,
))
styles.add(ParagraphStyle(
    name="TableCellBold", parent=styles["TableCell"], fontName="Helvetica-Bold",
    textColor=DEEP,
))


def P(text, style="BodyReport"):
    return Paragraph(text, styles[style])


def bullet(text):
    return Paragraph(f"- {text}", styles["BulletReport"])


def section_title(number, title):
    return P(f"{number}. {title}", "H1Navy")


def callout(title, body, color=PALE):
    table = Table([[P(title, "Callout")], [P(body)]], colWidths=[174 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), color),
        ("BOX", (0, 0), (-1, -1), 0.8, BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


def status_table(rows):
    data = [[P("Phase", "TableHead"), P("Status", "TableHead"), P("Scope", "TableHead")]]
    for phase, status, scope in rows:
        data.append([P(phase, "TableCellBold"), P(status, "TableCellBold"), P(scope, "TableCell")])
    table = Table(data, colWidths=[40 * mm, 29 * mm, 105 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("BACKGROUND", (0, 1), (-1, -1), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SOFT]),
    ]))
    return table


def two_column_cards(left_title, left_items, right_title, right_items):
    left = [P(left_title, "H2Navy")] + [bullet(item) for item in left_items]
    right = [P(right_title, "H2Navy")] + [bullet(item) for item in right_items]
    table = Table([[left, right]], colWidths=[85 * mm, 85 * mm], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), SOFT),
        ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.7, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


story = []

# Cover
story.append(Spacer(1, 24 * mm))
if LOGO.exists():
    logo = Image(str(LOGO), width=43 * mm, height=43 * mm)
    logo.hAlign = "CENTER"
    story.append(logo)
    story.append(Spacer(1, 8 * mm))
story.append(P("PADASIG PORTAL", "CoverTitle"))
story.append(P("Project Status, Completed Work, and Development Roadmap", "CoverSub"))
story.append(Spacer(1, 14 * mm))
story.append(callout(
    "Current position: Phase 2 - Django Foundation and Senior Portal Integration",
    "The core senior-facing MVP is substantially complete. Authentication, database-backed senior records, Profile and Settings, the responsive dashboard, Announcements, Documents, and private list-derived inclusion are implemented. Remaining Phase 2 work is final PostgreSQL migration verification, live browser QA, and operational hardening.",
))
story.append(Spacer(1, 13 * mm))
meta = Table([
    [P("Report date", "TableCellBold"), P("November 21, 2026", "TableCell")],
    [P("Project", "TableCellBold"), P("PADASIG Portal - Senior Citizen Benefits Tracking Portal", "TableCell")],
    [P("Environment", "TableCellBold"), P("Django 5.2 LTS, PostgreSQL 17, Python 3.13", "TableCell")],
    [P("Data policy", "TableCellBold"), P("Development and fictional data only; no real senior records", "TableCell")],
], colWidths=[35 * mm, 116 * mm], hAlign="CENTER")
meta.setStyle(TableStyle([
    ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
    ("BACKGROUND", (0, 0), (0, -1), PALE),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ("TOPPADDING", (0, 0), (-1, -1), 7),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
]))
story.append(meta)
story.append(PageBreak())

# Executive overview
story.append(section_title("1", "Executive Summary"))
story.append(P("PADASIG has moved from a standalone static prototype into a database-backed Django application. The current application separates staff and senior authentication, protects senior-facing routes, stores senior preferences and audit events, and renders portal information from real database records rather than hardcoded dashboard content."))
story.append(P("The project is not yet production-ready. It is a strong local-development MVP that still needs staff workflow completion, production security review, legal/privacy validation, full device testing, deployment infrastructure, backup procedures, and operational ownership."))
story.append(Spacer(1, 3 * mm))
story.append(status_table([
    ("Phase 1", "Complete", "Static UX prototype, senior-friendly visual system, responsive login and dashboard concepts."),
    ("Phase 2", "Active - core complete", "Django/PostgreSQL foundation, authentication, Profile/Settings, live dashboard, Announcements, Documents, private CSV inclusion."),
    ("Phase 3", "Next", "Staff operations: polished publishing, list-import review, contact approvals, corrections, audit and reporting."),
    ("Phase 4", "Planned", "Notifications and integrations: SMS/email decisions, chatbot scope, document-processing workflow, external services."),
    ("Phase 5", "Planned", "System-wide QA, accessibility, privacy/security assessment, performance, user acceptance testing."),
    ("Phase 6", "Planned", "Production deployment, monitoring, backups, recovery, staff training, launch and maintenance."),
]))
story.append(Spacer(1, 7 * mm))
story.append(callout(
    "Recommended next milestone",
    "Finish Phase 2 verification first: apply the latest PostgreSQL migrations, refresh safe demo data only when desired, run the full PostgreSQL test suite, and complete desktop/mobile visual QA. Then begin Phase 3 with staff announcement publishing and CSV review as the first operational workflow.",
    colors.HexColor("#EEF8F0"),
))
story.append(PageBreak())

# Completed work
story.append(section_title("2", "Completed Work"))
story.append(two_column_cards(
    "Foundation and data",
    [
        "Python 3.13 virtual environment and locked dependencies.",
        "Django 5.2 LTS project configured for PostgreSQL 17.",
        "Custom User model plus one-to-one Senior profile.",
        "Benefit catalog, announcements, inclusion rows, read receipts, proxies, contact requests, corrections, and audit log models.",
        "Schema migrations and repeatable fictional seed command.",
    ],
    "Authentication and safety",
    [
        "Senior ID plus password authentication and separate staff username authentication.",
        "Hashed passwords, failed-login throttling, CSRF protection, idle session expiry, logout, and protected routes.",
        "First-login password replacement and privacy-notice acceptance gates.",
        "One-time logo loading screen after successful returning-senior login.",
        "Senior users cannot access Django admin.",
    ],
))
story.append(Spacer(1, 5 * mm))
story.append(two_column_cards(
    "Senior portal UI",
    [
        "Responsive PADASIG login optimized for senior users and mobile screens.",
        "Shared sidebar, five-tab mobile navigation, light theme, optional dark preference, language setting, and continuous text sizing.",
        "Profile page driven by the authenticated senior record.",
        "Address can be edited directly; identity fields stay read-only; contact changes enter OSCA verification status.",
        "Shared Settings panel is accessible from Dashboard and Profile.",
    ],
    "Current dashboard",
    [
        "Compact authenticated profile banner with name, Senior ID, Edit Profile, and Settings.",
        "Stable center column for Profile and Benefit Overview.",
        "Independent desktop announcement feed in the right column.",
        "Latest Only is the default; Show All reveals all published posts newest first.",
        "Benefit payout details and separate For Senior / For Proxy requirement columns.",
    ],
))
story.append(PageBreak())

# Announcements
story.append(section_title("3", "Announcements, Benefits, and Documents"))
story.append(P("Announcements are stored in the database and shared across the dashboard, the dedicated Announcements page, the modal/detail presentation, and the Documents page. This keeps payout information and requirements in one source of truth."))
story.append(P("Announcement workflow currently implemented:" , "H2Navy"))
for text in [
    "All published announcements are available on the dedicated page, newest first, with client-side search.",
    "Dashboard feed uses the same published records, with Latest Only and Show All controls.",
    "Shared cards show OSCA identity, publication date, benefit/general chip, title, poster, and the view action.",
    "Shared modal supports compact and expanded details, direct post URLs, keyboard Escape, outside-click close, browser Back behavior, image zoom, and protected PDF links.",
    "Opening a post creates one database-backed read receipt; unread posts receive an accessible highlight with reduced-motion support.",
]:
    story.append(bullet(text))
story.append(Spacer(1, 4 * mm))
story.append(P("Private inclusion architecture", "H2Navy"))
flow = Table([
    [P("1", "TableCellBold"), P("Authorized staff uploads a private UTF-8 CSV containing a senior_id column.", "TableCell")],
    [P("2", "TableCellBold"), P("The system validates five-digit IDs, rejects unregistered IDs, and removes duplicates.", "TableCell")],
    [P("3", "TableCellBold"), P("Inclusion rows are synchronized exactly to the CSV. Row existence means Included; absence means Not included.", "TableCell")],
    [P("4", "TableCellBold"), P("Seniors see only their own status. The private CSV is never served through a senior route.", "TableCell")],
    [P("5", "TableCellBold"), P("An optional separate redacted PDF may be exposed through an authenticated route when staff enables it.", "TableCell")],
], colWidths=[12 * mm, 162 * mm])
flow.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (0, -1), PALE),
    ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
    ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ("TOPPADDING", (0, 0), (-1, -1), 7),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
]))
story.append(flow)
story.append(Spacer(1, 6 * mm))
story.append(callout(
    "Important rule",
    "PADASIG displays staff-provided inclusion records. It does not calculate legal or program eligibility. No pending or claimed status exists in the inclusion model; inclusion is derived only from the uploaded private list.",
    colors.HexColor("#FFF7E7"),
))
story.append(PageBreak())

# Current architecture
story.append(section_title("4", "Current System Architecture"))
architecture = [
    [P("Presentation", "TableHead"), P("Django templates, shared components, CSS, and vanilla JavaScript", "TableCell")],
    [P("Senior routes", "TableHead"), P("Login, password setup, consent, loading, dashboard, Profile, Announcements, Documents, Settings, Help, logout", "TableCell")],
    [P("Application logic", "TableHead"), P("Django views, authentication backends, middleware, forms, services, validators, protected file responses", "TableCell")],
    [P("Data layer", "TableHead"), P("PostgreSQL models and migrations for accounts, benefits, announcements, inclusion, preferences, requests, and audits", "TableCell")],
    [P("Staff surface", "TableHead"), P("Django admin for accounts and records; announcement CSV import and read-only inclusion rows", "TableCell")],
    [P("Development data", "TableHead"), P("Repeatable seed command with one managed fictional senior, fictional posts, poster assets, private CSV, and redacted sample PDF", "TableCell")],
]
arch_table = Table(architecture, colWidths=[42 * mm, 132 * mm])
arch_table.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (0, -1), NAVY),
    ("GRID", (0, 0), (-1, -1), 0.6, BORDER),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("ROWBACKGROUNDS", (1, 0), (1, -1), [colors.white, SOFT]),
    ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ("TOPPADDING", (0, 0), (-1, -1), 9),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
]))
story.append(arch_table)
story.append(Spacer(1, 7 * mm))
story.append(P("Key integrity and privacy decisions", "H2Navy"))
for text in [
    "The current codebase and database are the source of truth; the old static prototype remains separate.",
    "Full name, Senior ID, and date of birth are read-only for senior users.",
    "Address is directly editable with validation; registered contact changes require OSCA verification.",
    "Senior-specific inclusion status is never inferred from program text or another senior's record.",
    "Announcement images and optional redacted PDFs are served through authenticated views rather than public media URLs.",
    "No real senior data should be entered during development.",
]:
    story.append(bullet(text))
story.append(PageBreak())

# Verification
story.append(section_title("5", "Verification and Current Limitations"))
story.append(P("The latest implementation was checked with the project's automated and static validation tools."))
checks = [
    [P("Check", "TableHead"), P("Result", "TableHead"), P("Notes", "TableHead")],
    [P("Django system check", "TableCellBold"), P("Passed", "TableCellBold"), P("No system-check issues reported.", "TableCell")],
    [P("Migration drift", "TableCellBold"), P("Passed", "TableCellBold"), P("No ungenerated model changes detected.", "TableCell")],
    [P("Automated tests", "TableCellBold"), P("54 passed", "TableCellBold"), P("One PostgreSQL-only trigger test is skipped by the isolated SQLite runner.", "TableCell")],
    [P("JavaScript syntax", "TableCellBold"), P("Passed", "TableCellBold"), P("Announcement interactions and feed toggle parse successfully.", "TableCell")],
    [P("Diff/compile checks", "TableCellBold"), P("Passed", "TableCellBold"), P("No whitespace errors; Python modules compile.", "TableCell")],
    [P("Live PostgreSQL migration", "TableCellBold"), P("User environment required", "TableCellBold"), P("The agent sandbox cannot connect to localhost PostgreSQL.", "TableCell")],
    [P("Live browser QA", "TableCellBold"), P("Remaining", "TableCellBold"), P("Desktop/mobile visual and interaction checks must run against the user's local server.", "TableCell")],
]
check_table = Table(checks, colWidths=[42 * mm, 39 * mm, 93 * mm], repeatRows=1)
check_table.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), NAVY),
    ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SOFT]),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LEFTPADDING", (0, 0), (-1, -1), 7),
    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ("TOPPADDING", (0, 0), (-1, -1), 7),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
]))
story.append(check_table)
story.append(Spacer(1, 7 * mm))
story.append(P("Known limitations", "H2Navy"))
for text in [
    "The privacy notice is still a development draft and is not a legal compliance certification.",
    "Staff announcement publishing exists at a functional admin level but needs an operationally polished review/publish workflow.",
    "Contact-change approval and correction handling are not complete end-to-end staff workflows.",
    "SMS, email, AI/chatbot integration, and automated PDF extraction are not connected.",
    "Production hosting, secrets management, backups, monitoring, and recovery procedures are not configured.",
    "The working tree contains active development changes that should be reviewed and committed in logical groups.",
]:
    story.append(bullet(text))
story.append(PageBreak())

# Next phases
story.append(section_title("6", "Recommended Next Phases"))
next_rows = [
    [P("Priority", "TableHead"), P("Phase and deliverable", "TableHead"), P("Completion criteria", "TableHead")],
    [P("1", "TableCellBold"), P("Finish Phase 2: integration verification", "TableCellBold"), P("Apply migrations to PostgreSQL; run full tests; test included/not-included datasets; verify dashboard, modal, mobile navigation, text size, language, loading, and session expiry on target devices.", "TableCell")],
    [P("2", "TableCellBold"), P("Phase 3A: staff announcement operations", "TableCellBold"), P("Guided create/edit/preview/publish flow; private CSV validation summary; redacted PDF checks; draft/published lifecycle; safe replacement and audit visibility.", "TableCell")],
    [P("3", "TableCellBold"), P("Phase 3B: account service workflows", "TableCellBold"), P("OSCA queue for contact changes and profile corrections; approve/reject actions; user-visible results; audit history and staff permissions.", "TableCell")],
    [P("4", "TableCellBold"), P("Phase 3C: reporting and administration", "TableCellBold"), P("Search/filter/export requirements defined; role-based access reviewed; non-sensitive operational reports and audit review established.", "TableCell")],
    [P("5", "TableCellBold"), P("Phase 4: integrations", "TableCellBold"), P("Decide chatbot knowledge source and escalation; choose notification channels; define consent, retention, and failure handling; implement only approved integrations.", "TableCell")],
    [P("6", "TableCellBold"), P("Phase 5: quality and readiness", "TableCellBold"), P("Accessibility audit, senior usability testing, security/privacy review, performance testing, browser/device matrix, backup/restore drill, and signed UAT results.", "TableCell")],
    [P("7", "TableCellBold"), P("Phase 6: production launch", "TableCellBold"), P("Production infrastructure, HTTPS, environment secrets, monitoring, logs, backups, runbooks, staff training, controlled data migration, launch and support ownership.", "TableCell")],
]
next_table = Table(next_rows, colWidths=[16 * mm, 52 * mm, 106 * mm], repeatRows=1)
next_table.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), NAVY),
    ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SOFT]),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("ALIGN", (0, 1), (0, -1), "CENTER"),
    ("LEFTPADDING", (0, 0), (-1, -1), 7),
    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ("TOPPADDING", (0, 0), (-1, -1), 7),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
]))
story.append(next_table)
story.append(PageBreak())

# Immediate checklist
story.append(section_title("7", "Immediate Action Checklist"))
story.append(P("Complete these items before starting major new features:"))
for text in [
    "Back up the local development database before applying structural migrations.",
    "Run python manage.py migrate against the local PostgreSQL database.",
    "Run python manage.py test and confirm the PostgreSQL trigger checks pass.",
    "Start the local server and test login, first-time setup, returning login, loading animation, dashboard, Profile, Announcements, Documents, Settings, and logout.",
    "Test desktop, tablet, and senior-priority smartphone widths, including keyboard navigation and increased text size.",
    "Create one newer announcement whose private CSV includes the demo senior, then another that excludes the demo senior; verify both display states.",
    "Confirm the private CSV cannot be opened from a senior URL and the optional redacted PDF obeys its visibility switch.",
    "Review active changes and commit them in logical, documented groups before Phase 3.",
]:
    story.append(bullet(text))
story.append(Spacer(1, 6 * mm))
story.append(callout(
    "Phase 2 exit decision",
    "Phase 2 should be considered complete only after PostgreSQL migration, full local tests, and live responsive verification all pass. The recommended first task after that is the staff announcement publishing and list-review workflow.",
    colors.HexColor("#EEF8F0"),
))
story.append(Spacer(1, 12 * mm))
story.append(P("Document basis", "H2Navy"))
story.append(P("This report reflects the current PADASIG Django source code, project README, automated test results, and approved implementation decisions available on November 21, 2026. It intentionally excludes passwords, secrets, and real personal information.", "SmallReport"))


OUTPUT.parent.mkdir(parents=True, exist_ok=True)
doc = ReportDoc(str(OUTPUT))
doc.build(story)
print(OUTPUT)
