"""
Tests for reporting a concern (students report their mentors, mentors their mentees) and for
those reports reaching the admin's Reports page.

    cd backend
    pytest tests/test_reports_api.py -v
"""
import pytest

from test_student_mentor_api import api, app, client, matched_pair, no_secrets  # noqa: F401 (fixtures)

DETAILS = "During our session on Monday the mentor was rude and used offensive language."
REASON = "Harassment or abusive language"


def report(api, token, mentorship_id, reason=REASON, details=DETAILS):
    return api.post("/api/reports", token, {"mentorshipId": mentorship_id, "reason": reason, "details": details})


# ---------------------------------------------------------------- access

@pytest.mark.parametrize("method", ["get", "post"])
def test_reports_need_a_student_or_mentor(api, app, method):
    call = lambda token=None: api.send(method, "/api/reports", token, body={} if method == "post" else None)
    assert call().status_code == 401
    assert call(api.admin(app)).status_code == 403


def test_pending_mentor_cannot_report(api, app):
    m_token, _ = api.mentor(app, "Pending Mentor", approve=False)
    assert api.get("/api/reports", m_token).status_code == 403


# ---------------------------------------------------------------- listing

def test_student_sees_their_mentor_and_mentor_their_mentee(api, app):
    s_token, m_token, _, ms_id = matched_pair(api, app)
    s = api.get("/api/reports", s_token).get_json()
    assert REASON in s["reasons"] and s["reports"] == []
    assert [(p["mentorshipId"], p["name"], p["role"], p["status"]) for p in s["reportable"]] == [
        (ms_id, "Rohit Mentor", "mentor", "active")]
    m = api.get("/api/reports", m_token).get_json()
    assert [(p["name"], p["role"]) for p in m["reportable"]] == [("Ananya Student", "student")]


def test_nobody_to_report_without_a_mentorship(api, app):
    s_token, _ = api.student("Lonely Student")
    assert api.get("/api/reports", s_token).get_json()["reportable"] == []


# ---------------------------------------------------------------- submitting

def test_student_reports_mentor_and_admin_sees_it(api, app):
    s_token, _, _, ms_id = matched_pair(api, app)
    r = report(api, s_token, ms_id)
    assert r.status_code == 201, r.get_json()
    body = r.get_json()
    assert body["reason"] == REASON and body["details"] == DETAILS and body["status"] == "Open"
    assert body["reportedUser"] == "Rohit Mentor" and body["reportedRole"] == "mentor"
    assert api.get("/api/reports", s_token).get_json()["reports"] == [body]

    (c,) = api.get("/api/admin/concerns", api.admin(app)).get_json()
    assert c["type"] == REASON and c["details"] == DETAILS and c["reporterType"] == "Student"
    assert c["reporter"] == "Ananya Student" and c["reportedUser"] == "Rohit Mentor" and c["reportedRole"] == "Mentor"
    assert c["mentee"] == "Ananya Student" and c["mentor"] == "Rohit Mentor"
    assert api.get("/api/admin/overview", api.admin(app)).get_json()["stats"]["openConcerns"] == 1


def test_mentor_reports_mentee(api, app):
    _, m_token, _, ms_id = matched_pair(api, app)
    r = report(api, m_token, ms_id, "Repeatedly missed sessions without notice", "Missed three booked sessions in a row.")
    assert r.status_code == 201, r.get_json()
    assert r.get_json()["reportedUser"] == "Ananya Student"
    (c,) = api.get("/api/admin/concerns", api.admin(app)).get_json()
    assert c["reporterType"] == "Mentor" and c["reportedUser"] == "Ananya Student"


def test_ended_mentorship_can_still_be_reported(api, app):
    s_token, _, _, ms_id = matched_pair(api, app)
    assert api.post(f"/api/student/mentorships/{ms_id}/end", s_token, {}).status_code == 200
    (p,) = api.get("/api/reports", s_token).get_json()["reportable"]
    assert p["status"] == "ended"
    assert report(api, s_token, ms_id).status_code == 201


def test_only_own_mentorships_can_be_reported(api, app):
    _, _, _, ms_id = matched_pair(api, app)
    outsider, _ = api.student("Other Student")
    r = report(api, outsider, ms_id)
    assert r.status_code == 404
    assert report(api, outsider, 9999).status_code == 404
    assert api.get("/api/admin/concerns", api.admin(app)).get_json() == []


def test_reported_user_comes_from_the_mentorship_not_the_body(api, app):
    s_token, _, _, ms_id = matched_pair(api, app)
    r = api.post("/api/reports", s_token, {
        "mentorshipId": ms_id, "reason": REASON, "details": DETAILS, "reportedUserId": 1, "reportedBy": 1})
    assert r.status_code == 201 and r.get_json()["reportedUser"] == "Rohit Mentor"
    (c,) = api.get("/api/admin/concerns", api.admin(app)).get_json()
    assert c["reporter"] == "Ananya Student"


@pytest.mark.parametrize("body,message", [
    ({}, "Choose who you are reporting"),
    ({"mentorshipId": "1"}, "Choose who you are reporting"),
    ({"mentorshipId": True}, "Choose who you are reporting"),
    ({"reason": ""}, "Reason is required"),
    ({"reason": "Made up reason"}, "Choose a reason from the list"),
    ({"details": ""}, "Description is required"),
    ({"details": "too short"}, "at least 20 characters"),
    ({"details": "x" * 2001}, "at most 2000 characters"),
    ({"details": 42}, "Description must be text"),
])
def test_validation(api, app, body, message):
    s_token, _, _, ms_id = matched_pair(api, app)
    full = {"mentorshipId": ms_id, "reason": REASON, "details": DETAILS}
    r = api.post("/api/reports", s_token, {**full, **body} if body else {})
    assert r.status_code == 400 and message in r.get_json()["message"]


def test_one_open_report_per_person(api, app):
    s_token, _, _, ms_id = matched_pair(api, app)
    assert report(api, s_token, ms_id).status_code == 201
    r = report(api, s_token, ms_id)
    assert r.status_code == 409 and "already have an open report" in r.get_json()["message"]

    admin = api.admin(app)
    (c,) = api.get("/api/admin/concerns", admin).get_json()
    assert api.patch(f"/api/admin/concerns/{c['id']}", admin, {"status": "Resolved"}).status_code == 200
    assert report(api, s_token, ms_id).status_code == 201  # a new report once the old one is resolved
    assert [x["status"] for x in api.get("/api/reports", s_token).get_json()["reports"]] == ["Open", "Resolved"]


def test_reports_are_private_to_the_reporter(api, app):
    s_token, m_token, _, ms_id = matched_pair(api, app)
    assert report(api, s_token, ms_id).status_code == 201
    assert api.get("/api/reports", m_token).get_json()["reports"] == []
