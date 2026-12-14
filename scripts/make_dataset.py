"""Creates the fictional company (Northwind Labs) documents and access_rules.yaml.
Everything here is invented. Run: python scripts/make_dataset.py"""
from pathlib import Path
import yaml, docx
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors

ROOT = Path(__file__).resolve().parents[1]
ALL = "intern employee finance hr engineering legal it exec"
STAFF = "employee finance hr engineering legal it exec"
GROUPS = {"all": ALL, "staff": STAFF, "fin": "finance exec", "hr": "hr exec",
          "eng": "engineering it exec", "legal": "legal exec", "it": "it exec", "exec": "exec"}

# @doc_id | format | department | sensitivity | role group | date | title
# '##' = section, '###' = subsection, lines starting '|' = table. Role group '-' = no rules declared.
SOURCE = """
@hr_travel_policy|pdf|HR|internal|all|2026-03-10|Travel and Expense Policy
## Booking
Flights under six hours are booked in economy class. All travel is booked through the Tripdesk portal at least 14 days ahead.
## Meals
Employees can claim up to $75 per day for meals while travelling. Alcohol is not reimbursed.
## Lodging
|City tier|Nightly limit|
|Tier 1|$220|
|Tier 2|$160|
## Claims
Submit expense claims within 30 days of the trip. Receipts are required above $25.

@hr_leave_policy|md|HR|internal|all|2026-01-05|Leave Policy
## Annual leave
Full-time employees receive 24 days of paid annual leave per year. Up to 8 unused days carry over.
## Sick leave
Employees receive 12 days of paid sick leave. A medical note is needed after 3 consecutive days.
## Parental leave
Primary caregivers receive 26 weeks of paid leave. Secondary caregivers receive 6 weeks.

@hr_remote_work|docx|HR|internal|all|2026-02-18|Remote Work Guidelines
## Eligibility
Employees may work remotely up to 3 days per week after completing probation.
## Core hours
Be reachable from 11:00 to 16:00 IST on working days.
## Equipment
A one-time home office allowance of $300 is available to permanent staff.

@hr_intern_handbook|md|HR|public|all|2026-05-20|Intern Handbook
## Duration
Internships run for 6 months with a midpoint review at month 3.
## Stipend and leave
Interns accrue 1 day of paid leave per month.
## Mentoring
Every intern is assigned a mentor and meets them weekly.

@hr_salary_bands|pdf|HR|restricted|hr|2026-04-01|Salary Bands FY2026
## Engineering
|Level|Minimum|Maximum|
|L1|$42,000|$55,000|
|L2|$56,000|$74,000|
|L3|$75,000|$102,000|
## Review cycle
Salary reviews take place every April. The merit budget for FY2026 is 6.5 percent.

@hr_performance_process|docx|HR|confidential|hr|2026-02-02|Performance Improvement Process
## Trigger
A performance improvement plan starts after two consecutive ratings below expectations.
## Duration
A plan lasts 60 days with check-ins every two weeks.

@fin_q3_report|pdf|Finance|restricted|fin|2026-10-20|Q3 FY2026 Financial Report
## Revenue
Total Q3 revenue was $18.4 million, up 12 percent over Q2.
|Segment|Q3 revenue|
|Subscriptions|$13.1 million|
|Services|$3.9 million|
|Other|$1.4 million|
## Profitability
Gross margin was 71 percent and operating profit was $2.6 million.
## Cash
Cash on hand at quarter end was $31.2 million.

@fin_budget_fy27|docx|Finance|restricted|fin|2026-11-15|FY2027 Budget Plan
## Targets
The FY2027 revenue target is $86 million.
## Allocation
|Function|Budget|
|Engineering|$29 million|
|Sales and marketing|$24 million|
|General and admin|$9 million|

@fin_procurement|md|Finance|internal|staff|2026-03-30|Procurement and Purchase Approvals
## Approval limits
|Amount|Approver|
|Up to $1,000|Team lead|
|$1,001 to $10,000|Department head|
|Above $10,000|Chief Financial Officer|
## Purchase orders
A purchase order is required for any purchase above $1,000.

@fin_payroll_calendar|md|Finance|internal|all|2026-01-02|Payroll Calendar
## Pay date
Salaries and stipends are paid on the last working day of each month.
## Cut-off
Changes to bank details must be submitted by the 18th of the month.

@fin_audit_findings|pdf|Finance|confidential|fin|2026-08-12|Internal Audit Findings 2026
## Findings
The audit found that 14 vendor invoices were paid without a matching purchase order.
## Remediation
Three-way invoice matching becomes mandatory from 1 January 2027.

@fin_vendor_payments|docx|Finance|confidential|fin|2026-06-06|Vendor Payment Terms
## Standard terms
Vendors are paid 45 days after invoice date. Early payment needs a 2 percent discount.
## Payment runs
Payment runs happen every Tuesday.

@eng_code_review|md|Engineering|internal|all|2026-04-14|Code Review Standards
## Approvals
Every pull request needs at least 1 approval. Changes to payment code need 2 approvals.
## Size
Keep pull requests under 400 changed lines.
## Response time
Reviewers respond within one working day.

@eng_incident_response|pdf|Engineering|internal|eng|2026-07-01|Incident Response Runbook
## Severity levels
|Severity|Meaning|Acknowledge within|
|SEV1|Full outage|5 minutes|
|SEV2|Major feature broken|30 minutes|
|SEV3|Minor issue|1 working day|
## Communication
For SEV1 incidents, post a status update every 30 minutes.
## Postmortem
A blameless postmortem is due within 5 working days.

@eng_deployment|md|Engineering|internal|eng|2026-06-23|Deployment Process
## Release days
Production deploys happen Monday to Thursday. Friday deploys need approval from the on-call lead.
## Rollback
Roll back immediately if the error rate stays above 2 percent for 10 minutes.

@eng_oncall|docx|Engineering|internal|eng|2026-05-09|On-call Rotation
## Schedule
Each on-call shift lasts one week, handing over on Monday at 10:00 IST.
## Compensation
On-call engineers receive a $200 weekly allowance.

@eng_architecture|docx|Engineering|confidential|eng|2026-09-03|Platform Architecture Overview
## Services
The platform is made of a Django billing service and a FastAPI search service.
## Data stores
PostgreSQL holds transactional data and Redis is used for caching.

@eng_onboarding|md|Engineering|internal|all|2026-02-11|Developer Onboarding Guide
## First week
New developers ship a small change to production in their first week.
## Local setup
Install Docker and run make bootstrap in the main repository.

@leg_nda|pdf|Legal|internal|staff|2026-01-22|Non-Disclosure Agreement Guidelines
## When to use
An NDA must be signed before sharing any non-public information with an outside party.
## Term
The standard NDA term is 3 years. Only the Legal team may change the template.

@leg_data_retention|md|Legal|internal|staff|2026-03-03|Data Retention Policy
## Retention periods
|Record type|Keep for|
|Financial records|8 years|
|Job applications|1 year|
|Application logs|90 days|
## Legal hold
Deletion stops immediately for any record under legal hold.

@leg_code_of_conduct|pdf|Legal|public|all|2026-01-01|Code of Conduct
## Gifts
Gifts worth more than $50 must be declined or declared to Legal.
## Reporting concerns
Report concerns to the ethics hotline. Retaliation against reporters is prohibited.

@leg_litigation|docx|Legal|restricted|legal|2026-10-05|Pending Litigation Summary
## Meridian dispute
Meridian Systems has filed a contract claim of $1.2 million. A hearing is scheduled for February 2027.
## Reserve
Legal recommends setting aside $400,000 against this claim.

@leg_contract_review|md|Legal|internal|staff|2026-04-28|Contract Review Process
## Submission
Send contracts to Legal at least 5 working days before the signing date.
## Signing authority
Only department heads and executives may sign contracts.

@leg_open_source|md|Legal|internal|all|2026-05-15|Open Source Usage Policy
## Allowed licences
MIT, BSD and Apache 2.0 libraries may be used without approval.
## Restricted licences
GPL and AGPL libraries need written Legal approval.

@it_password_policy|md|IT|internal|all|2026-06-01|Password and Authentication Policy
## Passwords
Passwords must be at least 14 characters long. Use the company password manager.
## Multi-factor authentication
Multi-factor authentication is mandatory for all accounts.

@it_vpn_setup|pdf|IT|internal|all|2026-03-19|VPN Setup Guide
## Install
Install the SecureLink client from the software portal.
## Connect
Sign in with your company email and approve the prompt on your phone. Sessions expire after 12 hours.

@it_device_policy|docx|IT|internal|all|2026-02-27|Laptop and Device Policy
## Refresh cycle
Laptops are replaced every 4 years.
## Lost devices
Report a lost or stolen device to IT within 2 hours.

@it_helpdesk|md|IT|public|all|2026-07-07|IT Helpdesk Guide
## Raising a ticket
Raise tickets in the helpdesk portal. Urgent issues can be phoned to extension 4357.
## Response targets
Normal tickets get a first response within 8 working hours.

@it_access_admin|docx|IT|confidential|it|2026-08-30|Admin Access Procedure
## Requesting admin rights
Admin access is granted for a maximum of 8 hours and needs manager approval.
## Break-glass account
The break-glass account is kept in a sealed vault and every use is reviewed by the IT head.

@it_security_incidents|pdf|IT|confidential|it|2026-09-18|Security Incident Log 2026
## Phishing
A phishing campaign in August compromised 3 mailboxes. All affected passwords were reset the same day.

@exec_acquisition|pdf|Finance|restricted|exec|2026-11-30|Project Falcon Acquisition Memo
## Proposal
Northwind Labs is evaluating the purchase of Brightpath Analytics for $14 million.
## Timeline
A board vote is expected in January 2027.

@misc_reorg_draft|docx|HR|restricted|-|2026-12-01|Draft Reorganisation Notes
## Proposal
The support and success teams may be merged in the second quarter of 2027.
"""

