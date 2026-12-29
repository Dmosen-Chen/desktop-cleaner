from __future__ import annotations


def test_cli_reports_process_query_failure_without_traceback(
    monkeypatch, capsys
) -> None:
    import scripts.smoke_exe as smoke_exe
    from scripts.windows_processes import ProcessQueryError

    def fail_smoke(*_args, **_kwargs) -> None:
        raise ProcessQueryError("CIM query failed")

    monkeypatch.setattr(smoke_exe, "run_isolated_smoke", fail_smoke)

    assert smoke_exe.main([]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "[smoke] CIM query failed\n"
