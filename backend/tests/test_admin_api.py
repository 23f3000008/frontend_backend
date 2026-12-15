"""
Tests for the admin directories, analytics and concerns, and for the public/resources APIs.

Like test_student_mentor_api.py (whose fixtures are reused) no running server is needed: every
test gets a fresh temporary database.

    cd backend
    pytest tests/test_admin_api.py -v
"""
from datetime import date, datetime, timedelta

import pytest

import routes.admin as admin_routes
from models import ConcernReport, Mentorship, MentorshipSessionHistory, MentoringRequest, Student, User, db
from routes.common import fmt_date, today_ist
from test_student_mentor_api import api, app, client, matched_pair, no_secrets  # noqa: F401 (fixtures)

ADMIN_ENDPOINTS = [
    ("get", "/api/admin/overview"), ("get", "/api/admin/participation"), ("get", "/api/admin/mentors-list"),
    ("get", "/api/admin/mentees"), ("get", "/api/admin/students/1"), ("patch", "/api/admin/users/1/status"),
    ("get", "/api/admin/concerns"), ("patch", "/api/admin/concerns/1"),
]


def record(api, m_token, mentee_id, items=()):
    r = api.post("/api/mentor/sessions", m_token, {
        "menteeId": mentee_id, "date": fmt_date(today_ist()), "title": "T", "summary": "S", "actionItems": list(items)})
    assert r.status_code == 201, r.get_json()


# ---------------------------------------------------------------- access

@pytest.mark.parametrize("method,url", ADMIN_ENDPOINTS)
def test_admin_endpoints_need_an_admin(api, app, method, url):
    call = lambda token=None: api.send(method, url, token, body={} if method == "patch" else None)
    assert call().status_code == 401
    s_token, _ = api.student()
    m_token, _ = api.mentor(app)
    assert call(s_token).status_code == 403
    assert call(m_token).status_code == 403


@pytest.mark.parametrize("url", ["overview", "participation", "mentors-list", "mentees", "concerns"])
def test_empty_database(api, app, url):
    r = api.get(f"/api/admin/{url}", api.admin(app))
    assert r.status_code == 200
    if url in ("mentors-list", "mentees", "concerns"):
        assert r.get_json() == []


# ---------------------------------------------------------------- directories

def test_mentors_list(api, app):
    s_token, m_token, mentor_id, mentee_id = matched_pair(api, app)
    api.mentor(app, "Unapproved Mentor", approve=False)
    other, _ = api.student("Pending Student")
    api.post("/api/student/requests", other, {"mentorId": mentor_id, "goal": "Jobs"})
    record(api, m_token, mentee_id)
    r = api.get("/api/admin/mentors-list", api.admin(app))
    assert no_secrets(r)
    (m,) = r.get_json()
    assert m["id"] == mentor_id and m["name"] == "Rohit Mentor" and m["domain"] == "Jobs" and m["goals"] == ["Jobs"]
    assert (m["activeMentees"], m["capacity"], m["pendingRequests"], m["sessions"]) == (1, 3, 1, 1)
    assert m["available"] is True and m["accountStatus"] == "active"
    assert [x["name"] for x in m["menteeList"]] == ["Ananya Student"] and len(m["careerPath"]) == 2


def test_mentor_at_capacity_is_not_available(api, app):
    _, m_token, _, _ = matched_pair(api, app)
    api.put("/api/mentor/availability", m_token, {"maxMentees": 1})
    admin = api.admin(app)
    assert api.get("/api/admin/mentors-list", admin).get_json()[0]["available"] is False
    p = api.get("/api/admin/participation", admin).get_json()
    assert p["capacityUsed"] == 100 and p["mentorsAvailable"] == 0
    assert [(x["current"], x["capacity"]) for x in p["lowAvailability"]] == [(1, 1)]


