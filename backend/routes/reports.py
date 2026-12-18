"""Reporting a concern: a student reports one of their mentors, or a mentor one of their mentees.

Reports land in the existing concern_report table, so they show up in the admin's Reports page
(GET /api/admin/concerns). The reporter always comes from the token and the reported user from a
mentorship the reporter belongs to: the client never names a user id directly.
"""
from flask import Blueprint, g, jsonify

from auth_utils import APPROVAL_ERRORS, roles_required
from models import ApprovalStatus, ConcernReport, ConcernStatus, MentoringRequest, Mentorship, Role, db
from routes.common import ApiError, fmt_date, json_body, opt_str, register_error_handler, to_ist

reports_bp = Blueprint("reports", __name__, url_prefix="/api")
register_error_handler(reports_bp)

# The first line of the report becomes its title in the admin's list (see admin._concern_title).
REPORT_REASONS = (
    "Inappropriate or disrespectful behaviour",
    "Harassment or abusive language",
    "Unprofessional conduct during a session",
    "Repeatedly missed sessions without notice",
    "Spam or unwanted contact",
    "Other",
)
MIN_DETAILS = 20
MAX_DETAILS = 2000
OPEN_STATUSES = (ConcernStatus.OPEN, ConcernStatus.UNDER_REVIEW)


def _require_approved_mentor():
    """Mentors need an approved application, as for every other mentee feature."""
    if g.user.role == Role.MENTOR:
        status = g.user.mentor.approval_status
        if status != ApprovalStatus.APPROVED:
            raise ApiError(APPROVAL_ERRORS.get(status, "Your mentor application is awaiting admin approval"), 403)


def _is_party(ms):
    if g.user.role == Role.STUDENT:
        return ms.request.student_id == g.user.student.student_id
    return ms.request.mentor_id == g.user.mentor.mentor_id


def _my_mentorships():
    """Every mentorship (active, completed or ended) the current user is part of, newest first."""
    user = g.user
    query = Mentorship.query.join(MentoringRequest, Mentorship.request_id == MentoringRequest.id)
    if user.role == Role.STUDENT:
        query = query.filter(MentoringRequest.student_id == user.student.student_id)
    else:
        query = query.filter(MentoringRequest.mentor_id == user.mentor.mentor_id)
    return query.order_by(Mentorship.start_date.desc(), Mentorship.id.desc()).all()


def _other_party(ms):
    """The user on the other side of the mentorship from the current user."""
    return ms.mentor.user if g.user.role == Role.STUDENT else ms.student.user


def _split(summary):
    """issue_summary is stored as '<reason>\\n<details>'."""
    reason, _, details = summary.partition("\n")
    return (reason, details.strip()) if details else ("", reason)


def _report_payload(c):
    reason, details = _split(c.issue_summary)
    return {
        "id": c.id,
        "reason": reason or "Other",
        "details": details,
        "reportedUser": c.reported_user.name,
        "reportedRole": c.reported_user.role,
        "mentorshipId": c.mentorship_id,
        "reportedOn": fmt_date(to_ist(c.created_at)),
        "status": c.status,
    }


def _reportable_payload(ms):
    other = _other_party(ms)
    return {
        "mentorshipId": ms.id,
        "name": other.name,
        "avatar": other.user_photo,
        "role": other.role,
        "status": ms.status.lower(),  # active / completed / ended
        "startDate": fmt_date(ms.start_date),
        "endDate": fmt_date(ms.end_date),
    }


def _my_reports():
    rows = (
        ConcernReport.query.filter_by(reported_by=g.user.user_id)
        .order_by(ConcernReport.created_at.desc(), ConcernReport.id.desc())
        .all()
    )
    return [_report_payload(c) for c in rows]


@reports_bp.get("/reports")
@roles_required(Role.STUDENT, Role.MENTOR)
def list_reports():
    """GET /api/reports -> { reasons, reportable: [mentorship + other party], reports: [my reports] }"""
    _require_approved_mentor()
    seen, reportable = set(), []
    for ms in _my_mentorships():  # one entry per person: their latest mentorship with me
        other = _other_party(ms)
        if other.user_id not in seen:
            seen.add(other.user_id)
            reportable.append(_reportable_payload(ms))
    return jsonify({"reasons": list(REPORT_REASONS), "reportable": reportable, "reports": _my_reports()})


@reports_bp.post("/reports")
@roles_required(Role.STUDENT, Role.MENTOR)
def create_report():
    """POST /api/reports { mentorshipId, reason, details } -> 201 report

    A student can report a mentor, and a mentor a mentee, they have (or had) a mentorship with.
    One open report per person at a time: further details go to the administrator once it is reviewed.
    """
    _require_approved_mentor()
    data = json_body()
    mentorship_id = data.get("mentorshipId")
    if isinstance(mentorship_id, bool) or not isinstance(mentorship_id, int):
        raise ApiError("Choose who you are reporting")
    reason = opt_str(data, "reason", "Reason", 100, required=True)
    if reason not in REPORT_REASONS:
        raise ApiError("Choose a reason from the list")
    details = opt_str(data, "details", "Description", MAX_DETAILS, required=True)
    if len(details) < MIN_DETAILS:
        raise ApiError(f"Please describe what happened in at least {MIN_DETAILS} characters")

    ms = db.session.get(Mentorship, mentorship_id)
    if not ms or not _is_party(ms):
        raise ApiError("You can only report a mentor or mentee you have a mentorship with", 404)
    reported = _other_party(ms)

    already = ConcernReport.query.filter(
        ConcernReport.reported_by == g.user.user_id,
        ConcernReport.reported_user_id == reported.user_id,
        ConcernReport.status.in_(OPEN_STATUSES),
    ).first()
    if already:
        raise ApiError(
            f"You already have an open report about {reported.name}. The administrator will review it.", 409
        )

    report = ConcernReport(
        reported_by=g.user.user_id,
        reported_user_id=reported.user_id,
        mentorship_id=ms.id,
        issue_summary=f"{reason}\n{details}",
        status=ConcernStatus.OPEN,
    )
    db.session.add(report)
    db.session.commit()
    return jsonify(_report_payload(report)), 201
