import io
import sys

from scheduler import cli
from tests.conftest import PASSWORD


def run(monkeypatch, capsys, argv, stdin=""):
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    code = cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


async def test_cli_user_lifecycle(monkeypatch, capsys):
    # cli.main uses asyncio.run, so run it outside the test's event loop.
    import asyncio

    loop = asyncio.get_running_loop()

    def call(argv, stdin=""):
        return run(monkeypatch, capsys, argv, stdin)

    code, out, _ = await loop.run_in_executor(None, call, ["create-user", "--name", "Huseyn", "--email", "huseyn@example.com",
                                                           "--color", "d9560b", "--password-stdin"], PASSWORD + "\n")
    assert code == 0 and "created Huseyn" in out

    code, _, err = await loop.run_in_executor(None, call, ["create-user", "--name", "H", "--email", "h2@example.com",
                                                           "--password-stdin"], "short\n")
    assert code == 1 and "at least" in err

    code, out, _ = await loop.run_in_executor(None, call, ["list-users"])
    assert code == 0 and "huseyn@example.com" in out and "#D9560B" in out

    code, out, _ = await loop.run_in_executor(None, call, ["set-password", "--email", "HUSEYN@example.com", "--password-stdin"],
                                              "another-long-password\n")
    assert code == 0