def test_mentees_status_progress_and_next_session(api, app):
    s_token, m_token, mentor_id, mentee_id = matched_pair(api, app)
    pending, _ = api.student("Pending Student")
    api.post("/api/student/requests", pending, {"mentorId": mentor_id, "goal": "Jobs"})
    api.register("student", "New Student")
    record(api, m_token, mentee_id, [{"text": "a", "done": True}, {"text": "b", "done": False}])
    with app.app_context():
        ms = db.session.get(Mentorship, mentee_id)
        db.session.add(MentorshipSessionHistory(
            mentorship=ms, student_id=ms.student.student_id, mentor_id=mentor_id, session_date=today_ist() + timedelta(days=3),
            start_time=datetime(2026, 1, 1, 9).time(), end_time=datetime(2026, 1, 1, 10).time(), status="BOOKED"))
        db.session.commit()
    admin = api.admin(app)
    rows = {s["name"]: s for s in api.get("/api/admin/mentees", admin).get_json()}
    a = rows["Ananya Student"]
    assert a["status"] == "active" and a["mentor"]["name"] == "Rohit Mentor" and a["progress"] == 50 and a["nextSession"]
    assert rows["Pending Student"]["status"] == "pending" and rows["Pending Student"]["progress"] is None
    assert rows["New Student"]["status"] == "unmatched" and rows["New Student"]["careerGoal"] is None
    with app.app_context():
        ms = db.session.get(Mentorship, mentee_id)
        ms.status, ms.end_date = "Completed", today_ist()
        db.session.commit()
    rows = {s["name"]: s for s in api.get("/api/admin/mentees", admin).get_json()}
    assert rows["Ananya Student"]["status"] == "completed" and rows["Ananya Student"]["nextSession"] is None


def test_student_profile(api, app):
    _, profile = api.student()
    admin = api.admin(app)
    r = api.get(f"/api/admin/students/{profile['studentId']}", admin)
    assert r.get_json()["email"] == profile["email"] and r.get_json()["skills"] == ["Python", "SQL"] and no_secrets(r)
    assert api.get("/api/admin/students/9999", admin).status_code == 404


def test_suspend_and_reactivate(api, app):
    s_token, profile = api.student()
    m_token, mentor_id = api.mentor(app)
    admin = api.admin(app)
    m_url, s_url = f"/api/admin/users/{mentor_id}/status", f"/api/admin/users/{profile['studentId']}/status"

    r = api.patch(m_url, admin, {"role": "mentor", "accountStatus": "suspended"})
    assert r.status_code == 200 and r.get_json()["accountStatus"] == "suspended"
    assert api.get("/api/mentor/profile", m_token).status_code == 401
    assert api.get("/api/mentors", s_token).get_json() == []  # hidden from students
    assert api.get("/api/public/mentors").get_json() == []
    (m,) = api.get("/api/admin/mentors-list", admin).get_json()  # the admin still sees the mentor
    assert m["accountStatus"] == "suspended"
    api.patch(m_url, admin, {"role": "mentor", "accountStatus": "active"})
    assert api.get("/api/mentor/profile", m_token).status_code == 200

    api.patch(s_url, admin, {"role": "student", "accountStatus": "suspended"})
    assert api.get("/api/student/profile", s_token).status_code == 401
    api.patch(s_url, admin, {"role": "student", "accountStatus": "active"})
    assert api.get("/api/student/profile", s_token).status_code == 200


def test_role_decides_which_profile_the_id_means(api, app):
    _, s = api.student()
    m_token, mentor_id = api.mentor(app)
    assert s["studentId"] == mentor_id == 1
    api.patch("/api/admin/users/1/status", api.admin(app), {"role": "student", "accountStatus": "suspended"})
    assert api.get("/api/mentor/profile", m_token).status_code == 200


@pytest.mark.parametrize("body", [
    {}, {"role": "admin", "accountStatus": "suspended"}, {"role": "student"}, {"role": "student", "accountStatus": "deleted"},
    {"role": ["student"], "accountStatus": "active"}, {"role": "student", "accountStatus": {}},
])
def test_set_status_validation(api, app, body):
    api.student()
    assert api.patch("/api/admin/users/1/status", api.admin(app), body).status_code == 400


def test_set_status_unknown_user(api, app):
    body = {"role": "student", "accountStatus": "suspended"}
    assert api.patch("/api/admin/users/9999/status", api.admin(app), body).status_code == 404


# ---------------------------------------------------------------- analytics