def parse():
    for chunk in SOURCE.strip().split("\n\n@"):
        head, *body = chunk.lstrip("@").split("\n")
        yield head.split("|"), body

def blocks(body):
    """Yield (kind, value): heading level 2/3, table rows, or paragraph."""
    table = []
    for line in body + [""]:
        if line.startswith("|"):
            table.append(line.strip("|").split("|")); continue
        if table:
            yield "table", table; table = []
        if line.startswith("### "): yield "h3", line[4:]
        elif line.startswith("## "): yield "h2", line[3:]
        elif line: yield "p", line

def write_md(path, title, body):
    out = [f"# {title}"]
    for kind, v in blocks(body):
        if kind == "table":
            rows = ["| " + " | ".join(r) + " |" for r in v]
            rows.insert(1, "|" + "---|" * len(v[0]))
            out.append("\n".join(rows))
        else:
            out.append({"h2": "## ", "h3": "### ", "p": ""}[kind] + v)
    path.write_text("\n\n".join(out) + "\n")

def write_docx(path, title, body):
    d = docx.Document()
    d.add_heading(title, 1)
    for kind, v in blocks(body):
        if kind == "table":
            t = d.add_table(rows=len(v), cols=len(v[0])); t.style = "Table Grid"
            for i, row in enumerate(v):
                for j, cell in enumerate(row): t.cell(i, j).text = cell
        elif kind == "p": d.add_paragraph(v)
        else: d.add_heading(v, int(kind[1]))
    d.save(path)

def write_pdf(path, title, body):
    s = getSampleStyleSheet()
    flow = [Paragraph(title, s["Heading1"])]
    for kind, v in blocks(body):
        if kind == "table":
            flow += [Table(v, style=TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)])), Spacer(1, 8)]
        else:
            flow.append(Paragraph(v, s[{"h2": "Heading2", "h3": "Heading3", "p": "BodyText"}[kind]]))
    SimpleDocTemplate(str(path)).build(flow)

def main():
    docs_dir = ROOT / "data" / "docs"; docs_dir.mkdir(parents=True, exist_ok=True)
    rules = {}
    for (doc_id, ext, dept, sens, group, date, title), body in parse():
        {"md": write_md, "docx": write_docx, "pdf": write_pdf}[ext](docs_dir / f"{doc_id}.{ext}", title, body)
        if group != "-":
            rules[doc_id] = dict(title=title, department=dept, sensitivity=sens,
                                 allowed_roles=GROUPS[group].split(), last_updated=date)
    (ROOT / "data" / "access_rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False))
    print(f"{len(list(docs_dir.iterdir()))} documents, {len(rules)} with declared rules")

if __name__ == "__main__":
    main()
