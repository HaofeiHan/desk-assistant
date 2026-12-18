import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import ics, logic  # noqa: E402

TODAY = dt.date(2026, 12, 6)  # a Sunday


def hist(ratio, n, source="real", est=30):
    return [{"est_user_min": est, "actual_min": round(est * ratio), "source": source} for _ in range(n)]


# ------------------------------------------------------------- capture
def test_capture_example_sentence():
    r = logic.parse_capture("周二前写完 README，大概 30 分钟", TODAY)
    assert r["title"] == "写 README"
    assert r["est_min"] == 30
    assert r["due"] == "2026-12-08"  # next Tuesday


def test_capture_english_sentences():
    r = logic.parse_capture("Finish README by Tuesday, about 30 minutes", TODAY)
    assert r == {"title": "Finish README", "due": "2026-12-08", "est_min": 30, "parser": "rules"}
    assert logic.parse_capture("read paper an hour and a half", TODAY)["est_min"] == 90
    assert logic.parse_capture("make slides next wed 2h", TODAY)["due"] == "2026-12-09"
    assert logic.parse_capture("submit report Dec 20", TODAY)["due"] == "2026-12-20"
    r = logic.parse_capture("study for exam 12/9 45 min", TODAY)
    assert r["title"] == "Study for exam" and r["est_min"] == 45 and r["due"] == "2026-12-09"
    assert logic.parse_capture("Remind me to buy milk tomorrow", TODAY)["title"] == "Buy milk"


def test_capture_hours_and_halves():
    assert logic.parse_capture("做 PPT 1小时30分", TODAY)["est_min"] == 90
    assert logic.parse_capture("读论文 一个半小时", TODAY)["est_min"] == 90
    assert logic.parse_capture("散步 半小时", TODAY)["est_min"] == 30
    assert logic.parse_capture("复习 两小时", TODAY)["est_min"] == 120
    assert logic.parse_capture("整理 二十五分钟", TODAY)["est_min"] == 25


def test_capture_relative_days_and_dates():
    assert logic.parse_capture("明天交作业", TODAY)["due"] == "2026-12-07"
    assert logic.parse_capture("后天开会准备", TODAY)["due"] == "2026-12-08"
    # weeks start on Monday: from Sunday 12/6, "下周三" is Wed 12/9; from Wed 12/2 it is also 12/9
    assert logic.parse_capture("下周三 提交", TODAY)["due"] == "2026-12-09"
    assert logic.parse_capture("下周三 提交", dt.date(2026, 12, 2))["due"] == "2026-12-09"
    assert logic.parse_capture("周三 提交", dt.date(2026, 12, 2))["due"] == "2026-12-02"
    assert logic.parse_capture("12月20日 交报告", TODAY)["due"] == "2026-12-20"
    assert logic.parse_capture("买牛奶", TODAY)["due"] is None


def test_capture_never_returns_empty_title():
    assert logic.parse_capture("30分钟", TODAY)["title"]


# ----------------------------------------------------------- estimates
def test_estimate_needs_three_records():
    e = logic.estimate(30, hist(1.5, 2))
    assert not e["enough"] and e["adjusted_min"] == 30 and e["n"] == 2


def test_estimate_corrects_with_median_ratio():
    e = logic.estimate(30, hist(1.4, 5))
    assert e["enough"] and e["multiplier"] == 1.4 and e["adjusted_min"] == 40 and e["basis"] == "real"


def test_estimate_prefers_real_over_sample_and_labels_sample():
    both = hist(2.0, 3, "sample") + hist(1.0, 3, "real")
    assert logic.estimate(30, both)["basis"] == "real"
    assert logic.estimate(30, hist(2.0, 3, "sample"))["basis"] == "sample"
    assert logic.estimate(30, hist(2.0, 2, "sample") + hist(1.0, 2, "real"))["enough"] is False


def test_estimate_is_robust_to_one_outlier_and_clamped():
    h = hist(1.4, 4) + [{"est_user_min": 10, "actual_min": 300, "source": "real"}]
    assert logic.estimate(30, h)["multiplier"] == 1.4
    assert logic.estimate(30, hist(10, 4))["multiplier"] == 3.0


def test_estimate_none_without_user_estimate():
    assert logic.estimate(None, hist(1.4, 5))["enough"] is False


def test_fmt_dur():
    assert logic.fmt_dur(45) == "45 min"
    assert logic.fmt_dur(60) == "1 h"
    assert logic.fmt_dur(176) == "2 h 56 min"


# ----------------------------------------------------------------- nudge
NOW = dt.datetime(2026, 12, 6, 12, 4)


def task(i, title, est=30, due=None, **kw):
    return {"id": i, "title": title, "status": "pending", "est_user_min": est, "due": due,
            "timer_started_at": None, **kw}


def event(title, hours_ahead, mins=90):
    s = NOW + dt.timedelta(hours=hours_ahead)
    return {"title": title, "start": s, "end": s + dt.timedelta(minutes=mins)}