def test_overview(api, app):
    _, m_token, mentor_id, mentee_id = matched_pair(api, app)
    record(api, m_token, mentee_id)
    api.mentor(app, "Waiting Mentor", approve=False)
    api.register("mentor", "Incomplete Mentor")
    api.student("Lonely Student", careerGoal="Higher studies")
    o = api.get("/api/admin/overview", api.admin(app)).get_json()
    assert o["stats"] == {"totalStudents": 2, "approvedMentors": 1, "pendingRequests": 0, "activeMentorships": 1,
                          "completedSessions": 1, "pendingMentors": 1, "openConcerns": 0}
    assert {r["label"]: r["value"] for r in o["requestStatus"]} == {"Accepted": 1, "Pending": 0, "Declined": 0, "Cancelled": 0}
    assert len(o["trend"]["months"]) == 6 and o["trend"]["requests"][-1] == 1 and o["trend"]["completed"][-1] == 1
    d = o["directory"]
    assert (d["mentors"], d["availableMentors"], d["mentees"], d["activeMentees"], d["unmatchedMentees"]) == (1, 1, 2, 1, 1)
    assert o["insight"]["title"] == "1 student needs higher studies guidance"
    assert set(o["deltas"].values()) == {None}  # nothing existed before this month


def test_overview_deltas(api, app):
    api.student("Old Student")
    api.student("New Student")
    with app.app_context():
        User.query.filter_by(name="Old Student").one().created_at = datetime.utcnow() - timedelta(days=60)
        db.session.commit()
    assert api.get("/api/admin/overview", api.admin(app)).get_json()["deltas"]["totalStudents"] == 100


def test_months_cross_the_year_boundary_in_ist(api, app, monkeypatch):
    matched_pair(api, app)
    monkeypatch.setattr(admin_routes, "today_ist", lambda: date(2027, 2, 10))
    with app.app_context():
        MentoringRequest.query.one().sent_at = datetime(2026, 12, 31, 20, 0)  # 1 Jan 2027, 01:30 IST
        db.session.commit()
    p = api.get("/api/admin/participation", api.admin(app)).get_json()
    assert p["months"] == ["Sep", "Oct", "Nov", "Dec", "Jan", "Feb"]
    assert p["requests"] == [0, 0, 0, 0, 1, 0]


def test_participation(api, app):
    _, m_token, _, mentee_id = matched_pair(api, app)
    record(api, m_token, mentee_id)
    r = api.get("/api/admin/participation", api.admin(app))
    p = r.get_json()
    assert p["capacityUsed"] == 33 and p["mentorsAvailable"] == 1 and p["lowAvailability"] == []
    topics = {t["topic"]: t for t in p["topics"]}
    assert len(topics) == 5
    jobs = topics["Jobs"]
    assert (jobs["requests"], jobs["mentors"], jobs["slots"]) == (1, 1, 3)
    assert jobs["monthlyRequests"][-1] == 1 and jobs["monthlyCompleted"][-1] == 1
    assert topics["Internships"]["monthlyRequests"] == [0] * 6
    assert "Ananya" not in r.get_data(as_text=True)  # no student identities


def test_unmet_needs_compare_students_with_mentor_capacity(api, app):
    admin = api.admin(app)

    def need(topic="Entrepreneurship"):
        topics = api.get("/api/admin/participation", admin).get_json()["topics"]
        t = next(t for t in topics if t["topic"] == topic)
        return t["students"], t["mentors"], t["slots"], t["unmet"]

    api.register("student", "Incomplete Student")  # no profile yet: not counted
    assert need() == (0, 0, 0, 0)
    _, first = api.student("First Student", careerGoal="Entrepreneurship")
    assert need() == (1, 0, 0, 1)  # unmet although nobody could send a request
    api.mentor(app, "Unapproved Mentor", approve=False, mentoringArea="Entrepreneurship")
    api.mentor(app, "Jobs Mentor", mentoringArea="Jobs")
    assert need() == (1, 0, 0, 1)
    m_token, _ = api.mentor(app, "Founder Mentor", mentoringArea="Entrepreneurship")
    api.put("/api/mentor/availability", m_token, {"maxMentees": 1})
    assert need() == (1, 1, 1, 0)  # capacity equal to demand is enough
    api.student("Second Student", careerGoal="Entrepreneurship")
    assert need() == (2, 1, 1, 1)
    body = {"role": "student", "accountStatus": "suspended"}
    api.patch(f"/api/admin/users/{first['studentId']}/status", admin, body)
    assert need() == (1, 1, 1, 0)


