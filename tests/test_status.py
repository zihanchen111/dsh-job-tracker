import pytest

from job_tracker.domain import status as st


@pytest.mark.parametrize(
    "raw,code",
    [
        ("投递", st.APPLIED),
        ("投递中", st.APPLIED),
        ("已投递", st.APPLIED),
        ("一面", st.FIRST),
        ("初面", st.FIRST),
        ("二面", st.SECOND),
        ("三面", st.THIRD),
        ("笔试", st.TEST),
        ("被拒", st.REJECTED),
        ("未通过", st.REJECTED),
        ("发放offer", st.OFFER),
        ("Offer", st.OFFER),
        ("待入职", st.ONBOARDING),
    ],
)
def test_aliases(raw, code):
    assert st.normalize_status(raw) == (code, True)


def test_unknown_status_kept():
    code, valid = st.normalize_status("已投👇")
    assert code == st.UNKNOWN
    assert valid is False


def test_blank_status_defaults_to_applied():
    assert st.normalize_status("") == (st.APPLIED, True)
    assert st.normalize_status(None) == (st.APPLIED, True)


def test_terminal_and_active():
    assert st.is_terminal(st.REJECTED)
    assert st.is_terminal(st.OFFER)
    assert not st.is_terminal(st.APPLIED)
    assert st.is_active(st.ONBOARDING)


def test_rejected_label_is_soft_but_db_label_true():
    assert st.label(st.REJECTED) == "未通过"
    assert st.db_label(st.REJECTED) == "被拒"
