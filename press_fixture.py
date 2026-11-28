import argparse
from contextlib import closing, contextmanager
from functools import partial
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from desk.runtime import connect_database, initialize_database, main as workshop_main
from desk.server import make_server
from tests import Browser


FIXTURE = Path(__file__).resolve().parent / "samples" / "press-session.json"


def load_session():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@contextmanager
def running_desk(db_path):
    open_db = partial(connect_database, db_path)
    with closing(open_db()) as database:
        initialize_database(database)
    with make_server(open_db, port=0) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield Browser(server.server_address)
        finally:
            server.shutdown()
            thread.join()


def expect(response, status):
    if response.status != status:
        raise AssertionError(f"Expected HTTP {status}, got {response.status}: {response.source}")
    return response


def seed_workshop(browser, session):
    spec = session["source"]
    paper = spec["paper"]
    cells = ";".join(spec["paintable"])
    expect(browser.request("/papers", dict(paper=paper, rows=spec["rows"],
                                          columns=spec["columns"], paintable=cells)), 201)
    for first, second in spec["guides"]:
        expect(browser.guide(first, second, paper=paper), 200)
    for sample in spec["samples"]:
        preview = expect(browser.preview(sample["start"], sample["colour"], paper), 200)
        expect(browser.confirm(preview), 201)
    signed = expect(browser.issue(paper), 201)
    return signed.one("proof-result").attrs["data-proof"]


def smoke():
    session = load_session()
    with TemporaryDirectory(prefix="rubbing-press-") as directory:
        workshop_path = Path(directory) / "workshop.sqlite3"
        press_path = Path(directory) / "press.sqlite3"
        with running_desk(press_path) as press:
            with running_desk(workshop_path) as workshop:
                proof = seed_workshop(workshop, session)
                original = expect(workshop.proof(proof), 200)
                colours = original.proof_colours()
                origins = original.values("data-origin")
                if colours != [["1,1", "blue"], ["1,2", "red"]] or origins != ["S-1", "S-2"]:
                    raise AssertionError((colours, origins))
                if original.values("data-cell", "blank-cells") != ["1,3"]:
                    raise AssertionError("Expected a paintable blank at 1,3")
            expect(press.request("/"), 200)
            expect(press.proof(proof), 404)
        with running_desk(workshop_path) as reopened:
            if expect(reopened.proof(proof), 200).source != original.source:
                raise AssertionError("The original proof changed after restart")
    print(json.dumps({"proof": proof, "colours": colours, "origins": origins,
                      "blank": ["1,3"], "other_desk_status": 404}, ensure_ascii=False))


def main(argv=None):
    parser = argparse.ArgumentParser(description="拓印工作坊双端样例设施")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("smoke", help="核对普通清样及两个独立工作台")
    serve = commands.add_parser("serve", help="启动单个工作台")
    serve.add_argument("--db", default="workshop.sqlite3")
    serve.add_argument("--host", default="127.0.0.1", choices=["127.0.0.1"])
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    if args.command == "serve":
        return workshop_main(["--db", args.db, "serve", "--port", str(args.port)])
    smoke()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
