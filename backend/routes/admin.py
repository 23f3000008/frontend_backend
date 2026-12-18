"""Admin APIs: mentor applications, mentor/mentee directories, account status, analytics and concerns."""
import re
from collections import Counter, defaultdict
from datetime import datetime, time, timezone

from flask import Blueprint, jsonify, request
from sqlalchemy import func

from auth_utils import is_profile_complete, profile_completion, roles_required
from models import (
    AccountStatus, ActionItem, ActionItemStatus, ApprovalStatus, CareerGoal, ConcernReport, ConcernStatus, Mentor,
    MentoringRequest, Mentorship, MentorshipSessionHistory, MentorshipStatus, RequestStatus, Role, SessionStatus,
    Student, User, db,
)
from routes.common import (
    _MONTHS, IST, ApiError, career_path_payload, fmt_date, fmt_time, get_or_404, json_body, mentor_brief,
    mentor_is_discoverable, opt_str, register_error_handler, session_when, skill_names, student_profile_payload,
    to_ist, today_ist, utcnow,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")
register_error_handler(admin_bp)

DECISIONS = (ApprovalStatus.APPROVED, ApprovalStatus.REJECTED)
MAX_PER_PAGE = 100


def _application_payload(m):
    user = m.user
    skills = [r.skill.skill_name for r in m.skills]
    years = m.years_of_experience
    return {
        "id": m.mentor_id,
        "userId": user.user_id,
        "name": user.name,
        "email": user.email,
        "avatar": user.user_photo,
        "accountStatus": user.account_status,
        "role": m.work_role,
        "company": m.company,
        "location": None,  # not collected by the mentor profile
        "careerPath": m.mentoring_area.goal_name if m.mentoring_area else None,  # mentoring area
        "careerPathSteps": career_path_payload(m),
        "expertise": skills,
        "topics": skills,
        "experience": f"{years} year{'s' if years != 1 else ''}" if years is not None else None,
        "workJoiningYear": m.work_joining_year,
        "summary": m.bio,
        "bio": m.bio,
        "linkedin": m.linkedin,
        "submitted": fmt_date(user.created_at),
        "submittedAt": user.created_at.isoformat() + "Z",
        "reviewedAt": m.reviewed_at.isoformat() + "Z" if m.reviewed_at else None,
        "status": m.approval_status,
        "profileCompletion": profile_completion(user),
        # Derived from the profile itself; the admin UI shows these as verification items.
        "checklist": {
            "Professional background": bool(m.work_role and m.company and m.work_joining_year),
            "Career path": bool(m.career_path),
            "Skills & expertise": bool(skills),
            "Mentoring area": bool(m.mentoring_areas),
            "Mentor statement": bool(m.bio),
            "LinkedIn profile": bool(m.linkedin),
        },
    }


@admin_bp.get("/mentor-applications")
@roles_required(Role.ADMIN)
def list_applications():
    """GET /api/admin/mentor-applications?status=pending|approved|rejected&page=&perPage=

    A pending application is a mentor who has completed their profile and not been reviewed yet
    (mentors still filling in their profile have not applied). Without `status` all are returned.
    Pagination is optional; the total is in the X-Total-Count header.
    """
    status = (request.args.get("status") or "").strip().lower()
    if status and status not in (ApprovalStatus.PENDING, *DECISIONS):
        raise ApiError("status must be pending, approved or rejected")

    mentors = Mentor.query.join(User).order_by(User.created_at.desc(), Mentor.mentor_id.desc()).all()
    apps = [
        m for m in mentors
        if (m.approval_status != ApprovalStatus.PENDING or is_profile_complete(m.user))
        and (not status or m.approval_status == status)
    ]
    total = len(apps)

    if "page" in request.args or "perPage" in request.args:
        try:
            page = int(request.args.get("page", 1))
            per_page = int(request.args.get("perPage", 20))
        except ValueError:
            raise ApiError("page and perPage must be numbers")
        if page < 1 or not 1 <= per_page <= MAX_PER_PAGE:
            raise ApiError(f"page must be >= 1 and perPage between 1 and {MAX_PER_PAGE}")
        apps = apps[(page - 1) * per_page: page * per_page]

    resp = jsonify([_application_payload(m) for m in apps])
    resp.headers["X-Total-Count"] = str(total)
    return resp


@admin_bp.patch("/mentor-applications/<int:mentor_id>")
@roles_required(Role.ADMIN)
def decide_application(mentor_id):
    """PATCH /api/admin/mentor-applications/:id { status: 'approved' | 'rejected' } -> application

    Only pending applications can be decided, and only complete profiles can be approved.
    """
    data = json_body()
    decision = data.get("status")
    if not isinstance(decision, str) or decision.lower() not in DECISIONS:
        raise ApiError("status must be 'approved' or 'rejected'")
    decision = decision.lower()

    mentor = db.session.get(Mentor, mentor_id)
    if not mentor:
        raise ApiError("Application not found", 404)
    if mentor.approval_status != ApprovalStatus.PENDING:
        raise ApiError(f"This application has already been {mentor.approval_status}", 409)
    if not is_profile_complete(mentor.user):
        raise ApiError("This mentor has not completed their profile yet", 409)

    mentor.approved = decision == ApprovalStatus.APPROVED
    mentor.reviewed_at = utcnow()
    db.session.commit()
    return jsonify(_application_payload(mentor))


# ---------------------------------------------------------------- shared data loading

def _active_by_mentor():
    """{mentor_id: [active Mentorship, oldest first]}"""
    out = defaultdict(list)
    rows = (
        db.session.query(Mentorship, MentoringRequest.mentor_id)
        .join(MentoringRequest, Mentorship.request_id == MentoringRequest.id)
        .filter(Mentorship.status == MentorshipStatus.ACTIVE)
        .order_by(Mentorship.start_date, Mentorship.id)
    )
    for ms, mentor_id in rows:
        out[mentor_id].append(ms)
    return out


def _approved_mentors():
    return Mentor.query.join(User).filter(Mentor.approved.is_(True)).order_by(User.name, Mentor.mentor_id).all()


def _is_available(mentor, active_count):
    """Taking requests and below capacity (the account status is reported separately)."""
    return bool(mentor.available and active_count < mentor.max_mentees)


def _mentee_states():
    """[(Student, status, related Mentorship/MentoringRequest or None)] for every student.

    active (has a mentor now) > pending (request waiting) > completed (past mentorship) > unmatched
    """
    active, past, pending = {}, {}, {}
    rows = (
        db.session.query(Mentorship, MentoringRequest.student_id)
        .join(MentoringRequest, Mentorship.request_id == MentoringRequest.id)
        .order_by(Mentorship.start_date, Mentorship.id)
    )
    for ms, student_id in rows:  # the latest one wins
        (active if ms.status == MentorshipStatus.ACTIVE else past)[student_id] = ms
    for req in MentoringRequest.query.filter_by(status=RequestStatus.PENDING).order_by(MentoringRequest.id):
        pending[req.student_id] = req

    out = []
    for s in Student.query.join(User).order_by(User.name, Student.student_id):
        for status, group in (("active", active), ("pending", pending), ("completed", past)):
            if s.student_id in group:
                out.append((s, status, group[s.student_id]))
                break
        else:
            out.append((s, "unmatched", None))
    return out


# ---------------------------------------------------------------- directories

@admin_bp.get("/mentors-list")
@roles_required(Role.ADMIN)
def list_mentors():
    """GET /api/admin/mentors-list -> every approved mentor (suspended included) with their current load"""
    active = _active_by_mentor()
    pending = dict(
        db.session.query(MentoringRequest.mentor_id, func.count())
        .filter(MentoringRequest.status == RequestStatus.PENDING)
        .group_by(MentoringRequest.mentor_id).all()
    )
    sessions = dict(
        db.session.query(MentorshipSessionHistory.mentor_id, func.count())
        .filter(MentorshipSessionHistory.status == SessionStatus.COMPLETED)
        .group_by(MentorshipSessionHistory.mentor_id).all()
    )
    out = []
    for m in _approved_mentors():
        mentorships = active[m.mentor_id]
        area = m.mentoring_area.goal_name if m.mentoring_area else None
        out.append({
            **mentor_brief(m),  # id (mentorId), name, avatar, title, company
            "userId": m.user_id,
            "email": m.user.email,
            "accountStatus": m.user.account_status,
            "location": None,  # not collected by the mentor profile
            "domain": area,
            "goals": [area] if area else [],
            "tags": skill_names(m.skills),
            "experience": m.years_of_experience,
            "about": m.bio,
            "linkedin": m.linkedin,
            "rating": None,  # no feedback/rating data is collected yet
            "sessions": sessions.get(m.mentor_id, 0),
            "available": _is_available(m, len(mentorships)),
            "capacity": m.max_mentees,
            "activeMentees": len(mentorships),
            "pendingRequests": pending.get(m.mentor_id, 0),
            "menteeList": [
                {
                    "id": ms.student.student_id,
                    "name": ms.student.user.name,
                    "avatar": ms.student.user.user_photo,
                    "careerGoal": ms.student.goal.goal_name if ms.student.goal else None,
                }
                for ms in mentorships
            ],
            "careerPath": career_path_payload(m),
        })
    return jsonify(out)


def _progress_by_mentorship():
    """{mentorship_id: % of action items completed}; same rule as common.mentorship_progress."""
    rows = (
        db.session.query(
            MentorshipSessionHistory.mentorship_id,
            func.count(ActionItem.id),
            func.sum(db.case((ActionItem.status == ActionItemStatus.COMPLETED, 1), else_=0)),
        )
        .join(ActionItem, ActionItem.session_id == MentorshipSessionHistory.id)
        .group_by(MentorshipSessionHistory.mentorship_id)
    )
    return {mid: round(100 * done / total) for mid, total, done in rows}


def _next_sessions():
    """{mentorship_id: next booked session}"""
    out = {}
    rows = MentorshipSessionHistory.query.filter(
        MentorshipSessionHistory.status == SessionStatus.BOOKED,
        MentorshipSessionHistory.session_date >= today_ist(),
    ).order_by(MentorshipSessionHistory.session_date, MentorshipSessionHistory.start_time)
    for s in rows:
        out.setdefault(s.mentorship_id, s)
    return out


@admin_bp.get("/mentees")
@roles_required(Role.ADMIN)
def list_mentees():
    """GET /api/admin/mentees -> every student with status active | pending | completed | unmatched"""
    progress, upcoming = _progress_by_mentorship(), _next_sessions()
    out = []
    for s, status, link in _mentee_states():
        has_mentorship = status in ("active", "completed")
        out.append({
            "id": s.student_id,
            "userId": s.user_id,
            "name": s.user.name,
            "email": s.user.email,
            "avatar": s.user.user_photo,
            "accountStatus": s.user.account_status,
            "academicLevel": s.academic_level,
            "programme": s.programme,
            "careerGoal": s.goal.goal_name if s.goal else None,
            "skills": skill_names(s.skills),
            "status": status,
            "mentor": mentor_brief(link.mentor) if link else None,
            "progress": progress.get(link.id, 0) if has_mentorship else None,
            "nextSession": session_when(upcoming.get(link.id)) if status == "active" else None,
        })
    return jsonify(out)


@admin_bp.get("/students/<int:student_id>")
@roles_required(Role.ADMIN)
def get_student(student_id):
    """GET /api/admin/students/:id -> full student profile"""
    student = get_or_404(Student, student_id, "Student profile not found")
    return jsonify({**student_profile_payload(student), "accountStatus": student.user.account_status})


@admin_bp.patch("/users/<int:profile_id>/status")
@roles_required(Role.ADMIN)
def set_account_status(profile_id):
    """PATCH /api/admin/users/:id/status { role: 'mentor' | 'student', accountStatus: 'active' | 'suspended' }

    :id is the mentor id or student id (according to `role`), as returned by the two directories.
    """
    data = json_body()
    role, status = data.get("role"), data.get("accountStatus")
    if role not in (Role.MENTOR, Role.STUDENT):
        raise ApiError("role must be 'mentor' or 'student'")
    if status not in (AccountStatus.ACTIVE, AccountStatus.SUSPENDED):
        raise ApiError("accountStatus must be 'active' or 'suspended'")
    profile = get_or_404(Mentor if role == Role.MENTOR else Student, profile_id, "User not found")
    profile.user.account_status = status
    db.session.commit()
    return jsonify({
        "id": profile_id, "userId": profile.user_id, "role": role, "name": profile.user.name, "accountStatus": status,
    })


# ---------------------------------------------------------------- analytics

TREND_MONTHS = 6
LOW_AVAILABILITY = 0.35  # mentors with less than this share of their capacity free
MAX_LOW_AVAILABILITY = 10
REQUEST_STATUS_COLORS = (
    (RequestStatus.ACCEPTED, "#2e7d32"),
    (RequestStatus.PENDING, "#d5a64a"),
    (RequestStatus.DECLINED, "#d32f2f"),
    (RequestStatus.CANCELLED, "#b8af9e"),
)


def _last_months(n):
    """[(year, month)] for the last n months, oldest first, ending with the current (IST) month."""
    today = today_ist()
    index = today.year * 12 + today.month - 1
    return [divmod(i, 12) for i in range(index - n + 1, index + 1)]  # month is 0-based


def _month_key(d):
    return d.year, d.month - 1


def _request_status():
    counts = dict(db.session.query(MentoringRequest.status, func.count()).group_by(MentoringRequest.status).all())
    return [{"label": label, "value": counts.get(label, 0), "color": color} for label, color in REQUEST_STATUS_COLORS]


def _monthly_activity():
    """(requests, completed sessions), each a Counter keyed by (career goal id, (year, month))."""
    requests, completed = Counter(), Counter()
    for goal_id, sent_at in db.session.query(MentoringRequest.career_goal, MentoringRequest.sent_at):
        requests[goal_id, _month_key(to_ist(sent_at))] += 1
    rows = (
        db.session.query(MentoringRequest.career_goal, MentorshipSessionHistory.session_date)
        .select_from(MentorshipSessionHistory)
        .outerjoin(Mentorship, MentorshipSessionHistory.mentorship_id == Mentorship.id)
        .outerjoin(MentoringRequest, Mentorship.request_id == MentoringRequest.id)
        .filter(MentorshipSessionHistory.status == SessionStatus.COMPLETED)
    )
    for goal_id, day in rows:
        completed[goal_id, _month_key(day)] += 1
    return requests, completed


def _series(counter, months, goal_id=None):
    """Monthly values: every topic together, or only one career goal."""
    return [
        sum(n for (goal, month), n in counter.items() if month == m and (goal_id is None or goal == goal_id))
        for m in months
    ]


def _growth(total, before):
    """% change since the start of this month; None when there was nothing to compare with."""
    return round(100 * (total - before) / before) if before else None


def _growth_this_month(stats):
    first = today_ist().replace(day=1)
    # Stored datetimes are naive UTC; the month starts at midnight IST.
    first_utc = datetime.combine(first, time(), IST).astimezone(timezone.utc).replace(tzinfo=None)
    students = Student.query.join(User).filter(User.created_at < first_utc).count()
    mentors = Mentor.query.filter(
        Mentor.approved.is_(True), db.or_(Mentor.reviewed_at.is_(None), Mentor.reviewed_at < first_utc)
    ).count()
    mentorships = Mentorship.query.filter(
        Mentorship.start_date < first,
        db.or_(Mentorship.status == MentorshipStatus.ACTIVE, Mentorship.end_date >= first),
    ).count()
    sessions = MentorshipSessionHistory.query.filter(
        MentorshipSessionHistory.status == SessionStatus.COMPLETED, MentorshipSessionHistory.session_date < first
    ).count()
    return {
        "totalStudents": _growth(stats["totalStudents"], students),
        "approvedMentors": _growth(stats["approvedMentors"], mentors),
        "activeMentorships": _growth(stats["activeMentorships"], mentorships),
        "completedSessions": _growth(stats["completedSessions"], sessions),
    }


def _insight(states):
    """The career goal with the most active students who have no mentor."""
    waiting = Counter(
        s.goal.goal_name for s, status, _ in states
        if status in ("pending", "unmatched") and s.goal and s.user.account_status == AccountStatus.ACTIVE
    )
    if not waiting:
        return {
            "title": "No unmet guidance needs",
            "text": "No student with a career goal is currently awaiting a mentor match.",
        }
    goal, n = waiting.most_common(1)[0]
    if n == 1:
        who, chose, awaiting = "1 student needs", "This student", "is"
    else:
        who, chose, awaiting = f"{n} students need", "These students", "are"
    return {
        "title": f"{who} {goal.lower()} guidance",
        "text": f"{chose} chose '{goal}' as their primary goal and {awaiting} awaiting mentor matches.",
    }


@admin_bp.get("/overview")
@roles_required(Role.ADMIN)
def overview():
    """GET /api/admin/overview -> { stats, deltas, requestStatus, trend, directory, insight }"""
    active = _active_by_mentor()
    mentors = _approved_mentors()
    states = _mentee_states()
    by_status = Counter(status for _, status, _ in states)
    unreviewed = Mentor.query.filter(Mentor.approved.is_(False), Mentor.reviewed_at.is_(None))
    stats = {
        "totalStudents": len(states),
        "approvedMentors": len(mentors),
        "pendingRequests": MentoringRequest.query.filter_by(status=RequestStatus.PENDING).count(),
        "activeMentorships": sum(len(v) for v in active.values()),
        "completedSessions": MentorshipSessionHistory.query.filter_by(status=SessionStatus.COMPLETED).count(),
        "pendingMentors": sum(1 for m in unreviewed if is_profile_complete(m.user)),
        "openConcerns": ConcernReport.query.filter(
            ConcernReport.status.in_((ConcernStatus.OPEN, ConcernStatus.UNDER_REVIEW))
        ).count(),
    }
    months = _last_months(TREND_MONTHS)
    requests, completed = _monthly_activity()

    def faces(users):
        return [{"id": u.user_id, "name": u.name, "avatar": u.user_photo} for u in users[:4]]

    return jsonify({
        "stats": stats,
        "deltas": _growth_this_month(stats),
        "requestStatus": _request_status(),
        "trend": {
            "months": [_MONTHS[m] for _, m in months],
            "requests": _series(requests, months),
            "completed": _series(completed, months),
        },
        "directory": {
            "mentors": len(mentors),
            "availableMentors": sum(
                1 for m in mentors
                if m.user.account_status == AccountStatus.ACTIVE and _is_available(m, len(active[m.mentor_id]))
            ),
            "mentorAvatars": faces([m.user for m in mentors]),
            "mentees": len(states),
            "activeMentees": by_status["active"],
            "unmatchedMentees": by_status["unmatched"],
            "menteeAvatars": faces([s.user for s, _, _ in states]),
        },
        "insight": _insight(states),
    })


@admin_bp.get("/participation")
@roles_required(Role.ADMIN)
def participation():
    """GET /api/admin/participation -> aggregated analytics (no student identities)

    Monthly series cover the last 6 months. `topics` are the career goals. Demand is the number of
    students with that goal (not requests: without a mentor there is nobody to send a request to) and
    supply is the capacity declared by the mentors in that area. `unmet` is how many students exceed it.
    """
    active = _active_by_mentor()
    mentors = [m for m in _approved_mentors() if mentor_is_discoverable(m)]
    months = _last_months(TREND_MONTHS)
    requests, completed = _monthly_activity()

    total_requests = Counter()
    for (goal_id, _), n in requests.items():
        total_requests[goal_id] += n
    mentor_count, slots = Counter(), Counter()
    for m in mentors:
        mentor_count[m.mentoring_areas] += 1
        slots[m.mentoring_areas] += m.max_mentees
    # Same rule as for mentors: active account and complete profile.
    student_count = Counter(
        s.career_goal
        for s in Student.query.join(User).filter(
            User.account_status == AccountStatus.ACTIVE, Student.career_goal.isnot(None)
        )
        if is_profile_complete(s.user)
    )

    capacity = sum(m.max_mentees for m in mentors)
    used = sum(len(active[m.mentor_id]) for m in mentors)
    low = [
        {
            "id": m.mentor_id, "name": m.user.name, "avatar": m.user.user_photo,
            "current": len(active[m.mentor_id]), "capacity": m.max_mentees,
        }
        for m in mentors if 1 - len(active[m.mentor_id]) / m.max_mentees < LOW_AVAILABILITY
    ]
    low.sort(key=lambda x: x["current"] / x["capacity"], reverse=True)

    return jsonify({
        "months": [_MONTHS[m] for _, m in months],
        "requests": _series(requests, months),
        "completed": _series(completed, months),
        "requestStatus": _request_status(),
        "capacityUsed": round(100 * used / capacity) if capacity else 0,
        "mentorsAvailable": sum(1 for m in mentors if _is_available(m, len(active[m.mentor_id]))),
        "lowAvailability": low[:MAX_LOW_AVAILABILITY],
        "topics": [
            {
                "topic": goal.goal_name,
                "requests": total_requests[goal.id],
                "students": student_count[goal.id],
                "mentors": mentor_count[goal.id],
                "slots": slots[goal.id],
                "unmet": max(0, student_count[goal.id] - slots[goal.id]),
                "monthlyRequests": _series(requests, months, goal.id),
                "monthlyCompleted": _series(completed, months, goal.id),
            }
            for goal in CareerGoal.query.order_by(CareerGoal.id)
        ],
    })


# ---------------------------------------------------------------- reported concerns

CONCERN_STATUSES = (ConcernStatus.OPEN, ConcernStatus.UNDER_REVIEW, ConcernStatus.RESOLVED)
MAX_CONCERN_TITLE = 60
MAX_ADMIN_NOTES = 2000
NO_PARTY = "Not specified"


def _concern_title(text):
    """concern_report has no title column: use the first line/sentence of the report."""
    first = re.split(r"\n|(?<=[.!?])\s", text.strip(), maxsplit=1)[0].strip().rstrip(".")
    return first if len(first) <= MAX_CONCERN_TITLE else first[:MAX_CONCERN_TITLE - 1].rstrip() + "…"


def _concern_payload(c):
    if c.mentorship:
        mentee, mentor = c.mentorship.student.user.name, c.mentorship.mentor.user.name
    else:
        by_role = {u.role: u.name for u in (c.reported_user, c.reporter)}
        mentee, mentor = by_role.get(Role.STUDENT, NO_PARTY), by_role.get(Role.MENTOR, NO_PARTY)
    at = to_ist(c.created_at)
    timeline = [{"at": f"{fmt_date(at)}, {fmt_time(at)}", "text": f"Report submitted by {c.reporter.role}"}]
    if c.status != ConcernStatus.OPEN:
        # Status changes are not time-stamped in the database, so only the current state is known.
        timeline.append({"at": "Current status", "text": c.status})
    return {
        "id": c.id,
        "type": _concern_title(c.issue_summary),
        "reporterType": c.reporter.role.capitalize(),
        "reportedOn": fmt_date(at),
        "status": c.status,
        "mentee": mentee,
        "mentor": mentor,
        "reporter": c.reporter.name,
        "reportedUser": c.reported_user.name,
        "reportedRole": c.reported_user.role.capitalize(),
        # reports filed from the app are "<reason>\n<description>": the reason is already the title
        "details": c.issue_summary.partition("\n")[2].strip() or c.issue_summary,
        "notes": c.admin_notes or "",
        "timeline": timeline,
    }


@admin_bp.get("/concerns")
@roles_required(Role.ADMIN)
def list_concerns():
    """GET /api/admin/concerns -> reported concerns, newest first"""
    rows = ConcernReport.query.order_by(ConcernReport.created_at.desc(), ConcernReport.id.desc())
    return jsonify([_concern_payload(c) for c in rows])


@admin_bp.patch("/concerns/<int:concern_id>")
@roles_required(Role.ADMIN)
def update_concern(concern_id):
    """PATCH /api/admin/concerns/:id { status?, notes? } -> concern"""
    data = json_body()
    if "status" not in data and "notes" not in data:
        raise ApiError("Nothing to update: send status and/or notes")
    concern = get_or_404(ConcernReport, concern_id, "Report not found")
    if "status" in data:
        if data["status"] not in CONCERN_STATUSES:
            raise ApiError("status must be one of: " + ", ".join(CONCERN_STATUSES))
        concern.status = data["status"]
    if "notes" in data:
        concern.admin_notes = opt_str(data, "notes", "Notes", MAX_ADMIN_NOTES)
    db.session.commit()
    return jsonify(_concern_payload(concern))