# ---------------------------------------------------------------- concerns

@pytest.fixture
def concern(api, app):
    _, _, mentor_id, mentee_id = matched_pair(api, app)
    with app.app_context():
        ms = db.session.get(Mentorship, mentee_id)
        c = ConcernReport(
            reported_by=ms.mentor.user_id, reported_user_id=ms.student.user_id, mentorship_id=ms.id,
            issue_summary="Missed sessions. Mentee missed two sessions.", created_at=datetime(2026, 10, 27, 20, 0))
        db.session.add(c)
        db.session.commit()
        return c.id


def test_list_concerns(api, app, concern):
    (c,) = api.get("/api/admin/concerns", api.admin(app)).get_json()
    assert c["type"] == "Missed sessions" and c["reporterType"] == "Mentor" and c["status"] == "Open" and c["notes"] == ""
    assert c["mentee"] == "Ananya Student" and c["mentor"] == "Rohit Mentor"
    assert c["reportedOn"] == "28 Oct 2026"  # IST
    assert c["timeline"] == [{"at": "28 Oct 2026, 1:30 AM", "text": "Report submitted by mentor"}]


def test_concern_without_mentorship(api, app, concern):
    with app.app_context():
        admin_id = User.query.filter_by(role="admin").one().user_id
        db.session.add(ConcernReport(
            reported_by=Student.query.one().user_id, reported_user_id=admin_id, issue_summary="x" * 200))
        db.session.commit()
    c = api.get("/api/admin/concerns", api.admin(app)).get_json()[0]
    assert c["mentee"] == "Ananya Student" and c["mentor"] == "Not specified" and len(c["type"]) == 60


def test_update_concern(api, app, concern):
    admin = api.admin(app)
    url = f"/api/admin/concerns/{concern}"
    c = api.patch(url, admin, {"status": "Under review", "notes": " Called the mentee "}).get_json()
    assert c["status"] == "Under review" and c["notes"] == "Called the mentee"
    assert c["timeline"][-1] == {"at": "Current status", "text": "Under review"}
    assert api.get("/api/admin/overview", admin).get_json()["stats"]["openConcerns"] == 1
    c = api.patch(url, admin, {"status": "Resolved"}).get_json()
    assert c["notes"] == "Called the mentee"
    assert api.get("/api/admin/overview", admin).get_json()["stats"]["openConcerns"] == 0
    for bad in ({}, {"status": "Closed"}, {"status": ["Open"]}, {"status": None}, {"notes": 5}, {"notes": "x" * 2001}):
        assert api.patch(url, admin, bad).status_code == 400
    # a bad request must not half-apply
    assert api.patch(url, admin, {"status": "Open", "notes": 5}).status_code == 400
    assert api.get("/api/admin/concerns", admin).get_json()[0]["status"] == "Resolved"
    assert api.patch("/api/admin/concerns/9999", admin, {"status": "Open"}).status_code == 404


# ---------------------------------------------------------------- public & resources

def test_public_endpoints_need_no_login(api, app):
    _, m_token, mentor_id, mentee_id = matched_pair(api, app)
    record(api, m_token, mentee_id)
    api.mentor(app, "Unapproved Mentor", approve=False)
    assert api.get("/api/public/stats").get_json() == {"mentors": 1, "areas": 5, "sessions": 1, "feedback": None}
    (m,) = api.get("/api/public/mentors").get_json()
    assert set(m) == {"id", "name", "avatar", "title", "company", "tags", "available"} and m["id"] == mentor_id


def test_resources(api, app):
    assert api.get("/api/resources").status_code == 401
    token, _ = api.register("student", "New Student")  # available before the profile is complete
    everything = api.get("/api/resources", token).get_json()
    assert len(everything) == 8 and api.get("/api/resources?category=All", token).get_json() == everything
    placements = api.get("/api/resources?category=Placements", token).get_json()
    assert len(placements) == 3 and {r["category"] for r in placements} == {"Placements"}
    assert api.get("/api/resources", api.admin(app)).status_code == 403
