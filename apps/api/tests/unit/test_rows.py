from pazira_api.mcp.rows import Rows


def test_no_restart_after_the_list_shrinks() -> None:
    page = Rows(21, 20)
    assert page.cut("items", ["one", "two"]) == []
    assert page.told() == {"rows_shown": {"items": "none of 2"}}
    page = Rows(2, 20)
    assert page.cut("items", ["one", "two"]) == ["two"]
    assert page.cut("items.skills", ["python", "sql"]) == ["python", "sql"]
    assert page.told() == {"rows_shown": {"items": "2 to 2 of 2"}}


def test_exact_server_limit_does_not_promise_a_complete_result() -> None:
    rows = Rows(None, 20, asked=20)
    assert rows.cut("items", list(range(20))) == list(range(20))
    assert rows.told() == {"rows_shown": {"items": "1 to 20 of 20 or more"}}
    complete = Rows(None, 20, asked=20)
    assert complete.cut("items", [1]) == [1]
    assert complete.told() == {}


def test_next_offset_does_not_skip_the_smaller_window() -> None:
    for order in [(20, 50), (50, 20)]:
        rows = Rows(None, 20)
        for limit in order:
            rows.cut(str(limit), list(range(70)), limit)
        assert "rows_from=21" in rows.told()["more"]