def test_nudge_in_time():
    n = logic.build_nudge([task(1, "写 README", 30)], [event("课堂", 3)], NOW, hist(1.4, 5))
    assert n["kind"] == "start_in_time" and n["est_min"] == 40
    assert "Start now" in n["text"] and "2 h 20 min left" in n["text"]


def test_nudge_not_enough_and_tight():
    n = logic.build_nudge([task(1, "做 PPT", 120)], [event("课堂", 1)], NOW, [])
    assert n["kind"] == "not_enough"
    n = logic.build_nudge([task(1, "x", 50)], [event("课堂", 1)], NOW, [])
    assert n["kind"] == "tight"


def test_nudge_quiet_rules():
    t, e = [task(1, "x")], [event("课堂", 3)]
    assert logic.build_nudge(t, e, NOW.replace(hour=23, minute=30), []) is None
    assert logic.build_nudge(t, e, NOW.replace(hour=5), []) is None
    assert logic.build_nudge([], e, NOW, []) is None
    assert logic.build_nudge(t, e, NOW, [], snooze_until=NOW + dt.timedelta(minutes=10)) is None
    assert logic.build_nudge(t, e, NOW, [], muted={"start_in_time"}) is None
    running = [task(1, "x", timer_started_at="2026-12-06T12:00:00")]
    assert logic.build_nudge(running, e, NOW, []) is None


def test_nudge_without_event():
    n = logic.build_nudge([task(1, "x", 20, due="2026-12-06")], [], NOW, [])
    assert n["kind"] == "due_today"
    n = logic.build_nudge([task(1, "x", 20, due="2026-12-01")], [], NOW, [])
    assert n["kind"] == "overdue"


def test_due_label():
    assert logic.due_label("2026-12-06", TODAY) == "Today"
    assert logic.due_label("2026-12-07", TODAY) == "Tomorrow"
    assert logic.due_label("2026-12-04", TODAY) == "Overdue 2 days"
    assert logic.due_label("2026-12-20", TODAY) == "Dec 20"


# ------------------------------------------------------------------- ics
ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
SUMMARY:Studio\\, weekly
DTSTART;TZID=America/New_York:20261207T100000
DTEND;TZID=America/New_York:20261207T113000
RRULE:FREQ=WEEKLY;COUNT=3
END:VEVENT
BEGIN:VEVENT
SUMMARY:All day
DTSTART;VALUE=DATE:20261208
END:VEVENT
BEGIN:VEVENT
SUMMARY:Folded
 title
DTSTART:20261209T150000
END:VEVENT
END:VCALENDAR
"""


def test_ics_parses_recurring_allday_folded():
    evs = ics.parse_ics(ICS, dt.datetime(2026, 12, 6, 12, 0), days_ahead=30)
    titles = [e["title"] for e in evs]
    assert titles.count("Studio, weekly") == 3
    assert "All day" in titles and "Foldedtitle" in titles
    all_day = next(e for e in evs if e["title"] == "All day")
    assert all_day["all_day"] and all_day["start"].hour == 0
    studio = [e for e in evs if e["title"].startswith("Studio")]
    assert [e["start"].date().day for e in studio] == [7, 14, 21]


def test_relative_due_dates():
    T = dt.date(2026, 12, 8)  # a Tuesday
    due = lambda x: logic.parse_capture(x, T)["due"]
    assert due("essay in 3 days") == "2026-12-11"
    assert due("report in two weeks") == "2026-12-22"
    assert due("read paper next week") == "2026-12-14"
    assert due("clean room this weekend") == "2026-12-12"
    assert due("call mom next weekend") == "2026-12-19"
    assert due("submit form end of the week") == "2026-12-11"
    assert due("pay rent by the end of the month") == "2026-12-31"
    assert due("renew passport next month") == "2027-01-01"
    assert due("dentist on the 15th") == "2026-12-15"
    assert due("quiz by the 20th") == "2026-12-20"
    assert due("form due the 3rd") == "2027-01-03"            # already past this month
    assert due("fix bug 2026-12-15") == "2026-12-15"
    assert due("homework tomorow") == "2026-12-09" and due("demo wensday") == "2026-12-09"
    assert due("写报告3天后") == "2026-12-11" and due("复习 下周") == "2026-12-14"
    assert due("打扫 周末") == "2026-12-12" and due("交房租 月底") == "2026-12-31"
    assert due("交作业 15号") == "2026-12-15" and due("买菜 下周末") == "2026-12-19"
    assert due("buy a 20th birthday gift") is None             # an ordinal that isn't a date


def test_duration_ranges_and_clean_titles():
    T = dt.date(2026, 12, 8)
    r = logic.parse_capture("read 3-4 hours", T)
    assert r["est_min"] == 240 and r["title"] == "Read"
    assert logic.parse_capture("emails 20 to 30 min", T)["est_min"] == 30
    r = logic.parse_capture("essay in 3 days, about 2 hours", T)
    assert r["title"] == "Essay" and r["due"] == "2026-12-11" and r["est_min"] == 120
